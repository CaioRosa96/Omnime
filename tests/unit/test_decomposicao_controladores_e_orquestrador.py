"""Testes unitarios de regressao para controladores, orquestrador e inicializacao de episodios."""
from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

from omnime.controlador import ControladorApp
from omnime.controlador_catalogo import ControladorCatalogo
from omnime.controlador_episodios import ControladorEpisodios
from omnime.controlador_ferramentas import ControladorFerramentas
from omnime.detector_ferramentas import (
    ORIGEM_AUSENTE,
    ORIGEM_PORTATIL,
    ORIGEM_SISTEMA,
    ResultadoDeteccao,
)
from omnime.domain.enums import EpisodeStatus, ModoDownload, RecapPolicy, StatusConexaoDownloader
from omnime.domain.models import (
    SearchProfile,
    SeasonCatalogEntry,
    TrackedEpisode,
)
from omnime.events import CicloConcluido, EpisodioAtualizado, LogEmitido, WatchlistAlterada
from omnime.infra.config_store import EnvJsonConfigStore
from omnime.orquestrador import OrquestradorOmnime
from omnime.ports.managed_qbittorrent_port import ResultadoPreparacaoQB
from omnime.presentation.contracts import (
    AppConfigDTO,
    AtualizacaoControllerPort,
    CacheCleanupResultDTO,
    CatalogoControllerPort,
    CicloVidaControllerPort,
    ConfiguracaoControllerPort,
    ControladorViewPort,
    DiagnosticoControllerPort,
    DiagnosticoSistemaDTO,
    DiskStorageSummaryDTO,
    EpisodiosControllerPort,
    FerramentasControllerPort,
    LibraryMigrationResultDTO,
    LibraryOptimizationResultDTO,
    OrphanCleanupResultDTO,
    ReleaseCandidateDTO,
    ToolActionResultDTO,
    UpdateInfoDTO,
    resolver_subcontrolador_isp,
)
from omnime.services.catalogo_watchlist import CatalogoWatchlistService
from omnime.services.inicializacao_episodios import inicializar_episodios_obra
from tests.fakes import (
    FakeDownloader,
    FakeIndexer,
    FakeMetadata,
    FakePlayer,
    FakePostProcessor,
    FakeRepository,
    FakeView,
)


class _LauncherStub:
    def __init__(self, abrir_pasta_ok: bool = True, abrir_url_ok: bool = True) -> None:
        self.pastas: list[str] = []
        self.urls: list[str] = []
        self._abrir_pasta_ok = abrir_pasta_ok
        self._abrir_url_ok = abrir_url_ok

    def abrir_pasta(self, caminho: str) -> bool:
        self.pastas.append(caminho)
        return self._abrir_pasta_ok

    def abrir_url(self, url: str) -> bool:
        self.urls.append(url)
        return self._abrir_url_ok


class _InstaladorStub:
    WINGET_ID_MPCHC = "clsid2.mpc-hc"
    WINGET_ID_QBITTORRENT = "qBittorrent.qBittorrent"
    WINGET_ID_MKVTOOLNIX = "MoritzBunkus.MKVToolNix"

    def __init__(
        self,
        caminho_tradutor: str = "",
        caminho_mpchc: str = "",
        winget_ok: bool = True,
        erro: Exception | None = None,
    ) -> None:
        self._caminho_tradutor = caminho_tradutor
        self._caminho_mpchc = caminho_mpchc
        self._winget_ok = winget_ok
        self._erro = erro
        self.webserver_chamado = 0
        self.winget_ids: list[str] = []

    def baixar_tradutor(self, ao_progredir: Any = None, cancelado: Any = None) -> str:
        if self._erro is not None:
            raise self._erro
        if callable(ao_progredir):
            ao_progredir(0.5, "Baixando tradutor")
        return self._caminho_tradutor

    def baixar_mpchc_portatil(self, ao_progredir: Any = None, cancelado: Any = None) -> str:
        if self._erro is not None:
            raise self._erro
        if callable(ao_progredir):
            ao_progredir(0.5, "Baixando MPC-HC")
        return self._caminho_mpchc

    def instalar_via_winget(self, pacote_id: str) -> bool:
        self.winget_ids.append(pacote_id)
        if self._erro is not None:
            raise self._erro
        return self._winget_ok

    def configurar_webserver_mpchc_sistema(self) -> bool:
        self.webserver_chamado += 1
        return True


class _DetectorStub:
    def __init__(
        self,
        mpchc: ResultadoDeteccao | None = None,
        tradutor: ResultadoDeteccao | None = None,
        qb: ResultadoDeteccao | None = None,
    ) -> None:
        self._mpchc = mpchc or ResultadoDeteccao("", ORIGEM_AUSENTE)
        self._tradutor = tradutor or ResultadoDeteccao("", ORIGEM_AUSENTE)
        self._qb = qb or ResultadoDeteccao("", ORIGEM_AUSENTE)

    def detectar_mpchc(self) -> ResultadoDeteccao:
        return self._mpchc

    def detectar_tradutor(self) -> ResultadoDeteccao:
        return self._tradutor

    def detectar_qbittorrent(self) -> ResultadoDeteccao:
        return self._qb


class _ManagedQBStub:
    def __init__(
        self,
        exe: str = "C:/qB/qbittorrent.exe",
        alterou: bool = True,
        iniciou: bool = True,
        msg_inicio: str = "OK",
    ) -> None:
        self.exe = exe
        self.alterou = alterou
        self.iniciou = iniciou
        self.msg_inicio = msg_inicio
        self.encerrar_chamado = False
        self.garantir_exec_chamado = False

    def detectar_executavel(self, caminho_configurado: str = "") -> str:
        return caminho_configurado or self.exe

    def garantir_perfil_e_credenciais(
        self,
        profile_dir: str,
        url_atual: str = "",
        usuario_atual: str = "",
        senha_atual: str = "",
    ) -> ResultadoPreparacaoQB:
        return ResultadoPreparacaoQB(
            url=url_atual or "http://127.0.0.1:18080",
            usuario=usuario_atual or "omnime",
            senha=senha_atual or "senha_gerada_123",
            porta=18080,
            ini_path=f"{profile_dir or 'C:/prof'}/qBittorrent.ini",
            alterou_credenciais=self.alterou,
        )

    def garantir_em_execucao(
        self,
        exe_path: str,
        profile_dir: str,
        url: str,
        testar_online: Any,
        forcar: bool = False,
    ) -> tuple[bool, str]:
        self.garantir_exec_chamado = True
        return self.iniciou, self.msg_inicio

    def encerrar_se_gerenciado(self, shutdown_webui: Any) -> bool:
        self.encerrar_chamado = True
        return bool(shutdown_webui())


def _montar_ambiente(
    tmp_path: Path,
    *,
    downloader: Any = None,
    player: Any = None,
    managed_qb: Any = None,
    instalador: Any = None,
    launcher: Any = None,
    assincrono: bool = False,
) -> tuple[ControladorApp, FakeView, OrquestradorOmnime, EnvJsonConfigStore, _LauncherStub]:
    store = EnvJsonConfigStore(str(tmp_path), str(tmp_path))
    lib_dir = tmp_path / "Biblioteca"
    lib_dir.mkdir(parents=True, exist_ok=True)
    store.salvar(
        str(tmp_path / ".env"),
        AppConfigDTO(
            library_dir=str(lib_dir),
            tradutor_exe_path="",
            mpchc_exe_path="",
            qb_url="http://127.0.0.1:18080",
            qb_username="omnime",
            qb_password="pw",
            qb_modo="avancado",
        ),
    )
    repo = FakeRepository()
    meta = FakeMetadata()
    idx = FakeIndexer()
    dl = downloader or FakeDownloader()
    pp = FakePostProcessor()
    pl = player or FakePlayer()
    orq = OrquestradorOmnime(
        repo=repo,
        metadata=meta,
        indexer=idx,
        downloader=dl,
        post_processor=pp,
        player=pl,
        library_dir=str(lib_dir),
        capas_dir=str(tmp_path / "capas"),
        config_store=store,
        managed_qbittorrent=managed_qb,
    )
    view = FakeView()
    lnch = launcher or _LauncherStub()
    inst = instalador or _InstaladorStub()
    ctrl = ControladorApp(
        view=view,
        orquestrador=orq,
        executor_assincrono=assincrono,
        caminho_env=str(tmp_path / ".env"),
        config_store=store,
        system_launcher=lnch,
        instalador=inst,
    )
    return ctrl, view, orq, store, lnch


class TestInicializacaoESincronizacaoEpisodios:
    """Cobre os caminhos de inicializar_episodios_obra e _sincronizar_episodios_calendario."""

    def test_inicializar_on_demand_sem_calendario_e_releasing_com_corte(self) -> None:
        repo = FakeRepository()
        agora = datetime(2026, 11, 22, 18, 0, 0, tzinfo=UTC)
        perfil = SearchProfile(modo_download=ModoDownload.ON_DEMAND, start_from_episode=3, on_demand_janela=3)
        criados = inicializar_episodios_obra(
            anilist_id=700,
            total_episodes=12,
            profile=perfil,
            repo=repo,
            media_status="RELEASING",
            next_episode_number=4,
            agora_utc=agora,
        )
        assert [e.episode_number for e in criados] == [3.0]
        assert criados[0].status == EpisodeStatus.NA_JANELA_DE_BUSCA

    def test_inicializar_on_demand_com_calendario_ignora_recap_e_respeita_limite(self) -> None:
        repo = FakeRepository()
        agora = datetime(2026, 11, 22, 18, 0, 0, tzinfo=UTC)
        schedule = [
            {"episode": 1, "airingAt": int((agora - timedelta(days=14)).timestamp())},
            {"episode": 2, "airingAt": int((agora - timedelta(days=7)).timestamp())},
            {"episode": 2.5, "airingAt": int((agora - timedelta(days=5)).timestamp())},
            {"episode": 3, "airingAt": int((agora - timedelta(hours=2)).timestamp())},
            {"episode": 4, "airingAt": int((agora + timedelta(days=5)).timestamp())},
        ]
        perfil = SearchProfile(
            modo_download=ModoDownload.ON_DEMAND,
            start_from_episode=1,
            on_demand_janela=3,
            recap_policy=RecapPolicy.IGNORAR,
        )
        criados = inicializar_episodios_obra(
            anilist_id=701,
            total_episodes=12,
            profile=perfil,
            repo=repo,
            airing_schedule=schedule,
            media_status="RELEASING",
            agora_utc=agora,
        )
        nums = [(e.episode_number, e.status) for e in criados]
        assert nums == [
            (1.0, EpisodeStatus.NA_JANELA_DE_BUSCA),
            (2.0, EpisodeStatus.NA_JANELA_DE_BUSCA),
            (4.0, EpisodeStatus.AGUARDANDO_EXIBICAO),
        ]

    def test_inicializar_padrao_releasing_sem_mapa_e_finalizado_curto(self) -> None:
        repo = FakeRepository()
        agora = datetime(2026, 11, 22, 18, 0, 0, tzinfo=UTC)
        perfil = SearchProfile(modo_download=ModoDownload.PADRAO, start_from_episode=1)

        # Obra RELEASING sem mapa e sem next_episode_number -> nao cria episodios sinteticos
        criados_rel = inicializar_episodios_obra(
            anilist_id=702,
            total_episodes=12,
            profile=perfil,
            repo=repo,
            media_status="RELEASING",
            agora_utc=agora,
        )
        assert criados_rel == []

        # Obra RELEASING com next_episode_number=3 -> limita aos anteriores (1 e 2)
        criados_corte = inicializar_episodios_obra(
            anilist_id=703,
            total_episodes=12,
            profile=perfil,
            repo=repo,
            media_status="RELEASING",
            next_episode_number=3,
            agora_utc=agora,
        )
        assert [e.episode_number for e in criados_corte] == [1.0, 2.0]

        # Obra finalizada curta (4 eps) -> cria 1..4
        criados_fin = inicializar_episodios_obra(
            anilist_id=704,
            total_episodes=4,
            profile=perfil,
            repo=repo,
            media_status="FINISHED",
            agora_utc=agora,
        )
        assert [e.episode_number for e in criados_fin] == [1.0, 2.0, 3.0, 4.0]

    def test_sincronizar_episodios_calendario_faixa_on_demand_e_atualizacao_data(self) -> None:
        repo = FakeRepository()
        svc = CatalogoWatchlistService(repo=repo, metadata=FakeMetadata())
        agora = datetime(2026, 11, 22, 18, 0, 0, tzinfo=UTC)
        ts_passado = int((agora - timedelta(hours=3)).timestamp())
        ts_fut_1 = int((agora + timedelta(days=3)).timestamp())
        ts_fut_2 = int((agora + timedelta(days=4)).timestamp())

        # 1. Atualiza data de episodio ja existente em AGUARDANDO_EXIBICAO e protege episodio com midia
        repo.salvar_obra(800, "Anime Cal", SearchProfile(start_from_episode=2))
        repo.salvar_episodio(
            TrackedEpisode(
                "800:ep03",
                800,
                3.0,
                datetime.fromtimestamp(ts_fut_1, tz=UTC).isoformat(),
                status=EpisodeStatus.AGUARDANDO_EXIBICAO,
            )
        )
        repo.salvar_episodio(
            TrackedEpisode(
                "800:ep04",
                800,
                4.0,
                datetime.fromtimestamp(ts_fut_1, tz=UTC).isoformat(),
                status=EpisodeStatus.NA_JANELA_DE_BUSCA,
                torrent_hash="a" * 40,
            )
        )
        svc._sincronizar_episodios_calendario(
            800,
            [
                {"episode": None, "airingAt": ts_passado},
                {"episode": 1, "airingAt": ts_passado},
                {"episode": 1.5, "airingAt": ts_passado},
                {"episode": 2, "airingAt": ts_passado},
                {"episode": 3, "airingAt": ts_fut_2},
                {"episode": 4, "airingAt": ts_fut_2},
            ],
            SearchProfile(start_from_episode=2),
            agora_utc=agora,
        )
        ep1 = repo.obter_episodio("800:ep01")
        ep2 = repo.obter_episodio("800:ep02")
        ep3 = repo.obter_episodio("800:ep03")
        ep4 = repo.obter_episodio("800:ep04")
        assert ep1 is not None and ep1.is_watched is True and ep1.status == EpisodeStatus.ASSISTIDO
        assert repo.obter_episodio("800:ep01.5") is None
        assert ep2 is not None and ep2.status == EpisodeStatus.NA_JANELA_DE_BUSCA
        assert ep3 is not None and ep3.airing_at_utc == datetime.fromtimestamp(ts_fut_2, tz=UTC).isoformat()
        assert ep4 is not None and ep4.status == EpisodeStatus.NA_JANELA_DE_BUSCA

        # 2. FAIXA ignora episodios fora do intervalo
        perfil_faixa = SearchProfile(modo_download=ModoDownload.FAIXA, faixa_inicio=2, faixa_fim=3)
        repo.salvar_obra(801, "Anime Faixa", perfil_faixa)
        svc._sincronizar_episodios_calendario(
            801,
            [
                {"episode": 1, "airingAt": ts_passado},
                {"episode": 2, "airingAt": ts_passado},
                {"episode": 4, "airingAt": ts_passado},
            ],
            perfil_faixa,
            agora_utc=agora,
        )
        assert [e.episode_number for e in repo.listar_episodios(anilist_id=801)] == [2.0]

        # 3. ON_DEMAND limita novos liberados a janela configurada
        perfil_od = SearchProfile(modo_download=ModoDownload.ON_DEMAND, on_demand_janela=1)
        repo.salvar_obra(802, "Anime OD", perfil_od)
        svc._sincronizar_episodios_calendario(
            802,
            [
                {"episode": 1, "airingAt": ts_passado},
                {"episode": 2, "airingAt": ts_passado},
                {"episode": 3, "airingAt": ts_fut_1},
            ],
            perfil_od,
            agora_utc=agora,
        )
        eps_od = [(e.episode_number, e.status) for e in repo.listar_episodios(anilist_id=802)]
        assert eps_od == [
            (1.0, EpisodeStatus.NA_JANELA_DE_BUSCA),
            (3.0, EpisodeStatus.AGUARDANDO_EXIBICAO),
        ]


class TestControladorFerramentasCobertura:
    """Cobre todos os caminhos de ControladorFerramentas."""

    def test_detectar_todos_tipos_e_ausente(self, tmp_path: Path) -> None:
        inst = _InstaladorStub()
        det = _DetectorStub(
            mpchc=ResultadoDeteccao("C:/Program Files/MPC-HC/mpc-hc64.exe", ORIGEM_SISTEMA),
            tradutor=ResultadoDeteccao(str(tmp_path / "tdl.py"), ORIGEM_PORTATIL, python_path="py.exe"),
            qb=ResultadoDeteccao("", ORIGEM_AUSENTE),
        )
        ctrl = ControladorFerramentas(
            executar_tarefa=lambda fn, _ctx: fn(),
            detector=det,  # type: ignore[arg-type]
            instalador=inst,
        )
        res_list: list[ToolActionResultDTO] = []
        ctrl.detectar(ControladorFerramentas.TIPO_MPCHC, res_list.append)
        ctrl.detectar(ControladorFerramentas.TIPO_TRADUTOR, res_list.append)
        ctrl.detectar(ControladorFerramentas.TIPO_QBITTORRENT, res_list.append)
        ctrl.detectar("invalido", res_list.append)

        assert res_list[0].sucesso is True and inst.webserver_chamado == 1
        assert res_list[1].sucesso is True and res_list[1].python_path == "py.exe"
        assert res_list[2].sucesso is False
        assert res_list[3].sucesso is False and "desconhecido" in res_list[3].mensagem.lower()

    def test_obter_todos_modos_falhas_e_arquivo_ausente(self, tmp_path: Path) -> None:
        tdl_exe = tmp_path / "TradutorLegendas26.exe"
        tdl_exe.write_bytes(b"MZ")
        mpc_exe = tmp_path / "mpc-hc64.exe"
        mpc_exe.write_bytes(b"MZ")
        qb_exe = tmp_path / "qbittorrent.exe"
        qb_exe.write_bytes(b"MZ")

        det = _DetectorStub(
            mpchc=ResultadoDeteccao(str(mpc_exe), ORIGEM_SISTEMA),
            qb=ResultadoDeteccao(str(qb_exe), ORIGEM_SISTEMA),
        )
        inst_ok = _InstaladorStub(caminho_tradutor=str(tdl_exe), caminho_mpchc=str(mpc_exe), winget_ok=True)
        ctrl = ControladorFerramentas(
            executar_tarefa=lambda fn, _ctx: fn(),
            detector=det,  # type: ignore[arg-type]
            instalador=inst_ok,
        )
        progs: list[tuple[float, str]] = []
        res: list[ToolActionResultDTO] = []
        ctrl.obter(ControladorFerramentas.TIPO_TRADUTOR, ControladorFerramentas.MODO_PORTATIL, lambda f, m: progs.append((f, m)), res.append)
        ctrl.obter(ControladorFerramentas.TIPO_MPCHC, ControladorFerramentas.MODO_PORTATIL, lambda f, m: progs.append((f, m)), res.append)
        ctrl.obter(ControladorFerramentas.TIPO_MPCHC, ControladorFerramentas.MODO_WINGET, lambda f, m: progs.append((f, m)), res.append)
        ctrl.obter(ControladorFerramentas.TIPO_QBITTORRENT, ControladorFerramentas.MODO_WINGET, lambda f, m: progs.append((f, m)), res.append)
        ctrl.obter("x", "y", lambda f, m: None, res.append)

        assert all(r.sucesso for r in res[:4])
        assert res[4].sucesso is False

        # Falha winget e arquivo inexistente apos download
        inst_fail = _InstaladorStub(caminho_tradutor=str(tmp_path / "nao_existe.exe"), winget_ok=False)
        ctrl_fail = ControladorFerramentas(
            executar_tarefa=lambda fn, _ctx: fn(),
            detector=det,  # type: ignore[arg-type]
            instalador=inst_fail,
        )
        res_fail: list[ToolActionResultDTO] = []
        ctrl_fail.obter(ControladorFerramentas.TIPO_TRADUTOR, ControladorFerramentas.MODO_PORTATIL, lambda f, m: None, res_fail.append)
        ctrl_fail.obter(ControladorFerramentas.TIPO_MPCHC, ControladorFerramentas.MODO_WINGET, lambda f, m: None, res_fail.append)
        ctrl_fail.obter(ControladorFerramentas.TIPO_QBITTORRENT, ControladorFerramentas.MODO_WINGET, lambda f, m: None, res_fail.append)
        assert all(not r.sucesso for r in res_fail)


class TestControladorAppSubcontroladoresEOrquestrador:
    """Cobre eventos, subcontroladores e fluxos de OrquestradorOmnime antes da decomposicao."""

    def test_eventos_tipados_legado_erros_e_encerrando(self, tmp_path: Path) -> None:
        ctrl, view, orq, _, _ = _montar_ambiente(tmp_path)
        try:
            orq.repo.salvar_obra(10, "Anime Evento", SearchProfile())
            ep = TrackedEpisode(
                "10:ep01", 10, 1.0, "2026-11-15T15:00:00Z", status=EpisodeStatus.NA_JANELA_DE_BUSCA
            )
            orq.repo.salvar_episodio(ep)

            ctrl._ao_receber_evento_tipado(LogEmitido("mensagem teste"))
            assert any("[CORE] mensagem teste" in m for m in view.logs)

            ctrl._ao_receber_evento_tipado(WatchlistAlterada(10))
            assert len(view.watchlist) == 1

            ctrl._ao_receber_evento_tipado(EpisodioAtualizado(ep))
            assert len(view.episode_updates) == 1

            ctrl._ao_receber_evento_tipado(CicloConcluido({"buscados": 2, "processados": 1}))
            assert view.progress[-1][0] == 1

            ctrl._ao_receber_evento("log", "legado")
            assert any("legado" in m for m in view.logs)

            # _executar_tarefa registra erro sem derrubar
            def _falha() -> None:
                raise RuntimeError("boom")

            ctrl._executar_tarefa(_falha, "teste erro")
            assert any("Falha em teste erro: boom" in m for m in view.logs)

            ctrl.toggle_scheduler(False)
            assert any("pausado" in m for m in view.logs)
            ctrl.toggle_scheduler(True)
            assert any("ativado" in m for m in view.logs)

            # Quando encerrando, ignora novos eventos
            ctrl._encerrando = True
            qtd_logs = len(view.logs)
            ctrl._ao_receber_evento_tipado(LogEmitido("ignorar"))
            assert len(view.logs) == qtd_logs
        finally:
            ctrl.on_closing()

    def test_controlador_episodios_caminhos_borda_e_substituicao_pt(self, tmp_path: Path) -> None:
        player = FakePlayer()
        ctrl, view, orq, store, _ = _montar_ambiente(tmp_path, player=player)
        try:
            # Episodio inexistente em busca/reset/retraducao
            ctrl.trigger_episode_search("999:ep01")
            ctrl.resetar_erro_episodio("999:ep01")
            ctrl.force_episode_translation("999:ep01")
            assert sum(1 for m in view.logs if "nao encontrado" in m) >= 3

            # Episodio existente para resetar erro e concluir com sempre_excluir
            orq.repo.salvar_obra(20, "Anime Ep", SearchProfile())
            ep = TrackedEpisode(
                "20:ep01",
                20,
                1.0,
                "2026-11-15T15:00:00Z",
                status=EpisodeStatus.ATRASADO_OU_ERRO,
                retry_count=3,
                error_message="falha",
            )
            orq.repo.salvar_episodio(ep)
            ctrl.resetar_erro_episodio("20:ep01")
            assert orq.repo.obter_episodio("20:ep01").error_message is None  # type: ignore[union-attr]

            ctrl.concluir_episodio("20:ep01", excluir_video=False, sempre_excluir=True)
            assert store.carregar().auto_delete_watched_video is True

            # Player indisponivel dispara show_player_missing_prompt
            player.esta_disponivel = lambda: False  # type: ignore[method-assign]
            ctrl.play_episode("20:ep01")
            assert view.player_missing_prompts == 1

            # Player disponivel mas falha ao iniciar reproducao (sem arquivo)
            player.esta_disponivel = lambda: True  # type: ignore[method-assign]
            ctrl.play_episode("20:ep01")
            assert any("Falha ao iniciar" in m for m in view.logs)

            # Confirmar e cancelar substituicao PT
            cand_dto = ReleaseCandidateDTO(
                raw_title="[SubBR] Anime Ep - 01 [PT-BR].mkv",
                parsed_title="Anime Ep",
                episode_number=1.0,
                is_recap=False,
                group="SubBR",
                resolution="1080p",
                codec="x264",
                magnet_url="magnet:?xt=urn:btih:" + "b" * 40,
                torrent_hash="b" * 40,
                pub_date_utc="",
            )
            ctrl.confirmar_substituicao_pt("20:ep01", cand_dto)
            ctrl.cancelar_substituicao_pt("20:ep01")
            assert any("Cancelando substituicao PT" in m for m in view.logs)
        finally:
            ctrl.on_closing()

    def test_controlador_catalogo_sinopses_capas_reconciliacao_e_limpeza(self, tmp_path: Path) -> None:
        ctrl, view, orq, store, lnch = _montar_ambiente(tmp_path)
        try:
            # Traducao de sinopses: lista vazia, desativada na config e forcar=True
            orq.tradutor_sinopses.traduzir_sinopse = lambda aid, txt: f"PT:{txt}"  # type: ignore[method-assign]
            ctrl.solicitar_traducao_sinopses([])
            store.salvar(
                str(tmp_path / ".env"),
                AppConfigDTO(
                    library_dir=str(tmp_path / "Biblioteca"),
                    tradutor_exe_path="",
                    mpchc_exe_path="",
                    qb_url="http://127.0.0.1:18080",
                    qb_username="u",
                    qb_password="p",
                    auto_translate_synopses=False,
                ),
            )
            ctrl.solicitar_traducao_sinopses([(1, "Hello")])
            assert 1 not in view.synopses

            ctrl.solicitar_traducao_sinopses([(1, "   "), (1, "Hello")], forcar=True)
            assert view.synopses[1] == "PT:Hello"

            # Busca textual, reconciliacao batch, limpeza assistidos, pastas e recolhidos
            achados: list[Any] = []
            ctrl.buscar_animes_por_texto("Frieren", ao_concluir=achados.append)
            assert len(achados) == 1

            orq.repo.salvar_obra(30, "Anime Cat", SearchProfile())
            recs: list[Any] = []
            ctrl.reconciliar_batch_obra(30, ao_concluir=recs.append)
            assert len(recs) == 1

            limps: list[Any] = []
            ctrl.limpar_assistidos_obra(30, ao_concluir=limps.append)
            assert len(limps) == 1

            ctrl.abrir_pasta_obra(30)
            ctrl.open_episode_folder("30:ep01")
            ctrl.open_logs_folder()
            ctrl.abrir_pasta_banco()
            ctrl.abrir_pasta_cache()
            assert len(lnch.pastas) == 5

            ctrl.definir_nivel_log("DEBUG")
            ctrl.salvar_animes_recolhidos([30, 31])
            assert ctrl.obter_animes_recolhidos() == {30, 31}
            ctrl.dispensar_onboarding()
            assert ctrl.get_current_settings().onboarding_dispensado is True

            opts: list[Any] = []
            ctrl.otimizar_hardlinks_biblioteca(opts.append)
            assert len(opts) == 1
            migs: list[Any] = []
            ctrl.migrar_temp_downloads_legado(migs.append)
            assert len(migs) == 1
        finally:
            ctrl.on_closing()

    def test_orquestrador_qbittorrent_gerenciado_diagnostico_e_encerrar(
        self, tmp_path: Path, monkeypatch: Any
    ) -> None:
        from omnime.detector_ferramentas import DetectorFerramentas

        monkeypatch.setattr(
            DetectorFerramentas,
            "detectar_qbittorrent",
            lambda self: ResultadoDeteccao("", ORIGEM_AUSENTE),
        )
        dl = FakeDownloader(online=False)
        dl.encerrar_aplicacao = MagicMock(return_value=True)  # type: ignore[method-assign]
        mg = _ManagedQBStub(exe="", alterou=True, iniciou=False, msg_inicio="Falha ao iniciar")
        ctrl, _, orq, store, _ = _montar_ambiente(tmp_path, downloader=dl, managed_qb=mg)
        try:
            # 1. Sem executavel no modo gerenciado -> NAO_INSTALADO
            store.salvar(
                str(tmp_path / ".env"),
                AppConfigDTO(
                    library_dir=str(tmp_path / "Biblioteca"),
                    tradutor_exe_path="",
                    mpchc_exe_path="",
                    qb_url="http://127.0.0.1:18080",
                    qb_username="",
                    qb_password="",
                    qb_modo="gerenciado",
                    qb_exe_path="",
                    qb_encerrar_ao_sair=True,
                ),
            )
            diag_sem = orq.diagnosticar_qbittorrent()
            assert diag_sem.codigo == StatusConexaoDownloader.NAO_INSTALADO
            diag_pronto_sem = orq.garantir_qbittorrent_pronto()
            assert diag_pronto_sem.codigo == StatusConexaoDownloader.NAO_INSTALADO

            # 2. Modo gerenciado com executavel presente mas offline -> provisiona, salva e tenta iniciar
            mg.exe = "C:/qB/qbittorrent.exe"
            diag = orq.garantir_qbittorrent_pronto(forcar_inicio=True, caminho_env=str(tmp_path / ".env"))
            assert diag.ok is False
            assert diag.mensagem == "Falha ao iniciar"
            assert mg.garantir_exec_chamado is True

            # URL vazia em testar_conexao_qbittorrent
            ok_vazio, msg_vazio = orq.testar_conexao_qbittorrent("   ", "u", "p")
            assert ok_vazio is False and "URL" in msg_vazio

            # Episodio em batch True/False e ciclo bloqueado por lock
            orq.repo.salvar_obra(40, "Anime Batch", SearchProfile())
            ep_a = TrackedEpisode("40:ep01", 40, 1.0, "2026-11-15T15:00:00Z", torrent_hash="c" * 40)
            ep_b = TrackedEpisode("40:ep02", 40, 2.0, "2026-11-15T15:00:00Z", torrent_hash="c" * 40)
            ep_sem = TrackedEpisode("40:ep03", 40, 3.0, "2026-11-15T15:00:00Z")
            orq.repo.salvar_episodio(ep_a)
            orq.repo.salvar_episodio(ep_b)
            orq.repo.salvar_episodio(ep_sem)
            assert orq.episodio_esta_em_batch(ep_a) is True
            assert orq.episodio_esta_em_batch(ep_sem) is False

            with orq._ciclo_lock:
                resumo_ocupado = orq.executar_ciclo_scheduler()
            assert resumo_ocupado == {"promovidos": 0, "buscados": 0, "processados": 0}
        finally:
            ctrl.on_closing()
            assert mg.encerrar_chamado is True


class _DiagStubISP:
    def __init__(self, chamadas: list[str]) -> None:
        self._chamadas = chamadas

    def open_logs_folder(self) -> None:
        self._chamadas.append("logs")

    def abrir_pasta_banco(self) -> None:
        self._chamadas.append("banco")

    def abrir_pasta_cache(self) -> None:
        self._chamadas.append("cache")

    def definir_nivel_log(self, nivel: str) -> None:
        self._chamadas.append(f"nivel:{nivel}")

    def obter_diagnostico_sistema(self, ao_concluir: Any = None) -> None:
        self._chamadas.append("diag")
        if callable(ao_concluir):
            ao_concluir(
                DiagnosticoSistemaDTO(
                    versao_app="1.7.0",
                    sistema_operacional="Windows",
                    python_versao="3.11",
                    banco={"obras": 1, "episodios": 2},
                )
            )

    def limpar_cache_temporada_e_capas(self, ao_concluir: Any = None) -> None:
        self._chamadas.append("limpar_cache")
        if callable(ao_concluir):
            ao_concluir(CacheCleanupResultDTO(1, 1, 0))


class _ConfigStubISP:
    def __init__(self, chamadas: list[str], lib_dir: str) -> None:
        self._chamadas = chamadas
        self._lib_dir = lib_dir

    def save_settings(self, config: AppConfigDTO) -> None:
        self._chamadas.append("save_settings")

    def get_current_settings(self) -> AppConfigDTO:
        return AppConfigDTO(self._lib_dir, "", "", "http://127.0.0.1:18080", "u", "")

    def refresh_system_status(self) -> None:
        self._chamadas.append("refresh")

    def testar_conexao_qbittorrent(self, url: str, usuario: str, senha: str, ao_concluir: Any = None) -> None:
        self._chamadas.append("test_qb")
        if callable(ao_concluir):
            ao_concluir(True, "OK")

    def preparar_qbittorrent_gerenciado(self, ao_concluir: Any = None) -> None:
        self._chamadas.append("prep_qb")

    def preparar_todos_servicos(self, ao_progredir: Any = None, ao_concluir: Any = None) -> None:
        self._chamadas.append("prep_all")

    def dispensar_onboarding(self) -> None:
        self._chamadas.append("dismiss")

    def salvar_tema(self, tema: str) -> None:
        self._chamadas.append(f"tema:{tema}")

    def registrar_caminho_ferramenta(self, tipo: str, caminho: str, python_path: str | None = None) -> None:
        self._chamadas.append(f"reg:{tipo}")

    def abrir_url_externa(self, url: str) -> None:
        self._chamadas.append(f"url:{url}")

    def otimizar_hardlinks_biblioteca(self, ao_concluir: Any = None) -> None:
        self._chamadas.append("hardlinks")
        if callable(ao_concluir):
            ao_concluir(LibraryOptimizationResultDTO(0, 0, 0, "OK"))

    def migrar_temp_downloads_legado(self, ao_concluir: Any = None) -> None:
        self._chamadas.append("mig_legado")
        if callable(ao_concluir):
            ao_concluir(LibraryMigrationResultDTO(True, True, "", "", 0, 0, 0, "", "OK"))

    def inspecionar_armazenamento_disco(self, ao_concluir: Any = None) -> None:
        self._chamadas.append("inspecionar_disco")
        if callable(ao_concluir):
            ao_concluir(DiskStorageSummaryDTO())

    def limpar_sobras_armazenamento(
        self,
        incluir_sobras_temp: bool = True,
        incluir_orfaos_biblioteca: bool = False,
        ao_concluir: Any = None,
    ) -> None:
        self._chamadas.append("limpar_sobras")
        if callable(ao_concluir):
            ao_concluir(OrphanCleanupResultDTO(mensagem="Limpeza concluida."))

    def obter_animes_recolhidos(self) -> set[int]:
        return set()

    def salvar_animes_recolhidos(self, ids: Any) -> None:
        self._chamadas.append("recolhidos")


class _FerramentasStubISP:
    def __init__(self, chamadas: list[str]) -> None:
        self._chamadas = chamadas

    def detectar_ferramenta(self, tipo: str, ao_concluir: Any = None) -> None:
        self._chamadas.append(f"det:{tipo}")
        if callable(ao_concluir):
            ao_concluir(ToolActionResultDTO(True, "C:/tool.exe", "OK"))

    def obter_ferramenta(self, tipo: str, modo: str, ao_progredir: Any, ao_concluir: Any) -> None:
        self._chamadas.append(f"obter:{tipo}:{modo}")
        ao_concluir(ToolActionResultDTO(True, "C:/tool.exe", "OK"))


class _AtualizacaoStubISP:
    def __init__(self, chamadas: list[str]) -> None:
        self._chamadas = chamadas

    def verificar_atualizacoes(self, manual: bool = False, ao_concluir: Any = None) -> None:
        self._chamadas.append("ver_upd")
        if callable(ao_concluir):
            ao_concluir(UpdateInfoDTO("omnime", "1.7.0", "1.7.0", False, False, ""), None)

    def aplicar_atualizacao_omnime(self, ao_progredir: Any = None, ao_concluir: Any = None) -> None:
        self._chamadas.append("aplicar_upd")

    def atualizar_tradutor_bin(self, ao_progredir: Any = None, ao_concluir: Any = None) -> None:
        self._chamadas.append("upd_tdl")
        if callable(ao_concluir):
            ao_concluir(ToolActionResultDTO(True, "C:/tdl.exe", "OK"))

    def ignorar_versao_atualizacao(self, versao: str) -> None:
        self._chamadas.append(f"ign:{versao}")


class TestDecomposicaoIspEModaisDesacoplados:
    """Valida que ControladorApp expoe os 7 subprotocolos ISP e que modais funcionam com stubs minimos."""

    def test_controlador_app_expoe_7_subprotocolos_isp_e_view_resolve_todos(
        self, tmp_path: Path, qapp_qt: Any
    ) -> None:
        from omnime.ui.pyside6.app import InterfaceGraficaQt

        ctrl, _, _, _, _ = _montar_ambiente(tmp_path)
        view_qt = InterfaceGraficaQt(tema_inicial="escuro")
        try:
            assert isinstance(ctrl, ControladorViewPort)
            assert isinstance(ctrl.catalogo, CatalogoControllerPort)
            assert isinstance(ctrl.episodios, EpisodiosControllerPort)
            assert isinstance(ctrl.configuracao, ConfiguracaoControllerPort)
            assert isinstance(ctrl.ferramentas, FerramentasControllerPort)
            assert isinstance(ctrl.diagnostico, DiagnosticoControllerPort)
            assert isinstance(ctrl.ciclo_vida, CicloVidaControllerPort)
            assert isinstance(ctrl.atualizacao, AtualizacaoControllerPort)

            view_qt.set_controller(ctrl)
            assert view_qt.catalogo_controller is ctrl.catalogo
            assert view_qt.episodios_controller is ctrl.episodios
            assert view_qt.config_controller is ctrl.configuracao
            assert view_qt.ferramentas_controller is ctrl.ferramentas
            assert view_qt.diagnostico_controller is ctrl.diagnostico
            assert view_qt.ciclo_vida_controller is ctrl.ciclo_vida
            assert view_qt.atualizacao_controller is ctrl.atualizacao
        finally:
            view_qt.close()
            ctrl.on_closing()

    def test_modais_pyside6_aceitam_stubs_isp_minimos_sem_controlador_completo(
        self, tmp_path: Path, qapp_qt: Any
    ) -> None:
        from omnime.ui.pyside6.modal_config import ModalConfiguracoesQt
        from omnime.ui.pyside6.modal_ferramentas_dev import ModalFerramentasDevQt

        chamadas: list[str] = []
        diag_stub = _DiagStubISP(chamadas)
        cfg_stub = _ConfigStubISP(chamadas, str(tmp_path))
        ferr_stub = _FerramentasStubISP(chamadas)
        upd_stub = _AtualizacaoStubISP(chamadas)
        assert isinstance(diag_stub, DiagnosticoControllerPort)
        assert not isinstance(diag_stub, ControladorViewPort)
        assert isinstance(cfg_stub, ConfiguracaoControllerPort)
        assert isinstance(ferr_stub, FerramentasControllerPort)
        assert isinstance(upd_stub, AtualizacaoControllerPort)

        modal_dev = ModalFerramentasDevQt(None, controller=diag_stub)
        try:
            modal_dev.btn_pasta_banco.click()
            modal_dev.btn_pasta_cache.click()
            modal_dev.btn_limpar_cache.click()
            modal_dev.btn_limpar_cache.click()
            assert {"diag", "banco", "cache", "limpar_cache"}.issubset(set(chamadas))
        finally:
            modal_dev.close()

        modal_cfg = ModalConfiguracoesQt(
            None,
            config_atual=cfg_stub.get_current_settings(),
            config_controller=cfg_stub,
            ferramentas_controller=ferr_stub,
            atualizacao_controller=upd_stub,
        )
        try:
            modal_cfg.btn_deduplicar_hardlinks.click()
            modal_cfg.btn_mover_temp_legado.click()
            modal_cfg.secao_qb.btn_qb_detectar.click()
            assert modal_cfg._gestor_sidecar is not None
            modal_cfg._gestor_sidecar.atualizar_tradutor()
            assert {"hardlinks", "mig_legado", "det:qbittorrent", "upd_tdl"}.issubset(set(chamadas))
        finally:
            modal_cfg.close()

    def test_cobertura_extra_subcontroladores_raiz_cache_erro_e_diagnostico(
        self, tmp_path: Path
    ) -> None:
        launcher_falha = _LauncherStub(abrir_pasta_ok=False, abrir_url_ok=False)
        ctrl, view, orq, _, _ = _montar_ambiente(tmp_path, launcher=launcher_falha)
        try:
            # Diagnostico quando pasta nao existe + cache + url invalida
            ctrl.diagnostico.open_logs_folder()
            ctrl.diagnostico.abrir_pasta_banco()
            ctrl.diagnostico.abrir_pasta_cache()
            ctrl.configuracao.abrir_url_externa("ftp://invalido")
            assert any("ainda nao existe" in m for m in view.logs)

            # Catalogo: load_initial_data com cache quente + download de capa + sync obsoleto
            capa = tmp_path / "c1.jpg"
            capa.write_bytes(b"img")
            orq.metadata._cover_path = str(capa)  # type: ignore[attr-defined]
            item_cache = SeasonCatalogEntry(
                anilist_id=139587,
                canonical_title="TenKen",
                cover_url="https://img/1.jpg",
                cover_local_path=None,
            )
            orq.catalogo._season_cache.salvar([item_cache], season="FALL", year=2026)
            ctrl.load_initial_data()
            assert 139587 in view.covers

            # Reemitir grade ao ativar traducao e propriedades de compatibilidade
            ctrl._season_cards_cache = list(view.season_cards)
            assert len(ctrl._season_cards_cache) >= 1
            ctrl._reemitir_grade_para_traducao()
            ctrl._atualizar_flag_card(139587, is_tracked=True)
            ctrl._agendar_download_capas([{"anilist_id": 139587, "canonical_title": "TenKen", "cover_url": "https://img/1.jpg"}])

            # Ferramentas via ISP port
            resultados_ferr: list[ToolActionResultDTO] = []
            ctrl.ferramentas.detectar_ferramenta("invalido", resultados_ferr.append)
            ctrl.ferramentas.obter_ferramenta("invalido", "x", lambda _f, _m: None, resultados_ferr.append)
            assert len(resultados_ferr) == 2 and all(not r.sucesso for r in resultados_ferr)

            # Episodios: retraducao com erro retornado
            orq.repo.salvar_obra(55, "Anime Retrad", SearchProfile())
            ep55 = TrackedEpisode(
                "55:ep01", 55, 1.0, "2026-11-15T15:00:00Z", status=EpisodeStatus.PRONTO_PARA_ASSISTIR
            )
            orq.repo.salvar_episodio(ep55)
            ctrl.episodios.force_episode_translation("55:ep01")
            assert any("Falha ao retraduzir" in m for m in view.logs)
            ctrl.episodios.toggle_episode_watched("55:ep01", False)

            # Orquestrador: callbacks legados, capas_dir, scheduler e traducao de sinopses
            eventos_leg: list[tuple[str, Any]] = []
            orq.definir_callback_eventos(lambda ev, p: eventos_leg.append((ev, p)))
            orq.definir_capas_dir(str(tmp_path / "capas2"))
            orq.iniciar_scheduler(intervalo_segundos=60.0, atraso_inicial_segundos=60.0)
            orq.parar_scheduler()
            assert orq.obter_sinopse_traduzida_cache(55, "Original") is None
            assert orq.obter_obra(55) is not None
            assert orq.obter_episodio("55:ep01") is not None
            assert orq.obter_diagnostico_sistema()["banco"]["total_obras"] >= 1
            assert orq.possui_arquivos_para_migrar(str(tmp_path / "Biblioteca"), str(tmp_path / "Biblioteca2")) is False
        finally:
            ctrl.on_closing()

    def test_orquestrador_carrega_temp_downloads_dir_com_todas_portas_injetadas_e_honra_override_qb(
        self, tmp_path: Path
    ) -> None:
        store = EnvJsonConfigStore(str(tmp_path), str(tmp_path))
        lib_dir = tmp_path / "Biblioteca"
        temp_custom = tmp_path / "TempCustom"
        lib_dir.mkdir(parents=True, exist_ok=True)
        store.salvar(
            str(tmp_path / ".env"),
            AppConfigDTO(
                library_dir=str(lib_dir),
                tradutor_exe_path="",
                mpchc_exe_path="",
                qb_url="http://127.0.0.1:18080",
                qb_username="omnime",
                qb_password="pw",
                temp_downloads_dir=str(temp_custom),
                qb_modo="gerenciado",
            ),
        )

        class _SynTranslatorStub:
            def traduzir_texto(self, texto: str, idioma_destino: str = "pt") -> str:
                return texto

            def fechar(self) -> None:
                pass

        dl = FakeDownloader(online=False)
        orq = OrquestradorOmnime(
            repo=FakeRepository(),
            metadata=FakeMetadata(),
            indexer=FakeIndexer(),
            downloader=dl,
            post_processor=FakePostProcessor(),
            player=FakePlayer(),
            synopsis_translator=_SynTranslatorStub(),
            library_dir=str(lib_dir),
            config_store=store,
        )
        try:
            assert orq.temp_downloads_dir == str(temp_custom)
            assert orq._capas_dir == store.carregar().capas_dir

            # Substituicao dinamica de _managed_qbittorrent e garantir_qbittorrent_pronto deve ser respeitada
            from omnime.domain.downloader_diagnostics import DiagnosticoConexaoDownloader

            chamadas_garantir: list[bool] = []
            orq._managed_qbittorrent = _ManagedQBStub()
            orq.garantir_qbittorrent_pronto = lambda **kw: (  # type: ignore[method-assign]
                chamadas_garantir.append(bool(kw.get("forcar_inicio", False)))
                or DiagnosticoConexaoDownloader(
                    ok=True, codigo=StatusConexaoDownloader.CONECTADO, mensagem="OK"
                )
            )
            assert orq._assegurar_downloader_para_pipeline() is True
            assert chamadas_garantir == [False]
        finally:
            orq.encerrar()

    def test_subcontroladores_despacham_callbacks_na_view_dispatch_por_padrao(
        self, tmp_path: Path
    ) -> None:
        _, _, orq, store, _ = _montar_ambiente(tmp_path)
        view = FakeView()
        dispatches: list[Any] = []
        orig_dispatch = view.dispatch

        def _spy_dispatch(cb: Any) -> None:
            dispatches.append(cb)
            orig_dispatch(cb)

        view.dispatch = _spy_dispatch  # type: ignore[method-assign]
        pool = ThreadPoolExecutor(max_workers=1)
        try:
            cat = ControladorCatalogo(
                orquestrador=orq,
                view=view,
                pool_capas=pool,
                executar_tarefa=lambda fn, _ctx: fn(),
                renderizar_watchlist_ui=lambda: None,
                log_ui=lambda _m: None,
                refresh_system_status=lambda: None,
                assincrono=False,
            )
            res_busca: list[Any] = []
            cat.buscar_animes_por_texto("Frieren", ao_concluir=res_busca.append)
            assert len(res_busca) == 1
            assert len(dispatches) == 1

            ep_ctrl = ControladorEpisodios(
                orquestrador=orq,
                view=view,
                executar_tarefa=lambda fn, _ctx: fn(),
                log_ui=lambda _m: None,
                get_settings=lambda: store.carregar(),
                caminho_env=str(tmp_path / ".env"),
                assincrono=False,
                config_store=store,
            )
            res_pt: list[Any] = []
            ep_ctrl.buscar_versao_pt("999:ep01", ao_concluir=lambda c, e: res_pt.append((c, e)))
            assert len(res_pt) == 1
            assert len(dispatches) == 2
        finally:
            pool.shutdown(wait=False)
            orq.encerrar()

    def test_resolver_subcontrolador_isp_bloqueia_stub_incompativel_sem_attribute_error(
        self, tmp_path: Path, qapp_qt: Any
    ) -> None:
        from PySide6.QtWidgets import QPushButton

        from omnime.ui.pyside6.modal_config import ModalConfiguracoesQt

        chamadas: list[str] = []
        cfg_stub = _ConfigStubISP(chamadas, str(tmp_path))

        assert resolver_subcontrolador_isp(cfg_stub, "configuracao", ConfiguracaoControllerPort) is cfg_stub
        assert resolver_subcontrolador_isp(cfg_stub, "ferramentas", FerramentasControllerPort) is None
        assert resolver_subcontrolador_isp(cfg_stub, "atualizacao", AtualizacaoControllerPort) is None
        assert resolver_subcontrolador_isp(None, "configuracao", ConfiguracaoControllerPort) is None

        modal = ModalConfiguracoesQt(
            None,
            config_atual=cfg_stub.get_current_settings(),
            controller=cfg_stub,  # type: ignore[arg-type]
        )
        try:
            # Cliques em botoes de outras portas ISP nao podem disparar AttributeError
            modal.secao_qb.btn_qb_detectar.click()
            btn_ver = modal.findChild(QPushButton, "btn_verificar_atualizacoes")
            assert btn_ver is not None
            btn_ver.click()
            # Acoes da porta compativel continuam funcionando normalmente
            modal.btn_deduplicar_hardlinks.click()
            assert "hardlinks" in chamadas
        finally:
            modal.close()

    def test_concorrencia_sync_season_obsoleto_e_encerramento_monitor_player(
        self, tmp_path: Path
    ) -> None:
        ctrl, view, orq, _, _ = _montar_ambiente(tmp_path, assincrono=True)
        entrou_lenta = threading.Event()
        liberar_lenta = threading.Event()
        concluiu_rapida = threading.Event()

        def _sync_stub(
            season: str | None = None,
            year: int | None = None,
            usar_cache_se_disponivel: bool = False,
        ) -> list[SeasonCatalogEntry]:
            if season == "WINTER":
                entrou_lenta.set()
                liberar_lenta.wait(timeout=3.0)
                return [SeasonCatalogEntry(anilist_id=101, canonical_title="Antiga Winter")]
            return [SeasonCatalogEntry(anilist_id=202, canonical_title="Nova Spring")]

        orig_render = view.render_season_schedule

        def _render_spy(cards: Any) -> None:
            orig_render(cards)
            if any(c.anilist_id == 202 for c in cards):
                concluiu_rapida.set()

        orq.sincronizar_temporada = _sync_stub  # type: ignore[method-assign]
        view.render_season_schedule = _render_spy  # type: ignore[method-assign]
        try:
            ctrl.catalogo.sync_season(season="WINTER", year=2026)
            assert entrou_lenta.wait(timeout=2.0)

            ctrl.catalogo.sync_season(season="SPRING", year=2026)
            assert concluiu_rapida.wait(timeout=2.0)

            # Libera a resposta antiga: ela deve ser descartada por _sync_seq obsoleto
            liberar_lenta.set()
            orq_wait = threading.Event()
            ctrl._pool_io.submit(orq_wait.set).result(timeout=2.0)
            assert [c.anilist_id for c in view.season_cards] == [202]

            # Monitoramento assincrono do player encerra imediatamente ao chamar on_closing()
            video = tmp_path / "Biblioteca" / "ep01.mkv"
            video.write_bytes(b"mkv")
            orq.repo.salvar_obra(500, "Anime Async", SearchProfile())
            orq.repo.salvar_episodio(
                TrackedEpisode(
                    "500:ep01",
                    500,
                    1.0,
                    "2026-11-15T15:00:00Z",
                    status=EpisodeStatus.PRONTO_PARA_ASSISTIR,
                    processed_file_path=str(video),
                )
            )
            iniciou_play = threading.Event()
            orig_repro = orq.reproduzir_episodio

            def _repro_spy(ep_id: str, from_beginning: bool = False) -> bool:
                ok = orig_repro(ep_id, from_beginning=from_beginning)
                iniciou_play.set()
                return ok

            orq.reproduzir_episodio = _repro_spy  # type: ignore[method-assign]
            ctrl.episodios.play_episode("500:ep01")
            assert iniciou_play.wait(timeout=2.0)
        finally:
            ctrl.on_closing()
            assert ctrl._controlador_episodios._parar_monitor_evento.is_set() is True
            # Submissoes apos encerramento sao descartadas com seguranca
            ctrl.catalogo.agendar_download_capas(
                [SeasonCatalogEntry(anilist_id=901, canonical_title="Pos Close", cover_url="https://x/1.jpg")]
            )
            ctrl.catalogo.solicitar_traducao_sinopses([(901, "Text")], forcar=True)
            assert 901 not in ctrl._controlador_catalogo._capas_em_download
            assert 901 not in ctrl._controlador_catalogo._sinopses_em_traducao


