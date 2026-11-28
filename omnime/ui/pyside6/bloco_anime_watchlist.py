"""Bloco colapsavel PySide6 de um anime acompanhado dentro da Watchlist."""
from __future__ import annotations

import html
from typing import Callable, Mapping, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ...contratos_ui import (
    BatchReconciliationResultDTO,
    TrackedAnimeDTO,
    WatchedCleanupResultDTO,
)
from ...presentation.theme_tokens import TEMAS
from ...presentation.watchlist_summary import (
    calcular_resumo_bloco_watchlist,
    formatar_chips_perfil_watchlist,
    formatar_tooltip_perfil,
)
from .card_episodio import CardEpisodioQt
from .faixa_resumo_watchlist_qt import FaixaResumoWatchlistQt
from .seguranca_qt import widget_qt_valido


class BlocoAnimeWatchlistQt(QFrame):
    """Agrupa cabecalho do anime, faixa resumo recolhida, confirmacoes inline e episodios."""

    def __init__(
        self,
        parent=None,
        anime: Optional[TrackedAnimeDTO] = None,
        on_edit_profile: Optional[Callable[[TrackedAnimeDTO], None]] = None,
        on_remove_anime: Optional[Callable[[TrackedAnimeDTO], None]] = None,
        on_toggle_expand: Optional[Callable[[int], None]] = None,
        on_reconcile_batch: Optional[
            Callable[[int, Callable[[BatchReconciliationResultDTO], None]], None]
        ] = None,
        on_toggle_collapse: Optional[Callable[[int], None]] = None,
        on_play_quick: Optional[Callable[[str, bool], None]] = None,
        on_open_anime_folder: Optional[Callable[[int], None]] = None,
        on_clean_watched: Optional[
            Callable[[int, Callable[[WatchedCleanupResultDTO], None]], None]
        ] = None,
    ) -> None:
        super().__init__(parent)
        self.setProperty("variant", "card")
        self._anime = anime
        self._on_edit_profile = on_edit_profile
        self._on_remove_anime = on_remove_anime
        self._on_toggle_expand = on_toggle_expand
        self._on_reconcile_batch = on_reconcile_batch
        self._on_toggle_collapse = on_toggle_collapse
        self._on_play_quick = on_play_quick
        self._on_open_anime_folder = on_open_anime_folder
        self._on_clean_watched = on_clean_watched
        self._modo_dev = False
        self._recolhido = False
        self._total_filtrados_atual = 0
        self._mostrar_expandir_atual = False
        self._expandido_atual = False
        self._episodio_continuar_id: Optional[str] = None
        self._paleta_atual: Mapping[str, str | int] = TEMAS["escuro"]
        self._cards_episodios: list[CardEpisodioQt] = []
        self._chips_perfil: list[QLabel] = []
        self._construir_widgets()
        if anime is not None:
            self.atualizar_cabecalho(anime, len(anime.episodes), False, False, False)

    @property
    def anime(self) -> Optional[TrackedAnimeDTO]:
        """Retorna o DTO da obra associada a este bloco."""
        return self._anime

    @property
    def recolhido(self) -> bool:
        """Indica se o bloco esta recolhido exibindo apenas a faixa resumo."""
        return self._recolhido

    def _construir_widgets(self) -> None:
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(12, 10, 12, 10)
        raiz.setSpacing(6)

        cabecalho = QHBoxLayout()
        cabecalho.setSpacing(8)

        esq = QVBoxLayout()
        esq.setSpacing(2)
        self.lbl_titulo = QLabel("", self)
        self.lbl_titulo.setWordWrap(True)
        self.lbl_titulo.setMinimumWidth(140)
        self.lbl_titulo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.lbl_titulo.setProperty("typo", "titulo_bloco")
        esq.addWidget(self.lbl_titulo)

        self._container_chips = QWidget(self)
        self._layout_chips = QHBoxLayout(self._container_chips)
        self._layout_chips.setContentsMargins(0, 2, 0, 0)
        self._layout_chips.setSpacing(6)
        self._layout_chips.addStretch(1)
        esq.addWidget(self._container_chips)
        cabecalho.addLayout(esq, 1)

        self._acoes_cabecalho = QWidget(self)
        self._acoes_cabecalho.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred)
        dir_box = QHBoxLayout(self._acoes_cabecalho)
        dir_box.setContentsMargins(0, 0, 0, 0)
        dir_box.setSpacing(6)

        self.btn_recolher = QPushButton("Recolher", self._acoes_cabecalho)
        self.btn_recolher.setProperty("variant", "secundario")
        self.btn_recolher.clicked.connect(self._ao_alternar_recolhimento)
        dir_box.addWidget(self.btn_recolher)

        self.btn_pasta_obra = QPushButton("Pasta", self._acoes_cabecalho)
        self.btn_pasta_obra.setProperty("variant", "secundario")
        self.btn_pasta_obra.clicked.connect(self._ao_abrir_pasta_obra)
        dir_box.addWidget(self.btn_pasta_obra)

        self.btn_expandir = QPushButton("Ver todos", self._acoes_cabecalho)
        self.btn_expandir.setProperty("variant", "secundario")
        self.btn_expandir.clicked.connect(self._ao_alternar_expansao)
        self.btn_expandir.setVisible(False)
        dir_box.addWidget(self.btn_expandir)

        self.btn_editar = QPushButton("Editar Perfil", self._acoes_cabecalho)
        self.btn_editar.setProperty("variant", "secundario")
        self.btn_editar.clicked.connect(self._ao_editar)
        dir_box.addWidget(self.btn_editar)

        self.btn_mais = QPushButton("Mais ▾", self._acoes_cabecalho)
        self.btn_mais.setProperty("variant", "secundario")
        self.menu_mais = QMenu(self.btn_mais)
        self._acao_reconciliar_batch = self.menu_mais.addAction("Vincular Pacote (Batch)")
        self._acao_reconciliar_batch.triggered.connect(self._acionar_reconciliacao_batch)
        self._acao_limpar_assistidos = self.menu_mais.addAction("Limpar assistidos")
        self._acao_limpar_assistidos.triggered.connect(self._acionar_limpeza_menu)
        self.menu_mais.addSeparator()
        self._acao_remover = self.menu_mais.addAction("Remover da Watchlist")
        self._acao_remover.triggered.connect(self._ao_remover)
        self.btn_mais.setMenu(self.menu_mais)
        dir_box.addWidget(self.btn_mais)

        cabecalho.addWidget(self._acoes_cabecalho, 0, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignRight)
        raiz.addLayout(cabecalho)

        self._faixas = FaixaResumoWatchlistQt(
            self,
            on_play_quick=self._ao_continuar_rapido,
            on_confirm_clean=self._confirmar_limpeza_assistidos,
            on_confirm_remove=self._confirmar_remocao_obra,
        )
        self.frame_resumo = self._faixas.frame_resumo
        self.lbl_resumo_metricas = self._faixas.lbl_resumo_metricas
        self.btn_continuar_rapido = self._faixas.btn_continuar_rapido
        self.frame_limpeza = self._faixas.frame_limpeza
        self.btn_limpar_assistidos = self._faixas.btn_limpar_assistidos
        self.lbl_confirma_limpeza = self._faixas.lbl_confirma_limpeza
        self.btn_confirmar_limpeza = self._faixas.btn_confirmar_limpeza
        self.btn_cancelar_limpeza = self._faixas.btn_cancelar_limpeza
        self.frame_confirma_remocao = self._faixas.frame_confirma_remocao
        self.lbl_confirma_remocao = self._faixas.lbl_confirma_remocao
        self.btn_confirmar_remocao = self._faixas.btn_confirmar_remocao
        self.btn_cancelar_remocao = self._faixas.btn_cancelar_remocao
        raiz.addWidget(self._faixas)

        self.lbl_feedback_batch = QLabel("", self)
        self.lbl_feedback_batch.setProperty("role", "secundario")
        self.lbl_feedback_batch.setProperty("typo", "meta")
        self.lbl_feedback_batch.setWordWrap(True)
        self.lbl_feedback_batch.setVisible(False)
        raiz.addWidget(self.lbl_feedback_batch)

        self.container_episodios = QWidget(self)
        self._layout_episodios = QVBoxLayout(self.container_episodios)
        self._layout_episodios.setContentsMargins(0, 4, 0, 0)
        self._layout_episodios.setSpacing(6)
        raiz.addWidget(self.container_episodios)

    def atualizar_cabecalho(
        self,
        anime: TrackedAnimeDTO,
        total_filtrados: int,
        mostrar_expandir: bool,
        expandido: bool,
        recolhido: bool = False,
    ) -> None:
        """Atualiza titulo, perfil resumido, faixa de resumo e botoes do bloco."""
        mudou_obra = self._anime is not None and self._anime.anilist_id != anime.anilist_id
        self._anime = anime
        self._recolhido = bool(recolhido)
        self._total_filtrados_atual = int(total_filtrados)
        self._mostrar_expandir_atual = bool(mostrar_expandir)
        self._expandido_atual = bool(expandido)
        if mudou_obra:
            self._faixas.cancelar_confirmacao_remocao()

        prefixo_id = f"[ID {anime.anilist_id}] " if self._modo_dev else ""
        self.lbl_titulo.setText(f"{prefixo_id}{anime.canonical_title}")

        chips = formatar_chips_perfil_watchlist(
            anime, total_filtrados, incluir_espaco=not self._recolhido
        )
        self._atualizar_chips_perfil(chips, formatar_tooltip_perfil(anime))

        self.btn_recolher.setText("Expandir" if self._recolhido else "Recolher")
        if mostrar_expandir and not self._recolhido:
            self.btn_expandir.setText("Recolher lista" if expandido else f"Ver todos ({total_filtrados})")
            self.btn_expandir.setVisible(True)
        else:
            self.btn_expandir.setVisible(False)

        resumo = calcular_resumo_bloco_watchlist(anime)
        self._episodio_continuar_id = resumo.episodio_continuar_id
        self.container_episodios.setVisible(not self._recolhido)
        espaco_html = (
            f"  &nbsp;|&nbsp;  <span>{html.escape(resumo.texto_espaco)}</span>"
            if resumo.tem_espaco_disco
            else ""
        )
        texto_rich = (
            f"<span>{html.escape(resumo.texto_baixados)}</span>"
            f"  &nbsp;|&nbsp;  <b>{html.escape(resumo.texto_posicao)}</b>"
            f"{espaco_html}"
        )
        self._acao_limpar_assistidos.setVisible(resumo.assistidos_com_video_count > 0)
        self._acao_limpar_assistidos.setEnabled(resumo.assistidos_com_video_count > 0)
        if resumo.botao_limpar_assistidos_texto:
            self._acao_limpar_assistidos.setText(resumo.botao_limpar_assistidos_texto)
        self._faixas.atualizar_resumo(
            texto_resumo=texto_rich,
            botao_continuar_texto=resumo.botao_continuar_texto,
            tem_continuar=bool(resumo.episodio_continuar_id and resumo.botao_continuar_texto),
            recolhido=self._recolhido,
            assistidos_com_video=resumo.assistidos_com_video_count,
            botao_limpar_texto=resumo.botao_limpar_assistidos_texto,
            progresso_ratio=resumo.progresso_assistidos_ratio,
        )

    def _atualizar_chips_perfil(
        self, chips: tuple[tuple[str, str], ...], tooltip: str
    ) -> None:
        self._container_chips.setToolTip(tooltip)
        for chip in self._chips_perfil:
            self._layout_chips.removeWidget(chip)
            chip.deleteLater()
        self._chips_perfil.clear()
        for idx, (texto, variante) in enumerate(chips):
            lbl = QLabel(texto, self._container_chips)
            lbl.setProperty("variant", variante)
            self._layout_chips.insertWidget(idx, lbl)
            self._chips_perfil.append(lbl)

    def definir_cards_episodios(
        self, cards: list[CardEpisodioQt], preservar_removidos: bool = False
    ) -> None:
        """Sincroniza os CardEpisodioQt exibidos neste bloco reutilizando instancias vivas."""
        novos_set = set(cards)
        while self._layout_episodios.count():
            item = self._layout_episodios.takeAt(0)
            w = item.widget() if item is not None else None
            if w is not None and w not in novos_set:
                if preservar_removidos:
                    w.setVisible(False)
                else:
                    w.setParent(None)
                    w.deleteLater()
        self._cards_episodios = list(cards)
        for card in self._cards_episodios:
            if card.parent() is not self.container_episodios:
                card.setParent(self.container_episodios)
            self._layout_episodios.addWidget(card)
            card.setVisible(True)

    def definir_modo_desenvolvedor(self, ativo: bool) -> None:
        """Propaga Modo Desenvolvedor para cabecalho e cards do bloco."""
        novo = bool(ativo)
        if novo == self._modo_dev:
            return
        self._modo_dev = novo
        if self._anime is not None:
            total = self._total_filtrados_atual or len(self._anime.episodes)
            self.atualizar_cabecalho(
                self._anime,
                total,
                self._mostrar_expandir_atual,
                self._expandido_atual,
                recolhido=self._recolhido,
            )
        for card in self._cards_episodios:
            card.definir_modo_desenvolvedor(self._modo_dev)

    def aplicar_tema(self, cores: Mapping[str, str | int]) -> None:
        """Propaga o tema ativo para os cards de episodios do bloco."""
        self._paleta_atual = cores
        for card in self._cards_episodios:
            card.aplicar_tema(cores)

    def _confirmar_limpeza_assistidos(self) -> None:
        if self._anime is None or self._on_clean_watched is None:
            return
        self.btn_limpar_assistidos.setEnabled(False)
        self.lbl_feedback_batch.setText("Limpando videos assistidos...")
        self.lbl_feedback_batch.setVisible(True)
        self._on_clean_watched(self._anime.anilist_id, self._ao_concluir_limpeza)

    def _ao_concluir_limpeza(self, res: WatchedCleanupResultDTO) -> None:
        if not (widget_qt_valido(self) and widget_qt_valido(self.lbl_feedback_batch)):
            return
        self.btn_limpar_assistidos.setEnabled(True)
        self.lbl_feedback_batch.setText(res.mensagem)
        self.lbl_feedback_batch.setVisible(True)

    def _ao_continuar_rapido(self) -> None:
        if self._episodio_continuar_id and self._on_play_quick is not None:
            self._on_play_quick(self._episodio_continuar_id, False)

    def _ao_alternar_recolhimento(self) -> None:
        if self._anime is not None and self._on_toggle_collapse is not None:
            self._on_toggle_collapse(self._anime.anilist_id)

    def _ao_abrir_pasta_obra(self) -> None:
        if self._anime is not None and self._on_open_anime_folder is not None:
            self._on_open_anime_folder(self._anime.anilist_id)

    def _acionar_limpeza_menu(self) -> None:
        self._faixas.iniciar_confirmacao_limpeza()

    def _acionar_reconciliacao_batch(self) -> None:
        if self._anime is None or self._on_reconcile_batch is None:
            return
        self._acao_reconciliar_batch.setEnabled(False)
        self.lbl_feedback_batch.setText("Reconciliando arquivos de pacote (Batch)...")
        self.lbl_feedback_batch.setVisible(True)
        self._on_reconcile_batch(self._anime.anilist_id, self._ao_concluir_reconciliacao)

    def _ao_concluir_reconciliacao(self, res: BatchReconciliationResultDTO) -> None:
        if not (widget_qt_valido(self) and widget_qt_valido(self.lbl_feedback_batch)):
            return
        self._acao_reconciliar_batch.setEnabled(True)
        self.lbl_feedback_batch.setText(res.mensagem)
        self.lbl_feedback_batch.setVisible(True)

    def _ao_alternar_expansao(self) -> None:
        if self._anime is not None and self._on_toggle_expand is not None:
            self._on_toggle_expand(self._anime.anilist_id)

    def _ao_editar(self) -> None:
        if self._anime is not None and self._on_edit_profile is not None:
            self._on_edit_profile(self._anime)

    def _ao_remover(self) -> None:
        if self._anime is not None:
            self._faixas.iniciar_confirmacao_remocao(self._anime.canonical_title)

    def _confirmar_remocao_obra(self) -> None:
        if self._anime is not None and self._on_remove_anime is not None:
            self._on_remove_anime(self._anime)
