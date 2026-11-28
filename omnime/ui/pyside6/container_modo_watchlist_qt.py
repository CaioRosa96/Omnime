"""Container PySide6 por modo da Watchlist com reuso in-place de blocos e cards."""
from __future__ import annotations

from typing import Callable, Mapping, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

from ...contratos_ui import EpisodeViewDTO, TrackedAnimeDTO
from ...presentation.theme_tokens import TEMAS
from ...presentation.watchlist_state import EstadoVazioWatchlistVM, WatchlistBlocoPlano
from .bloco_anime_watchlist import BlocoAnimeWatchlistQt
from .card_episodio import CardEpisodioQt


class ContainerModoWatchlistQt:
    """Gerencia o scroll, o cache de blocos por anilist_id e de cards por episode_id."""

    def __init__(
        self,
        parent_stack: QWidget,
        on_open_grade: Optional[Callable[[], None]] = None,
    ) -> None:
        self._on_open_grade = on_open_grade
        self.scroll = QScrollArea(parent_stack)
        self.scroll.setWidgetResizable(True)
        self.conteudo = QWidget(self.scroll)
        self.conteudo.setObjectName("ScrollContent")
        self.layout = QVBoxLayout(self.conteudo)
        self.layout.setContentsMargins(2, 2, 6, 10)
        self.layout.setSpacing(10)
        self.layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        self.card_vazio = QFrame(self.conteudo)
        self.card_vazio.setProperty("variant", "vazio_card")
        box_vazio = QVBoxLayout(self.card_vazio)
        box_vazio.setContentsMargins(24, 24, 24, 24)
        box_vazio.setSpacing(8)
        box_vazio.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.lbl_vazio_titulo = QLabel("Nenhum anime encontrado", self.card_vazio)
        self.lbl_vazio_titulo.setProperty("typo", "titulo_card")
        self.lbl_vazio_titulo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        box_vazio.addWidget(self.lbl_vazio_titulo)

        self.lbl_vazio = QLabel("Nenhum anime encontrado nesta visão.", self.card_vazio)
        self.lbl_vazio.setProperty("role", "secundario")
        self.lbl_vazio.setProperty("typo", "meta")
        self.lbl_vazio.setWordWrap(True)
        self.lbl_vazio.setAlignment(Qt.AlignmentFlag.AlignCenter)
        box_vazio.addWidget(self.lbl_vazio)

        self.btn_vazio_acao = QPushButton("Explorar Grade da Temporada", self.card_vazio)
        self.btn_vazio_acao.setProperty("variant", "primario")
        self.btn_vazio_acao.clicked.connect(self._ao_clicar_acao_vazio)
        self.btn_vazio_acao.setVisible(False)
        box_vazio.addWidget(self.btn_vazio_acao, 0, Qt.AlignmentFlag.AlignCenter)

        self.card_vazio.setVisible(False)
        self.layout.addWidget(self.card_vazio)

        self.scroll.setWidget(self.conteudo)

        self._blocos_por_id: dict[int, BlocoAnimeWatchlistQt] = {}
        self._cards_por_id: dict[str, CardEpisodioQt] = {}
        self.blocos_visiveis: list[BlocoAnimeWatchlistQt] = []
        self.cards_visiveis: dict[str, CardEpisodioQt] = {}
        self._paleta_aplicada: Mapping[str, str | int] = TEMAS["escuro"]
        self._modo_dev_aplicado = False

    def _ao_clicar_acao_vazio(self) -> None:
        if self._on_open_grade is not None:
            self._on_open_grade()

    def renderizar(
        self,
        planos: list[WatchlistBlocoPlano],
        ids_obras_ativas: set[int],
        ids_episodios_ativos: set[str],
        modo_dev: bool,
        paleta: Mapping[str, str | int],
        criar_bloco: Callable[[QWidget, TrackedAnimeDTO], BlocoAnimeWatchlistQt],
        criar_card: Callable[[QWidget, EpisodeViewDTO], CardEpisodioQt],
        estado_vazio: Optional[EstadoVazioWatchlistVM] = None,
    ) -> None:
        """Sincroniza blocos e cards in-place preservando feedback, scroll e instancias vivas."""
        barra_v = self.scroll.verticalScrollBar()
        scroll_anterior = barra_v.value()
        tema_mudou = paleta != self._paleta_aplicada
        dev_mudou = modo_dev != self._modo_dev_aplicado

        self.conteudo.setUpdatesEnabled(False)
        try:
            for bloco_ant in self.blocos_visiveis:
                self.layout.removeWidget(bloco_ant)
                bloco_ant.setVisible(False)

            novos_blocos: list[BlocoAnimeWatchlistQt] = []
            novos_cards_visiveis: dict[str, CardEpisodioQt] = {}

            for plano in planos:
                aid = plano.anime.anilist_id
                bloco = self._blocos_por_id.get(aid)
                bloco_novo = bloco is None
                if bloco is None:
                    bloco = criar_bloco(self.conteudo, plano.anime)
                    self._blocos_por_id[aid] = bloco
                elif dev_mudou:
                    bloco.definir_modo_desenvolvedor(modo_dev)

                bloco.atualizar_cabecalho(
                    plano.anime,
                    plano.total_filtrados,
                    plano.mostrar_expandir,
                    plano.expandido,
                    recolhido=plano.recolhido,
                )

                cards_bloco: list[CardEpisodioQt] = []
                for ep in plano.episodios:
                    card = self._cards_por_id.get(ep.episode_id)
                    if card is None:
                        card = criar_card(bloco.container_episodios, ep)
                        card.aplicar_tema(paleta)
                        self._cards_por_id[ep.episode_id] = card
                    else:
                        card.definir_modo_desenvolvedor(modo_dev)
                        if card.dto != ep or tema_mudou:
                            card.atualizar_dados(ep, cores=paleta)
                    novos_cards_visiveis[ep.episode_id] = card
                    cards_bloco.append(card)

                bloco.definir_cards_episodios(cards_bloco, preservar_removidos=True)
                if bloco_novo:
                    bloco._paleta_atual = paleta
                self.layout.addWidget(bloco)
                bloco.setVisible(True)
                novos_blocos.append(bloco)

            self.blocos_visiveis = novos_blocos
            self.cards_visiveis = novos_cards_visiveis
            if not novos_blocos and estado_vazio is not None:
                self.lbl_vazio_titulo.setText(estado_vazio.titulo)
                self.lbl_vazio.setText(estado_vazio.descricao)
                tem_acao = bool(estado_vazio.acao_texto and self._on_open_grade is not None)
                if estado_vazio.acao_texto:
                    self.btn_vazio_acao.setText(estado_vazio.acao_texto)
                self.btn_vazio_acao.setVisible(tem_acao)
            self.card_vazio.setVisible(not novos_blocos)
            self._podar_removidos(ids_obras_ativas, ids_episodios_ativos)
            self._paleta_aplicada = paleta
            self._modo_dev_aplicado = modo_dev
        finally:
            self.conteudo.setUpdatesEnabled(True)
        barra_v.setValue(min(scroll_anterior, barra_v.maximum()))

    def _podar_removidos(
        self, ids_obras_ativas: set[int], ids_episodios_ativos: set[str]
    ) -> None:
        for eid in list(self._cards_por_id.keys()):
            if eid not in ids_episodios_ativos:
                card = self._cards_por_id.pop(eid)
                card.setParent(None)
                card.deleteLater()

        for aid in list(self._blocos_por_id.keys()):
            if aid not in ids_obras_ativas:
                bloco = self._blocos_por_id.pop(aid)
                self.layout.removeWidget(bloco)
                bloco.setParent(None)
                bloco.deleteLater()

    def obter_bloco(self, anilist_id: int) -> Optional[BlocoAnimeWatchlistQt]:
        """Retorna o bloco em cache para a obra informada, se existir."""
        return self._blocos_por_id.get(anilist_id)

    def obter_card(self, episode_id: str) -> Optional[CardEpisodioQt]:
        """Retorna o card em cache para o episodio informado, se existir."""
        return self._cards_por_id.get(episode_id)

    def definir_modo_desenvolvedor(self, ativo: bool) -> None:
        """Propaga Modo Desenvolvedor para todos os blocos e cards em cache."""
        self._modo_dev_aplicado = ativo
        for bloco in self._blocos_por_id.values():
            bloco.definir_modo_desenvolvedor(ativo)
        for card in self._cards_por_id.values():
            card.definir_modo_desenvolvedor(ativo)

    def aplicar_tema(self, cores: Mapping[str, str | int]) -> None:
        """Propaga paleta ativa para todos os blocos e cards deste modo."""
        self._paleta_aplicada = cores
        for bloco in self._blocos_por_id.values():
            bloco.aplicar_tema(cores)
        for card in self._cards_por_id.values():
            card.aplicar_tema(cores)
