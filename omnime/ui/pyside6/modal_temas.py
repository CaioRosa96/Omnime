"""Modal PySide6 para escolha de tema visual com aplicacao ao vivo."""
from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from ...presentation.theme_tokens import TEMAS, TEMAS_SUPORTADOS, resolver_chave_tema
from .tema_qss import aplicar_propriedade


class _CardTemaQt(QFrame):
    """Card clicavel de selecao de tema visual."""

    def __init__(self, parent=None, on_click: Optional[Callable[[], None]] = None) -> None:
        super().__init__(parent)
        self._on_click = on_click
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._on_click is not None:
            self._on_click()
            event.accept()
            return
        super().mousePressEvent(event)


class ModalTemasQt(QDialog):
    """Permite selecionar entre os temas Escuro, Claro, Alto Contraste e MS-DOS."""

    def __init__(
        self,
        parent=None,
        on_select_theme: Optional[Callable[[str], str]] = None,
        tema_atual: str = "escuro",
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Selecionar Tema Visual")
        self.setModal(True)
        self.setMinimumWidth(420)
        self._on_select_theme = on_select_theme
        self._tema_atual = resolver_chave_tema(tema_atual)
        self._botoes_tema: dict[str, QPushButton] = {}
        self._construir_widgets()
        self._atualizar_destaque_botoes()

    def _construir_widgets(self) -> None:
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(16, 16, 16, 16)
        raiz.setSpacing(10)

        self.lbl_titulo = QLabel("Aparência e Temas", self)
        self.lbl_titulo.setProperty("typo", "titulo_modal")
        raiz.addWidget(self.lbl_titulo)

        self.lbl_sub = QLabel(
            "Escolha um tema para aplicar imediatamente em toda a interface:", self
        )
        self.lbl_sub.setProperty("role", "secundario")
        self.lbl_sub.setWordWrap(True)
        raiz.addWidget(self.lbl_sub)

        for info in TEMAS_SUPORTADOS:
            chave = info.chave
            paleta = TEMAS[chave]
            acao_tema = self._criar_acao_tema(chave)
            card = _CardTemaQt(self, on_click=acao_tema)
            card.setProperty("variant", "card")
            linha = QHBoxLayout(card)
            linha.setContentsMargins(10, 8, 10, 8)
            linha.setSpacing(10)

            for token in ("bg_janela", "bg_card", "destaque_azul", "destaque_verde"):
                amostra = QLabel("", card)
                amostra.setFixedSize(14, 14)
                amostra.setStyleSheet(
                    f"background-color: {paleta[token]}; border: 1px solid {paleta['borda_card']};"
                )
                linha.addWidget(amostra)

            col_txt = QVBoxLayout()
            col_txt.setSpacing(2)
            lbl_nome = QLabel(info.nome, card)
            lbl_nome.setProperty("typo", "titulo_episodio")
            col_txt.addWidget(lbl_nome)

            lbl_desc = QLabel(info.descricao, card)
            lbl_desc.setProperty("role", "secundario")
            lbl_desc.setProperty("typo", "meta")
            lbl_desc.setWordWrap(True)
            col_txt.addWidget(lbl_desc)
            linha.addLayout(col_txt, 1)

            btn = QPushButton("Aplicar", card)
            btn.clicked.connect(acao_tema)
            linha.addWidget(btn)
            self._botoes_tema[chave] = btn
            raiz.addWidget(card)

        rodape = QHBoxLayout()
        rodape.addStretch(1)
        self.btn_fechar = QPushButton("Fechar", self)
        self.btn_fechar.setProperty("variant", "secundario")
        self.btn_fechar.clicked.connect(self.close)
        rodape.addWidget(self.btn_fechar)
        raiz.addLayout(rodape)

    def _criar_acao_tema(self, chave: str) -> Callable[[], None]:
        def _acionar() -> None:
            self._selecionar_tema(chave)

        return _acionar

    def _selecionar_tema(self, chave: str) -> None:
        alvo = resolver_chave_tema(chave)
        if self._on_select_theme is not None:
            alvo = resolver_chave_tema(self._on_select_theme(alvo))
        self._tema_atual = alvo
        self._atualizar_destaque_botoes()

    def _atualizar_destaque_botoes(self) -> None:
        for chave, btn in self._botoes_tema.items():
            ativo = chave == self._tema_atual
            btn.setText("Ativo" if ativo else "Aplicar")
            aplicar_propriedade(btn, "variant", "sucesso" if ativo else "primario")
