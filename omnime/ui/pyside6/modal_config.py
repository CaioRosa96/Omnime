"""Modal PySide6 de Configuracoes do Sistema com abas Geral, Integracoes e Sobre."""
from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ...contratos_ui import AppConfigDTO, ControladorViewPort
from .modal_config_armazenamento import construir_secao_armazenamento_qt
from .modal_config_atalhos import EditorAtalhosQt
from .modal_config_sidecar import GestorAcoesSidecarQt, construir_secao_sidecar_qt
from .modal_config_sobre import construir_aba_sobre_qt


class ModalConfiguracoesQt(QDialog):
    """Configura biblioteca, qBittorrent, ferramentas sidecar e Modo Desenvolvedor."""

    def __init__(
        self,
        parent=None,
        config_atual: Optional[AppConfigDTO] = None,
        on_save: Optional[Callable[[AppConfigDTO], None]] = None,
        controller: Optional[ControladorViewPort] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Configuracoes do Omnime")
        self.setModal(True)
        self.resize(650, 620)
        self.setMinimumSize(540, 480)
        self._config_atual = config_atual or AppConfigDTO("", "", "", "http://127.0.0.1:8080", "admin", "")
        self._on_save = on_save
        self._controller = controller
        self._gestor_sidecar: Optional[GestorAcoesSidecarQt] = None
        self._construir_widgets()

    def _construir_widgets(self) -> None:
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(14, 14, 14, 14)
        raiz.setSpacing(10)

        self.tabview = QTabWidget(self)
        tab_geral = QWidget(self.tabview)
        tab_integ = QWidget(self.tabview)
        self.editor_atalhos = EditorAtalhosQt(
            self.tabview,
            atalhos_iniciais=self._config_atual.shortcuts,
            on_conflict_change=self._ao_alterar_conflito_atalhos,
        )
        tab_sobre = QWidget(self.tabview)

        self._construir_aba_geral(tab_geral)
        self._construir_aba_integracoes(tab_integ)
        construir_aba_sobre_qt(tab_sobre, QVBoxLayout(tab_sobre), self._controller)

        self.tabview.addTab(tab_geral, "Geral")
        self.tabview.addTab(tab_integ, "Integrações")
        self.tabview.addTab(self.editor_atalhos, "Atalhos")
        self.tabview.addTab(tab_sobre, "Sobre")
        raiz.addWidget(self.tabview, 1)

        rodape = QHBoxLayout()
        rodape.addStretch(1)
        self.btn_cancelar = QPushButton("Cancelar", self)
        self.btn_cancelar.setProperty("variant", "secundario")
        self.btn_cancelar.clicked.connect(self.reject)
        rodape.addWidget(self.btn_cancelar)

        self.btn_salvar = QPushButton("Salvar Configuracoes", self)
        self.btn_salvar.setProperty("variant", "sucesso")
        self.btn_salvar.clicked.connect(self._salvar)
        rodape.addWidget(self.btn_salvar)
        raiz.addLayout(rodape)
        self._ao_alterar_conflito_atalhos(bool(self.editor_atalhos.lbl_conflito.isVisible()))

    def _construir_aba_geral(self, aba: QWidget) -> None:
        layout = QVBoxLayout(aba)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)

        refs = construir_secao_armazenamento_qt(aba, layout, self._config_atual, self._controller)
        self.entry_library: QLineEdit = refs["entry_library"]  # type: ignore[assignment]
        self.entry_temp_downloads: QLineEdit = refs["entry_temp_downloads"]  # type: ignore[assignment]
        self.chk_auto_delete: QCheckBox = refs["chk_auto_delete"]  # type: ignore[assignment]
        self.btn_deduplicar_hardlinks: QPushButton = refs["btn_deduplicar_hardlinks"]  # type: ignore[assignment]
        self.btn_mover_temp_legado: QPushButton = refs["btn_mover_temp_legado"]  # type: ignore[assignment]
        self.lbl_status_biblioteca: QLabel = refs["lbl_status_biblioteca"]  # type: ignore[assignment]

        card_dev = QFrame(aba)
        card_dev.setProperty("variant", "card")
        box_dev = QVBoxLayout(card_dev)
        box_dev.setContentsMargins(12, 10, 12, 10)
        box_dev.setSpacing(6)
        self.chk_traduzir_sinopses = QCheckBox(
            "Traduzir sinopses automaticamente para PT-BR", card_dev
        )
        self.chk_traduzir_sinopses.setChecked(bool(self._config_atual.auto_translate_synopses))
        box_dev.addWidget(self.chk_traduzir_sinopses)

        self.chk_dev_mode = QCheckBox("Modo Desenvolvedor (logs tecnicos, IDs e diagnostico)", card_dev)
        self.chk_dev_mode.setChecked(bool(self._config_atual.dev_mode))
        box_dev.addWidget(self.chk_dev_mode)
        layout.addWidget(card_dev)
        layout.addStretch(1)

    def _construir_aba_integracoes(self, aba: QWidget) -> None:
        raiz = QVBoxLayout(aba)
        raiz.setContentsMargins(6, 6, 6, 6)

        scroll = QScrollArea(aba)
        scroll.setWidgetResizable(True)
        conteudo = QWidget(scroll)
        conteudo.setObjectName("ScrollContent")
        layout = QVBoxLayout(conteudo)
        layout.setContentsMargins(6, 6, 10, 10)
        layout.setSpacing(10)

        self.entry_mpchc = QLineEdit(self._config_atual.mpchc_exe_path or "", conteudo)
        self.entry_tradutor = QLineEdit(self._config_atual.tradutor_exe_path or "", conteudo)
        self.entry_tradutor_python = QLineEdit(self._config_atual.tradutor_python_path or "", conteudo)
        self._gestor_sidecar = construir_secao_sidecar_qt(
            conteudo,
            layout,
            self._controller,
            self.entry_mpchc,
            self.entry_tradutor,
            self.entry_tradutor_python,
        )

        card_qb = QFrame(conteudo)
        card_qb.setProperty("variant", "card")
        box_qb = QVBoxLayout(card_qb)
        box_qb.setContentsMargins(12, 10, 12, 10)
        lbl_qb = QLabel("qBittorrent WebUI", card_qb)
        lbl_qb.setProperty("typo", "titulo_card")
        box_qb.addWidget(lbl_qb)

        form_qb = QFormLayout()
        form_qb.setSpacing(6)
        self.entry_qb_url = QLineEdit(self._config_atual.qb_url, card_qb)
        self.entry_qb_user = QLineEdit(self._config_atual.qb_username, card_qb)
        self.entry_qb_pass = QLineEdit(self._config_atual.qb_password, card_qb)
        self.entry_qb_pass.setEchoMode(QLineEdit.EchoMode.Password)
        form_qb.addRow("URL WebUI:", self.entry_qb_url)
        form_qb.addRow("Usuario:", self.entry_qb_user)
        form_qb.addRow("Senha:", self.entry_qb_pass)
        box_qb.addLayout(form_qb)
        layout.addWidget(card_qb)
        layout.addStretch(1)

        scroll.setWidget(conteudo)
        raiz.addWidget(scroll)

    def _ao_alterar_conflito_atalhos(self, tem_conflito: bool) -> None:
        if hasattr(self, "btn_salvar"):
            self.btn_salvar.setEnabled(not tem_conflito)

    def obter_config_construida(self) -> AppConfigDTO:
        """Constroi AppConfigDTO a partir dos valores preenchidos no formulario."""
        return AppConfigDTO(
            library_dir=self.entry_library.text().strip(),
            tradutor_exe_path=self.entry_tradutor.text().strip(),
            mpchc_exe_path=self.entry_mpchc.text().strip(),
            qb_url=self.entry_qb_url.text().strip(),
            qb_username=self.entry_qb_user.text().strip(),
            qb_password=self.entry_qb_pass.text(),
            auto_delete_watched_video=self.chk_auto_delete.isChecked(),
            tradutor_python_path=self.entry_tradutor_python.text().strip(),
            dev_mode=self.chk_dev_mode.isChecked(),
            temp_downloads_dir=self.entry_temp_downloads.text().strip(),
            auto_translate_synopses=self.chk_traduzir_sinopses.isChecked(),
            shortcuts=self.editor_atalhos.obter_atalhos(),
        )

    def _salvar(self) -> None:
        cfg = self.obter_config_construida()
        if self._on_save is not None:
            self._on_save(cfg)
        self.accept()
