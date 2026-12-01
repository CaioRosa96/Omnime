"""Modal PySide6 de Configuracoes do Sistema com abas Geral, Integracoes e Sobre."""
from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ...presentation.contracts import (
    AppConfigDTO,
    AtualizacaoControllerPort,
    ConfiguracaoControllerPort,
    ControladorViewPort,
    FerramentasControllerPort,
    SystemStatusDTO,
    resolver_subcontrolador_isp,
)
from .modal_config_armazenamento import construir_secao_armazenamento_qt
from .modal_config_atalhos import EditorAtalhosQt
from .modal_config_qbittorrent import SecaoQBittorrentQt
from .modal_config_sidecar import GestorAcoesSidecarQt, construir_secao_sidecar_qt
from .modal_config_sobre import construir_aba_sobre_qt


class ModalConfiguracoesQt(QDialog):
    """Configura biblioteca, qBittorrent, ferramentas sidecar e Modo Desenvolvedor."""

    def __init__(
        self,
        parent=None,
        config_atual: AppConfigDTO | None = None,
        on_save: Callable[[AppConfigDTO], None] | None = None,
        controller: ControladorViewPort | None = None,
        aba_inicial: int = 0,
        status_sistema: SystemStatusDTO | None = None,
        *,
        config_controller: ConfiguracaoControllerPort | None = None,
        ferramentas_controller: FerramentasControllerPort | None = None,
        atualizacao_controller: AtualizacaoControllerPort | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Configurações do Omnime")
        self.setModal(True)
        self.resize(650, 620)
        self.setMinimumSize(540, 480)
        self._config_atual = config_atual or AppConfigDTO("", "", "", "http://127.0.0.1:8080", "admin", "")
        self._on_save = on_save
        self._config_ctrl: ConfiguracaoControllerPort | None = (
            config_controller
            if config_controller is not None
            else resolver_subcontrolador_isp(controller, "configuracao", ConfiguracaoControllerPort)
        )
        self._ferramentas_ctrl: FerramentasControllerPort | None = (
            ferramentas_controller
            if ferramentas_controller is not None
            else resolver_subcontrolador_isp(controller, "ferramentas", FerramentasControllerPort)
        )
        self._atualizacao_ctrl: AtualizacaoControllerPort | None = (
            atualizacao_controller
            if atualizacao_controller is not None
            else resolver_subcontrolador_isp(controller, "atualizacao", AtualizacaoControllerPort)
        )
        self._aba_inicial = int(aba_inicial)
        self._status_sistema = status_sistema
        self._gestor_sidecar: GestorAcoesSidecarQt | None = None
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
        construir_aba_sobre_qt(
            tab_sobre,
            QVBoxLayout(tab_sobre),
            config_controller=self._config_ctrl,
            atualizacao_controller=self._atualizacao_ctrl,
        )

        self.tabview.addTab(tab_geral, "Geral")
        self.tabview.addTab(tab_integ, "Integrações")
        self.tabview.addTab(self.editor_atalhos, "Atalhos")
        self.tabview.addTab(tab_sobre, "Sobre")
        if 0 <= self._aba_inicial < self.tabview.count():
            self.tabview.setCurrentIndex(self._aba_inicial)
        raiz.addWidget(self.tabview, 1)

        rodape = QHBoxLayout()
        rodape.addStretch(1)
        self.btn_cancelar = QPushButton("Cancelar", self)
        self.btn_cancelar.setProperty("variant", "secundario")
        self.btn_cancelar.clicked.connect(self.reject)
        rodape.addWidget(self.btn_cancelar)

        self.btn_salvar = QPushButton("Salvar Configurações", self)
        self.btn_salvar.setProperty("variant", "sucesso")
        self.btn_salvar.clicked.connect(self._salvar)
        rodape.addWidget(self.btn_salvar)
        raiz.addLayout(rodape)
        self._ao_alterar_conflito_atalhos(bool(self.editor_atalhos.lbl_conflito.isVisible()))

    def _construir_aba_geral(self, aba: QWidget) -> None:
        layout = QVBoxLayout(aba)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)

        refs = construir_secao_armazenamento_qt(aba, layout, self._config_atual, self._config_ctrl)
        self.entry_library: QLineEdit = refs["entry_library"]  # type: ignore[assignment]
        self.entry_temp_downloads: QLineEdit = refs["entry_temp_downloads"]  # type: ignore[assignment]
        self.chk_auto_delete: QCheckBox = refs["chk_auto_delete"]  # type: ignore[assignment]
        self.chk_traduzir_sinopses: QCheckBox = refs["chk_traduzir_sinopses"]  # type: ignore[assignment]
        self.chk_dev_mode: QCheckBox = refs["chk_dev_mode"]  # type: ignore[assignment]
        self.chk_verificar_atualizacoes: QCheckBox = refs["chk_verificar_atualizacoes"]  # type: ignore[assignment]
        self.secao_avancada_geral = refs["secao_avancada"]
        self.btn_deduplicar_hardlinks: QPushButton = refs["btn_deduplicar_hardlinks"]  # type: ignore[assignment]
        self.btn_mover_temp_legado: QPushButton = refs["btn_mover_temp_legado"]  # type: ignore[assignment]
        self.btn_limpar_sobras: QPushButton = refs["btn_limpar_sobras"]  # type: ignore[assignment]
        self.painel_limpeza_sobras = refs["painel_limpeza_sobras"]
        self.lbl_espaco: QLabel = refs["lbl_espaco"]  # type: ignore[assignment]
        self.lbl_status_biblioteca: QLabel = refs["lbl_status_biblioteca"]  # type: ignore[assignment]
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
            None,
            self.entry_mpchc,
            self.entry_tradutor,
            self.entry_tradutor_python,
            status_sistema=self._status_sistema,
            ferramentas_controller=self._ferramentas_ctrl,
            config_controller=self._config_ctrl,
            atualizacao_controller=self._atualizacao_ctrl,
        )

        self.secao_qb = SecaoQBittorrentQt(
            conteudo,
            config_atual=self._config_atual,
            status_sistema=self._status_sistema,
            config_controller=self._config_ctrl,
            ferramentas_controller=self._ferramentas_ctrl,
        )
        self.entry_qb_url = self.secao_qb.entry_qb_url
        self.entry_qb_user = self.secao_qb.entry_qb_user
        self.entry_qb_pass = self.secao_qb.entry_qb_pass
        self.btn_testar_qb = self.secao_qb.btn_testar_qb
        self.lbl_status_qb = self.secao_qb.lbl_status_qb
        layout.addWidget(self.secao_qb)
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
            qb_modo=self.secao_qb.modo_selecionado(),
            qb_exe_path=self.secao_qb.exe_path_selecionado(),
            qb_profile_dir=self.secao_qb.profile_dir_selecionado(),
            qb_encerrar_ao_sair=self.secao_qb.encerrar_ao_sair_selecionado(),
            onboarding_dispensado=bool(getattr(self._config_atual, "onboarding_dispensado", False)),
            verificar_atualizacoes_auto=self.chk_verificar_atualizacoes.isChecked(),
            versao_atualizacao_ignorada=str(
                getattr(self._config_atual, "versao_atualizacao_ignorada", "") or ""
            ),
        )

    def _salvar(self) -> None:
        cfg = self.obter_config_construida()
        if self._on_save is not None:
            self._on_save(cfg)
        self.accept()
