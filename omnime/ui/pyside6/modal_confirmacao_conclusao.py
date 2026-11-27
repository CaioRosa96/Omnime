"""Modal PySide6 para confirmacao de conclusao e exclusao segura do arquivo assistido."""
from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)


class ModalConfirmacaoConclusaoQt(QDialog):
    """Confirma conclusao do episodio oferecendo exclusao da Biblioteca e preferencia global."""

    def __init__(
        self,
        parent=None,
        titulo_episodio: str = "",
        possui_arquivo_video: bool = True,
        sempre_excluir_padrao: bool = False,
        on_confirm: Optional[Callable[[bool, bool], None]] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Confirmar Conclusao")
        self.setModal(True)
        self.setMinimumWidth(420)
        self._titulo_episodio = titulo_episodio
        self._possui_arquivo_video = bool(possui_arquivo_video)
        self._sempre_excluir_padrao = bool(sempre_excluir_padrao)
        self._on_confirm = on_confirm
        self._construir_widgets()

    def _construir_widgets(self) -> None:
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(16, 16, 16, 16)
        raiz.setSpacing(10)

        self.lbl_titulo = QLabel("Confirmar Conclusao", self)
        self.lbl_titulo.setProperty("typo", "titulo_modal")
        raiz.addWidget(self.lbl_titulo)

        self.lbl_episodio = QLabel(self._titulo_episodio, self)
        self.lbl_episodio.setProperty("role", "secundario")
        self.lbl_episodio.setWordWrap(True)
        raiz.addWidget(self.lbl_episodio)

        self.chk_excluir_atual = QCheckBox(
            "Excluir arquivo de video da Biblioteca agora", self
        )
        self.chk_sempre_excluir = QCheckBox(
            "Sempre excluir automaticamente ao concluir episodios", self
        )

        if self._possui_arquivo_video:
            self.chk_excluir_atual.setChecked(True)
            self.chk_sempre_excluir.setChecked(self._sempre_excluir_padrao)
            raiz.addWidget(self.chk_excluir_atual)
            raiz.addWidget(self.chk_sempre_excluir)
        else:
            self.chk_excluir_atual.setChecked(False)
            self.chk_sempre_excluir.setChecked(False)
            self.chk_excluir_atual.setVisible(False)
            self.chk_sempre_excluir.setVisible(False)
            self.lbl_sem_video = QLabel(
                "Nenhum arquivo processado na Biblioteca sera removido.", self
            )
            self.lbl_sem_video.setProperty("role", "escuro")
            self.lbl_sem_video.setWordWrap(True)
            raiz.addWidget(self.lbl_sem_video)

        rodape = QHBoxLayout()
        rodape.addStretch(1)
        self.btn_cancelar = QPushButton("Cancelar", self)
        self.btn_cancelar.setProperty("variant", "secundario")
        self.btn_cancelar.clicked.connect(self.reject)
        rodape.addWidget(self.btn_cancelar)

        self.btn_confirmar = QPushButton("Confirmar", self)
        self.btn_confirmar.setProperty("variant", "sucesso")
        self.btn_confirmar.clicked.connect(self._confirmar)
        rodape.addWidget(self.btn_confirmar)
        raiz.addLayout(rodape)

    def _confirmar(self) -> None:
        excluir = self._possui_arquivo_video and self.chk_excluir_atual.isChecked()
        sempre = self._possui_arquivo_video and self.chk_sempre_excluir.isChecked()
        if self._on_confirm is not None:
            self._on_confirm(excluir, sempre)
        self.accept()
