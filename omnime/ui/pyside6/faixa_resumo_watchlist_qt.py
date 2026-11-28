"""Faixas de resumo recolhido, limpeza de assistidos e confirmacao inline de remocao."""
from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class FaixaResumoWatchlistQt(QWidget):
    """Encapsula resumo recolhido e faixas de confirmacao inline dentro do bloco."""

    def __init__(
        self,
        parent: QWidget,
        on_play_quick: Callable[[], None],
        on_confirm_clean: Callable[[], None],
        on_confirm_remove: Callable[[], None],
    ) -> None:
        super().__init__(parent)
        self._on_play_quick = on_play_quick
        self._on_confirm_clean = on_confirm_clean
        self._on_confirm_remove = on_confirm_remove
        self._confirmando_limpeza = False
        self._confirmando_remocao = False
        self._construir_widgets()

    def _construir_widgets(self) -> None:
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(6)

        self.frame_resumo = QFrame(self)
        self.frame_resumo.setProperty("variant", "card_sub")
        resumo_col = QVBoxLayout(self.frame_resumo)
        resumo_col.setContentsMargins(10, 6, 10, 6)
        resumo_col.setSpacing(5)

        resumo_box = QHBoxLayout()
        resumo_box.setSpacing(8)

        self.lbl_resumo_metricas = QLabel("", self.frame_resumo)
        self.lbl_resumo_metricas.setProperty("role", "secundario")
        self.lbl_resumo_metricas.setProperty("typo", "meta")
        self.lbl_resumo_metricas.setTextFormat(Qt.TextFormat.RichText)
        self.lbl_resumo_metricas.setWordWrap(True)
        resumo_box.addWidget(self.lbl_resumo_metricas, 1)

        self.btn_continuar_rapido = QPushButton("Continuar", self.frame_resumo)
        self.btn_continuar_rapido.setProperty("variant", "primario")
        self.btn_continuar_rapido.clicked.connect(self._on_play_quick)
        self.btn_continuar_rapido.setVisible(False)
        resumo_box.addWidget(self.btn_continuar_rapido)
        resumo_col.addLayout(resumo_box)

        self.barra_progresso_obra = QProgressBar(self.frame_resumo)
        self.barra_progresso_obra.setRange(0, 1000)
        self.barra_progresso_obra.setValue(0)
        self.barra_progresso_obra.setFixedHeight(4)
        self.barra_progresso_obra.setTextVisible(False)
        resumo_col.addWidget(self.barra_progresso_obra)

        self.frame_resumo.setVisible(False)
        raiz.addWidget(self.frame_resumo)

        self.frame_limpeza = QWidget(self)
        limp_box = QHBoxLayout(self.frame_limpeza)
        limp_box.setContentsMargins(0, 0, 0, 0)
        limp_box.setSpacing(6)

        self.btn_limpar_assistidos = QPushButton("Limpar assistidos", self.frame_limpeza)
        self.btn_limpar_assistidos.setProperty("variant", "ambar")
        self.btn_limpar_assistidos.clicked.connect(self.iniciar_confirmacao_limpeza)
        limp_box.addWidget(self.btn_limpar_assistidos)

        self.lbl_confirma_limpeza = QLabel("", self.frame_limpeza)
        self.lbl_confirma_limpeza.setProperty("role", "secundario")
        self.lbl_confirma_limpeza.setProperty("typo", "meta")
        self.lbl_confirma_limpeza.setVisible(False)
        limp_box.addWidget(self.lbl_confirma_limpeza)

        self.btn_confirmar_limpeza = QPushButton("Confirmar", self.frame_limpeza)
        self.btn_confirmar_limpeza.setProperty("variant", "perigo")
        self.btn_confirmar_limpeza.setVisible(False)
        self.btn_confirmar_limpeza.clicked.connect(self._executar_confirmacao_limpeza)
        limp_box.addWidget(self.btn_confirmar_limpeza)

        self.btn_cancelar_limpeza = QPushButton("Cancelar", self.frame_limpeza)
        self.btn_cancelar_limpeza.setProperty("variant", "secundario")
        self.btn_cancelar_limpeza.setVisible(False)
        self.btn_cancelar_limpeza.clicked.connect(self.cancelar_confirmacao_limpeza)
        limp_box.addWidget(self.btn_cancelar_limpeza)

        limp_box.addStretch(1)
        self.frame_limpeza.setVisible(False)
        raiz.addWidget(self.frame_limpeza)

        self.frame_confirma_remocao = QFrame(self)
        self.frame_confirma_remocao.setProperty("variant", "card_sub")
        rem_box = QHBoxLayout(self.frame_confirma_remocao)
        rem_box.setContentsMargins(10, 6, 10, 6)
        rem_box.setSpacing(6)

        self.lbl_confirma_remocao = QLabel("", self.frame_confirma_remocao)
        self.lbl_confirma_remocao.setProperty("role", "erro")
        self.lbl_confirma_remocao.setProperty("typo", "meta")
        self.lbl_confirma_remocao.setWordWrap(True)
        rem_box.addWidget(self.lbl_confirma_remocao, 1)

        self.btn_confirmar_remocao = QPushButton("Confirmar Remoção", self.frame_confirma_remocao)
        self.btn_confirmar_remocao.setProperty("variant", "perigo")
        self.btn_confirmar_remocao.clicked.connect(self._executar_confirmacao_remocao)
        rem_box.addWidget(self.btn_confirmar_remocao)

        self.btn_cancelar_remocao = QPushButton("Cancelar", self.frame_confirma_remocao)
        self.btn_cancelar_remocao.setProperty("variant", "secundario")
        self.btn_cancelar_remocao.clicked.connect(self.cancelar_confirmacao_remocao)
        rem_box.addWidget(self.btn_cancelar_remocao)

        self.frame_confirma_remocao.setVisible(False)
        raiz.addWidget(self.frame_confirma_remocao)

    def atualizar_resumo(
        self,
        texto_resumo: str,
        botao_continuar_texto: Optional[str],
        tem_continuar: bool,
        recolhido: bool,
        assistidos_com_video: int,
        botao_limpar_texto: Optional[str],
        progresso_ratio: float = 0.0,
    ) -> None:
        """Sincroniza metricas recolhidas e botoes de acao rapida e limpeza."""
        self.lbl_resumo_metricas.setText(texto_resumo)
        ratio = min(1.0, max(0.0, float(progresso_ratio)))
        self.barra_progresso_obra.setValue(int(round(ratio * 1000)))
        if tem_continuar and botao_continuar_texto:
            self.btn_continuar_rapido.setText(botao_continuar_texto)
            self.btn_continuar_rapido.setVisible(True)
        else:
            self.btn_continuar_rapido.setVisible(False)

        self.frame_resumo.setVisible(recolhido)

        if assistidos_com_video > 0 and botao_limpar_texto:
            self.btn_limpar_assistidos.setText(botao_limpar_texto)
            self.btn_limpar_assistidos.setEnabled(True)
            self.frame_limpeza.setVisible(True)
        else:
            self.cancelar_confirmacao_limpeza()
            self.frame_limpeza.setVisible(False)

    def iniciar_confirmacao_limpeza(self) -> None:
        """Exibe botoes inline para confirmar exclusao dos videos assistidos."""
        self._confirmando_limpeza = True
        self.btn_limpar_assistidos.setVisible(False)
        self.lbl_confirma_limpeza.setText("Remover vídeos já assistidos da Biblioteca?")
        self.lbl_confirma_limpeza.setVisible(True)
        self.btn_confirmar_limpeza.setVisible(True)
        self.btn_cancelar_limpeza.setVisible(True)

    def cancelar_confirmacao_limpeza(self) -> None:
        """Restaura o botao inicial de limpeza sem apagar arquivos."""
        self._confirmando_limpeza = False
        self.btn_limpar_assistidos.setVisible(True)
        self.lbl_confirma_limpeza.setVisible(False)
        self.btn_confirmar_limpeza.setVisible(False)
        self.btn_cancelar_limpeza.setVisible(False)

    def _executar_confirmacao_limpeza(self) -> None:
        self.cancelar_confirmacao_limpeza()
        self._on_confirm_clean()

    def iniciar_confirmacao_remocao(self, titulo_anime: str) -> None:
        """Exibe barra inline para confirmar remocao da obra da Watchlist."""
        self._confirmando_remocao = True
        self.lbl_confirma_remocao.setText(
            f"Remover '{titulo_anime}' da Watchlist (mantendo arquivos na Biblioteca)?"
        )
        self.frame_confirma_remocao.setVisible(True)

    def cancelar_confirmacao_remocao(self) -> None:
        """Oculta a confirmacao inline de remocao da obra."""
        self._confirmando_remocao = False
        self.frame_confirma_remocao.setVisible(False)

    def _executar_confirmacao_remocao(self) -> None:
        self.cancelar_confirmacao_remocao()
        self._on_confirm_remove()
