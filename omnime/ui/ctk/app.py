"""Camada View principal (InterfaceGrafica) orquestrando os paineis do Omnime."""
from __future__ import annotations

import queue
import threading
import time
from typing import Any, Callable, Mapping, Optional
import customtkinter as ctk

from ... import __version__
from ...contratos_ui import (
    AnimeSeasonCardDTO, ControladorViewPort, EpisodeViewDTO, LibraryMigrationResultDTO,
    SearchProfileDTO, SystemStatusDTO, TrackedAnimeDTO,
)
from ...presentation.geometria import calcular_geometria_janela_principal
from ...presentation.sidebar_counters import calcular_contadores_sidebar
from ..carregador_capas import encerrar_carregador_capas, obter_carregador_capas
from .footer import FooterView
from .gerenciador_modais import GerenciadorModais
from .grade_semanal import PainelGradeSemanalView
from .header import HeaderView
from .modal_aviso_migracao import ModalAvisoMigracao
from .sidebar import SidebarView
from .tema import CORES, TEMAS, definir_tema, inicializar_tema, obter_tema_ativo
from .watchlist import PainelWatchlistView

_INTERVALO_FILA_ATIVO_MS = 20
_INTERVALO_FILA_CONTINUACAO_MS = 10
_INTERVALO_FILA_OCIOSO_MS = 120
_TICKS_VAZIOS_PARA_OCIOSO = 5
_MAX_CALLBACKS_POR_TICK = 12
_ORCAMENTO_TICK_SEGUNDOS = 0.008


class InterfaceGrafica(ctk.CTk):
    """Janela principal desktop do Omnime implementando InterfaceGraficaPort."""

    def __init__(self, tema_inicial: Optional[str] = None) -> None:
        inicializar_tema(tema_inicial)
        super().__init__()
        self.title(f"Omnime - Gerenciador Autonomo de Animes v{__version__}")
        try:
            escala = float(self._get_window_scaling())
        except Exception:
            escala = 1.0
        try:
            largura_tela = int(self.winfo_screenwidth())
            altura_tela = int(self.winfo_screenheight())
        except Exception:
            largura_tela, altura_tela = 1280, 720
        w, h, x, y, min_w, min_h = calcular_geometria_janela_principal(largura_tela, altura_tela, escala)
        self.geometry(f"{w}x{h}+{x}+{y}")
        self.minsize(min_w, min_h)
        self.configure(fg_color=str(CORES["bg_janela"]))

        self._controller: Optional[ControladorViewPort] = None
        self._dev_mode = False
        self._aba_atual = "grade"
        self._total_grade = 0
        self._watchlist_cache: list[TrackedAnimeDTO] = []
        self._watchlist_render_pendente = False
        self._encerrado = False
        self._fila_ui: queue.SimpleQueue[Callable[[], None]] = queue.SimpleQueue()
        self._job_fila_ui: Optional[str] = None
        self._ticks_fila_vazios = 0
        self._intervalo_fila_atual_ms = _INTERVALO_FILA_ATIVO_MS
        self._modais = GerenciadorModais(self)
        self._montar_layout()
        self.protocol("WM_DELETE_WINDOW", self._ao_fechar)
        self._job_fila_ui = self.after(_INTERVALO_FILA_ATIVO_MS, self._drenar_fila_ui)

    def _ao_sincronizar_temporada(self, s: Optional[str], y: Optional[int]) -> None:
        if self._controller is not None:
            self._controller.sync_season(s, y)

    def _ao_disparar_scheduler(self) -> None:
        if self._controller is not None:
            self._controller.trigger_scheduler_cycle()

    def _ao_alterar_nivel_log(self, nivel: str) -> None:
        if self._controller is not None:
            self._controller.definir_nivel_log(nivel)

    def _ao_alternar_scheduler(self, enabled: bool) -> None:
        if self._controller is not None:
            self._controller.toggle_scheduler(enabled)

    def _ao_reproduzir_episodio(self, eid: str, from_beginning: bool) -> None:
        if self._controller is not None:
            self._controller.play_episode(eid, from_beginning)

    def _ao_alternar_assistido(self, eid: str, watched: bool) -> None:
        if self._controller is not None:
            self._controller.toggle_episode_watched(eid, watched)

    def _ao_abrir_pasta_episodio(self, eid: str) -> None:
        if self._controller is not None:
            self._controller.open_episode_folder(eid)

    def _ao_buscar_episodio(self, eid: str) -> None:
        if self._controller is not None:
            self._controller.trigger_episode_search(eid)

    def _ao_retraduzir_episodio(self, eid: str) -> None:
        if self._controller is not None:
            self._controller.force_episode_translation(eid)

    def _ao_forcar_busca_episodio(self, eid: str) -> None:
        if self._controller is not None:
            self._controller.trigger_episode_search(eid, forcar_futuro=True)

    def _ao_resetar_erro_episodio(self, eid: str) -> None:
        if self._controller is not None:
            self._controller.resetar_erro_episodio(eid)

    def _montar_layout(self) -> None:
        self.header = HeaderView(
            self,
            on_sync_season=self._ao_sincronizar_temporada,
            on_search_change=self._ao_filtrar_busca,
            on_open_theme=lambda: self._modais.abrir_seletor_temas(self.alternar_tema),
            on_open_settings=self._modais.abrir_configuracoes,
            on_global_search=self._modais.abrir_busca_global,
        )
        self.header.pack(side="top", fill="x")
        self.footer = FooterView(
            self,
            on_trigger_scheduler=self._ao_disparar_scheduler,
            on_open_logs_folder=self._modais.abrir_pasta_logs,
            on_open_dev_tools=self._modais.abrir_ferramentas_dev,
            on_change_log_level=self._ao_alterar_nivel_log,
            dev_mode=self._dev_mode,
        )
        self.footer.pack(side="bottom", fill="x")

        corpo = ctk.CTkFrame(self, fg_color="transparent", corner_radius=0)
        corpo.pack(side="top", fill="both", expand=True)
        self.sidebar = SidebarView(
            corpo, on_select_tab=self._ao_selecionar_aba,
            on_toggle_scheduler=self._ao_alternar_scheduler,
        )
        self.sidebar.pack(side="left", fill="y")

        self.container_conteudo = ctk.CTkFrame(corpo, fg_color=str(CORES["bg_janela"]), corner_radius=0)
        self.container_conteudo.pack(side="left", fill="both", expand=True)
        self.painel_grade = PainelGradeSemanalView(
            self.container_conteudo,
            on_anime_action=self._modais.abrir_modal_anime_grade,
            agendar_ui=self._agendar_ui,
        )
        self.painel_watchlist = PainelWatchlistView(
            self.container_conteudo,
            on_edit_profile=lambda a: self._modais.abrir_modal_perfil(a.anilist_id, a.canonical_title, a.profile, True),
            on_remove_anime=self._modais.confirmar_remocao,
            on_play_episode=self._ao_reproduzir_episodio,
            on_toggle_watched=self._ao_alternar_assistido,
            on_open_folder=self._ao_abrir_pasta_episodio,
            on_search_episode=self._ao_buscar_episodio,
            on_concluir_episodio=self._modais.ao_concluir_episodio,
            on_retranslate_episode=self._ao_retraduzir_episodio,
            on_force_search_episode=self._ao_forcar_busca_episodio,
            on_reset_error_episode=self._ao_resetar_erro_episodio,
        )
        self.painel_grade.pack(fill="both", expand=True)

    @property
    def controller(self) -> Optional[ControladorViewPort]:
        """Retorna o controlador atualmente associado a janela."""
        return self._controller

    def obter_perfil_watchlist(self, anilist_id: int) -> SearchProfileDTO:
        """Retorna o perfil salvo de um anime na Watchlist ou o perfil padrao."""
        return next(
            (a.profile for a in self._watchlist_cache if a.anilist_id == anilist_id),
            SearchProfileDTO(),
        )

    def limpar_cache_visual(self) -> None:
        """Limpa o cache em memoria de miniaturas e imagens carregadas."""
        obter_carregador_capas().limpar_caches()

    def obter_estatisticas_cache_visual(self) -> dict[str, int]:
        """Retorna metricas de ocupacao do cache visual de capas."""
        return obter_carregador_capas().obter_estatisticas_cache()

    def set_controller(self, controller: ControladorViewPort) -> None:
        """Injeta a referencia ao ControladorApp mediador."""
        self._controller = controller
        if hasattr(self.painel_watchlist, "definir_controller"):
            self.painel_watchlist.definir_controller(controller)

    def _ao_selecionar_aba(self, aba: str) -> None:
        if aba == self._aba_atual and (aba == "grade" or not self._watchlist_render_pendente):
            return
        self._aba_atual = aba
        if aba == "grade":
            if self.painel_watchlist.cancelar_render_pendente():
                self._watchlist_render_pendente = True
            self.painel_watchlist.pack_forget()
            self.painel_grade.pack(fill="both", expand=True)
            return
        mapa = {"watchlist": "todos", "em_andamento": "em_andamento", "downloads": "downloads"}
        self.painel_grade.pack_forget()
        modo = mapa.get(aba, "todos")
        if self._watchlist_render_pendente:
            self._watchlist_render_pendente = False
            self.painel_watchlist.definir_modo_filtro(modo, reconstruir=False)
            self.painel_watchlist.renderizar_watchlist(self._watchlist_cache)
        else:
            self.painel_watchlist.definir_modo_filtro(modo)
        self.painel_watchlist.pack(fill="both", expand=True)

    def _ao_filtrar_busca(self, termo: str) -> None:
        self.painel_grade.filtrar_por_texto(termo)
        na_grade = self._aba_atual == "grade"
        self.painel_watchlist.filtrar_por_texto(termo, reconstruir=not na_grade)
        if na_grade:
            self._watchlist_render_pendente = True

    def alternar_tema(self, nome_tema: Optional[str] = None, persistir: bool = True) -> str:
        """Alterna para o tema especificado ou cicla entre os temas disponiveis."""
        chaves = list(TEMAS.keys())
        if nome_tema and nome_tema in TEMAS:
            proximo = nome_tema
        else:
            atual = obter_tema_ativo()
            proximo = chaves[(chaves.index(atual) + 1) % len(chaves)] if atual in chaves else chaves[0]

        novas_cores = definir_tema(proximo)
        if persistir and self._controller is not None:
            self._controller.salvar_tema(proximo)
        self.configure(fg_color=str(novas_cores["bg_janela"]))
        self.container_conteudo.configure(fg_color=str(novas_cores["bg_janela"]))
        for componente in (self.header, self.sidebar, self.painel_grade, self.painel_watchlist, self.footer):
            componente.aplicar_tema(novas_cores)
        self.header.set_status(f"Tema: {novas_cores['nome']}")
        self.footer.escrever_log(f"[UI] Tema alterado para: {novas_cores['nome']}")
        self.update_idletasks()
        return proximo

    def _atualizar_contadores_sidebar(self) -> None:
        contadores = calcular_contadores_sidebar(self._total_grade, self._watchlist_cache)
        self.sidebar.atualizar_contadores(
            contadores.total_grade,
            contadores.total_watchlist,
            contadores.downloads,
            contadores.em_andamento,
        )

    def _agendar_ui(self, callback: Callable[[], None]) -> None:
        """Agenda callback de forma segura sem acessar Tcl/Tk fora da thread principal."""
        if self._encerrado:
            return
        if threading.current_thread() is threading.main_thread():
            try:
                self.after(0, callback)
            except Exception:
                pass
        else:
            self._fila_ui.put(callback)

    def _drenar_fila_ui(self) -> None:
        self._job_fila_ui = None
        if self._encerrado:
            return
        inicio = time.monotonic()
        processados = 0
        while processados < _MAX_CALLBACKS_POR_TICK and (
            processados == 0 or (time.monotonic() - inicio) < _ORCAMENTO_TICK_SEGUNDOS
        ):
            try:
                cb = self._fila_ui.get_nowait()
            except queue.Empty:
                break
            processados += 1
            try:
                cb()
            except Exception:
                pass

        if not self._fila_ui.empty():
            self._ticks_fila_vazios = 0
            proximo_ms = _INTERVALO_FILA_CONTINUACAO_MS
        elif processados > 0:
            self._ticks_fila_vazios = 0
            proximo_ms = _INTERVALO_FILA_ATIVO_MS
        else:
            self._ticks_fila_vazios += 1
            proximo_ms = (
                _INTERVALO_FILA_OCIOSO_MS
                if self._ticks_fila_vazios >= _TICKS_VAZIOS_PARA_OCIOSO
                else _INTERVALO_FILA_ATIVO_MS
            )

        self._intervalo_fila_atual_ms = proximo_ms
        if not self._encerrado:
            try:
                self._job_fila_ui = self.after(proximo_ms, self._drenar_fila_ui)
            except Exception:
                self._job_fila_ui = None

    def dispatch(self, callback: Callable[[], None]) -> None:
        """Agenda a execucao imediata de um callback na thread principal da UI."""
        self._agendar_ui(callback)

    def schedule(self, delay_ms: int, callback: Callable[[], None]) -> Any:
        """Agenda a execucao futura de um callback na thread principal apos delay_ms."""
        if self._encerrado:
            return None
        if threading.current_thread() is not threading.main_thread():
            if delay_ms <= 0:
                self._agendar_ui(callback)
            else:
                self._fila_ui.put(lambda: self.schedule(delay_ms, callback))
            return None
        try:
            return self.after(delay_ms, callback)
        except Exception:
            return None

    def run(self) -> None:
        """Inicia o loop principal de eventos da interface grafica."""
        self.mainloop()

    def close(self) -> None:
        """Fecha e libera recursos da janela principal conforme InterfaceGraficaPort."""
        self._encerrado = True
        try:
            self.destroy()
        except Exception:
            pass

    def render_season_schedule(self, cards: list[AnimeSeasonCardDTO]) -> None:
        """Agenda de forma thread-safe a renderizacao da Grade Semanal."""
        def _aplicar() -> None:
            self._total_grade = len(cards)
            self.painel_grade.renderizar_grade(cards)
            self._atualizar_contadores_sidebar()

        self._agendar_ui(_aplicar)

    def render_watchlist(self, animes: list[TrackedAnimeDTO]) -> None:
        """Agenda de forma thread-safe a renderizacao (preguicosa na aba grade) da Watchlist."""
        def _aplicar() -> None:
            self._watchlist_cache = list(animes)
            if self._aba_atual == "grade":
                self._watchlist_render_pendente = True
                self.painel_watchlist.definir_dados_sem_renderizar(animes)
            else:
                self._watchlist_render_pendente = False
                self.painel_watchlist.renderizar_watchlist(animes)
            self._atualizar_contadores_sidebar()

        self._agendar_ui(_aplicar)

    def update_episode_card(self, episode: EpisodeViewDTO) -> None:
        """Agenda de forma thread-safe a atualizacao de um card de episodio especifico."""
        def _aplicar() -> None:
            self.painel_watchlist.atualizar_card_episodio(episode)
            self._watchlist_cache = self.painel_watchlist.obter_animes()
            self._atualizar_contadores_sidebar()

        self._agendar_ui(_aplicar)

    def update_cover_image(self, anilist_id: int, image_path: str) -> None:
        """Agenda de forma thread-safe a atualizacao da capa de um anime."""
        self._agendar_ui(lambda: self.painel_grade.atualizar_capa_card(anilist_id, image_path))

    def update_synopsis(self, anilist_id: int, synopsis_pt: str) -> None:
        """Compatibilidade de contrato InterfaceGraficaPort no backend legado CTk."""
        _ = (anilist_id, synopsis_pt)

    def apply_shortcuts(self, shortcuts: Mapping[str, str]) -> None:
        """Compatibilidade de contrato InterfaceGraficaPort no backend legado CTk."""
        _ = shortcuts

    def update_system_status(self, status: SystemStatusDTO) -> None:
        """Agenda de forma thread-safe a atualizacao dos badges das integracoes."""
        self._agendar_ui(lambda: self.sidebar.atualizar_status_sistema(status))

    def log(self, msg: str) -> None:
        """Agenda de forma thread-safe o envio de linha ao console do rodape."""
        self._agendar_ui(lambda: self.footer.escrever_log(msg))

    def update_progress(self, current: int, total: int, status_msg: Optional[str] = None) -> None:
        """Agenda de forma thread-safe a atualizacao da barra de progresso global."""
        self._agendar_ui(lambda: self.footer.set_progresso(current, total, status_msg))

    def show_library_migration_notice(self, result: LibraryMigrationResultDTO) -> None:
        """Agenda de forma thread-safe a exibicao do modal de aviso de migracao da Biblioteca."""
        def _exibir() -> None:
            ModalAvisoMigracao(self, result)

        self._agendar_ui(_exibir)

    def _aplicar_dev_mode(self, ativo: bool) -> None:
        self._dev_mode = bool(ativo)
        self.footer.definir_modo_desenvolvedor(self._dev_mode)
        self.painel_grade.definir_modo_desenvolvedor(self._dev_mode)
        self.painel_watchlist.definir_modo_desenvolvedor(self._dev_mode)

    def set_dev_mode(self, enabled: bool) -> None:
        """Ativa ou desativa dinamicamente os recursos visuais do Modo Desenvolvedor."""
        ativo = bool(enabled)
        self._agendar_ui(lambda: self._aplicar_dev_mode(ativo))

    def destroy(self) -> None:
        """Marca encerramento, cancela loop de fila UI, encerra pool de capas e destroi a janela."""
        self._encerrado = True
        if self._job_fila_ui is not None:
            try:
                self.after_cancel(self._job_fila_ui)
            except Exception:
                pass
            self._job_fila_ui = None
        if hasattr(self, "painel_watchlist"):
            self.painel_watchlist.cancelar_render_pendente()
        encerrar_carregador_capas()
        super().destroy()

    def _ao_fechar(self) -> None:
        self._encerrado = True
        if self._controller is not None:
            self._controller.on_closing()
        else:
            self.destroy()
