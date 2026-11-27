"""Secao PySide6 de Armazenamento, Biblioteca e otimizacao de hardlinks."""
from __future__ import annotations

from typing import Optional

from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ...contratos_ui import (
    AppConfigDTO,
    ControladorViewPort,
    LibraryMigrationResultDTO,
    LibraryOptimizationResultDTO,
)
from .seguranca_qt import widget_qt_valido


def construir_secao_armazenamento_qt(
    parent: QWidget,
    layout_destino: QVBoxLayout,
    config_atual: AppConfigDTO,
    controller: Optional[ControladorViewPort],
) -> dict[str, object]:
    """Cria os campos de Biblioteca, temp downloads, auto-delete e acoes de disco."""
    card = QFrame(parent)
    card.setProperty("variant", "card")
    box = QVBoxLayout(card)
    box.setContentsMargins(12, 10, 12, 10)
    box.setSpacing(8)

    lbl_secao = QLabel("Armazenamento e Biblioteca", card)
    lbl_secao.setProperty("typo", "titulo_card")
    box.addWidget(lbl_secao)

    lbl_bib = QLabel("Pasta da Biblioteca (videos finais em Hardlink ou Remux):", card)
    lbl_bib.setProperty("role", "secundario")
    box.addWidget(lbl_bib)

    linha_bib = QHBoxLayout()
    entry_library = QLineEdit(config_atual.library_dir, card)
    linha_bib.addWidget(entry_library, 1)
    btn_procurar_bib = QPushButton("Procurar", card)
    btn_procurar_bib.clicked.connect(
        lambda: _selecionar_diretorio(parent, "Selecionar Pasta da Biblioteca", entry_library)
    )
    linha_bib.addWidget(btn_procurar_bib)
    box.addLayout(linha_bib)

    lbl_temp = QLabel(
        "Pasta de Downloads Temporarios / Seeding (vazio = pasta irma *_temp_downloads):", card
    )
    lbl_temp.setProperty("role", "secundario")
    box.addWidget(lbl_temp)

    linha_temp = QHBoxLayout()
    entry_temp_downloads = QLineEdit(config_atual.temp_downloads_dir, card)
    entry_temp_downloads.setPlaceholderText("Automatico (irmao da Biblioteca)")
    linha_temp.addWidget(entry_temp_downloads, 1)
    btn_procurar_temp = QPushButton("Procurar", card)
    btn_procurar_temp.clicked.connect(
        lambda: _selecionar_diretorio(
            parent, "Selecionar Pasta de Downloads Temporarios", entry_temp_downloads
        )
    )
    linha_temp.addWidget(btn_procurar_temp)
    box.addLayout(linha_temp)

    chk_auto_delete = QCheckBox(
        "Excluir automaticamente o video da Biblioteca ao concluir (>= 85% assistido)", card
    )
    chk_auto_delete.setChecked(bool(config_atual.auto_delete_watched_video))
    box.addWidget(chk_auto_delete)

    linha_acoes = QHBoxLayout()
    btn_deduplicar_hardlinks = QPushButton("Deduplicar Biblioteca (Hardlinks)", card)
    btn_mover_temp_legado = QPushButton("Migrar _temp_downloads Legado", card)
    linha_acoes.addWidget(btn_deduplicar_hardlinks)
    linha_acoes.addWidget(btn_mover_temp_legado)
    linha_acoes.addStretch(1)
    box.addLayout(linha_acoes)

    lbl_status_biblioteca = QLabel("", card)
    lbl_status_biblioteca.setProperty("role", "secundario")
    lbl_status_biblioteca.setWordWrap(True)
    lbl_status_biblioteca.setVisible(False)
    box.addWidget(lbl_status_biblioteca)

    def _otimizar() -> None:
        if controller is None:
            return
        btn_deduplicar_hardlinks.setEnabled(False)
        lbl_status_biblioteca.setText("Otimizando hardlinks na Biblioteca...")
        lbl_status_biblioteca.setVisible(True)

        def _fim(res: LibraryOptimizationResultDTO) -> None:
            if not (widget_qt_valido(card) and widget_qt_valido(btn_deduplicar_hardlinks)):
                return
            btn_deduplicar_hardlinks.setEnabled(True)
            lbl_status_biblioteca.setText(res.mensagem)
            lbl_status_biblioteca.setVisible(True)

        controller.otimizar_hardlinks_biblioteca(_fim)

    def _migrar_legado() -> None:
        if controller is None:
            return
        btn_mover_temp_legado.setEnabled(False)
        lbl_status_biblioteca.setText("Migrando _temp_downloads legado...")
        lbl_status_biblioteca.setVisible(True)

        def _fim(res: LibraryMigrationResultDTO) -> None:
            if not (widget_qt_valido(card) and widget_qt_valido(btn_mover_temp_legado)):
                return
            btn_mover_temp_legado.setEnabled(True)
            lbl_status_biblioteca.setText(res.message)
            lbl_status_biblioteca.setVisible(True)

        controller.migrar_temp_downloads_legado(_fim)

    btn_deduplicar_hardlinks.clicked.connect(_otimizar)
    btn_mover_temp_legado.clicked.connect(_migrar_legado)
    layout_destino.addWidget(card)

    return {
        "entry_library": entry_library,
        "entry_temp_downloads": entry_temp_downloads,
        "chk_auto_delete": chk_auto_delete,
        "btn_deduplicar_hardlinks": btn_deduplicar_hardlinks,
        "btn_mover_temp_legado": btn_mover_temp_legado,
        "lbl_status_biblioteca": lbl_status_biblioteca,
    }


def _selecionar_diretorio(parent: QWidget, titulo: str, entry: QLineEdit) -> None:
    pasta = QFileDialog.getExistingDirectory(parent, titulo, entry.text().strip() or "")
    if pasta:
        entry.setText(pasta)
