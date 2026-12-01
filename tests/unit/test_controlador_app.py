"""Testes unitarios do ControladorApp, mapeadores UI e entrypoint Omnime."""
from __future__ import annotations

import os
from collections.abc import Callable
from typing import Any

import Omnime
from omnime.adapters import QBittorrentAdapter
from omnime.controlador import ControladorApp
from omnime.domain.downloader_diagnostics import DiagnosticoConexaoDownloader
from omnime.domain.enums import EpisodeStatus, RecapPolicy, StatusConexaoDownloader
from omnime.domain.models import (
    MediaIdentity,
    PlayerSessionStatus,
    PostProcessRequest,
    PostProcessResult,
    ReleaseCandidate,
    SeasonCatalogEntry,
    TorrentStatus,
    TrackedEpisode,
)
from omnime.infra.config_store import EnvJsonConfigStore
from omnime.orquestrador import OrquestradorOmnime
from omnime.ports.managed_qbittorrent_port import ResultadoPreparacaoQB
from omnime.presentation.contracts import (
    AnimeSeasonCardDTO,
    AppConfigDTO,
    ControladorViewPort,
    EpisodeViewDTO,
    LibraryMigrationResultDTO,
    SearchProfileDTO,
    SystemStatusDTO,
    TrackedAnimeDTO,
)
from omnime.presentation.mappers import (
    converter_episodio_para_dto,
    converter_perfil_dominio_para_dto,
    converter_perfil_dto_para_dominio,
    formatar_horario_exibicao_local,
)
from omnime.repositories.sqlite_repository import RepositorioSqlite


class FakeView:
    def __init__(self) -> None:
        self.controller = None
        self.season_cards: list[AnimeSeasonCardDTO] = []
        self.watchlist: list[TrackedAnimeDTO] = []
        self.episode_updates: list[EpisodeViewDTO] = []
        self.covers: dict[int, str] = {}
        self.statuses: list[SystemStatusDTO] = []
        self.logs: list[str] = []
        self.progress: list[tuple[int, int, str | None]] = []
        self.migration_notices: list[LibraryMigrationResultDTO] = []
        self.dev_mode: bool = False
        self.closed = False
        self.running = False

    def set_controller(self, controller: ControladorViewPort) -> None: self.controller = controller
    def render_season_schedule(self, cards: list[AnimeSeasonCardDTO]) -> None: self.season_cards = list(cards)
    def render_watchlist(self, animes: list[TrackedAnimeDTO]) -> None: self.watchlist = list(animes)
    def update_episode_card(self, episode: EpisodeViewDTO) -> None: self.episode_updates.append(episode)
    def update_cover_image(self, anilist_id: int, image_path: str) -> None: self.covers[anilist_id] = image_path
    def update_synopsis(self, anilist_id: int, synopsis_pt: str) -> None: _ = (anilist_id, synopsis_pt)
    def apply_shortcuts(self, shortcuts: dict[str, str] | Any) -> None: _ = shortcuts
    def update_system_status(self, status: SystemStatusDTO) -> None: self.statuses.append(status)
    def log(self, msg: str) -> None: self.logs.append(msg)
    def update_progress(self, current: int, total: int, status_msg: str | None = None) -> None: self.progress.append((current, total, status_msg))
    def show_library_migration_notice(self, result: LibraryMigrationResultDTO) -> None: self.migration_notices.append(result)
    def set_dev_mode(self, enabled: bool) -> None: self.dev_mode = bool(enabled)
    def dispatch(self, callback: Callable[[], None]) -> None: callback()
    def schedule(self, delay_ms: int, callback: Callable[[], None]) -> Any: return callback()
    def run(self) -> None: self.running = True
    def close(self) -> None: self.closed = True


class FakeMetadata:
    def __init__(self, cover_path: str) -> None:
        self._cover_path = cover_path

    def buscar_temporada(self, season: str | None = None, year: int | None = None) -> list[SeasonCatalogEntry]:
        return [SeasonCatalogEntry(
            anilist_id=139587, canonical_title="Tensei Shitara Ken Deshita",
            subtitle_romaji="Reincarnated as a Sword", english_title="Reincarnated as a Sword",
            aliases=("TenKen",), studio="C2C", episodes=12,
            synopsis_short="Aventura", cover_url="https://img.local/139587.jpg",
            cover_local_path=None, next_episode_number=1, weekday_index=2,
            airing_time_local="11:30", airing_schedule=({"episode": 1, "airingAt": 1700000000},),
        )]

    def obter_detalhes_obra(self, external_id: int | str) -> MediaIdentity | None:
        return MediaIdentity(media_id=f"anilist:{external_id}", canonical_title="TenKen")

    def obter_calendario_obra(self, external_id: int | str) -> dict[str, Any] | None:
        return None

    def buscar_personagens(self, external_id: int | str) -> list[str]:
        return ["Fran"]

    def baixar_capa(self, anilist_id: int, cover_url: str | None) -> str | None:
        return self._cover_path if cover_url else None

    def fechar(self) -> None:
        pass


class FakeIndexer:
    def buscar_por_termo(self, termo: str, limit: int = 50) -> list[ReleaseCandidate]:
        return [ReleaseCandidate(
            "[SubsPlease] TenKen - 01 (1080p) [AA11BB22].mkv", "TenKen", 1.0, False,
            "SubsPlease", "1080p", "x264", "magnet:?xt=urn:btih:0123456789abcdef0123456789abcdef01234567",
            "0123456789abcdef0123456789abcdef01234567", "",
        )]

    def obter_ultimos_lancamentos(self, limit: int = 75) -> list[ReleaseCandidate]:
        return []


class FakeDownloader:
    def esta_online(self) -> bool: return True
    def adicionar_torrent(self, magnet_url: str, save_path: str | None = None, category: str | None = None) -> str | None:
        return "0123456789abcdef0123456789abcdef01234567"
    def obter_status_torrent(self, torrent_hash: str) -> TorrentStatus | None: return TorrentStatus(hash=torrent_hash, progress=0.5)
    def obter_status_torrents_em_lote(self, hashes: Any) -> dict[str, TorrentStatus]:
        return {h: TorrentStatus(hash=h, progress=0.5) for h in hashes}
    def listar_arquivos_torrent(self, torrent_hash: str) -> list[Any]: return []
    def definir_prioridade_arquivos(self, torrent_hash: str, file_ids: Any, priority: int) -> bool: return True
    def obter_arquivo_principal(self, torrent_hash: str) -> str | None: return None
    def obter_arquivo_episodio(self, torrent_hash: str, episode_number: float, season_number: int | None = None) -> str | None: return None
    def esta_concluido_para_processamento(self, torrent_hash: str, episode_number: float | None = None) -> bool: return False
    def mover_torrent(self, torrent_hash: str, novo_save_path: str) -> bool: return True
    def remover_torrent(self, torrent_hash: str, apagar_dados: bool = False) -> bool: return True


class FakePostProcessor:
    def esta_disponivel(self) -> bool: return True
    def processar_episodio(self, req: PostProcessRequest) -> PostProcessResult:
        return PostProcessResult(True, 0, False, False, req.input_mkv_path)


class FakePlayer:
    def __init__(self, status: PlayerSessionStatus) -> None: self._status = status
    def esta_disponivel(self) -> bool: return True
    def reproduzir(self, file_path: str, start_ms: int = 0) -> bool: return True
    def obter_status_reproducao(self) -> PlayerSessionStatus: return self._status
    def parar(self) -> None: pass


class FakeManagedQBittorrent:
    def __init__(self, exe_path: str) -> None: self._exe_path = exe_path
    def detectar_executavel(self, caminho_customizado: str = "") -> str: return caminho_customizado or self._exe_path
    def garantir_perfil_e_credenciais(
        self, profile_dir: str, url_atual: str, usuario_atual: str, senha_atual: str
    ) -> ResultadoPreparacaoQB:
        _ = profile_dir
        return ResultadoPreparacaoQB(url_atual, usuario_atual, senha_atual, 18080, "", False)
    def garantir_em_execucao(
        self, exe_path: str, profile_dir: str, url: str, testar_online: Callable[[], bool], forcar: bool = False
    ) -> tuple[bool, str]:
        _ = (exe_path, profile_dir, url, testar_online, forcar)
        return True, "ok"
    def encerrar_se_gerenciado(self, encerrar_api_cb: Callable[[], bool]) -> bool:
        _ = encerrar_api_cb
        return False


def _criar_controlador(tmp_path, capa_path="", player_status=None):
    orq = OrquestradorOmnime(
        repo=RepositorioSqlite(str(tmp_path / "omnime.db")), metadata=FakeMetadata(capa_path),
        indexer=FakeIndexer(), downloader=FakeDownloader(), post_processor=FakePostProcessor(),
        player=FakePlayer(player_status or PlayerSessionStatus(False, None, 0, 0, 0)),
        library_dir=str(tmp_path / "Bib"),
        managed_qbittorrent=FakeManagedQBittorrent(str(tmp_path / "qbittorrent.exe")),
    )
    view = FakeView()
    return ControladorApp(view, orq, executor_assincrono=False, caminho_env=str(tmp_path / ".env")), view, orq


def test_mapeadores_ui_conversoes_e_env(tmp_path, monkeypatch) -> None:
    for c in ("OMNIME_LIBRARY_DIR", "TRADUTOR_EXE_PATH", "MPCHC_EXE_PATH", "QBITTORRENT_URL", "QBITTORRENT_USERNAME", "QBITTORRENT_PASSWORD"):
        monkeypatch.delenv(c, raising=False)
    perfil_dom = converter_perfil_dto_para_dominio(SearchProfileDTO(resolution="720p", recap_policy="baixar_separado"))
    assert perfil_dom.recap_policy == RecapPolicy.BAIXAR_SEPARADO
    assert converter_perfil_dominio_para_dto(perfil_dom).resolution == "720p"
    assert formatar_horario_exibicao_local("") == "--:--"
    assert formatar_horario_exibicao_local("2026-11-15T15:00:00Z") != "--:--"

    ep_dto = converter_episodio_para_dto(TrackedEpisode("1:ep02", 1, 2.0, "2026-11-15T15:00:00Z", status=EpisodeStatus.ATRASADO_OU_ERRO))
    assert ep_dto.status == "ERRO" and ep_dto.title == "Episodio 02"

    env_path = tmp_path / ".env"
    env_path.write_text("# Comentario\nANILIST_API_URL=https://graphql.anilist.co\n", encoding="utf-8")
    store = EnvJsonConfigStore(diretorio_execucao=str(tmp_path), diretorio_projeto=str(tmp_path))
    store.salvar(str(env_path), AppConfigDTO(str(tmp_path / "L"), "t.exe", "m.exe", "http://127.0.0.1:9090", "u", "s"))
    conteudo = env_path.read_text(encoding="utf-8")
    assert "# Comentario" in conteudo and "QBITTORRENT_URL=http://127.0.0.1:9090" in conteudo
    assert store.carregar().qb_username == "u"
    assert EnvJsonConfigStore(diretorio_execucao=str(tmp_path), diretorio_projeto=str(tmp_path)).carregar().qb_username == "u"
    assert "QBITTORRENT_USERNAME" not in os.environ


def test_controlador_app_contrato_sync_e_capas(tmp_path) -> None:
    capa = tmp_path / "capa.jpg"
    capa.write_bytes(b"jpg")
    ctrl, view, _ = _criar_controlador(tmp_path, capa_path=str(capa))
    assert isinstance(ctrl, ControladorViewPort)

    ctrl.load_initial_data()
    assert len(view.season_cards) == 1 and view.covers[139587] == str(capa)
    assert view.statuses[-1].qbittorrent_online is True
    ctrl.on_closing()


def test_controlador_watchlist_busca_ciclo_e_assistido(tmp_path) -> None:
    ctrl, view, orq = _criar_controlador(tmp_path)
    ctrl.sync_season()
    ctrl.add_to_watchlist(139587, SearchProfileDTO(resolution="720p"))
    assert view.season_cards[0].is_tracked is True and len(view.watchlist) == 1

    ctrl.update_search_profile(139587, SearchProfileDTO(resolution="1080p", recap_policy="baixar_separado"))
    assert view.watchlist[0].profile.resolution == "1080p"

    ep_id = "139587:ep01"
    ctrl.trigger_episode_search(ep_id)
    assert orq.repo.obter_episodio(ep_id).status == EpisodeStatus.BAIXANDO
    assert view.episode_updates[-1].download_progress == 0.5
    ctrl.trigger_scheduler_cycle()
    assert view.watchlist[0].episodes[0].download_progress == 0.5
    ctrl.toggle_episode_watched(ep_id, True)
    assert view.episode_updates[-1].is_watched is True

    ctrl.remove_from_watchlist(139587)
    assert view.season_cards[0].is_tracked is False and view.watchlist == []
    ctrl.on_closing()


def test_controlador_reproducao_config_sem_vazar_senha_e_fechamento(tmp_path, monkeypatch) -> None:
    for c in ("OMNIME_LIBRARY_DIR", "TRADUTOR_EXE_PATH", "MPCHC_EXE_PATH", "QBITTORRENT_URL", "QBITTORRENT_USERNAME", "QBITTORRENT_PASSWORD"):
        monkeypatch.delenv(c, raising=False)
    vid = tmp_path / "ep01.mkv"
    vid.write_bytes(b"video")
    st = PlayerSessionStatus(False, str(vid), position_ms=1300000, duration_ms=1420000, state=0)
    ctrl, view, orq = _criar_controlador(tmp_path, player_status=st)
    orq.repo.salvar_obra(10, "Anime Dez", converter_perfil_dto_para_dominio(SearchProfileDTO()))
    orq.repo.salvar_episodio(TrackedEpisode("10:ep01", 10, 1.0, "2026-11-15T15:00:00Z", status=EpisodeStatus.PRONTO_PARA_ASSISTIR, processed_file_path=str(vid)))

    ctrl.play_episode("10:ep01")
    assert orq.repo.obter_episodio("10:ep01").is_watched is True and view.episode_updates[-1].status == "ASSISTIDO"

    segredo = "segredo_super_confidencial_123"
    ctrl.save_settings(AppConfigDTO(str(tmp_path / "BibNova"), "tr.exe", "mpc.exe", "http://127.0.0.1:8888", "caio", segredo))
    assert ctrl.get_current_settings().qb_username == "caio"
    assert all(segredo not in msg for msg in view.logs)

    resultados_teste: list[tuple[bool, str]] = []
    orq._adapter_factory = type(
        "_FactoryTesteQb",
        (),
        {"criar_downloader": staticmethod(lambda _cfg: FakeDownloader())},
    )()
    ctrl.testar_conexao_qbittorrent(
        "http://127.0.0.1:9999",
        "tester",
        "senha_teste_secreta",
        ao_concluir=lambda ok, msg: resultados_teste.append((ok, msg)),
    )
    assert resultados_teste == [(True, "Conexão estabelecida com sucesso!")]
    assert ctrl.get_current_settings().qb_url == "http://127.0.0.1:8888"
    assert all("senha_teste_secreta" not in msg for msg in view.logs)

    ctrl.on_closing()
    assert view.closed is True


def test_omnime_entrypoint_check_mode(tmp_path, monkeypatch, capsys) -> None:
    monkeypatch.setenv("OMNIME_DB_PATH", str(tmp_path / "check.db"))
    monkeypatch.setenv("OMNIME_LIBRARY_DIR", str(tmp_path / "Bib"))
    monkeypatch.setenv("OMNIME_LOG_DIR", str(tmp_path / "logs"))
    monkeypatch.setenv("QBITTORRENT_PASSWORD", "senha_nao_imprimir")
    monkeypatch.setattr(
        QBittorrentAdapter,
        "diagnosticar_conexao",
        lambda self: DiagnosticoConexaoDownloader(
            ok=False,
            codigo=StatusConexaoDownloader.OFFLINE_RECUSADO,
            mensagem="qBittorrent offline (simulado).",
            url_testada=self._url,
        ),
    )
    monkeypatch.setattr(QBittorrentAdapter, "esta_online", lambda self: False)

    codigo = Omnime.main(["--check"])
    saida = capsys.readouterr().out
    assert codigo == 0 and "Omnime Diagnostics [OK]" in saida and "senha_nao_imprimir" not in saida


def test_omnime_check_mode_nunca_importa_gui(tmp_path, monkeypatch) -> None:
    """Garante que o entrypoint --check execute sem carregar toolkits graficos nem rede real."""
    import subprocess
    import sys

    env = os.environ.copy()
    raiz_repo = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    env["PYTHONPATH"] = raiz_repo
    env["OMNIME_DB_PATH"] = str(tmp_path / "check_iso.db")
    env["OMNIME_LIBRARY_DIR"] = str(tmp_path / "Bib")
    env["OMNIME_LOG_DIR"] = str(tmp_path / "logs")
    env["QBITTORRENT_URL"] = "http://127.0.0.1:19999"
    script = (
        "import sys, Omnime; "
        "from omnime.adapters import QBittorrentAdapter; "
        "from omnime.domain.downloader_diagnostics import DiagnosticoConexaoDownloader; "
        "from omnime.domain.enums import StatusConexaoDownloader; "
        "QBittorrentAdapter.diagnosticar_conexao = lambda self: DiagnosticoConexaoDownloader("
        "ok=False, codigo=StatusConexaoDownloader.OFFLINE_RECUSADO, "
        "mensagem='qBittorrent offline (simulado).', url_testada=self._url); "
        "code = Omnime.main(['--check']); "
        "assert code == 0; "
        "assert 'PySide6' not in sys.modules, 'PySide6 foi importado em --check!'; "
        "assert 'omnime.ui.pyside6' not in sys.modules; "
        "assert 'tkinter' not in sys.modules"
    )
    proc = subprocess.run(
        [sys.executable, "-c", script],
        cwd=str(tmp_path),
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 0, f"stdout={proc.stdout}\nstderr={proc.stderr}"


def test_controlador_force_episode_translation(tmp_path) -> None:
    ctrl, view, orq = _criar_controlador(tmp_path)
    orq.repo.salvar_obra(186541, "Mezametara", converter_perfil_dto_para_dominio(SearchProfileDTO()))
    raw_vid = tmp_path / "downloads" / "ep07.mkv"
    raw_vid.parent.mkdir(parents=True, exist_ok=True)
    raw_vid.write_bytes(b"raw")
    antigo_vid = tmp_path / "Bib" / "Mezametara" / "ep07_PT-BR.mkv"
    antigo_vid.parent.mkdir(parents=True, exist_ok=True)
    antigo_vid.write_bytes(b"errado")
    novo_vid = tmp_path / "Bib" / "Mezametara" / "ep07_PT.mkv"

    chamadas: list[PostProcessRequest] = []

    def _proc(req: PostProcessRequest) -> PostProcessResult:
        chamadas.append(req)
        novo_vid.write_bytes(b"traduzido")
        return PostProcessResult(True, 0, False, False, str(novo_vid))

    orq.post_processor.processar_episodio = _proc
    orq.repo.salvar_episodio(
        TrackedEpisode(
            "186541:ep07", 186541, 7.0, "2026-11-15T15:00:00Z",
            status=EpisodeStatus.PRONTO_PARA_ASSISTIR,
            raw_file_path=str(raw_vid),
            processed_file_path=str(antigo_vid),
        )
    )

    ctrl.force_episode_translation("186541:ep07")

    assert len(chamadas) == 1
    assert chamadas[0].skip_if_target_exists is False
    assert not antigo_vid.exists()
    assert novo_vid.is_file()
    assert view.episode_updates[-1].status == "PRONTO"
    assert view.episode_updates[-1].processed_file_path == str(novo_vid)
    assert any("retraducao" in msg.lower() for msg in view.logs)
    ctrl.on_closing()


def test_save_settings_propaga_adaptadores_para_todos_subservicos(tmp_path, monkeypatch) -> None:
    """Regressao CRIT-01: salvar configuracoes sincroniza todas as sub-instancias internas."""
    from omnime.adapters import MpcHcAdapter, TradutorLegendasCliAdapter

    monkeypatch.setattr(
        QBittorrentAdapter,
        "diagnosticar_conexao",
        lambda self: DiagnosticoConexaoDownloader(
            ok=False,
            codigo=StatusConexaoDownloader.OFFLINE_RECUSADO,
            mensagem="qBittorrent offline (simulado).",
            url_testada=self._url,
        ),
    )
    monkeypatch.setattr(
        OrquestradorOmnime,
        "garantir_qbittorrent_pronto",
        lambda self, **kwargs: DiagnosticoConexaoDownloader(
            ok=False,
            codigo=StatusConexaoDownloader.OFFLINE_RECUSADO,
            mensagem="qBittorrent offline (simulado).",
            url_testada="http://127.0.0.1:9095",
        ),
    )

    orq = OrquestradorOmnime(
        repo=RepositorioSqlite(str(tmp_path / "prop.db")),
        metadata=FakeMetadata(""),
        indexer=FakeIndexer(),
        downloader=QBittorrentAdapter("http://127.0.0.1:8080", "u", "p", "c"),
        post_processor=TradutorLegendasCliAdapter("antigo_tdl.exe"),
        player=MpcHcAdapter("antigo_mpc.exe"),
        library_dir=str(tmp_path / "Bib"),
    )
    view = FakeView()
    ctrl = ControladorApp(view, orq, executor_assincrono=False, caminho_env=str(tmp_path / ".env"))

    novo_tdl = tmp_path / "novo_tdl.exe"
    novo_tdl.write_bytes(b"MZ")
    novo_mpc = tmp_path / "novo_mpc.exe"
    novo_mpc.write_bytes(b"MZ")

    ctrl.save_settings(
        AppConfigDTO(
            library_dir=str(tmp_path / "Bib"),
            tradutor_exe_path=str(novo_tdl),
            mpchc_exe_path=str(novo_mpc),
            qb_url="http://127.0.0.1:9095",
            qb_username="admin2",
            qb_password="pw2",
        )
    )

    assert orq.downloader is orq.pipeline._downloader
    assert orq.downloader is orq.pipeline._retradutor._downloader
    assert orq.downloader is orq.migrador._downloader
    assert orq.post_processor is orq.pipeline._post_processor
    assert orq.post_processor is orq.pipeline._processador_legendas._post_processor
    assert orq.player is orq.player_mgr._player
    assert orq.post_processor.esta_disponivel() is True
    assert orq.player.esta_disponivel() is True
    ctrl.on_closing()


def test_controlador_contratos_fase1_tema_ferramenta_url_e_dtos(tmp_path, monkeypatch) -> None:
    """Valida novos contratos agnosticos da Fase 1 no ControladorApp."""
    from omnime.preferencias_portateis import PreferenciasPortateis
    from omnime.presentation.contracts import (
        CacheCleanupResultDTO,
        DiagnosticoSistemaDTO,
        ReleaseCandidateDTO,
    )

    pref_path = tmp_path / "preferencias.json"
    monkeypatch.setattr(PreferenciasPortateis, "obter_caminho_padrao", lambda: str(pref_path))
    abertas: list[str] = []
    monkeypatch.setattr("omnime.infra.system_launcher.webbrowser.open_new_tab", abertas.append)

    ctrl, view, orq = _criar_controlador(tmp_path)
    try:
        ctrl.salvar_tema("claro")
        assert PreferenciasPortateis.carregar(str(pref_path)).get("OMNIME_TEMA") == "claro"

        cfg_antes = ctrl.get_current_settings()
        tdl_py = tmp_path / "tradutor.py"
        tdl_py.write_text("print('ok')", encoding="utf-8")
        ctrl.registrar_caminho_ferramenta("tradutor", str(tdl_py), python_path="py.exe")
        cfg_py = ctrl.get_current_settings()
        assert cfg_py.tradutor_exe_path == str(tdl_py)
        assert cfg_py.tradutor_python_path == "py.exe"
        assert cfg_py.library_dir == cfg_antes.library_dir

        tdl_fake = tmp_path / "TradutorLegendas26.exe"
        tdl_fake.write_bytes(b"MZ")
        ctrl.registrar_caminho_ferramenta("tradutor", str(tdl_fake), python_path="py.exe")
        cfg_depois = ctrl.get_current_settings()
        assert cfg_depois.tradutor_exe_path == str(tdl_fake)
        assert cfg_depois.tradutor_python_path is None
        assert cfg_depois.library_dir == cfg_antes.library_dir

        ctrl.abrir_url_externa("https://github.com/CaioRosa96/Omnime")
        assert abertas == ["https://github.com/CaioRosa96/Omnime"]

        diags: list[DiagnosticoSistemaDTO] = []
        ctrl.obter_diagnostico_sistema(diags.append)
        assert len(diags) == 1 and isinstance(diags[0], DiagnosticoSistemaDTO)

        limpezas: list[CacheCleanupResultDTO] = []
        ctrl.limpar_cache_temporada_e_capas(limpezas.append)
        assert len(limpezas) == 1 and isinstance(limpezas[0], CacheCleanupResultDTO)

        orq.repo.salvar_obra(501, "Anime PT", converter_perfil_dto_para_dominio(SearchProfileDTO()))
        orq.repo.salvar_episodio(
            TrackedEpisode(
                "501:ep01", 501, 1.0, "2026-11-15T15:00:00Z", status=EpisodeStatus.PRONTO_PARA_ASSISTIR
            )
        )
        orq.substituicao_pt.buscar_release_pt = lambda ep_id: (  # type: ignore[method-assign]
            ReleaseCandidate(
                "[SubBR] Anime PT - 01 [PT-BR].mkv",
                "Anime PT",
                1.0,
                False,
                "SubBR",
                "1080p",
                "x264",
                "magnet:?xt=urn:btih:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
                "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
                "",
            ),
            None,
        )
        resultados_pt: list[tuple[ReleaseCandidateDTO | None, str | None]] = []
        ctrl.buscar_versao_pt("501:ep01", lambda cand, err: resultados_pt.append((cand, err)))
        assert len(resultados_pt) == 1
        assert isinstance(resultados_pt[0][0], ReleaseCandidateDTO)
        assert resultados_pt[0][1] is None
    finally:
        ctrl.on_closing()


def test_env_json_config_store_nao_muta_os_environ_e_definir_library_cria_temp(
    tmp_path, monkeypatch
) -> None:
    """Garante que EnvJsonConfigStore mantem snapshot isolado e definir_library_dir cria _temp_downloads."""
    from omnime.infra.config_store import EnvJsonConfigStore

    monkeypatch.delenv("QBITTORRENT_URL", raising=False)
    monkeypatch.delenv("OMNIME_LIBRARY_DIR", raising=False)

    store = EnvJsonConfigStore(diretorio_execucao=str(tmp_path), diretorio_projeto=str(tmp_path))
    env_file = tmp_path / ".env"
    store.salvar(
        str(env_file),
        AppConfigDTO(
            library_dir=str(tmp_path / "BibStore"),
            tradutor_exe_path="",
            mpchc_exe_path="",
            qb_url="http://127.0.0.1:7777",
            qb_username="user_store",
            qb_password="pw_store",
        ),
    )
    assert "QBITTORRENT_URL" not in os.environ
    assert "OMNIME_LIBRARY_DIR" not in os.environ
    assert store.carregar().qb_url == "http://127.0.0.1:7777"

    from omnime.services.caminhos_pipeline import obter_pasta_temp_downloads

    _, _, orq = _criar_controlador(tmp_path)
    nova_lib = tmp_path / "BibTempDir"
    orq.definir_library_dir(str(nova_lib))
    assert os.path.isdir(obter_pasta_temp_downloads(str(nova_lib)))
    orq.encerrar()
