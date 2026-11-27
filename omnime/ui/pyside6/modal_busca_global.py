"""Modal PySide6 de busca global no catalogo AniList com busca automatica ao digitar."""
from __future__ import annotations

from dataclasses import replace
from typing import Callable, Optional

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ...contratos_ui import AnimeSeasonCardDTO
from .card_anime import CardAnimeQt
from .seguranca_qt import widget_qt_valido

_DEBOUNCE_BUSCA_GLOBAL_MS = 500
_MIN_CHARS_AUTO_BUSCA = 3


class ModalBuscaGlobalQt(QDialog):
    """Pesquisa global por nome no AniList permitindo adicionar qualquer obra a Watchlist."""

    def __init__(
        self,
        parent=None,
        query_inicial: str = "",
        on_search: Optional[
            Callable[[str, Callable[[list[AnimeSeasonCardDTO]], None]], None]
        ] = None,
        on_select_anime: Optional[Callable[[AnimeSeasonCardDTO], None]] = None,
        agendar_ui: Optional[Callable[[Callable[[], None]], None]] = None,
        modo_desenvolvedor: bool = False,
        on_request_translate: Optional[Callable[[list[tuple[int, str]], bool], None]] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Busca Global AniList")
        self.setModal(True)
        self.resize(740, 580)
        self.setMinimumSize(580, 420)
        self._query_inicial = query_inicial.strip()
        self._on_search = on_search
        self._on_select_anime = on_select_anime
        self._agendar_ui = agendar_ui
        self._modo_dev = bool(modo_desenvolvedor)
        self._on_request_translate = on_request_translate
        self._cards: list[CardAnimeQt] = []
        self._seq_busca = 0

        self._timer_auto = QTimer(self)
        self._timer_auto.setSingleShot(True)
        self._timer_auto.timeout.connect(self._disparar_busca_automatica)

        self._construir_widgets()
        if self._query_inicial:
            self.entry_busca.blockSignals(True)
            self.entry_busca.setText(self._query_inicial)
            self.entry_busca.blockSignals(False)
            self.executar_busca()

    def _construir_widgets(self) -> None:
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(16, 16, 16, 16)
        raiz.setSpacing(10)

        barra = QHBoxLayout()
        barra.setSpacing(8)
        self.entry_busca = QLineEdit(self)
        self.entry_busca.setPlaceholderText("Digite o nome do anime no AniList (busca automatica)...")
        self.entry_busca.setClearButtonEnabled(True)
        self.entry_busca.textChanged.connect(self._ao_digitar_busca)
        self.entry_busca.returnPressed.connect(self.executar_busca)
        barra.addWidget(self.entry_busca, 1)

        self.btn_buscar = QPushButton("Buscar no AniList", self)
        self.btn_buscar.setProperty("variant", "primario")
        self.btn_buscar.clicked.connect(self.executar_busca)
        barra.addWidget(self.btn_buscar)
        raiz.addLayout(barra)

        self.lbl_status = QLabel("Digite um titulo para buscar no AniList.", self)
        self.lbl_status.setProperty("role", "secundario")
        raiz.addWidget(self.lbl_status)

        self.scroll_resultados = QScrollArea(self)
        self.scroll_resultados.setWidgetResizable(True)
        self._conteudo_scroll = QWidget(self.scroll_resultados)
        self._conteudo_scroll.setObjectName("ScrollContent")
        self._layout_resultados = QVBoxLayout(self._conteudo_scroll)
        self._layout_resultados.setContentsMargins(2, 2, 6, 8)
        self._layout_resultados.setSpacing(8)
        self._layout_resultados.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.scroll_resultados.setWidget(self._conteudo_scroll)
        raiz.addWidget(self.scroll_resultados, 1)

        rodape = QHBoxLayout()
        rodape.addStretch(1)
        self.btn_fechar = QPushButton("Fechar", self)
        self.btn_fechar.setProperty("variant", "secundario")
        self.btn_fechar.clicked.connect(self.close)
        rodape.addWidget(self.btn_fechar)
        raiz.addLayout(rodape)

    def _ao_digitar_busca(self, texto: str) -> None:
        termo = texto.strip()
        if not termo:
            self._timer_auto.stop()
            self._seq_busca += 1
            self._limpar_resultados()
            self.lbl_status.setText("Digite um titulo para buscar no AniList.")
            return
        if len(termo) < _MIN_CHARS_AUTO_BUSCA:
            self._timer_auto.stop()
            self.lbl_status.setText(
                f"Digite ao menos {_MIN_CHARS_AUTO_BUSCA} caracteres para busca automatica (ou pressione Enter)."
            )
            return
        self._timer_auto.start(_DEBOUNCE_BUSCA_GLOBAL_MS)

    def _disparar_busca_automatica(self) -> None:
        termo = self.entry_busca.text().strip()
        if len(termo) >= _MIN_CHARS_AUTO_BUSCA:
            self.executar_busca()

    def executar_busca(self) -> None:
        """Dispara pesquisa no AniList imediatamente descartando respostas obsoletas."""
        self._timer_auto.stop()
        termo = self.entry_busca.text().strip()
        if not termo:
            self.lbl_status.setText("Informe um termo de busca antes de pesquisar.")
            return
        self._seq_busca += 1
        seq_esperada = self._seq_busca
        self.btn_buscar.setEnabled(False)
        self.lbl_status.setText(f"Buscando '{termo}' no AniList...")
        if self._on_search is not None:
            def _ao_concluir(cards: list[AnimeSeasonCardDTO]) -> None:
                self._ao_receber_resultados(cards, seq_esperada)

            self._on_search(termo, _ao_concluir)

    def _ao_receber_resultados(self, cards: list[AnimeSeasonCardDTO], seq_esperada: int = -1) -> None:
        if not (
            widget_qt_valido(self)
            and widget_qt_valido(self.btn_buscar)
            and widget_qt_valido(self._conteudo_scroll)
        ):
            return
        if seq_esperada != -1 and seq_esperada != self._seq_busca:
            return
        self.btn_buscar.setEnabled(True)
        self._limpar_resultados()
        if not cards:
            self.lbl_status.setText("Nenhum anime encontrado no AniList para esta busca.")
            return
        self.lbl_status.setText(f"{len(cards)} resultado(s) encontrado(s).")
        pendentes: list[tuple[int, str]] = []
        for dto in cards:
            card = CardAnimeQt(
                self._conteudo_scroll,
                dto=dto,
                on_track_click=self._ao_selecionar_card,
                agendar_ui=self._agendar_ui,
                modo_desenvolvedor=self._modo_dev,
                on_expand_synopsis=self._ao_expandir_sinopse_card,
            )
            self._layout_resultados.addWidget(card)
            self._cards.append(card)
            if dto.synopsis_short and not dto.synopsis_pt:
                pendentes.append((dto.anilist_id, dto.synopsis_short))
        if pendentes and self._on_request_translate is not None:
            self._on_request_translate(pendentes, False)

    def _ao_expandir_sinopse_card(self, dto: AnimeSeasonCardDTO) -> None:
        if self._on_request_translate is not None and dto.synopsis_short and not dto.synopsis_pt:
            self._on_request_translate([(dto.anilist_id, dto.synopsis_short)], True)

    def _ao_selecionar_card(self, dto: AnimeSeasonCardDTO) -> None:
        if self._on_select_anime is not None:
            self._on_select_anime(dto)

    def _limpar_resultados(self) -> None:
        for card in self._cards:
            if not widget_qt_valido(card):
                continue
            self._layout_resultados.removeWidget(card)
            card.setParent(None)
            card.deleteLater()
        self._cards.clear()

    def atualizar_status_acompanhamento(self, anilist_id: int, is_tracked: bool) -> None:
        """Atualiza imediatamente o botao de acompanhamento de um card visivel."""
        for card in self._cards:
            if not widget_qt_valido(card):
                continue
            if card.dto.anilist_id == anilist_id and card.dto.is_tracked != is_tracked:
                card.atualizar_dto(replace(card.dto, is_tracked=is_tracked))

    def sincronizar_acompanhados(self, ids_acompanhados: set[int]) -> None:
        """Sincroniza em lote o estado de acompanhamento dos resultados visiveis."""
        for card in self._cards:
            if not widget_qt_valido(card):
                continue
            deve_seguir = card.dto.anilist_id in ids_acompanhados
            if card.dto.is_tracked != deve_seguir:
                card.atualizar_dto(replace(card.dto, is_tracked=deve_seguir))

    def atualizar_capa(self, anilist_id: int, image_path: str) -> None:
        """Atualiza capa do card correspondente na busca global caso visivel."""
        for card in self._cards:
            if widget_qt_valido(card) and card.dto.anilist_id == anilist_id:
                card.atualizar_capa(image_path)

    def atualizar_sinopse(self, anilist_id: int, synopsis_pt: str) -> None:
        """Atualiza sinopse traduzida do card correspondente na busca global."""
        for card in self._cards:
            if widget_qt_valido(card) and card.dto.anilist_id == anilist_id:
                card.atualizar_sinopse(synopsis_pt)
