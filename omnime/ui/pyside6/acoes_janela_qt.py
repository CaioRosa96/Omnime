"""Mixin de callbacks de acoes, atalhos e modais da janela principal PySide6."""
from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from ...presentation.contracts import (
    AnimeSeasonCardDTO,
    BatchReconciliationResultDTO,
    CatalogoControllerPort,
    CicloVidaControllerPort,
    ConfiguracaoControllerPort,
    DiagnosticoControllerPort,
    EpisodeViewDTO,
    EpisodiosControllerPort,
    LibraryMigrationResultDTO,
    ReleaseCandidateDTO,
    TrackedAnimeDTO,
    WatchedCleanupResultDTO,
)

if TYPE_CHECKING:
    from .footer import FooterQt
    from .gerenciador_modais import GerenciadorModaisQt
    from .grade_semanal import PainelGradeSemanalQt
    from .sidebar import SidebarQt
    from .watchlist import PainelWatchlistQt

_MAPA_ABA_WATCHLIST = {
    "watchlist": "todos",
    "em_andamento": "em_andamento",
    "downloads": "downloads",
}


class AcoesJanelaQtMixin:
    """Encapsula delegacao de acoes de UI e atalhos para subcontroladores ISP."""

    _catalogo_ctrl: CatalogoControllerPort | None
    _episodios_ctrl: EpisodiosControllerPort | None
    _config_ctrl: ConfiguracaoControllerPort | None
    _diagnostico_ctrl: DiagnosticoControllerPort | None
    _ciclo_vida_ctrl: CicloVidaControllerPort | None
    sidebar: "SidebarQt"
    footer: "FooterQt"
    painel_grade: "PainelGradeSemanalQt"
    painel_watchlist: "PainelWatchlistQt"
    _modais: "GerenciadorModaisQt"
    _aba_atual: str
    _dev_mode: bool
    _watchlist_render_pendente: bool
    _watchlist_dados_cache: list[TrackedAnimeDTO]

    def _ao_selecionar_aba(self, aba: str) -> None:
        self._aba_atual = aba
        if aba == "grade":
            self._stack_central.setCurrentWidget(self.painel_grade)  # type: ignore[attr-defined]
            return
        modo = _MAPA_ABA_WATCHLIST.get(aba, "todos")
        self.painel_watchlist.definir_modo_filtro(modo, reconstruir=False)
        self._stack_central.setCurrentWidget(self.painel_watchlist)  # type: ignore[attr-defined]
        self._watchlist_render_pendente = False
        self.painel_watchlist.renderizar_watchlist(self._watchlist_dados_cache)

    def _ao_sincronizar_temporada(
        self, season: str, year: int, forcar_rede: bool = True
    ) -> None:
        if self._catalogo_ctrl is not None:
            self._catalogo_ctrl.sync_season(season, year, forcar_rede=forcar_rede)

    def _ao_solicitar_traducao_sinopses(
        self, itens: list[tuple[int, str]], forcar: bool = False
    ) -> None:
        if self._catalogo_ctrl is not None:
            self._catalogo_ctrl.solicitar_traducao_sinopses(itens, forcar=forcar)

    def _ao_alterar_animes_recolhidos(self, ids: set[int]) -> None:
        if self._config_ctrl is not None:
            self._config_ctrl.salvar_animes_recolhidos(sorted(ids))

    def _ao_abrir_pasta_obra(self, anilist_id: int) -> None:
        if self._catalogo_ctrl is not None:
            self._catalogo_ctrl.abrir_pasta_obra(anilist_id)

    def _ao_limpar_assistidos_obra(
        self, anilist_id: int, ao_concluir: Callable[[WatchedCleanupResultDTO], None]
    ) -> None:
        if self._catalogo_ctrl is not None:
            self._catalogo_ctrl.limpar_assistidos_obra(anilist_id, ao_concluir)

    def _ativar_aba_por_atalho(self, aba: str) -> None:
        self.sidebar.selecionar_aba(aba)
        self._ao_selecionar_aba(aba)

    def _atalho_focar_filtro(self) -> None:
        if self._aba_atual == "grade":
            self.painel_grade.focar_filtro()
        else:
            self.painel_watchlist.focar_filtro()

    def _atalho_sincronizar_temporada(self) -> None:
        season, year = self.painel_grade.obter_temporada_selecionada()
        self._ao_sincronizar_temporada(season, year, True)

    def _atalho_limpar_busca(self) -> None:
        if self._aba_atual == "grade":
            self.painel_grade.limpar_filtro()
        else:
            self.painel_watchlist.limpar_filtro()

    def _atalho_alternar_recolher_todos(self) -> None:
        if self._aba_atual != "grade":
            self.painel_watchlist.alternar_recolher_todos()

    def _atalho_alternar_logs(self) -> None:
        if self._dev_mode:
            self.footer.toggle_logs()

    def _ao_alternar_scheduler(self, enabled: bool) -> None:
        if self._ciclo_vida_ctrl is not None:
            self._ciclo_vida_ctrl.toggle_scheduler(enabled)

    def _ao_executar_ciclo_agora(self) -> None:
        if self._ciclo_vida_ctrl is not None:
            self._ciclo_vida_ctrl.trigger_scheduler_cycle()

    def _ao_abrir_pasta_logs(self) -> None:
        if self._diagnostico_ctrl is not None:
            self._diagnostico_ctrl.open_logs_folder()

    def _ao_alterar_nivel_log(self, nivel: str) -> None:
        if self._diagnostico_ctrl is not None:
            self._diagnostico_ctrl.definir_nivel_log(nivel)

    def _ao_remover_anime(self, anime: TrackedAnimeDTO) -> None:
        if self._catalogo_ctrl is not None:
            self._catalogo_ctrl.remove_from_watchlist(anime.anilist_id)

    def _ao_reproduzir_episodio(self, ep_id: str, from_beginning: bool) -> None:
        if self._episodios_ctrl is not None:
            self._episodios_ctrl.play_episode(ep_id, from_beginning=from_beginning)

    def _ao_alternar_assistido(self, ep_id: str, watched: bool) -> None:
        if self._episodios_ctrl is not None:
            self._episodios_ctrl.toggle_episode_watched(ep_id, watched)

    def _ao_forcar_retraducao(self, ep_id: str) -> None:
        if self._episodios_ctrl is not None:
            self._episodios_ctrl.force_episode_translation(ep_id)

    def _ao_buscar_episodio_agora(self, ep_id: str, forcar_futuro: bool) -> None:
        if self._episodios_ctrl is not None:
            self._episodios_ctrl.trigger_episode_search(ep_id, forcar_futuro=forcar_futuro)

    def _ao_resetar_erro_episodio(self, ep_id: str) -> None:
        if self._episodios_ctrl is not None:
            self._episodios_ctrl.resetar_erro_episodio(ep_id)

    def _ao_abrir_pasta_episodio(self, ep_id: str) -> None:
        if self._episodios_ctrl is not None:
            self._episodios_ctrl.open_episode_folder(ep_id)

    def _ao_buscar_versao_pt(
        self,
        ep_id: str,
        ao_concluir: Callable[[ReleaseCandidateDTO | None, str | None], None],
    ) -> None:
        if self._episodios_ctrl is not None:
            self._episodios_ctrl.buscar_versao_pt(ep_id, ao_concluir)

    def _ao_confirmar_substituicao_pt(self, ep_id: str, cand: ReleaseCandidateDTO) -> None:
        if self._episodios_ctrl is not None:
            self._episodios_ctrl.confirmar_substituicao_pt(ep_id, cand)

    def _ao_cancelar_substituicao_pt(self, ep_id: str) -> None:
        if self._episodios_ctrl is not None:
            self._episodios_ctrl.cancelar_substituicao_pt(ep_id)

    def _ao_reconciliar_batch(
        self, aid: int, ao_concluir: Callable[[BatchReconciliationResultDTO], None]
    ) -> None:
        if self._catalogo_ctrl is not None:
            self._catalogo_ctrl.reconciliar_batch_obra(aid, ao_concluir)

    def _abrir_modal_selecao_download(self, anime: AnimeSeasonCardDTO) -> None:
        if self._modais is not None:
            self._modais.abrir_selecao_download(anime)

    def _abrir_modal_perfil_anime(self, anime: TrackedAnimeDTO) -> None:
        if self._modais is not None:
            self._modais.abrir_perfil_anime(anime)

    def _abrir_modal_conclusao(self, episode: EpisodeViewDTO) -> None:
        if self._modais is not None:
            self._modais.abrir_confirmacao_conclusao(episode)

    def _abrir_modal_busca_global(self, termo: str) -> None:
        if self._modais is not None:
            self._modais.abrir_busca_global(termo)

    def _abrir_modal_temas(self) -> None:
        if self._modais is not None:
            self._modais.abrir_temas()

    def _abrir_modal_configuracoes(self, aba_inicial: int = 0) -> None:
        if self._modais is not None:
            self._modais.abrir_configuracoes(aba_inicial=aba_inicial)

    def _abrir_modal_ferramentas_dev(self) -> None:
        if self._modais is not None:
            self._modais.abrir_ferramentas_dev()

    def _exibir_aviso_migracao(self, result: LibraryMigrationResultDTO) -> None:
        if self._modais is not None:
            self._modais.exibir_aviso_migracao(result)
