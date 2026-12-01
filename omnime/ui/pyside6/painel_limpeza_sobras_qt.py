"""Painel inline de previa e confirmacao para limpeza seletiva de sobras em disco."""
from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ...presentation.contracts import DiskStorageSummaryDTO
from ...presentation.storage_presenter import formatar_previa_limpeza_sobras


class PainelLimpezaSobrasQt(QFrame):
    """Painel inline oculto ate o usuario solicitar limpeza de sobras e orfaos."""

    def __init__(
        self,
        parent: QWidget,
        ao_confirmar: Callable[[bool, bool], None] | None = None,
        ao_cancelar: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self._ao_confirmar = ao_confirmar
        self._ao_cancelar = ao_cancelar
        self.setProperty("variant", "card")
        self.setVisible(False)
        self._construir_ui()

    def _construir_ui(self) -> None:
        box = QVBoxLayout(self)
        box.setContentsMargins(10, 8, 10, 8)
        box.setSpacing(6)

        lbl_titulo = QLabel("Limpeza de sobras e arquivos órfãos", self)
        lbl_titulo.setProperty("typo", "titulo_card")
        box.addWidget(lbl_titulo)

        self.lbl_resumo_previa = QLabel("", self)
        self.lbl_resumo_previa.setProperty("role", "secundario")
        self.lbl_resumo_previa.setProperty("typo", "meta")
        self.lbl_resumo_previa.setWordWrap(True)
        box.addWidget(self.lbl_resumo_previa)

        self.chk_sobras_temp = QCheckBox(
            "Limpar sobras de downloads e episódios já assistidos", self
        )
        self.chk_sobras_temp.setChecked(True)
        self.chk_sobras_temp.toggled.connect(self._atualizar_estado_confirmar)
        box.addWidget(self.chk_sobras_temp)

        self.chk_orfaos_bib = QCheckBox(
            "Remover vídeos na Biblioteca fora da sua Watchlist atual", self
        )
        self.chk_orfaos_bib.setChecked(False)
        self.chk_orfaos_bib.toggled.connect(self._atualizar_estado_confirmar)
        box.addWidget(self.chk_orfaos_bib)

        linha_botoes = QHBoxLayout()
        linha_botoes.addStretch(1)
        self.btn_cancelar = QPushButton("Cancelar", self)
        self.btn_cancelar.setProperty("variant", "secundario")
        self.btn_cancelar.clicked.connect(self._cancelar)
        linha_botoes.addWidget(self.btn_cancelar)

        self.btn_confirmar = QPushButton("Confirmar Limpeza", self)
        self.btn_confirmar.setProperty("variant", "perigo")
        self.btn_confirmar.clicked.connect(self._confirmar)
        linha_botoes.addWidget(self.btn_confirmar)
        box.addLayout(linha_botoes)

    def exibir_carregando(self) -> None:
        """Exibe painel em modo de preparacao enquanto calcula previa real em background."""
        self.lbl_resumo_previa.setText("Calculando tamanho das sobras em disco...")
        self.chk_sobras_temp.setEnabled(False)
        self.chk_orfaos_bib.setEnabled(False)
        self.btn_confirmar.setEnabled(False)
        self.setVisible(True)

    def aplicar_previa(self, resumo: DiskStorageSummaryDTO) -> None:
        """Preenche contadores e tamanhos reais nos checkboxes de confirmacao."""
        previa = formatar_previa_limpeza_sobras(resumo)
        self.lbl_resumo_previa.setText(previa.resumo_geral)
        self.chk_sobras_temp.setText(previa.rotulo_sobras_temp)
        self.chk_orfaos_bib.setText(previa.rotulo_orfaos_biblioteca)
        self.chk_sobras_temp.setChecked(True)
        self.chk_orfaos_bib.setChecked(False)
        self.chk_sobras_temp.setEnabled(True)
        self.chk_orfaos_bib.setEnabled(True)
        self.setVisible(True)
        self._atualizar_estado_confirmar()

    def _atualizar_estado_confirmar(self) -> None:
        marcou = self.chk_sobras_temp.isChecked() or self.chk_orfaos_bib.isChecked()
        self.btn_confirmar.setEnabled(marcou and self.chk_sobras_temp.isEnabled())

    def _confirmar(self) -> None:
        self.btn_confirmar.setEnabled(False)
        self.btn_cancelar.setEnabled(False)
        if callable(self._ao_confirmar):
            self._ao_confirmar(
                self.chk_sobras_temp.isChecked(),
                self.chk_orfaos_bib.isChecked(),
            )

    def _cancelar(self) -> None:
        self.setVisible(False)
        if callable(self._ao_cancelar):
            self._ao_cancelar()

    def reabilitar_apos_conclusao(self) -> None:
        """Restaura controles apos o termino da limpeza em background."""
        self.btn_cancelar.setEnabled(True)
        self.chk_sobras_temp.setEnabled(True)
        self.chk_orfaos_bib.setEnabled(True)
        self.setVisible(False)
        self._atualizar_estado_confirmar()
