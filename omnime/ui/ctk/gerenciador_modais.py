"""Gerenciador centralizado de abertura e callbacks de modais e dialogos da interface."""
from __future__ import annotations

from tkinter import messagebox
from typing import TYPE_CHECKING, Callable

from ...contratos_ui import AnimeSeasonCardDTO, EpisodeViewDTO, SearchProfileDTO, TrackedAnimeDTO
from .modal_config import ModalConfiguracoes
from .modal_confirmacao_conclusao import ModalConfirmacaoConclusao
from .modal_busca_global import ModalBuscaGlobal
from .modal_ferramentas_dev import ModalFerramentasDev
from .modal_perfil_anime import ModalPerfilAnime
from .modal_selecao_download import ModalSelecaoDownload
from .modal_temas import ModalTemas

if TYPE_CHECKING:
    from .app import InterfaceGrafica


class GerenciadorModais:
    """Isola a instanciacao e callbacks dos modais da janela principal."""

    def __init__(self, view: InterfaceGrafica) -> None:
        self._view = view

    def abrir_modal_anime_grade(self, dto: AnimeSeasonCardDTO) -> None:
        """Abre configuracao de perfil para obra selecionada na grade."""
        perfil = self._view.obter_perfil_watchlist(dto.anilist_id)
        ctrl = self._view.controller
        if not dto.is_tracked and ctrl is not None:
            def _on_confirm(p: SearchProfileDTO) -> None:
                ctrl.add_to_watchlist(dto.anilist_id, p)

            ModalSelecaoDownload(
                self._view, dto.canonical_title, dto.total_episodes, initial_profile=perfil, on_confirm=_on_confirm
            )
        else:
            self.abrir_modal_perfil(dto.anilist_id, dto.canonical_title, perfil, dto.is_tracked)

    def abrir_busca_global(self, termo: str) -> None:
        """Abre modal de busca global no AniList por qualquer obra (antigos, classicos, temporadas)."""
        ctrl = self._view.controller
        if ctrl is None:
            return
        ModalBuscaGlobal(
            self._view,
            termo_inicial=termo,
            controller=ctrl,
            on_add_anime=ctrl.add_to_watchlist,
        )

    def abrir_modal_perfil(
        self, anilist_id: int, titulo: str, perfil: SearchProfileDTO, ja_seguido: bool
    ) -> None:
        """Abre dialogo de edicao do perfil de busca de uma obra."""
        ctrl = self._view.controller

        def _ao_salvar(aid: int, novo_perfil: SearchProfileDTO) -> None:
            if ctrl is None:
                return
            if ja_seguido:
                ctrl.update_search_profile(aid, novo_perfil)
            else:
                ctrl.add_to_watchlist(aid, novo_perfil)

        ModalPerfilAnime(self._view, anilist_id, titulo, initial_profile=perfil, on_save=_ao_salvar)

    def confirmar_remocao(self, anime: TrackedAnimeDTO) -> None:
        """Exibe confirmacao antes de remover anime da Watchlist."""
        ctrl = self._view.controller
        msg = (
            f"Remover '{anime.canonical_title}' da Watchlist?\n"
            "Torrents exclusivos no qBittorrent e arquivos temporarios da obra serao removidos;\n"
            "episodios ja salvos na pasta final da Biblioteca permanecem preservados."
        )
        if messagebox.askyesno("Confirmar Remocao", msg, parent=self._view) and ctrl is not None:
            ctrl.remove_from_watchlist(anime.anilist_id)

    def ao_concluir_episodio(self, dto: EpisodeViewDTO) -> None:
        """Trata o fluxo de conclusao de episodio e confirmacao de exclusao de video."""
        ctrl = self._view.controller
        if ctrl is None:
            return
        settings = ctrl.get_current_settings()
        possui_arquivo = bool(dto.processed_file_path)

        if settings.auto_delete_watched_video:
            ctrl.concluir_episodio(
                dto.episode_id,
                excluir_video=possui_arquivo,
                sempre_excluir=True,
            )
            return

        def _on_confirm(excluir: bool, sempre: bool) -> None:
            ctrl_atual = self._view.controller
            if ctrl_atual is not None:
                ctrl_atual.concluir_episodio(
                    dto.episode_id,
                    excluir_video=excluir,
                    sempre_excluir=sempre,
                )

        ModalConfirmacaoConclusao(
            self._view,
            titulo_episodio=f"Ep. {dto.episode_number:g} - {dto.title}",
            possui_arquivo_video=possui_arquivo,
            sempre_excluir_padrao=False,
            on_confirm=_on_confirm,
        )

    def abrir_configuracoes(self) -> None:
        """Abre a janela modal de configuracoes do sistema."""
        ctrl = self._view.controller
        if ctrl is not None:
            ModalConfiguracoes(
                self._view,
                ctrl.get_current_settings(),
                on_save=ctrl.save_settings,
                controller=ctrl,
            )

    def abrir_seletor_temas(self, ao_selecionar_tema: Callable[[str], str]) -> None:
        """Abre modal para escolha e aplicacao de tema visual."""
        ModalTemas(self._view, on_select_theme=ao_selecionar_tema)

    def abrir_pasta_logs(self) -> None:
        """Solicita ao controlador a abertura da pasta de auditoria."""
        ctrl = self._view.controller
        if ctrl is not None:
            ctrl.open_logs_folder()

    def abrir_ferramentas_dev(self) -> None:
        """Abre a janela auxiliar de ferramentas e diagnostico para desenvolvedores."""
        ctrl = self._view.controller
        if ctrl is not None:
            ModalFerramentasDev(
                self._view,
                ctrl,
                on_clear_visual_cache=self._view.limpar_cache_visual,
                get_visual_cache_stats=self._view.obter_estatisticas_cache_visual,
            )
