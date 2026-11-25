"""Testes de regressao para ResolvedorArquivosBatchService, QBittorrentAdapter e Pipeline de Batches."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock

from omnime.adapters.qbittorrent_adapter import QBittorrentAdapter
from omnime.domain.enums import EpisodeStatus, ModoDownload, RecapPolicy
from omnime.domain.models import (
    PostProcessResult,
    SearchProfile,
    TorrentFileEntry,
    TorrentStatus,
    TrackedEpisode,
)
from omnime.domain.release_parser import ReleaseParser
from omnime.ports.downloader_port import DownloaderPort
from omnime.repositories.sqlite_repository import RepositorioSqlite
from omnime.services.gerenciador_on_demand import GerenciadorOnDemand
from omnime.services.pipeline_episodios import PipelineEpisodiosService
from omnime.services.resolvedor_arquivos_batch import ResolvedorArquivosBatchService
from tests.fakes.fake_adapters import FakeDownloader


def test_resolvedor_arquivos_batch_ignora_extras_recaps_e_nunca_cai_no_maior_mkv() -> None:
    """Bug #2: nunca retorna S02E10 maior para ep02 quando ep02 nao existe no batch."""
    arquivos = [
        TorrentFileEntry(0, "Clevatess S02/Extras/NCOP1.mkv", "/dl/NCOP1.mkv", 250_000_000),
        TorrentFileEntry(1, "Clevatess S02/Specials/Bonus_PV.mkv", "/dl/Bonus_PV.mkv", 150_000_000),
        TorrentFileEntry(2, "Clevatess S02/Clevatess - OP1.mkv", "/dl/OP1.mkv", 120_000_000),
        TorrentFileEntry(3, "Clevatess S02/Clevatess - ED1.mkv", "/dl/ED1.mkv", 120_000_000),
        TorrentFileEntry(4, "Clevatess S02/Clevatess - OVA1.mkv", "/dl/OVA1.mkv", 800_000_000),
        TorrentFileEntry(5, "Clevatess S02/[AnoZu] Clevatess S02E01 1080p DDP 2.0 H.264.mkv", "/dl/E01.mkv", 900_000_000),
        TorrentFileEntry(6, "Clevatess S02/[AnoZu] Clevatess S02E06.5 1080p Recap.mkv", "/dl/E06_5.mkv", 950_000_000),
        TorrentFileEntry(7, "Clevatess S02/[AnoZu] Clevatess S02E10 1080p DDP 2.0 H.264.mkv", "/dl/E10.mkv", 1_800_000_000),
    ]

    # Episodio 01 resolve para E01.mkv (mesmo E10 sendo o dobro do tamanho)
    res_ep1 = ResolvedorArquivosBatchService.resolver_arquivo_episodio(arquivos, 1.0, season_number=2)
    assert res_ep1 is not None and res_ep1.full_path == "/dl/E01.mkv"

    # Episodio 02 ausente no batch de >=2 videos: retorna None (JAMAIS E10.mkv!)
    res_ep2 = ResolvedorArquivosBatchService.resolver_arquivo_episodio(arquivos, 2.0, season_number=2)
    assert res_ep2 is None

    # Recap 6.5 ignorado por padrao, mas aceito quando RecapPolicy.BAIXAR_SEPARADO
    assert (
        ResolvedorArquivosBatchService.resolver_arquivo_episodio(
            arquivos, 6.5, season_number=2, recap_policy=RecapPolicy.IGNORAR
        )
        is None
    )
    res_recap = ResolvedorArquivosBatchService.resolver_arquivo_episodio(
        arquivos, 6.5, season_number=2, recap_policy=RecapPolicy.BAIXAR_SEPARADO
    )
    assert res_recap is not None and res_recap.full_path == "/dl/E06_5.mkv"


def test_resolvedor_filtra_temporada_em_batch_multi_temporada() -> None:
    """Em batch S01-S02, seleciona S02E02 quando season_number=2 e ignora S01E02."""
    arquivos = [
        TorrentFileEntry(0, "Clevatess S01-S02/Season 1/Clevatess - 02.mkv", "/dl/S1E02.mkv", 1_500_000_000),
        TorrentFileEntry(1, "Clevatess S01-S02/Season 2/Clevatess - 02.mkv", "/dl/S2E02.mkv", 1_100_000_000),
        TorrentFileEntry(2, "Clevatess S01-S02/Clevatess S01E03.mkv", "/dl/S1E03.mkv", 1_400_000_000),
        TorrentFileEntry(3, "Clevatess S01-S02/Clevatess S02E03.mkv", "/dl/S2E03.mkv", 1_200_000_000),
    ]
    r2 = ResolvedorArquivosBatchService.resolver_arquivo_episodio(arquivos, 2.0, season_number=2)
    r3 = ResolvedorArquivosBatchService.resolver_arquivo_episodio(arquivos, 3.0, season_number=2)
    assert r2 is not None and r2.full_path == "/dl/S2E02.mkv"
    assert r3 is not None and r3.full_path == "/dl/S2E03.mkv"


def test_qbittorrent_adapter_listar_prioridade_e_conclusao_por_episodio(tmp_path: Path) -> None:
    """Valida novos metodos do DownloaderPort em QBittorrentAdapter e FakeDownloader."""
    assert isinstance(FakeDownloader(), DownloaderPort)

    cliente = MagicMock()
    adapter = QBittorrentAdapter(
        url="http://127.0.0.1:8080", username="u", password="p", client_factory=lambda **kw: cliente
    )
    assert isinstance(adapter, DownloaderPort)

    h = "b" * 40
    ep1_file = tmp_path / "Batch" / "Clevatess S02E01.mkv"
    ep1_file.parent.mkdir(parents=True, exist_ok=True)
    ep1_file.write_bytes(b"video_ep1")

    cliente.torrents_info.return_value = [
        {
            "hash": h,
            "name": "Clevatess S02",
            "state": "stalledUP",
            "progress": 0.5,
            "save_path": str(tmp_path),
            "content_path": str(tmp_path / "Batch"),
            "amount_left": 0,
        }
    ]
    cliente.torrents_files.return_value = [
        {"index": 0, "name": "Batch/Clevatess S02E01.mkv", "size": 900, "progress": 1.0, "priority": 1},
        {"index": 1, "name": "Batch/Clevatess S02E02.mkv", "size": 1200, "progress": 0.0, "priority": 0},
    ]

    entradas = adapter.listar_arquivos_torrent(h)
    assert len(entradas) == 2 and entradas[0].index == 0 and entradas[1].priority == 0

    assert adapter.definir_prioridade_arquivos(h, [1], 1) is True
    cliente.torrents_file_priority.assert_called_once_with(torrent_hash=h, file_ids=[1], priority=1)

    assert adapter.obter_arquivo_episodio(h, 1.0, season_number=2) == str(ep1_file)
    assert adapter.esta_concluido_para_processamento(h, episode_number=1.0) is True
    assert adapter.esta_concluido_para_processamento(h, episode_number=2.0) is False


def test_pipeline_batch_proativo_cache_ciclo_e_fan_out_completo(tmp_path: Path) -> None:
    """Seleciona batch uma unica vez para 3 episodios, evita spam no Nyaa e faz fan-out por arquivo."""
    repo = RepositorioSqlite(str(tmp_path / "batch_fanout.db"))
    indexer = MagicMock()
    downloader = MagicMock()
    post_processor = MagicMock()
    lib_dir = tmp_path / "Biblioteca"

    pipeline = PipelineEpisodiosService(
        repo=repo, indexer=indexer, downloader=downloader, post_processor=post_processor, library_dir=str(lib_dir)
    )

    perfil = SearchProfile(modo_download=ModoDownload.PADRAO, resolution="1080p", preferir_batch=True)
    repo.salvar_obra(9001, "Clevatess II", perfil, title_english="Clevatess Season 2", total_episodes=3)
    passado = (datetime.now(timezone.utc) - timedelta(hours=3)).isoformat()
    for n in (1, 2, 3):
        repo.salvar_episodio(
            TrackedEpisode(f"9001:ep0{n}", 9001, float(n), passado, status=EpisodeStatus.NA_JANELA_DE_BUSCA)
        )

    batch_hash = "c" * 40
    cand_batch = ReleaseParser.parse_release(
        "[AnoZu] Clevatess S02 1080p CR WEB-DL Multi-Sub DDP 2.0 H.264 | Clevatess II: Majuu no Ou",
        magnet_url=f"magnet:?xt=urn:btih:{batch_hash}",
        torrent_hash=batch_hash,
    )
    assert cand_batch is not None and cand_batch.is_batch is True

    indexer.obter_ultimos_lancamentos.return_value = []
    indexer.buscar_por_termo.return_value = [cand_batch]
    downloader.listar_arquivos_torrent.return_value = []
    downloader.adicionar_torrent.return_value = batch_hash

    res_busca = pipeline.processar_janela_de_busca()
    assert len(res_busca) == 3
    assert all(e.status == EpisodeStatus.BAIXANDO and e.torrent_hash == batch_hash for e in res_busca)
    # Adicionou o torrent do batch UMA unica vez para os 3 episodios!
    assert downloader.adicionar_torrent.call_count == 1
    # Cache intra-ciclo: nao repetiu o mesmo termo para cada um dos 3 episodios
    termos_chamados = [c.args[0] for c in indexer.buscar_por_termo.call_args_list]
    assert len(termos_chamados) == len(set(t.lower() for t in termos_chamados))

    # Agora simula conclusao do batch com 3 arquivos distintos em disco e fan-out
    seed_dir = tmp_path / "seed"
    seed_dir.mkdir(parents=True)
    arquivos_batch: list[TorrentFileEntry] = []
    mapa_caminhos: dict[float, str] = {}
    for idx, n in enumerate((1, 2, 3)):
        p = seed_dir / f"[AnoZu] Clevatess S02E0{n} 1080p DDP 2.0 H.264.mkv"
        p.write_bytes(f"conteudo_ep_{n}".encode("utf-8"))
        mapa_caminhos[float(n)] = str(p)
        arquivos_batch.append(TorrentFileEntry(idx, p.name, str(p), 1000 + n * 500, progress=1.0, priority=1))

    downloader.listar_arquivos_torrent.return_value = arquivos_batch
    downloader.esta_concluido_para_processamento.return_value = True
    downloader.obter_arquivo_episodio.side_effect = lambda h, ep_num, season_number=None: mapa_caminhos.get(float(ep_num))
    post_processor.processar_episodio.side_effect = lambda req: PostProcessResult(
        success=True, exit_code=2, skipped_already_exists=True, should_retry=False, output_video_path=req.input_mkv_path
    )

    prontos = pipeline.processar_downloads_e_legendas()
    assert len(prontos) == 3
    for n in (1, 2, 3):
        ep_db = repo.obter_episodio(f"9001:ep0{n}")
        assert ep_db is not None
        assert ep_db.status == EpisodeStatus.PRONTO_PARA_ASSISTIR
        assert ep_db.fonte_legenda == "ORIGINAL_PT"
        assert ep_db.raw_file_path == mapa_caminhos[float(n)]
        assert ep_db.processed_file_path is not None and f"S02E0{n}" in ep_db.processed_file_path
    repo.encerrar()


def test_on_demand_batch_aplica_prioridade_seletiva_e_avanca_janela(tmp_path: Path) -> None:
    """Opcao A: no ON_DEMAND aplica prioridade 1 apenas na janela ativa e libera 1 nos proximos ao avancar."""
    repo = RepositorioSqlite(str(tmp_path / "ondemand_batch.db"))
    indexer = MagicMock()
    downloader = MagicMock()
    post_processor = MagicMock()
    pipeline = PipelineEpisodiosService(
        repo=repo, indexer=indexer, downloader=downloader, post_processor=post_processor, library_dir=str(tmp_path / "Lib")
    )

    perfil = SearchProfile(modo_download=ModoDownload.ON_DEMAND, on_demand_janela=2, preferir_batch=True)
    repo.salvar_obra(9002, "Clevatess II", perfil, total_episodes=4)
    passado = (datetime.now(timezone.utc) - timedelta(hours=3)).isoformat()
    for n in (1, 2):
        repo.salvar_episodio(
            TrackedEpisode(f"9002:ep0{n}", 9002, float(n), passado, status=EpisodeStatus.NA_JANELA_DE_BUSCA)
        )

    batch_hash = "d" * 40
    cand_batch = ReleaseParser.parse_release(
        "[AnoZu] Clevatess S02 1080p CR WEB-DL Multi-Sub DDP 2.0 H.264",
        magnet_url=f"magnet:?xt=urn:btih:{batch_hash}",
        torrent_hash=batch_hash,
    )
    arquivos_batch = [
        TorrentFileEntry(0, "Clevatess/S02E01.mkv", "/dl/S02E01.mkv", 1000, progress=0.0, priority=1),
        TorrentFileEntry(1, "Clevatess/S02E02.mkv", "/dl/S02E02.mkv", 1000, progress=0.0, priority=1),
        TorrentFileEntry(2, "Clevatess/S02E03.mkv", "/dl/S02E03.mkv", 1000, progress=0.0, priority=1),
        TorrentFileEntry(3, "Clevatess/S02E04.mkv", "/dl/S02E04.mkv", 1000, progress=0.0, priority=1),
        TorrentFileEntry(4, "Clevatess/Extras/NCOP.mkv", "/dl/NCOP.mkv", 200, progress=0.0, priority=1),
    ]
    indexer.obter_ultimos_lancamentos.return_value = [cand_batch]
    downloader.adicionar_torrent.return_value = batch_hash
    downloader.listar_arquivos_torrent.return_value = arquivos_batch
    downloader.obter_status_torrent.return_value = TorrentStatus(hash=batch_hash, state="downloading", progress=0.1)

    pipeline.processar_janela_de_busca()

    chamadas_prio = downloader.definir_prioridade_arquivos.call_args_list
    # Ep 1 e 2 recebem prioridade 1; Ep 3, 4 e NCOP recebem prioridade 0
    assert any(c.args == (batch_hash, [0, 1], 1) or set(c.args[1]) == {0, 1} and c.args[2] == 1 for c in chamadas_prio)
    assert any(set(c.args[1]) == {2, 3, 4} and c.args[2] == 0 for c in chamadas_prio)

    # Marca ep 1 como assistido e avanca janela On Demand -> promove/cria ep 3 liberando prioridade 1 no arquivo idx=2
    downloader.definir_prioridade_arquivos.reset_mock()
    ep1 = repo.obter_episodio("9002:ep01")
    assert ep1 is not None
    repo.salvar_episodio(TrackedEpisode(
        ep1.episode_id, ep1.anilist_id, ep1.episode_number, ep1.airing_at_utc,
        status=EpisodeStatus.ASSISTIDO, torrent_hash=batch_hash, is_watched=True
    ))

    novos = GerenciadorOnDemand.verificar_e_avancar_janela(9002, repo, downloader=downloader)
    assert len(novos) == 1 and novos[0].episode_number == 3.0
    assert novos[0].torrent_hash == batch_hash
    assert novos[0].status == EpisodeStatus.BAIXANDO
    assert any(set(c.args[1]) == {1, 2} and c.args[2] == 1 for c in downloader.definir_prioridade_arquivos.call_args_list)
    repo.encerrar()
