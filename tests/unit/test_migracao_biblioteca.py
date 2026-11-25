"""Testes unitarios de migracao de biblioteca, verificacao de espaco livre e pasta temporaria."""
from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

from omnime.contratos_ui import AppConfigDTO, LibraryMigrationResultDTO
from omnime.controlador import ControladorApp
from omnime.domain.enums import EpisodeStatus
from omnime.domain.models import PostProcessResult, ReleaseCandidate, SearchProfile, TrackedEpisode
from omnime.orquestrador import OrquestradorOmnime
from omnime.repositories.sqlite_repository import RepositorioSqlite
from omnime.services import migracao_biblioteca as mod_migracao
from omnime.services.migracao_biblioteca import formatar_tamanho_bytes, obter_espaco_livre_destino
from omnime.services.pipeline_episodios import obter_pasta_temp_downloads
from tests.unit.test_controlador_app import FakeIndexer, FakeMetadata, FakePlayer, FakePostProcessor, FakeView
from omnime.domain.models import PlayerSessionStatus


def test_formatadores_e_espaco_livre_destino(tmp_path: Path) -> None:
    assert formatar_tamanho_bytes(512) == "512 B"
    assert formatar_tamanho_bytes(2048) == "2.00 KB"
    assert formatar_tamanho_bytes(5 * 1024 * 1024) == "5.00 MB"
    assert formatar_tamanho_bytes(3 * 1024 * 1024 * 1024) == "3.00 GB"

    destino_inexistente = tmp_path / "PastaNova" / "Subpasta" / "Animes"
    espaco = obter_espaco_livre_destino(str(destino_inexistente))
    assert espaco > 0


def test_pipeline_baixa_em_pasta_temp_e_salva_na_pasta_do_anime(tmp_path: Path) -> None:
    lib_dir = tmp_path / "AnimesSelecionados"
    repo = RepositorioSqlite(str(tmp_path / "omnime.db"))
    indexer = MagicMock()
    downloader = MagicMock()
    post_processor = MagicMock()
    player = MagicMock()

    orq = OrquestradorOmnime(
        repo=repo,
        metadata=MagicMock(),
        indexer=indexer,
        downloader=downloader,
        post_processor=post_processor,
        player=player,
        library_dir=str(lib_dir),
    )

    repo.salvar_obra(154587, "Sousou no Frieren", SearchProfile())
    ep = TrackedEpisode(
        episode_id="154587:ep01",
        anilist_id=154587,
        episode_number=1.0,
        airing_at_utc="2026-11-15T10:00:00+00:00",
        status=EpisodeStatus.NA_JANELA_DE_BUSCA,
    )
    repo.salvar_episodio(ep)

    hash_hex = "e" * 40
    indexer.obter_ultimos_lancamentos.return_value = [
        ReleaseCandidate(
            raw_title="[SubsPlease] Sousou no Frieren - 01 (1080p).mkv",
            parsed_title="Sousou no Frieren",
            episode_number=1.0,
            is_recap=False,
            group="SubsPlease",
            resolution="1080p",
            codec="x264",
            magnet_url=f"magnet:?xt=urn:btih:{hash_hex}",
            torrent_hash=hash_hex,
            pub_date_utc="2026-11-15T12:00:00Z",
        )
    ]
    downloader.adicionar_torrent.return_value = hash_hex
    downloader.esta_concluido_para_processamento.return_value = False

    orq.executar_ciclo_scheduler()
    esperado_temp = Path(obter_pasta_temp_downloads(str(lib_dir), "Sousou no Frieren"))
    assert esperado_temp.is_dir()
    downloader.adicionar_torrent.assert_called_once()
    assert downloader.adicionar_torrent.call_args.kwargs["save_path"] == str(esperado_temp)

    arquivo_temp = esperado_temp / "Frieren_01.mkv"
    arquivo_temp.write_bytes(b"video_em_seed")
    downloader.esta_concluido_para_processamento.return_value = True
    downloader.obter_arquivo_principal.return_value = str(arquivo_temp)
    post_processor.processar_episodio.return_value = PostProcessResult(
        success=True,
        exit_code=2,
        skipped_already_exists=True,
        should_retry=False,
        output_video_path=str(arquivo_temp),
    )

    orq.executar_ciclo_scheduler()
    ep_pronto = repo.obter_episodio("154587:ep01")
    esperado_final = lib_dir / "Sousou no Frieren" / "Frieren_01.mkv"
    assert ep_pronto is not None
    assert ep_pronto.processed_file_path == str(esperado_final)
    assert esperado_final.is_file()
    assert arquivo_temp.is_file()
    orq.encerrar()


def test_controlador_migra_biblioteca_preservando_pastas_por_anime_e_emite_aviso(tmp_path: Path, monkeypatch) -> None:
    for c in ("OMNIME_LIBRARY_DIR", "TRADUTOR_EXE_PATH", "MPCHC_EXE_PATH", "QBITTORRENT_URL", "QBITTORRENT_USERNAME", "QBITTORRENT_PASSWORD"):
        monkeypatch.delenv(c, raising=False)

    bib_antiga = tmp_path / "BibliotecaAntiga"
    bib_nova = tmp_path / "BibliotecaNova"
    pasta_anime1 = bib_antiga / "Sousou no Frieren"
    pasta_anime2 = bib_antiga / "DanDaDan"
    pasta_temp_anime2 = bib_antiga / "_temp_downloads" / "DanDaDan"
    pasta_anime1.mkdir(parents=True)
    pasta_anime2.mkdir(parents=True)
    pasta_temp_anime2.mkdir(parents=True)

    arq_frieren = pasta_anime1 / "Frieren_Ep01.mkv"
    arq_frieren.write_bytes(b"frieren_ep01_conteudo")
    arq_dandadan = pasta_anime2 / "DanDaDan_Ep01.mkv"
    arq_dandadan.write_bytes(b"dandadan_ep01_conteudo")
    arq_temp_dandadan = pasta_temp_anime2 / "DanDaDan_Ep02.mkv.!qB"
    arq_temp_dandadan.write_bytes(b"parcial")

    downloader = MagicMock()
    downloader.esta_online.return_value = True
    downloader.mover_torrent.return_value = True
    orq = OrquestradorOmnime(
        repo=RepositorioSqlite(str(tmp_path / "omnime.db")),
        metadata=FakeMetadata(""),
        indexer=FakeIndexer(),
        downloader=downloader,
        post_processor=FakePostProcessor(),
        player=FakePlayer(PlayerSessionStatus(False, None, 0, 0, 0)),
        library_dir=str(bib_antiga),
    )
    orq.repo.salvar_obra(154587, "Sousou no Frieren", SearchProfile())
    orq.repo.salvar_obra(171018, "DanDaDan", SearchProfile())
    orq.repo.salvar_episodio(
        TrackedEpisode(
            episode_id="154587:ep01",
            anilist_id=154587,
            episode_number=1.0,
            airing_at_utc="2026-11-15T10:00:00+00:00",
            status=EpisodeStatus.PRONTO_PARA_ASSISTIR,
            processed_file_path=str(arq_frieren),
        )
    )
    orq.repo.salvar_episodio(
        TrackedEpisode(
            episode_id="171018:ep01",
            anilist_id=171018,
            episode_number=1.0,
            airing_at_utc="2026-11-15T10:00:00+00:00",
            status=EpisodeStatus.PRONTO_PARA_ASSISTIR,
            processed_file_path=str(arq_dandadan),
        )
    )
    hash_ativo = "f" * 40
    orq.repo.salvar_episodio(
        TrackedEpisode(
            episode_id="171018:ep02",
            anilist_id=171018,
            episode_number=2.0,
            airing_at_utc="2026-11-16T10:00:00+00:00",
            status=EpisodeStatus.BAIXANDO,
            torrent_hash=hash_ativo,
            raw_file_path=str(arq_temp_dandadan),
        )
    )

    view = FakeView()
    ctrl = ControladorApp(view, orq, executor_assincrono=False, caminho_env=str(tmp_path / ".env"))
    ctrl.save_settings(
        AppConfigDTO(
            library_dir=str(bib_nova),
            tradutor_exe_path="tradutor.exe",
            mpchc_exe_path="mpc.exe",
            qb_url="http://127.0.0.1:8080",
            qb_username="admin",
            qb_password="123",
        )
    )

    novo_frieren = bib_nova / "Sousou no Frieren" / "Frieren_Ep01.mkv"
    novo_dandadan = bib_nova / "DanDaDan" / "DanDaDan_Ep01.mkv"
    novo_temp_dandadan = Path(obter_pasta_temp_downloads(str(bib_nova), "DanDaDan")) / "DanDaDan_Ep02.mkv.!qB"

    assert novo_frieren.is_file() and not arq_frieren.exists()
    assert novo_dandadan.is_file() and not arq_dandadan.exists()
    assert novo_temp_dandadan.is_file() and not arq_temp_dandadan.exists()
    assert not (bib_nova / "_temp_downloads").exists()
    assert not pasta_anime1.exists()

    assert orq.library_dir == str(bib_nova)
    assert orq.pipeline._library_dir == str(bib_nova)
    assert orq.pipeline._processador_legendas._library_dir == str(bib_nova)
    assert orq.pipeline._retradutor._library_dir == str(bib_nova)
    assert orq.player_mgr._library_dir == str(bib_nova)
    assert ctrl.get_current_settings().library_dir == str(bib_nova)
    assert orq.repo.obter_episodio("154587:ep01").processed_file_path == str(novo_frieren)
    assert orq.repo.obter_episodio("171018:ep01").processed_file_path == str(novo_dandadan)
    assert orq.repo.obter_episodio("171018:ep02").raw_file_path == str(novo_temp_dandadan)

    downloader.mover_torrent.assert_called_once_with(
        hash_ativo,
        str(Path(obter_pasta_temp_downloads(str(bib_nova), "DanDaDan"))),
    )

    assert len(view.migration_notices) == 1
    aviso: LibraryMigrationResultDTO = view.migration_notices[0]
    assert aviso.success is True
    assert aviso.has_enough_space is True
    assert aviso.moved_files_count == 3
    assert aviso.new_library_dir == str(bib_nova)
    ctrl.on_closing()


def test_controlador_aborta_migracao_quando_falta_espaco_no_destino(tmp_path: Path, monkeypatch) -> None:
    for c in ("OMNIME_LIBRARY_DIR", "TRADUTOR_EXE_PATH", "MPCHC_EXE_PATH", "QBITTORRENT_URL", "QBITTORRENT_USERNAME", "QBITTORRENT_PASSWORD"):
        monkeypatch.delenv(c, raising=False)

    bib_antiga = tmp_path / "BibliotecaAtual"
    bib_nova = tmp_path / "DiscoSemEspaco"
    pasta_anime = bib_antiga / "Frieren"
    pasta_anime.mkdir(parents=True)
    arq_video = pasta_anime / "Ep01.mkv"
    arq_video.write_bytes(b"X" * 2048)

    orq = OrquestradorOmnime(
        repo=RepositorioSqlite(str(tmp_path / "omnime.db")),
        metadata=FakeMetadata(""),
        indexer=FakeIndexer(),
        downloader=MagicMock(),
        post_processor=FakePostProcessor(),
        player=FakePlayer(PlayerSessionStatus(False, None, 0, 0, 0)),
        library_dir=str(bib_antiga),
    )
    orq.repo.salvar_obra(154587, "Frieren", SearchProfile())
    orq.repo.salvar_episodio(
        TrackedEpisode(
            episode_id="154587:ep01",
            anilist_id=154587,
            episode_number=1.0,
            airing_at_utc="2026-11-15T10:00:00+00:00",
            status=EpisodeStatus.PRONTO_PARA_ASSISTIR,
            processed_file_path=str(arq_video),
        )
    )

    monkeypatch.setattr(mod_migracao, "obter_espaco_livre_destino", lambda _: 512)

    view = FakeView()
    ctrl = ControladorApp(view, orq, executor_assincrono=False, caminho_env=str(tmp_path / ".env"))
    ctrl.save_settings(
        AppConfigDTO(
            library_dir=str(bib_nova),
            tradutor_exe_path="tradutor.exe",
            mpchc_exe_path="mpc.exe",
            qb_url="http://127.0.0.1:8080",
            qb_username="admin",
            qb_password="123",
        )
    )

    # Arquivo e configuracao devem permanecer intactos na pasta antiga
    assert arq_video.is_file()
    assert not bib_nova.exists()
    assert orq.library_dir == str(bib_antiga)
    assert ctrl.get_current_settings().library_dir == str(bib_antiga)
    assert orq.repo.obter_episodio("154587:ep01").processed_file_path == str(arq_video)

    assert len(view.migration_notices) == 1
    aviso = view.migration_notices[0]
    assert aviso.success is False
    assert aviso.has_enough_space is False
    assert aviso.moved_files_count == 0
    assert aviso.required_bytes == 2048
    assert aviso.available_bytes == 512
    assert "insuficiente" in aviso.message.lower()
    ctrl.on_closing()


def test_migracao_delega_torrent_em_seed_e_tolera_file_lock_em_temp_downloads(
    tmp_path: Path, monkeypatch
) -> None:
    """Regressao ALTO-03: episodios em seed (PRONTO) com torrent_hash acionam mover_torrent sem quebrar."""
    bib_antiga = tmp_path / "BibAntiga"
    bib_nova = tmp_path / "BibNova"
    pasta_temp = bib_antiga / "_temp_downloads" / "Frieren"
    pasta_temp.mkdir(parents=True)
    arq_seed = pasta_temp / "Frieren_01.mkv"
    arq_seed.write_bytes(b"seed-locked")

    downloader = MagicMock()
    downloader.esta_online.return_value = True
    downloader.mover_torrent.return_value = True

    orq = OrquestradorOmnime(
        repo=RepositorioSqlite(str(tmp_path / "seed_mig.db")),
        metadata=FakeMetadata(""),
        indexer=FakeIndexer(),
        downloader=downloader,
        post_processor=FakePostProcessor(),
        player=FakePlayer(PlayerSessionStatus(False, None, 0, 0, 0)),
        library_dir=str(bib_antiga),
    )
    orq.repo.salvar_obra(154587, "Frieren", SearchProfile())
    hash_seed = "a" * 40
    orq.repo.salvar_episodio(
        TrackedEpisode(
            episode_id="154587:ep01",
            anilist_id=154587,
            episode_number=1.0,
            airing_at_utc="2026-11-15T10:00:00+00:00",
            status=EpisodeStatus.PRONTO_PARA_ASSISTIR,
            torrent_hash=hash_seed,
            raw_file_path=str(arq_seed),
        )
    )

    # Simula File Lock do Windows no arquivo em seeding no qBittorrent
    orig_move = mod_migracao.shutil.move

    def _move_com_lock(src: str, dst: str):
        if "Frieren_01.mkv" in src:
            raise PermissionError("Arquivo bloqueado pelo qBittorrent em seeding")
        return orig_move(src, dst)

    monkeypatch.setattr(mod_migracao.shutil, "move", _move_com_lock)

    resultado = orq.migrar_biblioteca(str(bib_nova))
    assert resultado.success is True
    esperado_temp_frieren = Path(obter_pasta_temp_downloads(str(bib_nova), "Frieren"))
    downloader.mover_torrent.assert_called_once_with(
        hash_seed, str(esperado_temp_frieren)
    )
    ep_pos = orq.repo.obter_episodio("154587:ep01")
    assert ep_pos.raw_file_path == str(esperado_temp_frieren / "Frieren_01.mkv")
    orq.encerrar()


def test_migracao_nao_mascara_erro_em_temp_downloads_quando_mover_torrent_falha(
    tmp_path: Path, monkeypatch
) -> None:
    """Se mover_torrent retornar False para outro anime e shutil.move falhar, o erro deve ser reportado."""
    bib_antiga = tmp_path / "BibAntiga2"
    bib_nova = tmp_path / "BibNova2"
    pasta_temp_ok = bib_antiga / "_temp_downloads" / "Frieren"
    pasta_temp_falha = bib_antiga / "_temp_downloads" / "DanDaDan"
    pasta_temp_ok.mkdir(parents=True)
    pasta_temp_falha.mkdir(parents=True)
    arq_ok = pasta_temp_ok / "Frieren_01.mkv"
    arq_ok.write_bytes(b"ok")
    arq_falha = pasta_temp_falha / "DanDaDan_01.mkv"
    arq_falha.write_bytes(b"locked-without-delegation")

    downloader = MagicMock()
    downloader.esta_online.return_value = True
    downloader.mover_torrent.side_effect = lambda h, p: h == ("a" * 40)

    orq = OrquestradorOmnime(
        repo=RepositorioSqlite(str(tmp_path / "seed_fail.db")),
        metadata=FakeMetadata(""),
        indexer=FakeIndexer(),
        downloader=downloader,
        post_processor=FakePostProcessor(),
        player=FakePlayer(PlayerSessionStatus(False, None, 0, 0, 0)),
        library_dir=str(bib_antiga),
    )
    orq.repo.salvar_obra(154587, "Frieren", SearchProfile())
    orq.repo.salvar_obra(171018, "DanDaDan", SearchProfile())
    orq.repo.salvar_episodio(
        TrackedEpisode(
            episode_id="154587:ep01",
            anilist_id=154587,
            episode_number=1.0,
            airing_at_utc="2026-11-15T10:00:00+00:00",
            status=EpisodeStatus.PRONTO_PARA_ASSISTIR,
            torrent_hash="a" * 40,
            raw_file_path=str(arq_ok),
        )
    )
    orq.repo.salvar_episodio(
        TrackedEpisode(
            episode_id="171018:ep01",
            anilist_id=171018,
            episode_number=1.0,
            airing_at_utc="2026-11-15T10:00:00+00:00",
            status=EpisodeStatus.BAIXANDO,
            torrent_hash="b" * 40,
            raw_file_path=str(arq_falha),
        )
    )

    orig_move = mod_migracao.shutil.move

    def _move_com_lock(src: str, dst: str):
        if "DanDaDan_01.mkv" in src:
            raise PermissionError("Falha de permissao e mover_torrent retornou False")
        return orig_move(src, dst)

    monkeypatch.setattr(mod_migracao.shutil, "move", _move_com_lock)

    resultado = orq.migrar_biblioteca(str(bib_nova))
    assert resultado.success is False
    assert len(resultado.errors) == 1
    assert "DanDaDan_01.mkv" in resultado.errors[0]
    orq.encerrar()
