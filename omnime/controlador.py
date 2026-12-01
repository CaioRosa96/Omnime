"""Controlador MVC composto por subcontroladores ISP mediando View e OrquestradorOmnime."""
from __future__ import annotations

import os
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from .controlador_atualizacao import ControladorAtualizacao
from .controlador_catalogo import ControladorCatalogo
from .controlador_configuracao import ControladorConfiguracao
from .controlador_diagnostico import ControladorDiagnostico
from .controlador_episodios import ControladorEpisodios
from .controlador_eventos import DespachanteEventosUI
from .controlador_ferramentas import ControladorFerramentas
from .detector_ferramentas import DetectorFerramentas
from .events import AppEvent
from .logger import app_logger
from .orquestrador import OrquestradorOmnime
from .ports.config_store_port import ConfigStorePort
from .ports.system_launcher_port import SystemLauncherPort
from .ports.tool_installer_port import ToolInstallerPort
from .ports.updater_port import UpdaterPort
from .presentation.contracts import (
    AnimeSeasonCardDTO,
    AppConfigDTO,
    AtualizacaoControllerPort,
    BatchReconciliationResultDTO,
    CacheCleanupResultDTO,
    CatalogoControllerPort,
    CicloVidaControllerPort,
    ConfiguracaoControllerPort,
    DiagnosticoControllerPort,
    DiagnosticoSistemaDTO,
    EpisodiosControllerPort,
    FerramentasControllerPort,
    InterfaceGraficaPort,
    LibraryMigrationResultDTO,
    LibraryOptimizationResultDTO,
    ReleaseCandidateDTO,
    SearchProfileDTO,
    ToolActionResultDTO,
    UpdateInfoDTO,
    WatchedCleanupResultDTO,
)


class ControladorApp:
    """Compoe os 7 subcontroladores ISP e implementa ControladorViewPort para a View."""

    def __init__(
        self,
        view: InterfaceGraficaPort,
        orquestrador: OrquestradorOmnime | None = None,
        executor_assincrono: bool = True,
        caminho_env: str | None = None,
        config_store: ConfigStorePort | None = None,
        system_launcher: SystemLauncherPort | None = None,
        updater: UpdaterPort | None = None,
        instalador: ToolInstallerPort | None = None,
    ) -> None:
        self._view = view
        self._assincrono = executor_assincrono
        self._updater_explicito = updater is not None
        self._encerrando = False
        self._pool_io = ThreadPoolExecutor(max_workers=3, thread_name_prefix="OmnimeCtrl")
        self._pool_capas = ThreadPoolExecutor(max_workers=4, thread_name_prefix="OmnimeCapas")
        self._pool_sinopses = ThreadPoolExecutor(max_workers=2, thread_name_prefix="OmnimeSinopse")
        self._orquestrador = orquestrador if orquestrador is not None else self._criar_orquestrador(config_store)
        store_ativo = config_store or self._orquestrador.config_store
        self._caminho_env = caminho_env or os.path.join(store_ativo.obter_diretorio_projeto(), ".env")
        detector_ativo = DetectorFerramentas(store_ativo.obter_diretorio_execucao())
        launcher_ativo = system_launcher if system_launcher is not None else self._criar_launcher()
        instalador_ativo = (
            instalador
            if instalador is not None
            else self._criar_instalador(detector_ativo, store_ativo)
        )
        updater_ativo = updater if updater is not None else self._criar_updater(store_ativo)

        self._eventos = DespachanteEventosUI(
            orquestrador=self._orquestrador,
            view=self._view,
            log_ui=self._log_ui,
            esta_encerrando=lambda: self._encerrando,
        )
        self._orquestrador.definir_ouvinte_eventos(self._eventos.ao_receber_evento_tipado)

        self._controlador_ferramentas = ControladorFerramentas(
            executar_tarefa=self._executar_tarefa,
            detector=detector_ativo,
            instalador=instalador_ativo,
            log=self._log_ui,
            dispatch=self._view.dispatch,
        )
        self._controlador_config = ControladorConfiguracao(
            caminho_env=self._caminho_env,
            orquestrador=self._orquestrador,
            view=self._view,
            executar_tarefa=self._executar_tarefa,
            log_ui=self._log_ui,
            config_store=store_ativo,
            system_launcher=launcher_ativo,
            ao_ativar_traducao_sinopses=self._reemitir_grade_para_traducao,
            detector=detector_ativo,
            instalador=instalador_ativo,
        )
        self._controlador_catalogo = ControladorCatalogo(
            orquestrador=self._orquestrador,
            view=self._view,
            pool_capas=self._pool_capas,
            executar_tarefa=self._executar_tarefa,
            renderizar_watchlist_ui=self._eventos.renderizar_watchlist_ui,
            log_ui=self._log_ui,
            refresh_system_status=self.refresh_system_status,
            assincrono=self._assincrono,
            esta_encerrando=lambda: self._encerrando,
            pool_sinopses=self._pool_sinopses,
            get_settings=self.get_current_settings,
            garantir_qbittorrent_boot=self._controlador_config.garantir_qbittorrent_boot,
            abrir_pasta_obra_cb=self._controlador_config.abrir_pasta_obra,
            dispatch_ui=self._view.dispatch,
        )
        self._controlador_episodios = ControladorEpisodios(
            orquestrador=self._orquestrador,
            view=self._view,
            executar_tarefa=self._executar_tarefa,
            log_ui=self._log_ui,
            get_settings=self.get_current_settings,
            caminho_env=self._caminho_env,
            assincrono=self._assincrono,
            esta_encerrando=lambda: self._encerrando,
            config_store=store_ativo,
            open_episode_folder_cb=self._controlador_config.open_episode_folder,
            dispatch_ui=self._view.dispatch,
        )
        self._controlador_diagnostico = ControladorDiagnostico(
            orquestrador=self._orquestrador,
            view=self._view,
            executar_tarefa=self._executar_tarefa,
            log_ui=self._log_ui,
            config_store=store_ativo,
            system_launcher=launcher_ativo,
            sync_season=self.sync_season,
        )
        self._controlador_atualizacao = ControladorAtualizacao(
            updater=updater_ativo,
            config_store=store_ativo,
            view=self._view,
            executar_tarefa=self._executar_tarefa,
            log_ui=self._log_ui,
            ao_encerrar_app=self.on_closing,
            registrar_caminho_ferramenta=self.registrar_caminho_ferramenta,
            refresh_system_status=self.refresh_system_status,
            get_settings=self.get_current_settings,
            caminho_env=self._caminho_env,
        )
        self._view.set_controller(self)

    @staticmethod
    def _criar_orquestrador(config_store: ConfigStorePort | None) -> OrquestradorOmnime:
        from .bootstrap import criar_orquestrador

        return criar_orquestrador(config_store=config_store)

    @staticmethod
    def _criar_launcher() -> SystemLauncherPort:
        from .bootstrap import criar_sistema_launcher

        return criar_sistema_launcher()

    @staticmethod
    def _criar_instalador(
        detector: DetectorFerramentas, config_store: ConfigStorePort
    ) -> ToolInstallerPort:
        from .bootstrap import criar_instalador_ferramentas

        return criar_instalador_ferramentas(detector=detector, config_store=config_store)

    @staticmethod
    def _criar_updater(config_store: ConfigStorePort) -> UpdaterPort:
        from .bootstrap import criar_servico_atualizacao

        return criar_servico_atualizacao(config_store=config_store)

    @property
    def catalogo(self) -> CatalogoControllerPort:
        """Expoe o subcontrolador segregado de Catalogo e Watchlist."""
        return self._controlador_catalogo

    @property
    def episodios(self) -> EpisodiosControllerPort:
        """Expoe o subcontrolador segregado de Episodios e Reproducao."""
        return self._controlador_episodios

    @property
    def configuracao(self) -> ConfiguracaoControllerPort:
        """Expoe o subcontrolador segregado de Configuracoes e Integracoes."""
        return self._controlador_config

    @property
    def ferramentas(self) -> FerramentasControllerPort:
        """Expoe o subcontrolador segregado de Ferramentas Sidecar."""
        return self._controlador_ferramentas

    @property
    def diagnostico(self) -> DiagnosticoControllerPort:
        """Expoe o subcontrolador segregado de Diagnostico, Logs e Cache."""
        return self._controlador_diagnostico

    @property
    def ciclo_vida(self) -> CicloVidaControllerPort:
        """Expoe o contrato segregado de Ciclo de Vida e Scheduler."""
        return self

    @property
    def atualizacao(self) -> AtualizacaoControllerPort:
        """Expoe o subcontrolador segregado de Atualizacoes."""
        return self._controlador_atualizacao

    def _executar_tarefa(self, fn: Callable[[], None], contexto: str) -> None:
        def _runner() -> None:
            try:
                fn()
            except Exception as exc:
                app_logger.exception("Erro inesperado em %s", contexto)
                self._view.log(f"[ERRO] Falha em {contexto}: {exc}")

        if not self._assincrono:
            _runner()
        elif not self._encerrando:
            try:
                self._pool_io.submit(_runner)
            except RuntimeError:
                pass

    def _log_ui(self, msg: str) -> None:
        """Registra mensagem simultaneamente no arquivo de auditoria e no console da UI."""
        app_logger.info(msg)
        self._view.log(msg)

    def _renderizar_watchlist_ui(self) -> None:
        self._eventos.renderizar_watchlist_ui()

    def _reemitir_grade_para_traducao(self) -> None:
        cards = list(self._controlador_catalogo.season_cards_cache)
        if cards:
            self._view.render_season_schedule(cards)

    def _ao_receber_evento_tipado(self, evento: AppEvent) -> None:
        self._eventos.ao_receber_evento_tipado(evento)

    def _ao_receber_evento(self, evento: str, payload: Any) -> None:
        self._eventos.ao_receber_evento(evento, payload)

    @property
    def _season_cards_cache(self) -> list[AnimeSeasonCardDTO]:
        return self._controlador_catalogo.season_cards_cache

    @_season_cards_cache.setter
    def _season_cards_cache(self, val: list[AnimeSeasonCardDTO]) -> None:
        self._controlador_catalogo.season_cards_cache = val

    def _atualizar_flag_card(self, anilist_id: int, **alteracoes: Any) -> list[AnimeSeasonCardDTO]:
        return self._controlador_catalogo.atualizar_flag_card(anilist_id, **alteracoes)

    def _agendar_download_capas(self, itens: list[dict[str, Any]]) -> None:
        self._controlador_catalogo.agendar_download_capas(itens)

    def load_initial_data(self) -> None:
        """Carrega cache local de grade/watchlist imediatamente e sincroniza em background."""
        cfg = self.get_current_settings()
        self._view.set_dev_mode(cfg.dev_mode)
        self._view.apply_shortcuts(cfg.shortcuts)
        self._controlador_catalogo.load_initial_data()
        if self._assincrono or self._updater_explicito:
            self._controlador_atualizacao.verificar_automaticamente()

    def trigger_scheduler_cycle(self) -> None:
        """Executa manualmente um ciclo completo do pipeline e atualiza a Watchlist."""
        def _tarefa() -> None:
            self._view.update_progress(0, 1, "Executando ciclo do pipeline...")
            self._orquestrador.executar_ciclo_scheduler()
            self._eventos.renderizar_watchlist_ui()
            self.refresh_system_status()

        self._executar_tarefa(_tarefa, "ciclo do scheduler")

    def toggle_scheduler(self, enabled: bool) -> None:
        self._orquestrador.alternar_scheduler(enabled)
        self._log_ui(f"[INFO] Scheduler {'ativado' if enabled else 'pausado'}.")
        self._executar_tarefa(self.refresh_system_status, "alternar scheduler")

    def on_closing(self) -> None:
        """Encerra scheduler, monitoramento de player, pools em background, WAL e janela grafica."""
        self._encerrando = True
        self._controlador_episodios.encerrar()
        self._orquestrador.encerrar()
        self._pool_io.shutdown(wait=False, cancel_futures=True)
        self._pool_capas.shutdown(wait=False, cancel_futures=True)
        self._pool_sinopses.shutdown(wait=False, cancel_futures=True)
        self._view.close()

    def sync_season(
        self, season: str | None = None, year: int | None = None, forcar_rede: bool = True
    ) -> None:
        self._controlador_catalogo.sync_season(season, year, forcar_rede=forcar_rede)

    def add_to_watchlist(self, anilist_id: int, profile: SearchProfileDTO) -> None:
        self._controlador_catalogo.add_to_watchlist(anilist_id, profile)

    def update_search_profile(self, anilist_id: int, profile: SearchProfileDTO) -> None:
        self._controlador_catalogo.update_search_profile(anilist_id, profile)

    def remove_from_watchlist(self, anilist_id: int) -> None:
        self._controlador_catalogo.remove_from_watchlist(anilist_id)

    def buscar_animes_por_texto(
        self, query: str, ao_concluir: Callable[[list[AnimeSeasonCardDTO]], None] | None = None
    ) -> None:
        self._controlador_catalogo.buscar_animes_por_texto(query, ao_concluir)

    def reconciliar_batch_obra(
        self,
        anilist_id: int,
        ao_concluir: Callable[[BatchReconciliationResultDTO], None] | None = None,
    ) -> None:
        self._controlador_catalogo.reconciliar_batch_obra(anilist_id, ao_concluir)

    def solicitar_traducao_sinopses(
        self, itens: Sequence[tuple[int, str]], forcar: bool = False
    ) -> None:
        self._controlador_catalogo.solicitar_traducao_sinopses(itens, forcar=forcar)

    def limpar_assistidos_obra(
        self,
        anilist_id: int,
        ao_concluir: Callable[[WatchedCleanupResultDTO], None] | None = None,
    ) -> None:
        self._controlador_catalogo.limpar_assistidos_obra(anilist_id, ao_concluir)

    def abrir_pasta_obra(self, anilist_id: int) -> None:
        self._controlador_catalogo.abrir_pasta_obra(anilist_id)

    def trigger_episode_search(self, episode_id: str, forcar_futuro: bool = False) -> None:
        self._controlador_episodios.trigger_episode_search(episode_id, forcar_futuro=forcar_futuro)

    def resetar_erro_episodio(self, episode_id: str) -> None:
        self._controlador_episodios.resetar_erro_episodio(episode_id)

    def force_episode_translation(self, episode_id: str) -> None:
        self._controlador_episodios.force_episode_translation(episode_id)

    def play_episode(self, episode_id: str, from_beginning: bool = False) -> None:
        self._controlador_episodios.play_episode(episode_id, from_beginning=from_beginning)

    def toggle_episode_watched(self, episode_id: str, watched: bool) -> None:
        self._controlador_episodios.toggle_episode_watched(episode_id, watched)

    def concluir_episodio(
        self, episode_id: str, excluir_video: bool = False, sempre_excluir: bool = False
    ) -> None:
        self._controlador_episodios.concluir_episodio(
            episode_id, excluir_video=excluir_video, sempre_excluir=sempre_excluir
        )

    def open_episode_folder(self, episode_id: str) -> None:
        self._controlador_episodios.open_episode_folder(episode_id)

    def buscar_versao_pt(
        self,
        episode_id: str,
        ao_concluir: Callable[[ReleaseCandidateDTO | None, str | None], None] | None = None,
    ) -> None:
        self._controlador_episodios.buscar_versao_pt(episode_id, ao_concluir)

    def confirmar_substituicao_pt(self, episode_id: str, candidato: ReleaseCandidateDTO) -> None:
        self._controlador_episodios.confirmar_substituicao_pt(episode_id, candidato)

    def cancelar_substituicao_pt(self, episode_id: str) -> None:
        self._controlador_episodios.cancelar_substituicao_pt(episode_id)

    def save_settings(self, config: AppConfigDTO) -> None:
        self._controlador_config.save_settings(config)

    def get_current_settings(self) -> AppConfigDTO:
        return self._controlador_config.get_current_settings()

    def refresh_system_status(self) -> None:
        self._controlador_config.refresh_system_status()

    def testar_conexao_qbittorrent(
        self,
        url: str,
        usuario: str,
        senha: str,
        ao_concluir: Callable[[bool, str], None] | None = None,
    ) -> None:
        self._controlador_config.testar_conexao_qbittorrent(url, usuario, senha, ao_concluir=ao_concluir)

    def preparar_qbittorrent_gerenciado(
        self, ao_concluir: Callable[[bool, str], None] | None = None
    ) -> None:
        self._controlador_config.preparar_qbittorrent_gerenciado(ao_concluir=ao_concluir)

    def preparar_todos_servicos(
        self,
        ao_progredir: Callable[[float, str], None] | None = None,
        ao_concluir: Callable[[bool, str], None] | None = None,
    ) -> None:
        self._controlador_config.preparar_todos_servicos(
            ao_progredir=ao_progredir, ao_concluir=ao_concluir
        )

    def dispensar_onboarding(self) -> None:
        self._controlador_config.dispensar_onboarding()

    def salvar_tema(self, tema: str) -> None:
        self._controlador_config.salvar_tema(tema)

    def registrar_caminho_ferramenta(
        self, tipo: str, caminho: str, python_path: str | None = None
    ) -> None:
        self._controlador_config.registrar_caminho_ferramenta(tipo, caminho, python_path=python_path)

    def abrir_url_externa(self, url: str) -> None:
        self._controlador_config.abrir_url_externa(url)

    def otimizar_hardlinks_biblioteca(
        self, ao_concluir: Callable[[LibraryOptimizationResultDTO], None] | None = None
    ) -> None:
        self._controlador_config.otimizar_hardlinks_biblioteca(ao_concluir)

    def migrar_temp_downloads_legado(
        self, ao_concluir: Callable[[LibraryMigrationResultDTO], None] | None = None
    ) -> None:
        self._controlador_config.migrar_temp_downloads_legado(ao_concluir)

    def obter_animes_recolhidos(self) -> set[int]:
        return self._controlador_config.obter_animes_recolhidos()

    def salvar_animes_recolhidos(self, ids: Sequence[int]) -> None:
        self._controlador_config.salvar_animes_recolhidos(ids)

    def detectar_ferramenta(
        self, tipo: str, ao_concluir: Callable[[ToolActionResultDTO], None] | None = None
    ) -> None:
        self._controlador_ferramentas.detectar_ferramenta(tipo, ao_concluir)

    def obter_ferramenta(
        self,
        tipo: str,
        modo: str,
        ao_progredir: Callable[[float, str], None],
        ao_concluir: Callable[[ToolActionResultDTO], None],
    ) -> None:
        self._controlador_ferramentas.obter_ferramenta(tipo, modo, ao_progredir, ao_concluir)

    def open_logs_folder(self) -> None:
        self._controlador_diagnostico.open_logs_folder()

    def abrir_pasta_banco(self) -> None:
        self._controlador_diagnostico.abrir_pasta_banco()

    def abrir_pasta_cache(self) -> None:
        self._controlador_diagnostico.abrir_pasta_cache()

    def definir_nivel_log(self, nivel: str) -> None:
        self._controlador_diagnostico.definir_nivel_log(nivel)

    def obter_diagnostico_sistema(
        self, ao_concluir: Callable[[DiagnosticoSistemaDTO], None] | None = None
    ) -> None:
        self._controlador_diagnostico.obter_diagnostico_sistema(ao_concluir)

    def limpar_cache_temporada_e_capas(
        self, ao_concluir: Callable[[CacheCleanupResultDTO], None] | None = None
    ) -> None:
        self._controlador_diagnostico.limpar_cache_temporada_e_capas(ao_concluir)

    def verificar_atualizacoes(
        self,
        manual: bool = False,
        ao_concluir: Callable[[UpdateInfoDTO, UpdateInfoDTO | None], None] | None = None,
    ) -> None:
        self._controlador_atualizacao.verificar_atualizacoes(manual=manual, ao_concluir=ao_concluir)

    def aplicar_atualizacao_omnime(
        self,
        ao_progredir: Callable[[float, str], None] | None = None,
        ao_concluir: Callable[[bool, str], None] | None = None,
    ) -> None:
        self._controlador_atualizacao.aplicar_atualizacao_omnime(
            ao_progredir=ao_progredir, ao_concluir=ao_concluir
        )

    def atualizar_tradutor_bin(
        self,
        ao_progredir: Callable[[float, str], None] | None = None,
        ao_concluir: Callable[[ToolActionResultDTO], None] | None = None,
    ) -> None:
        self._controlador_atualizacao.atualizar_tradutor_bin(
            ao_progredir=ao_progredir, ao_concluir=ao_concluir
        )

    def ignorar_versao_atualizacao(self, versao: str) -> None:
        self._controlador_atualizacao.ignorar_versao_atualizacao(versao)
