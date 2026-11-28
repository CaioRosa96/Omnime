"""Controlador MVC mediando a InterfaceGrafica e o OrquestradorOmnime."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import os
from typing import Any, Callable, Optional, Sequence

from .contratos_ui import (
    AnimeSeasonCardDTO,
    AppConfigDTO,
    BatchReconciliationResultDTO,
    CacheCleanupResultDTO,
    DiagnosticoSistemaDTO,
    InterfaceGraficaPort,
    LibraryMigrationResultDTO,
    LibraryOptimizationResultDTO,
    ReleaseCandidateDTO,
    SearchProfileDTO,
    ToolActionResultDTO,
    UpdateInfoDTO,
    WatchedCleanupResultDTO,
)
from .controlador_atualizacao import ControladorAtualizacao
from .controlador_catalogo import ControladorCatalogo
from .controlador_configuracao import ControladorConfiguracao
from .controlador_episodios import ControladorEpisodios
from .controlador_ferramentas import ControladorFerramentas
from .detector_ferramentas import DetectorFerramentas
from .domain.enums import EpisodeStatus
from .events import (
    AppEvent,
    CicloConcluido,
    EpisodioAtualizado,
    LogEmitido,
    WatchlistAlterada,
    para_evento_tipado,
)
from .logger import app_logger
from .mapeadores_ui import (
    converter_episodio_para_dto,
    mapear_diagnostico_para_dto,
    montar_watchlist_dtos,
)
from .orquestrador import OrquestradorOmnime
from .ports.config_store_port import ConfigStorePort
from .ports.system_launcher_port import SystemLauncherPort
from .ports.updater_port import UpdaterPort
from .presentation.cycle_status_formatter import formatar_status_ciclo_ui


class ControladorApp:
    """Implementa ControladorViewPort conectando a View ao nucleo assincrono."""

    def __init__(
        self,
        view: InterfaceGraficaPort,
        orquestrador: Optional[OrquestradorOmnime] = None,
        executor_assincrono: bool = True,
        caminho_env: Optional[str] = None,
        config_store: Optional[ConfigStorePort] = None,
        system_launcher: Optional[SystemLauncherPort] = None,
        updater: Optional[UpdaterPort] = None,
    ) -> None:
        self._view = view
        self._assincrono = executor_assincrono
        self._updater_explicito = updater is not None
        self._encerrando = False
        self._pool_io = ThreadPoolExecutor(max_workers=3, thread_name_prefix="OmnimeCtrl")
        self._pool_capas = ThreadPoolExecutor(max_workers=4, thread_name_prefix="OmnimeCapas")
        self._pool_sinopses = ThreadPoolExecutor(max_workers=2, thread_name_prefix="OmnimeSinopse")
        if orquestrador is not None:
            self._orquestrador = orquestrador
        else:
            from .bootstrap import criar_orquestrador

            self._orquestrador = criar_orquestrador(config_store=config_store)
        self._orquestrador.definir_ouvinte_eventos(self._ao_receber_evento_tipado)
        store_ativo = config_store or self._orquestrador.config_store
        self._caminho_env = caminho_env or os.path.join(store_ativo.obter_diretorio_projeto(), ".env")
        self._controlador_ferramentas = ControladorFerramentas(
            executar_tarefa=self._executar_tarefa,
            detector=DetectorFerramentas(store_ativo.obter_diretorio_execucao()),
            log=self._log_ui,
        )
        self._controlador_config = ControladorConfiguracao(
            caminho_env=self._caminho_env,
            orquestrador=self._orquestrador,
            view=self._view,
            executar_tarefa=self._executar_tarefa,
            log_ui=self._log_ui,
            config_store=store_ativo,
            system_launcher=system_launcher,
            ao_ativar_traducao_sinopses=self._reemitir_grade_para_traducao,
        )
        self._controlador_catalogo = ControladorCatalogo(
            orquestrador=self._orquestrador,
            view=self._view,
            pool_capas=self._pool_capas,
            executar_tarefa=self._executar_tarefa,
            renderizar_watchlist_ui=self._renderizar_watchlist_ui,
            log_ui=self._log_ui,
            refresh_system_status=self.refresh_system_status,
            assincrono=self._assincrono,
            esta_encerrando=lambda: self._encerrando,
            pool_sinopses=self._pool_sinopses,
            get_settings=self.get_current_settings,
            garantir_qbittorrent_boot=self._controlador_config.garantir_qbittorrent_boot,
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
        )
        updater_ativo = updater
        if updater_ativo is None:
            from .bootstrap import criar_servico_atualizacao

            updater_ativo = criar_servico_atualizacao(config_store=store_ativo)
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
        obras, eps = self._orquestrador.obter_watchlist_dados()
        eps_baixando = [
            ep
            for lista in eps.values()
            for ep in lista
            if ep.torrent_hash and ep.status == EpisodeStatus.BAIXANDO
        ]
        progs = self._orquestrador.obter_progressos_download(eps_baixando) if eps_baixando else {}
        espaco = self._orquestrador.calcular_espaco_watchlist(eps)
        self._view.render_watchlist(
            montar_watchlist_dtos(
                obras,
                eps,
                progresso_por_episodio=progs,
                bytes_por_obra=espaco.bytes_por_obra,
                bytes_assistidos_por_obra=espaco.bytes_assistidos_por_obra,
                bytes_por_episodio=espaco.bytes_por_episodio,
            )
        )

    def _reemitir_grade_para_traducao(self) -> None:
        cards = list(self._controlador_catalogo.season_cards_cache)
        if cards:
            self._view.render_season_schedule(cards)

    def _ao_receber_evento_tipado(self, evento: AppEvent) -> None:
        if self._encerrando:
            return
        if isinstance(evento, LogEmitido):
            self._log_ui(f"[CORE] {evento.mensagem}")
        elif isinstance(evento, WatchlistAlterada):
            self._renderizar_watchlist_ui()
        elif isinstance(evento, EpisodioAtualizado):
            ep = evento.episodio
            prog = self._orquestrador.obter_progresso_download(ep)
            em_batch = self._orquestrador.episodio_esta_em_batch(ep)
            file_size_bytes = 0
            anime_disk_bytes: Optional[int] = None
            anime_watched_bytes: Optional[int] = None
            try:
                _, eps_map = self._orquestrador.obter_watchlist_dados()
                eps_obra = list(eps_map.get(ep.anilist_id) or ())
                if not any(item.episode_id == ep.episode_id for item in eps_obra):
                    eps_obra.append(ep)
                else:
                    eps_obra = [ep if item.episode_id == ep.episode_id else item for item in eps_obra]
                espaco = self._orquestrador.calcular_espaco_watchlist({ep.anilist_id: eps_obra})
                file_size_bytes = espaco.bytes_por_episodio.get(ep.episode_id, 0)
                anime_disk_bytes = espaco.bytes_por_obra.get(ep.anilist_id)
                anime_watched_bytes = espaco.bytes_assistidos_por_obra.get(ep.anilist_id)
            except Exception:
                pass
            self._view.update_episode_card(
                converter_episodio_para_dto(
                    ep,
                    download_progress=prog,
                    em_batch=em_batch,
                    file_size_bytes=file_size_bytes,
                    anime_disk_usage_bytes=anime_disk_bytes,
                    anime_watched_disk_usage_bytes=anime_watched_bytes,
                )
            )
        elif isinstance(evento, CicloConcluido):
            msg = formatar_status_ciclo_ui(
                int(evento.resumo.get("buscados", 0) or 0),
                int(evento.resumo.get("processados", 0) or 0),
            )
            app_logger.info("[CORE] %s", msg)
            self._view.update_progress(1, 1, msg)

    def _ao_receber_evento(self, evento: str, payload: Any) -> None:
        tipado = para_evento_tipado(evento, payload)
        if tipado is not None:
            self._ao_receber_evento_tipado(tipado)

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

    def sync_season(
        self, season: Optional[str] = None, year: Optional[int] = None, forcar_rede: bool = True
    ) -> None:
        self._controlador_catalogo.sync_season(season, year, forcar_rede=forcar_rede)

    def add_to_watchlist(self, anilist_id: int, profile: SearchProfileDTO) -> None:
        self._controlador_catalogo.add_to_watchlist(anilist_id, profile)

    def update_search_profile(self, anilist_id: int, profile: SearchProfileDTO) -> None:
        self._controlador_catalogo.update_search_profile(anilist_id, profile)

    def remove_from_watchlist(self, anilist_id: int) -> None:
        self._controlador_catalogo.remove_from_watchlist(anilist_id)

    def trigger_episode_search(self, episode_id: str, forcar_futuro: bool = False) -> None:
        self._controlador_episodios.trigger_episode_search(episode_id, forcar_futuro=forcar_futuro)

    def resetar_erro_episodio(self, episode_id: str) -> None:
        self._controlador_episodios.resetar_erro_episodio(episode_id)

    def force_episode_translation(self, episode_id: str) -> None:
        self._controlador_episodios.force_episode_translation(episode_id)

    def trigger_scheduler_cycle(self) -> None:
        """Executa manualmente um ciclo completo do pipeline e atualiza a Watchlist."""
        def _tarefa() -> None:
            self._view.update_progress(0, 1, "Executando ciclo do pipeline...")
            self._orquestrador.executar_ciclo_scheduler()
            self._renderizar_watchlist_ui()
            self.refresh_system_status()

        self._executar_tarefa(_tarefa, "ciclo do scheduler")

    def toggle_scheduler(self, enabled: bool) -> None:
        self._orquestrador.alternar_scheduler(enabled)
        self._log_ui(f"[INFO] Scheduler {'ativado' if enabled else 'pausado'}.")
        self._executar_tarefa(self.refresh_system_status, "alternar scheduler")

    def play_episode(self, episode_id: str, from_beginning: bool = False) -> None:
        self._controlador_episodios.play_episode(episode_id, from_beginning=from_beginning)

    def toggle_episode_watched(self, episode_id: str, watched: bool) -> None:
        self._controlador_episodios.toggle_episode_watched(episode_id, watched)

    def concluir_episodio(self, episode_id: str, excluir_video: bool = False, sempre_excluir: bool = False) -> None:
        self._controlador_episodios.concluir_episodio(episode_id, excluir_video=excluir_video, sempre_excluir=sempre_excluir)

    def buscar_versao_pt(
        self,
        episode_id: str,
        ao_concluir: Optional[Callable[[Optional[ReleaseCandidateDTO], Optional[str]], None]] = None,
    ) -> None:
        def _cb(candidato: Optional[ReleaseCandidateDTO], erro: Optional[str]) -> None:
            if callable(ao_concluir):
                def _entregar() -> None:
                    ao_concluir(candidato, erro)

                self._view.dispatch(_entregar)

        self._controlador_episodios.buscar_versao_pt(episode_id, _cb)

    def confirmar_substituicao_pt(self, episode_id: str, candidato: ReleaseCandidateDTO) -> None:
        self._controlador_episodios.confirmar_substituicao_pt(episode_id, candidato)

    def cancelar_substituicao_pt(self, episode_id: str) -> None:
        self._controlador_episodios.cancelar_substituicao_pt(episode_id)

    def buscar_animes_por_texto(
        self,
        query: str,
        ao_concluir: Optional[Callable[[list[AnimeSeasonCardDTO]], None]] = None,
    ) -> None:
        def _cb(cards: list[AnimeSeasonCardDTO]) -> None:
            if callable(ao_concluir):
                def _entregar() -> None:
                    ao_concluir(cards)

                self._view.dispatch(_entregar)

        self._controlador_catalogo.buscar_animes_por_texto(query, _cb)

    def reconciliar_batch_obra(
        self,
        anilist_id: int,
        ao_concluir: Optional[Callable[[BatchReconciliationResultDTO], None]] = None,
    ) -> None:
        """Dispara reconciliacao local de Batch da obra e entrega DTO na thread da UI."""
        def _cb(res: BatchReconciliationResultDTO) -> None:
            if callable(ao_concluir):
                def _entregar() -> None:
                    ao_concluir(res)

                self._view.dispatch(_entregar)

        self._controlador_catalogo.reconciliar_batch_obra(anilist_id, _cb)

    def solicitar_traducao_sinopses(
        self, itens: Sequence[tuple[int, str]], forcar: bool = False
    ) -> None:
        self._controlador_catalogo.solicitar_traducao_sinopses(itens, forcar=forcar)

    def limpar_assistidos_obra(
        self,
        anilist_id: int,
        ao_concluir: Optional[Callable[[WatchedCleanupResultDTO], None]] = None,
    ) -> None:
        def _cb(res: WatchedCleanupResultDTO) -> None:
            if callable(ao_concluir):
                def _entregar() -> None:
                    ao_concluir(res)

                self._view.dispatch(_entregar)

        self._controlador_catalogo.limpar_assistidos_obra(anilist_id, _cb)

    def abrir_pasta_obra(self, anilist_id: int) -> None:
        self._controlador_config.abrir_pasta_obra(anilist_id)

    def obter_animes_recolhidos(self) -> set[int]:
        return self._controlador_config.obter_animes_recolhidos()

    def salvar_animes_recolhidos(self, ids: Sequence[int]) -> None:
        self._controlador_config.salvar_animes_recolhidos(ids)

    def open_episode_folder(self, episode_id: str) -> None:
        self._controlador_config.open_episode_folder(episode_id)

    def open_logs_folder(self) -> None:
        self._controlador_config.open_logs_folder()

    def abrir_pasta_banco(self) -> None:
        self._controlador_config.abrir_pasta_banco()

    def abrir_pasta_cache(self) -> None:
        self._controlador_config.abrir_pasta_cache()

    def definir_nivel_log(self, nivel: str) -> None:
        self._controlador_config.definir_nivel_log(nivel)

    def salvar_tema(self, tema: str) -> None:
        self._controlador_config.salvar_tema(tema)

    def testar_conexao_qbittorrent(
        self,
        url: str,
        usuario: str,
        senha: str,
        ao_concluir: Optional[Callable[[bool, str], None]] = None,
    ) -> None:
        self._controlador_config.testar_conexao_qbittorrent(
            url, usuario, senha, ao_concluir=ao_concluir
        )

    def preparar_qbittorrent_gerenciado(
        self,
        ao_concluir: Optional[Callable[[bool, str], None]] = None,
    ) -> None:
        self._controlador_config.preparar_qbittorrent_gerenciado(ao_concluir=ao_concluir)

    def preparar_todos_servicos(
        self,
        ao_progredir: Optional[Callable[[float, str], None]] = None,
        ao_concluir: Optional[Callable[[bool, str], None]] = None,
    ) -> None:
        self._controlador_config.preparar_todos_servicos(
            ao_progredir=ao_progredir, ao_concluir=ao_concluir
        )

    def dispensar_onboarding(self) -> None:
        self._controlador_config.dispensar_onboarding()

    def registrar_caminho_ferramenta(
        self, tipo: str, caminho: str, python_path: Optional[str] = None
    ) -> None:
        self._controlador_config.registrar_caminho_ferramenta(tipo, caminho, python_path=python_path)

    def abrir_url_externa(self, url: str) -> None:
        self._controlador_config.abrir_url_externa(url)

    def obter_diagnostico_sistema(
        self, ao_concluir: Optional[Callable[[DiagnosticoSistemaDTO], None]] = None
    ) -> None:
        """Coleta diagnostico do sistema em background e entrega o resultado na UI thread."""
        def _tarefa() -> None:
            dados = self._orquestrador.obter_diagnostico_sistema()
            dto = mapear_diagnostico_para_dto(dados)
            if callable(ao_concluir):
                def _entregar() -> None:
                    ao_concluir(dto)

                self._view.dispatch(_entregar)

        self._executar_tarefa(_tarefa, "obter diagnostico do sistema")

    def limpar_cache_temporada_e_capas(
        self, ao_concluir: Optional[Callable[[CacheCleanupResultDTO], None]] = None
    ) -> None:
        """Limpa cache de temporada e capas em disco, notifica a UI e resincroniza a grade."""
        def _tarefa() -> None:
            resumo = self._orquestrador.limpar_cache_temporada_e_capas()
            resumo_dto = CacheCleanupResultDTO(
                capas_removidas=int(resumo.get("capas_removidas", 0)),
                cache_temporada_removido=int(resumo.get("cache_temporada_removido", 0)),
                sinopses_removidas=int(resumo.get("sinopses_removidas", 0)),
            )
            self._log_ui(
                "[DEV] Cache limpo: "
                f"{resumo_dto.capas_removidas} capa(s), "
                f"temporada={resumo_dto.cache_temporada_removido}, "
                f"sinopses={resumo_dto.sinopses_removidas}."
            )
            if callable(ao_concluir):
                def _entregar() -> None:
                    ao_concluir(resumo_dto)

                self._view.dispatch(_entregar)
            self.sync_season()

        self._executar_tarefa(_tarefa, "limpar cache de temporada e capas")

    def save_settings(self, config: AppConfigDTO) -> None:
        self._controlador_config.save_settings(config)

    def otimizar_hardlinks_biblioteca(
        self, ao_concluir: Optional[Callable[[LibraryOptimizationResultDTO], None]] = None
    ) -> None:
        self._controlador_config.otimizar_hardlinks_biblioteca(ao_concluir)

    def migrar_temp_downloads_legado(
        self, ao_concluir: Optional[Callable[[LibraryMigrationResultDTO], None]] = None
    ) -> None:
        self._controlador_config.migrar_temp_downloads_legado(ao_concluir)

    def get_current_settings(self) -> AppConfigDTO:
        return self._controlador_config.get_current_settings()

    def refresh_system_status(self) -> None:
        self._controlador_config.refresh_system_status()

    def detectar_ferramenta(
        self, tipo: str, ao_concluir: Optional[Callable[[ToolActionResultDTO], None]] = None
    ) -> None:
        """Executa auto-deteccao de ferramenta externa despachando o retorno na thread da UI."""
        def _ao_concluir(res: ToolActionResultDTO) -> None:
            if callable(ao_concluir):
                def _entregar() -> None:
                    ao_concluir(res)

                self._view.dispatch(_entregar)

        self._controlador_ferramentas.detectar(tipo, _ao_concluir)

    def obter_ferramenta(
        self,
        tipo: str,
        modo: str,
        ao_progredir: Callable[[float, str], None],
        ao_concluir: Callable[[ToolActionResultDTO], None],
    ) -> None:
        """Executa download ou instalacao de ferramenta despachando callbacks na thread da UI."""
        def _ao_progredir(fracao: float, msg: str) -> None:
            if callable(ao_progredir):
                def _entregar() -> None:
                    ao_progredir(fracao, msg)

                self._view.dispatch(_entregar)

        def _ao_concluir(res: ToolActionResultDTO) -> None:
            if callable(ao_concluir):
                def _entregar() -> None:
                    ao_concluir(res)

                self._view.dispatch(_entregar)

        self._controlador_ferramentas.obter(tipo, modo, _ao_progredir, _ao_concluir)

    def verificar_atualizacoes(
        self,
        manual: bool = False,
        ao_concluir: Optional[Callable[[UpdateInfoDTO, Optional[UpdateInfoDTO]], None]] = None,
    ) -> None:
        self._controlador_atualizacao.verificar_atualizacoes(
            manual=manual, ao_concluir=ao_concluir
        )

    def aplicar_atualizacao_omnime(
        self,
        ao_progredir: Optional[Callable[[float, str], None]] = None,
        ao_concluir: Optional[Callable[[bool, str], None]] = None,
    ) -> None:
        self._controlador_atualizacao.aplicar_atualizacao_omnime(
            ao_progredir=ao_progredir, ao_concluir=ao_concluir
        )

    def atualizar_tradutor_bin(
        self,
        ao_progredir: Optional[Callable[[float, str], None]] = None,
        ao_concluir: Optional[Callable[[ToolActionResultDTO], None]] = None,
    ) -> None:
        self._controlador_atualizacao.atualizar_tradutor_bin(
            ao_progredir=ao_progredir, ao_concluir=ao_concluir
        )

    def ignorar_versao_atualizacao(self, versao: str) -> None:
        self._controlador_atualizacao.ignorar_versao(versao)

    def on_closing(self) -> None:
        """Encerra scheduler, monitoramento de player, pools em background, WAL e janela grafica."""
        self._encerrando = True
        self._controlador_episodios.encerrar()
        self._orquestrador.encerrar()
        self._pool_io.shutdown(wait=False, cancel_futures=True)
        self._pool_capas.shutdown(wait=False, cancel_futures=True)
        self._pool_sinopses.shutdown(wait=False, cancel_futures=True)
        self._view.close()
