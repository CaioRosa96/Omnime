"""Coordenador de modais PySide6 mantendo instancia unica e ligacao com o controlador."""
from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtWidgets import QDialog, QMessageBox, QWidget

from ...presentation.contracts import (
    AnimeSeasonCardDTO,
    AppConfigDTO,
    EpisodeViewDTO,
    LibraryMigrationResultDTO,
    SearchProfileDTO,
    TrackedAnimeDTO,
)
from ...presentation.episode_card_presenter import formatar_numero_episodio
from .carregador_capas_qt import obter_carregador_capas_qt
from .modal_aviso_migracao import ModalAvisoMigracaoQt
from .modal_busca_global import ModalBuscaGlobalQt
from .modal_config import ModalConfiguracoesQt
from .modal_confirmacao_conclusao import ModalConfirmacaoConclusaoQt
from .modal_ferramentas_dev import ModalFerramentasDevQt
from .modal_perfil_anime import ModalPerfilAnimeQt
from .modal_selecao_download import ModalSelecaoDownloadQt
from .modal_temas import ModalTemasQt
from .seguranca_qt import widget_qt_valido

if TYPE_CHECKING:
    from .app import InterfaceGraficaQt


class GerenciadorModaisQt:
    """Centraliza criacao, foco unico e callbacks dos dialogos modais PySide6."""

    def __init__(self, janela: "InterfaceGraficaQt") -> None:
        self._janela = janela
        self._modal_busca: ModalBuscaGlobalQt | None = None
        self._modal_temas: ModalTemasQt | None = None
        self._modal_config: ModalConfiguracoesQt | None = None
        self._modal_dev: ModalFerramentasDevQt | None = None
        self._modal_aviso: ModalAvisoMigracaoQt | None = None
        self._modal_ativo: QDialog | None = None

    @staticmethod
    def _fechar_dialogo(dialogo: QDialog | None) -> None:
        if widget_qt_valido(dialogo) and dialogo is not None:
            try:
                if dialogo.isVisible():
                    dialogo.close()
            except RuntimeError:
                pass

    def _resolver_pai_modal(self, parent_override: QWidget | None) -> QWidget:
        if (
            parent_override is not None
            and widget_qt_valido(parent_override)
            and parent_override.isVisible()
        ):
            return parent_override
        return self._janela

    def fechar_todos(self) -> None:
        """Fecha qualquer modal aberto antes de encerrar a janela principal."""
        for dlg in (
            self._modal_ativo,
            self._modal_busca,
            self._modal_temas,
            self._modal_config,
            self._modal_dev,
            self._modal_aviso,
        ):
            self._fechar_dialogo(dlg)

    def atualizar_capa(self, anilist_id: int, image_path: str) -> None:
        """Propaga nova capa baixada para a janela de Busca Global caso esteja aberta."""
        if not widget_qt_valido(self._modal_busca):
            self._modal_busca = None
            return
        if self._modal_busca is not None and self._modal_busca.isVisible():
            self._modal_busca.atualizar_capa(anilist_id, image_path)

    def atualizar_sinopse(self, anilist_id: int, synopsis_pt: str) -> None:
        """Propaga sinopse traduzida para a janela de Busca Global caso esteja aberta."""
        if not widget_qt_valido(self._modal_busca):
            self._modal_busca = None
            return
        if self._modal_busca is not None and self._modal_busca.isVisible():
            self._modal_busca.atualizar_sinopse(anilist_id, synopsis_pt)

    def sincronizar_acompanhados(self, ids_acompanhados: set[int]) -> None:
        """Atualiza o estado de acompanhamento dos cards visiveis na Busca Global."""
        if not widget_qt_valido(self._modal_busca):
            self._modal_busca = None
            return
        if self._modal_busca is not None and self._modal_busca.isVisible():
            self._modal_busca.sincronizar_acompanhados(ids_acompanhados)

    def abrir_selecao_download(
        self,
        anime: AnimeSeasonCardDTO,
        parent_override: QWidget | None = None,
    ) -> None:
        """Abre configuracao inicial de acompanhamento ou edicao de perfil se ja rastreado."""
        pai = self._resolver_pai_modal(parent_override)
        if anime.is_tracked:
            rastreado = next(
                (a for a in self._janela.watchlist_cache if a.anilist_id == anime.anilist_id),
                None,
            )
            if rastreado is not None:
                self.abrir_perfil_anime(rastreado, parent_override=parent_override)
                return
            QMessageBox.information(
                pai,
                "Anime na Watchlist",
                f"'{anime.canonical_title}' ja esta na sua Watchlist.",
            )
            return

        self._fechar_dialogo(self._modal_ativo)
        catalogo_ctrl = self._janela.catalogo_controller

        def _ao_confirmar(perfil: SearchProfileDTO) -> None:
            if catalogo_ctrl is not None:
                catalogo_ctrl.add_to_watchlist(anime.anilist_id, perfil)
            if widget_qt_valido(self._modal_busca) and self._modal_busca is not None:
                self._modal_busca.atualizar_status_acompanhamento(anime.anilist_id, True)

        modal = ModalSelecaoDownloadQt(
            pai,
            anime_title=anime.canonical_title,
            total_episodes=anime.total_episodes,
            on_confirm=_ao_confirmar,
        )
        self._modal_ativo = modal
        modal.open()

    def abrir_perfil_anime(
        self,
        anime: TrackedAnimeDTO,
        parent_override: QWidget | None = None,
    ) -> None:
        """Abre modal para edicao do perfil de busca da obra selecionada."""
        self._fechar_dialogo(self._modal_ativo)
        catalogo_ctrl = self._janela.catalogo_controller
        pai = self._resolver_pai_modal(parent_override)
        modal = ModalPerfilAnimeQt(
            pai,
            anilist_id=anime.anilist_id,
            title=anime.canonical_title,
            profile=anime.profile or SearchProfileDTO(),
            on_save=lambda aid, perfil: (
                catalogo_ctrl.update_search_profile(aid, perfil)
                if catalogo_ctrl is not None
                else None
            ),
        )
        self._modal_ativo = modal
        modal.open()

    def abrir_confirmacao_conclusao(self, episode: EpisodeViewDTO) -> None:
        """Abre confirmacao de conclusao com opcao de exclusao segura do arquivo."""
        self._fechar_dialogo(self._modal_ativo)
        config_ctrl = self._janela.config_controller
        episodios_ctrl = self._janela.episodios_controller
        sempre_padrao = (
            config_ctrl.get_current_settings().auto_delete_watched_video
            if config_ctrl is not None
            else False
        )
        titulo_ep = f"{formatar_numero_episodio(episode.episode_number)} - {episode.title}"
        modal = ModalConfirmacaoConclusaoQt(
            self._janela,
            titulo_episodio=titulo_ep,
            possui_arquivo_video=bool(episode.processed_file_path),
            sempre_excluir_padrao=sempre_padrao,
            on_confirm=lambda exc, sem: (
                episodios_ctrl.concluir_episodio(
                    episode.episode_id, excluir_video=exc, sempre_excluir=sem
                )
                if episodios_ctrl is not None
                else None
            ),
        )
        self._modal_ativo = modal
        modal.open()

    def abrir_busca_global(self, termo: str) -> None:
        """Abre modal de busca global AniList com o termo digitado no cabecalho."""
        self._fechar_dialogo(self._modal_busca)
        catalogo_ctrl = self._janela.catalogo_controller
        modal = ModalBuscaGlobalQt(
            self._janela,
            query_inicial=termo,
            on_search=catalogo_ctrl.buscar_animes_por_texto if catalogo_ctrl is not None else None,
            on_select_anime=lambda dto: self.abrir_selecao_download(
                dto, parent_override=self._modal_busca
            ),
            agendar_ui=self._janela.dispatch,
            modo_desenvolvedor=self._janela.dev_mode,
            on_request_translate=(
                catalogo_ctrl.solicitar_traducao_sinopses if catalogo_ctrl is not None else None
            ),
        )
        self._modal_busca = modal
        modal.show()

    def abrir_temas(self) -> None:
        """Abre seletor visual de temas com aplicacao ao vivo."""
        self._fechar_dialogo(self._modal_temas)
        modal = ModalTemasQt(
            self._janela,
            on_select_theme=self._janela.alternar_tema,
            tema_atual=self._janela.tema_ativo,
        )
        self._modal_temas = modal
        modal.show()

    def abrir_configuracoes(self, aba_inicial: int = 0) -> None:
        """Abre configuracoes do sistema e ferramentas sidecar."""
        self._fechar_dialogo(self._modal_config)
        config_ctrl = self._janela.config_controller
        cfg = (
            config_ctrl.get_current_settings()
            if config_ctrl is not None
            else AppConfigDTO("", "", "", "http://127.0.0.1:8080", "admin", "")
        )
        modal = ModalConfiguracoesQt(
            self._janela,
            config_atual=cfg,
            on_save=config_ctrl.save_settings if config_ctrl is not None else None,
            aba_inicial=aba_inicial,
            status_sistema=self._janela._ultimo_status_sistema,
            config_controller=config_ctrl,
            ferramentas_controller=self._janela.ferramentas_controller,
            atualizacao_controller=self._janela.atualizacao_controller,
        )
        self._modal_config = modal
        modal.show()

    def abrir_ferramentas_dev(self) -> None:
        """Abre painel de diagnostico e limpeza de cache do Modo Desenvolvedor."""
        self._fechar_dialogo(self._modal_dev)
        carregador = obter_carregador_capas_qt()
        modal = ModalFerramentasDevQt(
            self._janela,
            controller=self._janela.diagnostico_controller,
            on_clear_visual_cache=carregador.limpar_caches,
            get_visual_cache_stats=carregador.obter_estatisticas_cache,
        )
        self._modal_dev = modal
        modal.show()

    def exibir_aviso_migracao(self, result: LibraryMigrationResultDTO) -> None:
        """Exibe aviso nao-bloqueante do resultado de migracao de biblioteca."""
        self._fechar_dialogo(self._modal_aviso)
        modal = ModalAvisoMigracaoQt(self._janela, result=result)
        self._modal_aviso = modal
        modal.show()
