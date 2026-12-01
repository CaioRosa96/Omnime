"""Suite smoke E2E deterministica: SQLite WAL real em tmp_path, ciclo completo e CLI --check."""
from __future__ import annotations

import http.server
import os
import subprocess
import sys
import threading
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from omnime.domain.enums import EpisodeStatus
from omnime.domain.models import (
    PlayerSessionStatus,
    PostProcessRequest,
    PostProcessResult,
    SearchProfile,
    SeasonCatalogEntry,
    TorrentFileEntry,
    TorrentStatus,
    TrackedEpisode,
)
from omnime.events import AppEvent, CicloConcluido, EpisodioAtualizado, WatchlistAlterada
from omnime.infra.config_store import EnvJsonConfigStore
from omnime.orquestrador import OrquestradorOmnime
from omnime.repositories.sqlite_repository import RepositorioSqlite
from tests.fakes import FakeDownloader, FakeIndexer, FakeMetadata, FakePlayer, FakePostProcessor


class _E2EDownloader(FakeDownloader):
    """Simula ciclo de vida de torrent em disco temporario sem rede real."""

    def __init__(self, temp_downloads_dir: Path) -> None:
        super().__init__(online=True)
        self._temp_dir = temp_downloads_dir
        self._torrents: dict[str, dict[str, Any]] = {}
        self.adicionados: list[tuple[str, str | None]] = []

    def adicionar_torrent(
        self, magnet_url: str, save_path: str | None = None, category: str | None = None
    ) -> str | None:
        torrent_hash = "0123456789abcdef0123456789abcdef01234567"
        pasta_destino = Path(save_path) if save_path else self._temp_dir
        pasta_destino.mkdir(parents=True, exist_ok=True)
        arquivo_raw = pasta_destino / "[SubsPlease] TenKen - 01 (1080p) [AA11BB22].mkv"
        self._torrents[torrent_hash] = {
            "progress": 0.4,
            "state": "downloading",
            "raw_path": arquivo_raw,
        }
        self.adicionados.append((magnet_url, save_path))
        return torrent_hash

    def concluir_download(self, torrent_hash: str, conteudo: bytes = b"MKV_RAW_SEED_BYTES") -> Path:
        dados = self._torrents[torrent_hash]
        arquivo: Path = dados["raw_path"]
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_bytes(conteudo)
        dados["progress"] = 1.0
        dados["state"] = "uploading"
        return arquivo

    def obter_status_torrent(self, torrent_hash: str) -> TorrentStatus | None:
        dados = self._torrents.get(torrent_hash)
        if not dados:
            return None
        return TorrentStatus(hash=torrent_hash, progress=dados["progress"], state=dados["state"])

    def obter_status_torrents_em_lote(self, torrent_hashes: Sequence[str]) -> dict[str, TorrentStatus]:
        return {
            h: st
            for h in torrent_hashes
            if (st := self.obter_status_torrent(h)) is not None
        }

    def listar_arquivos_torrent(self, torrent_hash: str) -> list[TorrentFileEntry]:
        dados = self._torrents.get(torrent_hash)
        if not dados:
            return []
        arq: Path = dados["raw_path"]
        tam = arq.stat().st_size if arq.is_file() else 0
        return [
            TorrentFileEntry(
                index=0,
                relative_path=arq.name,
                full_path=str(arq),
                size_bytes=tam,
                progress=dados["progress"],
                priority=1,
            )
        ]

    def obter_arquivo_principal(self, torrent_hash: str) -> str | None:
        dados = self._torrents.get(torrent_hash)
        return str(dados["raw_path"]) if dados else None

    def obter_arquivo_episodio(
        self,
        torrent_hash: str,
        episode_number: float,
        season_number: int | None = None,
    ) -> str | None:
        return self.obter_arquivo_principal(torrent_hash)

    def esta_concluido_para_processamento(
        self, torrent_hash: str, episode_number: float | None = None
    ) -> bool:
        dados = self._torrents.get(torrent_hash)
        return bool(dados and dados["progress"] >= 1.0 and dados["state"] == "uploading")


class _E2EPostProcessor(FakePostProcessor):
    """Grava arquivo traduzido na pasta de saida da biblioteca preservando o arquivo em seed."""

    def __init__(self) -> None:
        self.requisicoes: list[PostProcessRequest] = []

    def processar_episodio(self, req: PostProcessRequest) -> PostProcessResult:
        self.requisicoes.append(req)
        pasta_saida = Path(req.output_dir)
        pasta_saida.mkdir(parents=True, exist_ok=True)
        nome_orig = Path(req.input_mkv_path).stem
        destino = pasta_saida / f"{nome_orig}_PTBR.mkv"
        destino.write_bytes(b"MKV_LEGENDADO_PTBR")
        return PostProcessResult(
            success=True,
            exit_code=0,
            skipped_already_exists=False,
            should_retry=False,
            output_video_path=str(destino),
        )


class _E2EPlayer(FakePlayer):
    """Player deterministico que registra arquivo aberto e permite simular progresso."""

    def __init__(self) -> None:
        super().__init__(PlayerSessionStatus(False, None, 0, 0, 0))
        self.abertos: list[tuple[str, int]] = []

    def reproduzir(self, file_path: str, start_ms: int = 0) -> bool:
        self.abertos.append((file_path, start_ms))
        self._status = PlayerSessionStatus(True, file_path, start_ms, 1_400_000, 2)
        return True

    def definir_progresso(self, file_path: str, position_ms: int, duration_ms: int = 1_400_000) -> None:
        self._status = PlayerSessionStatus(True, file_path, position_ms, duration_ms, 2)


class _MetadataCalendarioDeterministico(FakeMetadata):
    """Retorna obra com horario de exibicao controlado pelo teste."""

    def __init__(self, airing_at_epoch: int) -> None:
        super().__init__()
        self._airing_at_epoch = airing_at_epoch

    def buscar_temporada(
        self, season: str | None = None, year: int | None = None
    ) -> list[SeasonCatalogEntry]:
        return [
            SeasonCatalogEntry(
                anilist_id=139587,
                canonical_title="Tensei Shitara Ken Deshita",
                subtitle_romaji="Reincarnated as a Sword",
                english_title="Reincarnated as a Sword",
                aliases=("TenKen",),
                studio="C2C",
                episodes=12,
                synopsis_short="Aventura deterministica",
                cover_url="https://img.local/139587.jpg",
                cover_local_path=None,
                next_episode_number=1,
                weekday_index=2,
                airing_time_local="11:30",
                airing_schedule=({"episode": 1, "airingAt": self._airing_at_epoch},),
            )
        ]


def test_e2e_ciclo_completo_sqlite_pipeline_reproducao_e_reabertura(tmp_path: Path) -> None:
    """Exercita o ciclo completo real sobre SQLite WAL em tmp_path e valida persistencia ao reabrir."""
    db_path = tmp_path / "omnime_e2e.db"
    library_dir = tmp_path / "Biblioteca"
    temp_dir = tmp_path / "Biblioteca_temp_downloads"
    capas_dir = tmp_path / "capas"
    library_dir.mkdir(parents=True, exist_ok=True)
    temp_dir.mkdir(parents=True, exist_ok=True)

    agora = datetime.now(UTC).replace(microsecond=0)
    airing_passado = int((agora - timedelta(hours=2)).timestamp())

    store = EnvJsonConfigStore(str(tmp_path), str(tmp_path))
    repo = RepositorioSqlite(str(db_path))
    downloader = _E2EDownloader(temp_dir)
    post_processor = _E2EPostProcessor()
    player = _E2EPlayer()
    eventos: list[AppEvent] = []

    orq = OrquestradorOmnime(
        repo=repo,
        metadata=_MetadataCalendarioDeterministico(airing_passado),
        indexer=FakeIndexer(),
        downloader=downloader,
        post_processor=post_processor,
        player=player,
        library_dir=str(library_dir),
        capas_dir=str(capas_dir),
        temp_downloads_dir=str(temp_dir),
        config_store=store,
        on_event=eventos.append,
    )
    try:
        # 1. Sincroniza temporada e adiciona obra a Watchlist
        catalogo = orq.sincronizar_temporada(season="SPRING", year=2026)
        assert len(catalogo) == 1
        obra_entry = catalogo[0]
        orq.adicionar_a_watchlist(obra_entry.anilist_id, SearchProfile(), dados_obra=obra_entry)

        ep_id = TrackedEpisode.gerar_id(obra_entry.anilist_id, 1)
        ep_inicial = orq.obter_episodio(ep_id)
        assert ep_inicial is not None
        assert ep_inicial.status == EpisodeStatus.NA_JANELA_DE_BUSCA

        # 2. Primeiro ciclo: busca release no indexer e inicia download no downloader
        resumo_busca = orq.executar_ciclo_scheduler(agora_utc=agora)
        assert resumo_busca["buscados"] >= 1
        ep_baixando = orq.obter_episodio(ep_id)
        assert ep_baixando is not None
        assert ep_baixando.status == EpisodeStatus.BAIXANDO
        assert ep_baixando.torrent_hash is not None

        # 3. Conclui download em seeding e executa segundo ciclo (pos-processamento)
        raw_seed_path = downloader.concluir_download(ep_baixando.torrent_hash)
        resumo_proc = orq.executar_ciclo_scheduler(agora_utc=agora)
        assert resumo_proc["processados"] >= 1
        assert len(post_processor.requisicoes) == 1

        ep_pronto = orq.obter_episodio(ep_id)
        assert ep_pronto is not None
        assert ep_pronto.status == EpisodeStatus.PRONTO_PARA_ASSISTIR
        assert ep_pronto.processed_file_path is not None
        proc_path = Path(ep_pronto.processed_file_path)
        assert proc_path.is_file()
        assert raw_seed_path.is_file()
        assert raw_seed_path.read_bytes() == b"MKV_RAW_SEED_BYTES"
        assert os.path.normcase(str(proc_path)) != os.path.normcase(str(raw_seed_path))

        # 4. Reproduz episodio e valida transicoes EM_ANDAMENTO (< 85%) -> ASSISTIDO (>= 85%)
        assert orq.reproduzir_episodio(ep_id) is True
        assert len(player.abertos) == 1

        player.definir_progresso(str(proc_path), position_ms=560_000, duration_ms=1_400_000)
        ep_andamento = orq.monitorar_sessao_player_ativa()
        assert ep_andamento is not None
        assert ep_andamento.status == EpisodeStatus.EM_ANDAMENTO
        assert ep_andamento.is_watched is False

        player.definir_progresso(str(proc_path), position_ms=1_260_000, duration_ms=1_400_000)
        ep_assistido = orq.monitorar_sessao_player_ativa()
        assert ep_assistido is not None
        assert ep_assistido.status == EpisodeStatus.ASSISTIDO
        assert ep_assistido.is_watched is True

        assert any(isinstance(ev, WatchlistAlterada) for ev in eventos)
        assert any(isinstance(ev, CicloConcluido) for ev in eventos)
        assert any(isinstance(ev, EpisodioAtualizado) for ev in eventos)
    finally:
        orq.encerrar()

    # 5. Reabre SQLite do zero e comprova persistencia integral em disco
    repo_reaberto = RepositorioSqlite(str(db_path))
    try:
        obra_persistida = repo_reaberto.obter_obra(139587)
        assert obra_persistida is not None
        assert obra_persistida.canonical_title == "Tensei Shitara Ken Deshita"

        ep_persistido = repo_reaberto.obter_episodio("139587:ep01")
        assert ep_persistido is not None
        assert ep_persistido.status == EpisodeStatus.ASSISTIDO
        assert ep_persistido.is_watched is True
        assert ep_persistido.playback_position_ms == 1_260_000
        assert ep_persistido.processed_file_path == str(proc_path)
    finally:
        repo_reaberto.encerrar()


def test_e2e_episodio_futuro_respeita_carencia_e_libera_apos_30_minutos(tmp_path: Path) -> None:
    """Valida a regra de carencia de 30 minutos pos-exibicao ponta a ponta com SQLite real."""
    db_path = tmp_path / "omnime_carencia.db"
    library_dir = tmp_path / "Biblioteca"
    temp_dir = tmp_path / "Biblioteca_temp_downloads"
    library_dir.mkdir(parents=True, exist_ok=True)
    temp_dir.mkdir(parents=True, exist_ok=True)

    t_exibicao = datetime.now(UTC).replace(microsecond=0) + timedelta(days=1)
    store = EnvJsonConfigStore(str(tmp_path), str(tmp_path))
    repo = RepositorioSqlite(str(db_path))
    downloader = _E2EDownloader(temp_dir)

    orq = OrquestradorOmnime(
        repo=repo,
        metadata=_MetadataCalendarioDeterministico(int(t_exibicao.timestamp())),
        indexer=FakeIndexer(),
        downloader=downloader,
        post_processor=_E2EPostProcessor(),
        player=_E2EPlayer(),
        library_dir=str(library_dir),
        capas_dir=str(tmp_path / "capas"),
        temp_downloads_dir=str(temp_dir),
        config_store=store,
    )
    try:
        obra_entry = orq.sincronizar_temporada(season="SPRING", year=2026)[0]
        orq.adicionar_a_watchlist(obra_entry.anilist_id, SearchProfile(), dados_obra=obra_entry)
        ep_id = TrackedEpisode.gerar_id(obra_entry.anilist_id, 1)

        # Ao adicionar antes da exibicao, episodio nasce bloqueado em AGUARDANDO_EXIBICAO
        ep_inicial = orq.obter_episodio(ep_id)
        assert ep_inicial is not None
        assert ep_inicial.status == EpisodeStatus.AGUARDANDO_EXIBICAO

        # Em T0 + 10 min: ainda dentro da carencia de 30 min -> permanece bloqueado
        orq.executar_ciclo_scheduler(agora_utc=t_exibicao + timedelta(minutes=10))
        ep_cedo = orq.obter_episodio(ep_id)
        assert ep_cedo is not None
        assert ep_cedo.status == EpisodeStatus.AGUARDANDO_EXIBICAO
        assert downloader.adicionados == []

        # Em T0 + 35 min: carencia cumprida -> entra na janela e inicia download
        orq.executar_ciclo_scheduler(agora_utc=t_exibicao + timedelta(minutes=35))
        ep_liberado = orq.obter_episodio(ep_id)
        assert ep_liberado is not None
        assert ep_liberado.status == EpisodeStatus.BAIXANDO
        assert len(downloader.adicionados) == 1
    finally:
        orq.encerrar()


class _HandlerHttp404Silencioso(http.server.BaseHTTPRequestHandler):
    """Responde 404 imediato em loopback para evitar timeouts reais e isolar o qBittorrent do host."""

    def do_GET(self) -> None:
        self.send_response(404)
        self.end_headers()

    def do_POST(self) -> None:
        self.send_response(404)
        self.end_headers()

    def log_message(self, format: str, *args: object) -> None:
        return


def test_e2e_cli_omnime_check_headless_em_ambiente_isolado(tmp_path: Path) -> None:
    """Executa CLI real Omnime.py --check em tmp_path sem importar PySide6 e sem tocar no .env/host."""
    raiz_repo = Path(__file__).resolve().parents[2]
    db_path = tmp_path / "cli_check.db"
    lib_dir = tmp_path / "cli_biblioteca"
    log_dir = tmp_path / "cli_logs"
    qb_profile_dir = tmp_path / "cli_qb_profile"
    fake_mpchc = tmp_path / "mpc-hc64.exe"
    fake_tradutor = tmp_path / "TradutorLegendas26.exe"
    fake_mpchc.write_bytes(b"")
    fake_tradutor.write_bytes(b"")

    servidor = http.server.HTTPServer(("127.0.0.1", 0), _HandlerHttp404Silencioso)
    porta = servidor.server_address[1]
    url_isolada = f"http://127.0.0.1:{porta}"
    thread_srv = threading.Thread(target=servidor.serve_forever, daemon=True)
    thread_srv.start()

    env = os.environ.copy()
    env.update(
        {
            "PYTHONUTF8": "1",
            "PYTHONPATH": str(raiz_repo),
            "OMNIME_DB_PATH": str(db_path),
            "OMNIME_LIBRARY_DIR": str(lib_dir),
            "OMNIME_LOG_DIR": str(log_dir),
            "QBITTORRENT_MODO": "avancado",
            "QBITTORRENT_URL": url_isolada,
            "QBITTORRENT_USERNAME": "e2e",
            "QBITTORRENT_PASSWORD": "e2e",
            "QBITTORRENT_PROFILE_DIR": str(qb_profile_dir),
            "MPCHC_EXE_PATH": str(fake_mpchc),
            "TRADUTOR_EXE_PATH": str(fake_tradutor),
        }
    )

    script_verificacao = (
        "import sys; "
        "import Omnime; "
        "rc = Omnime.main(['--check']); "
        "assert 'PySide6' not in sys.modules, 'PySide6 nao deve ser importado no modo --check'; "
        "raise SystemExit(rc)"
    )
    try:
        resultado = subprocess.run(
            [sys.executable, "-c", script_verificacao],
            cwd=str(tmp_path),
            env=env,
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    finally:
        servidor.shutdown()
        servidor.server_close()

    assert resultado.returncode == 0, f"stderr={resultado.stderr}\nstdout={resultado.stdout}"
    assert "Omnime Diagnostics [OK]" in resultado.stdout
    assert str(lib_dir) in resultado.stdout
    assert str(db_path) in resultado.stdout
    assert f"OFFLINE ({url_isolada}) (avancado, porta_outro_servico)" in resultado.stdout
    assert db_path.is_file()
