"""Aba PySide6 de configuracao e personalizacao de atalhos de teclado."""
from __future__ import annotations

from typing import Callable, Mapping, Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
    QKeySequenceEdit,
)

from ...presentation.shortcuts import (
    ATALHOS_PADRAO,
    ESPECIFICACOES_ATALHOS,
    detectar_conflitos_atalhos,
    mesclar_atalhos_personalizados,
    normalizar_sequencia_atalho,
)


class EditorAtalhosQt(QWidget):
    """Painel de edicao de atalhos com validacao de conflitos em tempo real."""

    def __init__(
        self,
        parent=None,
        atalhos_iniciais: Optional[Mapping[str, str]] = None,
        on_conflict_change: Optional[Callable[[bool], None]] = None,
    ) -> None:
        super().__init__(parent)
        self._on_conflict_change = on_conflict_change
        self._editores: dict[str, QKeySequenceEdit] = {}
        self._inicial = mesclar_atalhos_personalizados(atalhos_iniciais)
        self._construir_widgets()
        self.definir_atalhos(self._inicial)

    def _construir_widgets(self) -> None:
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(8, 8, 8, 8)
        raiz.setSpacing(8)

        topo = QHBoxLayout()
        lbl_info = QLabel(
            "Clique no campo desejado e pressione a nova combinacao de teclas.", self
        )
        lbl_info.setProperty("role", "secundario")
        lbl_info.setWordWrap(True)
        topo.addWidget(lbl_info, 1)

        self.btn_restaurar_padroes = QPushButton("Restaurar Padroes", self)
        self.btn_restaurar_padroes.setProperty("variant", "secundario")
        self.btn_restaurar_padroes.clicked.connect(self.restaurar_padroes)
        topo.addWidget(self.btn_restaurar_padroes)
        raiz.addLayout(topo)

        self.lbl_conflito = QLabel("", self)
        self.lbl_conflito.setProperty("role", "erro")
        self.lbl_conflito.setWordWrap(True)
        self.lbl_conflito.setVisible(False)
        raiz.addWidget(self.lbl_conflito)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        conteudo = QWidget(scroll)
        conteudo.setObjectName("ScrollContent")
        box = QVBoxLayout(conteudo)
        box.setContentsMargins(2, 2, 6, 8)
        box.setSpacing(8)
        box.setAlignment(Qt.AlignmentFlag.AlignTop)

        categorias: dict[str, list] = {}
        for spec in ESPECIFICACOES_ATALHOS:
            categorias.setdefault(spec.categoria, []).append(spec)

        for cat, specs in categorias.items():
            card = QFrame(conteudo)
            card.setProperty("variant", "card")
            card_box = QVBoxLayout(card)
            card_box.setContentsMargins(10, 8, 10, 8)
            card_box.setSpacing(6)

            lbl_cat = QLabel(cat, card)
            lbl_cat.setProperty("typo", "titulo_card")
            card_box.addWidget(lbl_cat)

            for spec in specs:
                linha = QHBoxLayout()
                linha.setSpacing(8)

                lbl_rotulo = QLabel(spec.rotulo, card)
                linha.addWidget(lbl_rotulo, 1)

                editor = QKeySequenceEdit(card)
                editor.setFixedWidth(160)
                editor.keySequenceChanged.connect(lambda _seq, _id=spec.acao_id: self._validar_conflitos())
                linha.addWidget(editor)
                self._editores[spec.acao_id] = editor

                btn_limpar = QPushButton("Limpar", card)
                btn_limpar.setProperty("variant", "secundario")
                btn_limpar.clicked.connect(lambda _chk=False, ed=editor: ed.clear())
                linha.addWidget(btn_limpar)

                card_box.addLayout(linha)
            box.addWidget(card)

        scroll.setWidget(conteudo)
        raiz.addWidget(scroll, 1)

    def definir_atalhos(self, mapa: Mapping[str, str]) -> None:
        """Preenche os campos QKeySequenceEdit a partir do mapeamento informado."""
        mesclado = mesclar_atalhos_personalizados(mapa)
        for acao_id, editor in self._editores.items():
            seq = normalizar_sequencia_atalho(mesclado.get(acao_id, ""))
            editor.blockSignals(True)
            editor.setKeySequence(QKeySequence(seq) if seq else QKeySequence())
            editor.blockSignals(False)
        self._validar_conflitos()

    def restaurar_padroes(self) -> None:
        """Restaura todas as combinacoes para os valores padrao de fabrica."""
        self.definir_atalhos(ATALHOS_PADRAO)

    def obter_atalhos(self) -> dict[str, str]:
        """Retorna o dicionario de atalhos editados pelo usuario."""
        resultado: dict[str, str] = {}
        for acao_id, editor in self._editores.items():
            seq_txt = editor.keySequence().toString(QKeySequence.SequenceFormat.PortableText)
            resultado[acao_id] = normalizar_sequencia_atalho(seq_txt)
        return resultado

    def _validar_conflitos(self) -> None:
        conflitos = detectar_conflitos_atalhos(self.obter_atalhos())
        tem_conflito = bool(conflitos)
        if tem_conflito:
            partes = [f"{seq}: {', '.join(rotulos)}" for seq, rotulos in conflitos.items()]
            self.lbl_conflito.setText("Conflito de atalhos detectado -> " + " | ".join(partes))
            self.lbl_conflito.setVisible(True)
        else:
            self.lbl_conflito.clear()
            self.lbl_conflito.setVisible(False)
        if self._on_conflict_change is not None:
            self._on_conflict_change(tem_conflito)
