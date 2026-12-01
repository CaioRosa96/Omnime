"""Modal PySide6 nao-bloqueante para exibir resultado de migracao da Biblioteca."""
from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from ...presentation.contracts import LibraryMigrationResultDTO


def _formatar_mb_gb(qtd_bytes: int) -> str:
    mb = max(0, int(qtd_bytes)) / (1024.0 * 1024.0)
    if mb >= 1024.0:
        return f"{mb / 1024.0:.2f} GB"
    return f"{mb:.1f} MB"


class ModalAvisoMigracaoQt(QDialog):
    """Apresenta resultado, espaco disponivel e caminhos apos alteracao da Biblioteca."""

    def __init__(self, parent=None, result: LibraryMigrationResultDTO | None = None) -> None:
        super().__init__(parent)
        self._result = result or LibraryMigrationResultDTO(
            success=True,
            has_enough_space=True,
            old_library_dir="",
            new_library_dir="",
            moved_files_count=0,
            required_bytes=0,
            available_bytes=0,
            temp_downloads_dir="",
            message="",
        )
        self.setModal(False)
        self.setMinimumWidth(480)
        self._construir_widgets()

    def _construir_widgets(self) -> None:
        res = self._result
        if res.success:
            titulo = "Biblioteca Atualizada"
        elif not res.has_enough_space:
            titulo = "Espaco Insuficiente para Migracao"
        else:
            titulo = "Aviso de Migracao da Biblioteca"

        self.setWindowTitle(titulo)
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(16, 16, 16, 16)
        raiz.setSpacing(10)

        self.lbl_titulo = QLabel(titulo, self)
        self.lbl_titulo.setProperty("typo", "titulo_modal")
        if not res.success:
            self.lbl_titulo.setProperty("role", "erro")
        raiz.addWidget(self.lbl_titulo)

        self.lbl_msg = QLabel(res.message or "Operacao concluida.", self)
        self.lbl_msg.setWordWrap(True)
        raiz.addWidget(self.lbl_msg)

        detalhes = QFrame(self)
        detalhes.setProperty("variant", "card")
        box = QVBoxLayout(detalhes)
        box.setContentsMargins(10, 8, 10, 8)
        box.setSpacing(4)
        linhas = [
            f"Origem: {res.old_library_dir or '-'}",
            f"Destino: {res.new_library_dir or '-'}",
            f"Downloads temporarios: {res.temp_downloads_dir or '-'}",
            f"Arquivos movidos: {res.moved_files_count}",
            f"Necessario / Disponivel: {_formatar_mb_gb(res.required_bytes)} / {_formatar_mb_gb(res.available_bytes)}",
        ]
        for texto in linhas:
            lbl = QLabel(texto, detalhes)
            lbl.setProperty("role", "secundario")
            lbl.setWordWrap(True)
            box.addWidget(lbl)
        if res.errors:
            lbl_err = QLabel("Erros: " + "; ".join(res.errors[:5]), detalhes)
            lbl_err.setProperty("role", "erro")
            lbl_err.setWordWrap(True)
            box.addWidget(lbl_err)
        raiz.addWidget(detalhes)

        rodape = QHBoxLayout()
        rodape.addStretch(1)
        self.btn_fechar = QPushButton("Fechar", self)
        self.btn_fechar.setProperty("variant", "primario")
        self.btn_fechar.clicked.connect(self.close)
        rodape.addWidget(self.btn_fechar)
        raiz.addLayout(rodape)
