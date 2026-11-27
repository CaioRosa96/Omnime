"""Modal PySide6 para escolha de tema visual com aplicacao ao vivo."""
from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from ...presentation.theme_tokens import TEMAS, resolver_chave_tema
from .tema_qss import aplicar_propriedade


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

        self.lbl_titulo = QLabel("Aparencia e Temas", self)
        self.lbl_titulo.setProperty("typo", "titulo_modal")
        raiz.addWidget(self.lbl_titulo)

        self.lbl_sub = QLabel(
            "Escolha um tema para aplicar imediatamente em toda a interface:", self
        )
        self.lbl_sub.setProperty("role", "secundario")
        self.lbl_sub.setWordWrap(True)
        raiz.addWidget(self.lbl_sub)

        for chave, paleta in TEMAS.items():
            card = QFrame(self)
            card.setProperty("variant", "card")
            linha = QHBoxLayout(card)
            linha.setContentsMargins(10, 8, 10, 8)
            linha.setSpacing(8)

            for token in ("bg_janela", "bg_card", "destaque_azul", "destaque_verde"):
                amostra = QLabel("", card)
                amostra.setFixedSize(14, 14)
                amostra.setStyleSheet(
                    f"background-color: {paleta[token]}; border: 1px solid {paleta['borda_card']};"
                )
                linha.addWidget(amostra)

            lbl_nome = QLabel(str(paleta["nome"]), card)
            lbl_nome.setProperty("typo", "titulo_episodio")
            linha.addWidget(lbl_nome, 1)

            btn = QPushButton("Aplicar", card)
            btn.clicked.connect(lambda _chk=False, c=chave: self._selecionar_tema(c))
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
