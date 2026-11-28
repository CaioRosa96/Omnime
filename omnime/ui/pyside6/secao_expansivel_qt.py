"""Componente reutilizavel de secao expansivel (Progressive Disclosure) para PySide6."""
from __future__ import annotations

from typing import Optional

from PySide6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget


class SecaoExpansivelQt(QWidget):
    """Bloco colapsavel DRY com botao de alternancia, resumo opcional e area de conteudo."""

    def __init__(
        self,
        parent: QWidget,
        titulo_fechado: str,
        titulo_aberto: Optional[str] = None,
        resumo_inicial: str = "",
        expandida: bool = False,
    ) -> None:
        super().__init__(parent)
        self._titulo_fechado = titulo_fechado
        self._titulo_aberto = titulo_aberto or titulo_fechado.replace("▸", "▾")
        self._expandida = bool(expandida)

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 2, 0, 0)
        raiz.setSpacing(6)

        self.btn_toggle = QPushButton(self)
        self.btn_toggle.setProperty("variant", "secundario")
        self.btn_toggle.clicked.connect(self.alternar)
        raiz.addWidget(self.btn_toggle)

        self.lbl_resumo = QLabel(resumo_inicial, self)
        self.lbl_resumo.setProperty("role", "secundario")
        self.lbl_resumo.setProperty("typo", "meta")
        self.lbl_resumo.setWordWrap(True)
        self.lbl_resumo.setVisible(bool(resumo_inicial) and not self._expandida)
        raiz.addWidget(self.lbl_resumo)

        self.conteudo = QWidget(self)
        self.layout_conteudo = QVBoxLayout(self.conteudo)
        self.layout_conteudo.setContentsMargins(8, 2, 0, 2)
        self.layout_conteudo.setSpacing(6)
        raiz.addWidget(self.conteudo)

        self.definir_expandida(self._expandida)

    @property
    def expandida(self) -> bool:
        """Indica se o conteudo avancado esta expandido."""
        return self._expandida

    def alternar(self) -> None:
        """Alterna o estado expandido/recolhido da secao."""
        self.definir_expandida(not self._expandida)

    def definir_expandida(self, ativa: bool) -> None:
        """Define explicitamente se o conteudo avancado deve ficar visivel."""
        self._expandida = bool(ativa)
        self.conteudo.setVisible(self._expandida)
        self.btn_toggle.setText(self._titulo_aberto if self._expandida else self._titulo_fechado)
        tem_resumo = bool(self.lbl_resumo.text().strip())
        self.lbl_resumo.setVisible(tem_resumo and not self._expandida)

    def definir_resumo(self, texto: str) -> None:
        """Atualiza o resumo exibido enquanto a secao permanece recolhida."""
        self.lbl_resumo.setText(texto)
        self.lbl_resumo.setVisible(bool(texto.strip()) and not self._expandida)
