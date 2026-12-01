"""Janela principal PySide6 implementando InterfaceGraficaPort (Humble View)."""
from __future__ import annotations

import sys
from collections.abc import Callable, Mapping
from typing import Any

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QCloseEvent, QFont
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QMainWindow,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ...presentation.contracts import (
    AnimeSeasonCardDTO,
    AppConfigDTO,
    AtualizacaoControllerPort,
    CatalogoControllerPort,
    CicloVidaControllerPort,
    ConfiguracaoControllerPort,
    ControladorViewPort,
    DiagnosticoControllerPort,
    EpisodeViewDTO,
    EpisodiosControllerPort,
    FerramentasControllerPort,
    LibraryMigrationResultDTO,
    SystemStatusDTO,
    TrackedAnimeDTO,
    UpdateInfoDTO,
    resolver_subcontrolador_isp,
)
from ...presentation.geometria import calcular_geometria_janela_principal
from ...presentation.onboarding_presenter import formatar_status_rodape_completo
from ...presentation.sidebar_counters import calcular_contadores_sidebar
from ...presentation.theme_tokens import TEMAS, resolver_chave_tema
from ...presentation.watchlist_state import atualizar_episodio_em_animes
from ...presentation.wizard_inicial_presenter import avaliar_wizard_inicial
from ...versao import InfoVersao
from .acoes_janela_qt import AcoesJanelaQtMixin
from .banner_atualizacao_qt import BannerAtualizacaoQt
from .banner_onboarding_qt import BannerOnboardingQt
from .carregador_capas_qt import encerrar_carregador_capas_qt
from .footer import FooterQt
from .gerenciador_modais import GerenciadorModaisQt
from .gestor_atalhos_qt import GestorAtalhosQt
from .grade_semanal import PainelGradeSemanalQt
from .header import HeaderQt
from .sidebar import SidebarQt
from .tema_qss import gerar_qss_tema
from .watchlist import PainelWatchlistQt
from .wizard_inicial_qt import WizardConfiguracaoInicialQt


class _PonteSinaisQt(QObject):
    """Transporta callbacks de threads secundarias para o loop principal Qt."""

    despachar = Signal(object)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.despachar.connect(self._executar_callback, Qt.ConnectionType.AutoConnection)

    def _executar_callback(self, callback: object) -> None:
        if callable(callback):
            callback()


class InterfaceGraficaQt(AcoesJanelaQtMixin, QMainWindow):
    """Janela desktop nativa em PySide6 cumprindo o contrato InterfaceGraficaPort."""

    def __init__(self, tema_inicial: str | None = "escuro") -> None:
        app_qt = QApplication.instance()
        if not isinstance(app_qt, QApplication):
            app_qt = QApplication(sys.argv[:1] or ["Omnime"])
        self._app_qt: QApplication = app_qt

        super().__init__()
        self.controller: ControladorViewPort | None = None
        self._catalogo_ctrl: CatalogoControllerPort | None = None
        self._episodios_ctrl: EpisodiosControllerPort | None = None
        self._config_ctrl: ConfiguracaoControllerPort | None = None
        self._ferramentas_ctrl: FerramentasControllerPort | None = None
        self._diagnostico_ctrl: DiagnosticoControllerPort | None = None
        self._ciclo_vida_ctrl: CicloVidaControllerPort | None = None
        self._atualizacao_ctrl: AtualizacaoControllerPort | None = None
        self.tema_ativo = resolver_chave_tema(tema_inicial or "escuro")
        self._cores_tema: Mapping[str, str | int] = TEMAS[self.tema_ativo]
        self._dev_mode = False
        self._fechada = False
        self._encerrando_janela = False
        self._aba_atual = "grade"
        self._watchlist_render_pendente = False
        self._watchlist_dados_cache: list[TrackedAnimeDTO] = []
        self._total_grade_cache = 0
        self._ultimo_status_sistema: SystemStatusDTO | None = None
        self._onboarding_dispensado = False
        self._wizard_estava_bloqueado = False
        self._wizard_concluido_sessao = False
        self._modais = GerenciadorModaisQt(self)
        self._ponte = _PonteSinaisQt(self)

        self.setWindowTitle(InfoVersao.titulo_janela())
        fonte_base = self._app_qt.font()
        if fonte_base.pointSize() <= 0:
            fonte_base.setPointSize(9)
            self._app_qt.setFont(fonte_base)
        self._aplicar_geometria_inicial()
        self._construir_widgets()
        self.alternar_tema(self.tema_ativo, persistir=False)

    @property
    def watchlist_cache(self) -> list[TrackedAnimeDTO]:
        """Snapshot em memoria da watchlist exibida na interface."""
        return self._watchlist_dados_cache

    @property
    def dev_mode(self) -> bool:
        """Indica se o Modo Desenvolvedor esta ativo na interface."""
        return self._dev_mode

    def _aplicar_geometria_inicial(self) -> None:
        tela = self._app_qt.primaryScreen()
        if tela is not None:
            disp = tela.availableGeometry()
            larg, alt, pos_x, pos_y, min_w, min_h = calcular_geometria_janela_principal(
                disp.width(), disp.height(), escala=1.0
            )
            self.setMinimumSize(min_w, min_h)
            self.resize(larg, alt)
            self.move(disp.x() + pos_x, disp.y() + pos_y)
        else:
            self.setMinimumSize(900, 540)
            self.resize(1180, 700)

    def _construir_widgets(self) -> None:
        raiz = QWidget(self)
        raiz.setObjectName("CentralRoot")
        layout_raiz = QVBoxLayout(raiz)
        layout_raiz.setContentsMargins(0, 0, 0, 0)
        layout_raiz.setSpacing(0)

        self.header = HeaderQt(
            raiz,
            on_open_theme=self._abrir_modal_temas,
            on_open_settings=self._abrir_modal_configuracoes,
            on_global_search=self._abrir_modal_busca_global,
        )
        layout_raiz.addWidget(self.header)

        corpo = QHBoxLayout()
        corpo.setContentsMargins(0, 0, 0, 0)
        corpo.setSpacing(0)

        self.sidebar = SidebarQt(
            raiz,
            on_select_tab=self._ao_selecionar_aba,
            on_toggle_scheduler=self._ao_alternar_scheduler,
            on_open_integrations=lambda: self._abrir_modal_configuracoes(aba_inicial=1),
        )
        corpo.addWidget(self.sidebar)

        self._stack_central = QStackedWidget(raiz)
        self.painel_grade = PainelGradeSemanalQt(
            self._stack_central,
            on_anime_action=self._abrir_modal_selecao_download,
            agendar_ui=self.dispatch,
            on_sync_season=self._ao_sincronizar_temporada,
            on_request_translate=self._ao_solicitar_traducao_sinopses,
        )
        self.painel_watchlist = PainelWatchlistQt(
            self._stack_central,
            on_edit_profile=self._abrir_modal_perfil_anime,
            on_remove_anime=self._ao_remover_anime,
            on_play=self._ao_reproduzir_episodio,
            on_toggle_watched=self._ao_alternar_assistido,
            on_open_conclusion_modal=self._abrir_modal_conclusao,
            on_force_translate=self._ao_forcar_retraducao,
            on_trigger_search=self._ao_buscar_episodio_agora,
            on_reset_error=self._ao_resetar_erro_episodio,
            on_open_folder=self._ao_abrir_pasta_episodio,
            on_search_pt=self._ao_buscar_versao_pt,
            on_confirm_pt=self._ao_confirmar_substituicao_pt,
            on_cancel_pt=self._ao_cancelar_substituicao_pt,
            on_reconcile_batch=self._ao_reconciliar_batch,
            on_change_collapsed_ids=self._ao_alterar_animes_recolhidos,
            on_open_anime_folder=self._ao_abrir_pasta_obra,
            on_clean_watched=self._ao_limpar_assistidos_obra,
            on_open_grade=lambda: self._ativar_aba_por_atalho("grade"),
        )
        self._stack_central.addWidget(self.painel_grade)
        self._stack_central.addWidget(self.painel_watchlist)

        area_central = QWidget(raiz)
        layout_centro = QVBoxLayout(area_central)
        layout_centro.setContentsMargins(0, 0, 0, 0)
        layout_centro.setSpacing(6)
        self.banner_onboarding = BannerOnboardingQt(
            area_central,
            on_prepare_all=self._ao_preparar_todos_servicos,
            on_open_integrations=lambda: self._abrir_modal_configuracoes(aba_inicial=1),
            on_dismiss=self._ao_dispensar_onboarding,
            on_install_mpchc=self._ao_instalar_mpchc_rapido,
        )
        layout_centro.addWidget(self.banner_onboarding)
        self.banner_atualizacao = BannerAtualizacaoQt(
            area_central,
            on_apply_update=self._ao_aplicar_atualizacao_omnime,
            on_open_release=self._ao_abrir_url_atualizacao,
            on_ignore_version=self._ao_ignorar_atualizacao,
        )
        layout_centro.addWidget(self.banner_atualizacao)
        layout_centro.addWidget(self._stack_central, 1)
        corpo.addWidget(area_central, 1)
        layout_raiz.addLayout(corpo, 1)

        self.footer = FooterQt(
            raiz,
            on_trigger_scheduler=self._ao_executar_ciclo_agora,
            on_open_logs_folder=self._ao_abrir_pasta_logs,
            on_open_dev_tools=self._abrir_modal_ferramentas_dev,
            on_change_log_level=self._ao_alterar_nivel_log,
            dev_mode=self._dev_mode,
        )
        layout_raiz.addWidget(self.footer)
        self._pagina_principal = raiz
        self.wizard_inicial = WizardConfiguracaoInicialQt(
            self,
            on_get_config=self._obter_config_wizard,
            on_save_config=self._ao_salvar_config_wizard,
            on_prepare_all=self._ao_preparar_todos_servicos,
            on_refresh_status=self._ao_atualizar_status_wizard,
            on_open_manual_integrations=lambda: self._abrir_modal_configuracoes(aba_inicial=1),
            on_finish_wizard=self._ao_concluir_wizard,
            on_obtain_tool=self._ao_obter_ferramenta_wizard,
            on_detect_tool=self._ao_detectar_ferramenta_wizard,
            on_prepare_qb=self._ao_preparar_qb_wizard,
        )
        self._stack_janela = QStackedWidget(self)
        self._stack_janela.addWidget(self._pagina_principal)
        self._stack_janela.addWidget(self.wizard_inicial)
        self._stack_janela.setCurrentWidget(self.wizard_inicial)
        self.setCentralWidget(self._stack_janela)
        self._gestor_atalhos = GestorAtalhosQt(
            self,
            acoes={
                "aba_grade": lambda: self._ativar_aba_por_atalho("grade"),
                "aba_watchlist": lambda: self._ativar_aba_por_atalho("watchlist"),
                "aba_em_andamento": lambda: self._ativar_aba_por_atalho("em_andamento"),
                "aba_downloads": lambda: self._ativar_aba_por_atalho("downloads"),
                "focar_filtro": self._atalho_focar_filtro,
                "busca_global": lambda: self._abrir_modal_busca_global(
                    self.header.obter_termo_busca()
                ),
                "sincronizar_temporada": self._atalho_sincronizar_temporada,
                "limpar_busca": self._atalho_limpar_busca,
                "executar_ciclo": self._ao_executar_ciclo_agora,
                "alternar_recolher_todos": self._atalho_alternar_recolher_todos,
                "abrir_configuracoes": self._abrir_modal_configuracoes,
                "abrir_temas": self._abrir_modal_temas,
                "alternar_logs": self._atalho_alternar_logs,
            },
        )

    @property
    def catalogo_controller(self) -> CatalogoControllerPort | None:
        return self._catalogo_ctrl

    @property
    def episodios_controller(self) -> EpisodiosControllerPort | None:
        return self._episodios_ctrl

    @property
    def config_controller(self) -> ConfiguracaoControllerPort | None:
        return self._config_ctrl

    @property
    def ferramentas_controller(self) -> FerramentasControllerPort | None:
        return self._ferramentas_ctrl

    @property
    def diagnostico_controller(self) -> DiagnosticoControllerPort | None:
        return self._diagnostico_ctrl

    @property
    def ciclo_vida_controller(self) -> CicloVidaControllerPort | None:
        return self._ciclo_vida_ctrl

    @property
    def atualizacao_controller(self) -> AtualizacaoControllerPort | None:
        return self._atualizacao_ctrl

    def set_controller(self, controller: ControladorViewPort) -> None:
        self.controller = controller
        self._catalogo_ctrl = resolver_subcontrolador_isp(
            controller, "catalogo", CatalogoControllerPort
        )
        self._episodios_ctrl = resolver_subcontrolador_isp(
            controller, "episodios", EpisodiosControllerPort
        )
        self._config_ctrl = resolver_subcontrolador_isp(
            controller, "configuracao", ConfiguracaoControllerPort
        )
        self._ferramentas_ctrl = resolver_subcontrolador_isp(
            controller, "ferramentas", FerramentasControllerPort
        )
        self._diagnostico_ctrl = resolver_subcontrolador_isp(
            controller, "diagnostico", DiagnosticoControllerPort
        )
        self._ciclo_vida_ctrl = resolver_subcontrolador_isp(
            controller, "ciclo_vida", CicloVidaControllerPort
        )
        self._atualizacao_ctrl = resolver_subcontrolador_isp(
            controller, "atualizacao", AtualizacaoControllerPort
        )
        if self._config_ctrl is not None:
            try:
                self.painel_watchlist.definir_animes_recolhidos(
                    self._config_ctrl.obter_animes_recolhidos()
                )
            except Exception:
                pass
            try:
                cfg_atual = self._config_ctrl.get_current_settings()
                self._onboarding_dispensado = bool(cfg_atual.onboarding_dispensado)
                self.wizard_inicial.preencher_config(cfg_atual)
            except Exception:
                pass

    def _obter_config_wizard(self) -> AppConfigDTO | None:
        if self._config_ctrl is None:
            return None
        return self._config_ctrl.get_current_settings()

    def _ao_salvar_config_wizard(self, cfg: AppConfigDTO) -> None:
        if self._config_ctrl is not None:
            self._config_ctrl.save_settings(cfg)

    def _ao_atualizar_status_wizard(self) -> None:
        if self._config_ctrl is not None:
            self._config_ctrl.refresh_system_status()

    def _ao_concluir_wizard(self) -> None:
        self._wizard_concluido_sessao = True
        self._wizard_estava_bloqueado = False
        self._stack_janela.setCurrentWidget(self._pagina_principal)
        if self._ciclo_vida_ctrl is not None:
            self._ciclo_vida_ctrl.toggle_scheduler(True)
        if self._total_grade_cache == 0 and self._catalogo_ctrl is not None:
            self._catalogo_ctrl.sync_season(forcar_rede=True)

    def _ao_obter_ferramenta_wizard(
        self, tipo: str, modo: str, ao_progredir: Any, ao_concluir: Any
    ) -> None:
        if self._ferramentas_ctrl is None:
            return

        def _ao_fim(res: Any) -> None:
            if getattr(res, "sucesso", False) and self._config_ctrl is not None:
                caminho = getattr(res, "caminho", "")
                py_path = getattr(res, "python_path", None)
                if caminho and tipo in ("mpchc", "tradutor", "qbittorrent"):
                    self._config_ctrl.registrar_caminho_ferramenta(tipo, caminho, python_path=py_path)
                else:
                    self._config_ctrl.refresh_system_status()
            if callable(ao_concluir):
                ao_concluir(res)

        self._ferramentas_ctrl.obter_ferramenta(tipo, modo, ao_progredir, _ao_fim)

    def _ao_detectar_ferramenta_wizard(self, tipo: str, ao_concluir: Any) -> None:
        if self._ferramentas_ctrl is None:
            return

        def _ao_fim(res: Any) -> None:
            if getattr(res, "sucesso", False) and self._config_ctrl is not None:
                caminho = getattr(res, "caminho", "")
                py_path = getattr(res, "python_path", None)
                if caminho and tipo in ("mpchc", "tradutor", "qbittorrent"):
                    self._config_ctrl.registrar_caminho_ferramenta(tipo, caminho, python_path=py_path)
                else:
                    self._config_ctrl.refresh_system_status()
            if callable(ao_concluir):
                ao_concluir(res)

        self._ferramentas_ctrl.detectar_ferramenta(tipo, _ao_fim)

    def _ao_preparar_qb_wizard(self, ao_concluir: Any) -> None:
        if self._config_ctrl is not None:
            self._config_ctrl.preparar_qbittorrent_gerenciado(ao_concluir=ao_concluir)

    def _atualizar_visibilidade_wizard(self, status: SystemStatusDTO) -> None:
        vm = avaliar_wizard_inicial(status)
        self.wizard_inicial.atualizar_status(status)
        if vm.bloqueado:
            self._wizard_estava_bloqueado = True
            self._wizard_concluido_sessao = False
            self._stack_janela.setCurrentWidget(self.wizard_inicial)
            return
        if self._wizard_estava_bloqueado and not self._wizard_concluido_sessao:
            self._stack_janela.setCurrentWidget(self.wizard_inicial)
            return
        self._stack_janela.setCurrentWidget(self._pagina_principal)

    def _ao_preparar_todos_servicos(self, ao_progredir: Any, ao_concluir: Any) -> None:
        if self._config_ctrl is not None:
            self._config_ctrl.preparar_todos_servicos(ao_progredir, ao_concluir)

    def _ao_dispensar_onboarding(self) -> None:
        self._onboarding_dispensado = True
        if self._config_ctrl is not None:
            self._config_ctrl.dispensar_onboarding()

    def _ao_instalar_mpchc_rapido(
        self, tipo: str, modo: str, ao_progredir: Any, ao_concluir: Any
    ) -> None:
        if self._ferramentas_ctrl is not None:
            def _ao_fim(res: Any) -> None:
                if (
                    getattr(res, "sucesso", False)
                    and getattr(res, "caminho", "")
                    and self._config_ctrl is not None
                ):
                    self._config_ctrl.registrar_caminho_ferramenta(tipo, res.caminho)
                if callable(ao_concluir):
                    ao_concluir(res)

            self._ferramentas_ctrl.obter_ferramenta(tipo, modo, ao_progredir, _ao_fim)

    def show_player_missing_prompt(self) -> None:
        """Exibe aviso inline não-bloqueante para instalar o MPC-HC em 1 clique."""
        self.dispatch(self.banner_onboarding.exibir_alerta_player_ausente)

    def _ao_aplicar_atualizacao_omnime(self, ao_progredir: Any, ao_concluir: Any) -> None:
        if self._atualizacao_ctrl is not None:
            self._atualizacao_ctrl.aplicar_atualizacao_omnime(ao_progredir, ao_concluir)

    def _ao_abrir_url_atualizacao(self, url: str) -> None:
        if self._config_ctrl is not None:
            self._config_ctrl.abrir_url_externa(url)

    def _ao_ignorar_atualizacao(self, versao: str) -> None:
        if self._atualizacao_ctrl is not None:
            self._atualizacao_ctrl.ignorar_versao_atualizacao(versao)

    def show_update_available(self, info: UpdateInfoDTO) -> None:
        """Exibe faixa discreta notificando nova versao disponivel de forma thread-safe."""
        self.dispatch(lambda: self.banner_atualizacao.exibir_atualizacao(info))

    def dispatch(self, callback: Callable[[], None]) -> None:
        if self._fechada:
            return
        try:
            self._ponte.despachar.emit(callback)
        except RuntimeError:
            pass

    def schedule(self, delay_ms: int, callback: Callable[[], None]) -> Any:
        if self._fechada:
            return None
        atraso = max(0, int(delay_ms))

        def _executar() -> None:
            if not self._fechada:
                callback()

        self.dispatch(lambda: QTimer.singleShot(atraso, _executar))
        return None

    def run(self) -> None:
        """Exibe a janela e inicia o loop de eventos Qt sem duplicar a carga inicial."""
        self.show()
        self._app_qt.exec()

    def close(self) -> None:  # type: ignore[override]
        self._fechada = True
        self._modais.fechar_todos()
        encerrar_carregador_capas_qt()
        super().close()

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._encerrando_janela or self._fechada:
            event.accept()
            return
        self._encerrando_janela = True
        try:
            if self._ciclo_vida_ctrl is not None:
                self._ciclo_vida_ctrl.on_closing()
            else:
                self.close()
        finally:
            self._encerrando_janela = False
        event.accept()

    def alternar_tema(self, nome_tema: str, persistir: bool = True) -> str:
        """Aplica folha QSS do tema selecionado e atualiza todos os paineis."""
        chave = resolver_chave_tema(nome_tema)
        qss, cores = gerar_qss_tema(chave)
        self.tema_ativo = chave
        self._cores_tema = cores
        self._app_qt.setFont(QFont(str(cores["fonte_ui"]), 9))
        self._app_qt.setStyleSheet(qss)
        self.header.aplicar_tema(cores)
        self.sidebar.aplicar_tema(cores)
        self.footer.aplicar_tema(cores)
        self.painel_grade.aplicar_tema(cores)
        self.painel_watchlist.aplicar_tema(cores)
        if persistir and self._config_ctrl is not None:
            self._config_ctrl.salvar_tema(chave)
        return chave

    def render_season_schedule(self, cards: list[AnimeSeasonCardDTO]) -> None:
        self.dispatch(lambda: self._aplicar_grade(list(cards)))

    def _aplicar_grade(self, cards: list[AnimeSeasonCardDTO]) -> None:
        self._total_grade_cache = len(cards)
        self.painel_grade.renderizar_grade(cards)
        self._atualizar_contadores_sidebar()

    def render_watchlist(self, animes: list[TrackedAnimeDTO]) -> None:
        self.dispatch(lambda: self._aplicar_watchlist(list(animes)))

    def _aplicar_watchlist(self, animes: list[TrackedAnimeDTO]) -> None:
        self._watchlist_dados_cache = animes
        self._atualizar_contadores_sidebar()
        self._modais.sincronizar_acompanhados({a.anilist_id for a in animes})
        if self._aba_atual == "grade":
            self._watchlist_render_pendente = True
            self.painel_watchlist.definir_dados_sem_renderizar(animes)
            return
        self._watchlist_render_pendente = False
        self.painel_watchlist.renderizar_watchlist(animes)

    def update_episode_card(self, episode: EpisodeViewDTO) -> None:
        self.dispatch(lambda: self._aplicar_atualizacao_episodio(episode))

    def _aplicar_atualizacao_episodio(self, episode: EpisodeViewDTO) -> None:
        atualizar_episodio_em_animes(self._watchlist_dados_cache, episode)
        if not self._watchlist_render_pendente:
            self.painel_watchlist.atualizar_episodio_card(episode)
        self._atualizar_contadores_sidebar()

    def update_cover_image(self, anilist_id: int, image_path: str) -> None:
        def _aplicar() -> None:
            self.painel_grade.atualizar_capa_card(anilist_id, image_path)
            self._modais.atualizar_capa(anilist_id, image_path)

        self.dispatch(_aplicar)

    def update_synopsis(self, anilist_id: int, synopsis_pt: str) -> None:
        """Propaga sinopse traduzida de forma thread-safe para grade e busca global."""
        def _aplicar() -> None:
            self.painel_grade.atualizar_sinopse_card(anilist_id, synopsis_pt)
            self._modais.atualizar_sinopse(anilist_id, synopsis_pt)

        self.dispatch(_aplicar)

    def apply_shortcuts(self, shortcuts: Mapping[str, str]) -> None:
        """Aplica mapeamento de atalhos personalizados ao vivo na janela principal."""
        copia = dict(shortcuts or {})

        def _aplicar() -> None:
            self._gestor_atalhos.aplicar_atalhos(copia)

        self.dispatch(_aplicar)

    def update_system_status(self, status: SystemStatusDTO) -> None:
        def _aplicar() -> None:
            self._ultimo_status_sistema = status
            self.sidebar.atualizar_status_sistema(status)
            self.banner_onboarding.atualizar_status(
                status, dispensado=self._onboarding_dispensado
            )
            self._atualizar_visibilidade_wizard(status)
            alerta_svc = formatar_status_rodape_completo(status)
            if alerta_svc and not self.footer.progressbar.isVisible():
                self.footer.set_status(alerta_svc)

        self.dispatch(_aplicar)

    def log(self, msg: str) -> None:
        self.dispatch(lambda: self.footer.escrever_log(msg))

    def update_progress(
        self, current: int, total: int, status_msg: str | None = None
    ) -> None:
        self.dispatch(lambda: self.footer.set_progresso(current, total, status_msg))

    def show_library_migration_notice(self, result: LibraryMigrationResultDTO) -> None:
        self.dispatch(lambda: self._exibir_aviso_migracao(result))

    def set_dev_mode(self, enabled: bool) -> None:
        def _aplicar() -> None:
            self._dev_mode = bool(enabled)
            self.footer.definir_modo_desenvolvedor(self._dev_mode)
            self.painel_grade.definir_modo_desenvolvedor(self._dev_mode)
            self.painel_watchlist.definir_modo_desenvolvedor(self._dev_mode)

        self.dispatch(_aplicar)

    def _atualizar_contadores_sidebar(self) -> None:
        c = calcular_contadores_sidebar(self._total_grade_cache, self._watchlist_dados_cache)
        self.sidebar.atualizar_contadores(
            c.total_grade, c.total_watchlist, c.downloads, c.em_andamento
        )
