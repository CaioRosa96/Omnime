"""Secao PySide6 de configuracao e diagnostico do qBittorrent (Gerenciado vs. Avancado)."""
from __future__ import annotations

from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

from ...presentation.contracts import (
    TOOL_MODE_WINGET,
    TOOL_QBITTORRENT,
    AppConfigDTO,
    ConfiguracaoControllerPort,
    ControladorViewPort,
    FerramentasControllerPort,
    SystemStatusDTO,
    ToolActionResultDTO,
    resolver_subcontrolador_isp,
)
from ...presentation.qbittorrent_presenter import apresentar_config_qbittorrent
from ...versao import InfoVersao
from .seguranca_qt import widget_qt_valido
from .tema_qss import aplicar_propriedade


class SecaoQBittorrentQt(QFrame):
    """Cartao com Progressive Disclosure para qBittorrent Zero-Config e modo avancado."""

    def __init__(
        self,
        parent: QWidget,
        config_atual: AppConfigDTO,
        controller: ControladorViewPort | None = None,
        status_sistema: SystemStatusDTO | None = None,
        *,
        config_controller: ConfiguracaoControllerPort | None = None,
        ferramentas_controller: FerramentasControllerPort | None = None,
    ) -> None:
        super().__init__(parent)
        self.setProperty("variant", "card")
        self._config_atual = config_atual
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
        self._status_sistema = status_sistema
        self._qb_exe_path = str(getattr(config_atual, "qb_exe_path", "") or "").strip()
        self._qb_profile_dir = str(getattr(config_atual, "qb_profile_dir", "") or "").strip()
        self._modo_atual = (
            "avancado"
            if str(getattr(config_atual, "qb_modo", "gerenciado") or "").strip().lower() == "avancado"
            else "gerenciado"
        )
        self._construir_widgets()
        self._sincronizar_visibilidade()

    def _construir_widgets(self) -> None:
        box = QVBoxLayout(self)
        box.setContentsMargins(12, 10, 12, 10)
        box.setSpacing(8)

        topo = QHBoxLayout()
        lbl_titulo = QLabel("Downloads (qBittorrent)", self)
        lbl_titulo.setProperty("typo", "titulo_card")
        topo.addWidget(lbl_titulo, 1)
        self.badge_qb = QLabel("", self)
        self.badge_qb.setVisible(self._status_sistema is not None)
        topo.addWidget(self.badge_qb)
        box.addLayout(topo)

        self._grupo_modo = QButtonGroup(self)
        self.radio_qb_gerenciado = QRadioButton(
            "Automático gerenciado pelo Omnime (Recomendado)", self
        )
        self.radio_qb_avancado = QRadioButton(
            "Avançado (Usar meu qBittorrent existente)", self
        )
        for rb, modo in (
            (self.radio_qb_gerenciado, "gerenciado"),
            (self.radio_qb_avancado, "avancado"),
        ):
            self._grupo_modo.addButton(rb)
            rb.setChecked(self._modo_atual == modo)
            rb.toggled.connect(lambda checked, m=modo: self._ao_selecionar_modo(m) if checked else None)
            box.addWidget(rb)

        self.lbl_qb_ajuda_modo = QLabel("", self)
        self.lbl_qb_ajuda_modo.setProperty("role", "secundario")
        self.lbl_qb_ajuda_modo.setProperty("typo", "meta")
        self.lbl_qb_ajuda_modo.setWordWrap(True)
        box.addWidget(self.lbl_qb_ajuda_modo)

        self.container_qb_gerenciado = QWidget(self)
        box_ger = QVBoxLayout(self.container_qb_gerenciado)
        box_ger.setContentsMargins(0, 4, 0, 0)
        box_ger.setSpacing(6)

        self.lbl_qb_exe = QLabel("", self.container_qb_gerenciado)
        self.lbl_qb_exe.setProperty("role", "secundario")
        self.lbl_qb_exe.setWordWrap(True)
        box_ger.addWidget(self.lbl_qb_exe)

        acoes_ger = QHBoxLayout()
        acoes_ger.setSpacing(6)
        self.btn_qb_preparar = QPushButton("Preparar e Conectar Agora", self.container_qb_gerenciado)
        self.btn_qb_preparar.setProperty("variant", "sucesso")
        self.btn_qb_preparar.clicked.connect(self._preparar_e_conectar)
        acoes_ger.addWidget(self.btn_qb_preparar)

        self.btn_qb_winget = QPushButton("Instalar via Winget", self.container_qb_gerenciado)
        self.btn_qb_winget.setProperty("variant", "primario")
        self.btn_qb_winget.clicked.connect(self._instalar_winget)
        acoes_ger.addWidget(self.btn_qb_winget)

        self.btn_qb_detectar = QPushButton("Auto-Detectar", self.container_qb_gerenciado)
        self.btn_qb_detectar.clicked.connect(self._detectar)
        acoes_ger.addWidget(self.btn_qb_detectar)

        self.btn_qb_procurar = QPushButton("Procurar", self.container_qb_gerenciado)
        self.btn_qb_procurar.clicked.connect(self._procurar_exe)
        acoes_ger.addWidget(self.btn_qb_procurar)

        self.btn_qb_site = QPushButton("Site Oficial", self.container_qb_gerenciado)
        self.btn_qb_site.clicked.connect(self._abrir_site)
        acoes_ger.addWidget(self.btn_qb_site)
        acoes_ger.addStretch(1)
        box_ger.addLayout(acoes_ger)

        self.lbl_qb_uac_aviso = QLabel(
            "Dica: a instalação pelo Winget pode solicitar confirmação de administrador (UAC) do Windows.",
            self.container_qb_gerenciado,
        )
        self.lbl_qb_uac_aviso.setProperty("role", "escuro")
        self.lbl_qb_uac_aviso.setProperty("typo", "meta")
        self.lbl_qb_uac_aviso.setWordWrap(True)
        box_ger.addWidget(self.lbl_qb_uac_aviso)

        self.chk_qb_manter_seeding = QCheckBox(
            "Manter qBittorrent aberto em segundo plano (compartilhando) ao fechar",
            self.container_qb_gerenciado,
        )
        encerrar_ao_sair = bool(getattr(self._config_atual, "qb_encerrar_ao_sair", True))
        self.chk_qb_manter_seeding.setChecked(not encerrar_ao_sair)
        box_ger.addWidget(self.chk_qb_manter_seeding)
        box.addWidget(self.container_qb_gerenciado)

        self.container_qb_avancado = QWidget(self)
        box_av = QVBoxLayout(self.container_qb_avancado)
        box_av.setContentsMargins(0, 4, 0, 0)
        box_av.setSpacing(6)

        form_qb = QFormLayout()
        form_qb.setSpacing(6)
        self.entry_qb_url = QLineEdit(self._config_atual.qb_url, self.container_qb_avancado)
        self.entry_qb_user = QLineEdit(self._config_atual.qb_username, self.container_qb_avancado)
        self.entry_qb_pass = QLineEdit(self._config_atual.qb_password, self.container_qb_avancado)
        self.entry_qb_pass.setEchoMode(QLineEdit.EchoMode.Password)
        form_qb.addRow("Endereço Web:", self.entry_qb_url)
        form_qb.addRow("Usuário:", self.entry_qb_user)
        form_qb.addRow("Senha:", self.entry_qb_pass)
        box_av.addLayout(form_qb)

        linha_teste = QHBoxLayout()
        self.btn_testar_qb = QPushButton("Testar Conexão", self.container_qb_avancado)
        self.btn_testar_qb.setProperty("variant", "primario")
        self.btn_testar_qb.clicked.connect(self._testar_conexao_avancada)
        linha_teste.addWidget(self.btn_testar_qb)
        linha_teste.addStretch(1)
        box_av.addLayout(linha_teste)
        box.addWidget(self.container_qb_avancado)

        self.lbl_status_qb = QLabel("", self)
        self.lbl_status_qb.setProperty("role", "secundario")
        self.lbl_status_qb.setWordWrap(True)
        self.lbl_status_qb.setVisible(False)
        box.addWidget(self.lbl_status_qb)

    def _ao_selecionar_modo(self, modo: str) -> None:
        self._modo_atual = "avancado" if modo == "avancado" else "gerenciado"
        self._sincronizar_visibilidade()

    def _sincronizar_visibilidade(self) -> None:
        vm = apresentar_config_qbittorrent(self._modo_atual, self._qb_exe_path, self._status_sistema)
        self.lbl_qb_ajuda_modo.setText(vm.mensagem_ajuda_modo)
        self.lbl_qb_exe.setText(vm.texto_executavel)
        self.container_qb_gerenciado.setVisible(vm.modo_gerenciado)
        self.container_qb_avancado.setVisible(vm.exibir_campos_manuais)
        self.btn_qb_preparar.setVisible(vm.executavel_encontrado)
        self.btn_qb_winget.setVisible(not vm.executavel_encontrado)
        self.lbl_qb_uac_aviso.setVisible(not vm.executavel_encontrado)
        self.btn_qb_site.setVisible(not vm.executavel_encontrado)
        if self._status_sistema is not None:
            self.badge_qb.setText(vm.badge_texto)
            aplicar_propriedade(self.badge_qb, "variant", vm.badge_variante)
            self.badge_qb.setVisible(True)

    def _definir_feedback(self, ok: bool, msg: str) -> None:
        if not (widget_qt_valido(self) and widget_qt_valido(self.lbl_status_qb)):
            return
        self.lbl_status_qb.setProperty("role", "secundario" if ok else "erro")
        estilo = self.lbl_status_qb.style()
        if estilo is not None:
            estilo.unpolish(self.lbl_status_qb)
            estilo.polish(self.lbl_status_qb)
        self.lbl_status_qb.setText(msg)
        self.lbl_status_qb.setVisible(True)
        if ok:
            self.badge_qb.setText("● Conectado")
            aplicar_propriedade(self.badge_qb, "variant", "chip_sucesso")
            self.badge_qb.setVisible(True)

    def _definir_ocupado_gerenciado(self, ocupado: bool) -> None:
        for btn in (self.btn_qb_preparar, self.btn_qb_winget, self.btn_qb_detectar, self.btn_qb_procurar):
            btn.setEnabled(not ocupado)

    def _preparar_e_conectar(self) -> None:
        if self._config_ctrl is None:
            return
        self._definir_ocupado_gerenciado(True)
        self._definir_feedback(True, "Configurando e iniciando o qBittorrent automaticamente...")

        def _fim(ok: bool, msg: str) -> None:
            if not widget_qt_valido(self):
                return
            self._definir_ocupado_gerenciado(False)
            self._definir_feedback(ok, msg)
            if ok and self._config_ctrl is not None:
                atual = self._config_ctrl.get_current_settings()
                self._qb_exe_path = atual.qb_exe_path or self._qb_exe_path
                self.entry_qb_url.setText(atual.qb_url)
                self.entry_qb_user.setText(atual.qb_username)
                self.entry_qb_pass.setText(atual.qb_password)
                self._sincronizar_visibilidade()

        self._config_ctrl.preparar_qbittorrent_gerenciado(_fim)

    def _instalar_winget(self) -> None:
        if self._ferramentas_ctrl is None:
            return
        self._definir_ocupado_gerenciado(True)
        self._definir_feedback(True, "Instalando qBittorrent via Winget (confirme o UAC se solicitado)...")

        def _prog(_frac: float, msg: str) -> None:
            self._definir_feedback(True, msg)

        def _fim(res: ToolActionResultDTO) -> None:
            if not widget_qt_valido(self):
                return
            self._definir_ocupado_gerenciado(False)
            if res.sucesso and res.caminho:
                self._qb_exe_path = res.caminho
                if self._config_ctrl is not None:
                    self._config_ctrl.registrar_caminho_ferramenta(TOOL_QBITTORRENT, res.caminho)
                self._sincronizar_visibilidade()
            self._definir_feedback(res.sucesso, res.mensagem)

        self._ferramentas_ctrl.obter_ferramenta(TOOL_QBITTORRENT, TOOL_MODE_WINGET, _prog, _fim)

    def _detectar(self) -> None:
        if self._ferramentas_ctrl is None:
            return
        self._definir_ocupado_gerenciado(True)
        self._definir_feedback(True, "Detectando qBittorrent no sistema...")

        def _fim(res: ToolActionResultDTO) -> None:
            if not widget_qt_valido(self):
                return
            self._definir_ocupado_gerenciado(False)
            if res.sucesso and res.caminho:
                self._qb_exe_path = res.caminho
                if self._config_ctrl is not None:
                    self._config_ctrl.registrar_caminho_ferramenta(TOOL_QBITTORRENT, res.caminho)
                self._sincronizar_visibilidade()
            self._definir_feedback(res.sucesso, res.mensagem)

        self._ferramentas_ctrl.detectar_ferramenta(TOOL_QBITTORRENT, _fim)

    def _procurar_exe(self) -> None:
        caminho, _ = QFileDialog.getOpenFileName(
            self, "Selecionar executável do qBittorrent", "", "Executáveis (*.exe);;Todos (*.*)"
        )
        if not caminho:
            return
        self._qb_exe_path = caminho
        if self._config_ctrl is not None:
            self._config_ctrl.registrar_caminho_ferramenta(TOOL_QBITTORRENT, caminho)
        self._sincronizar_visibilidade()
        self._definir_feedback(True, "Executável do qBittorrent selecionado.")

    def _abrir_site(self) -> None:
        if self._config_ctrl is not None:
            self._config_ctrl.abrir_url_externa(InfoVersao.URL_QBITTORRENT_DOWNLOAD)

    def _testar_conexao_avancada(self) -> None:
        if self._config_ctrl is None:
            return
        self.btn_testar_qb.setEnabled(False)
        self._definir_feedback(True, "Testando conexão...")

        def _fim(ok: bool, msg: str) -> None:
            if not widget_qt_valido(self):
                return
            self.btn_testar_qb.setEnabled(True)
            self._definir_feedback(ok, msg)

        self._config_ctrl.testar_conexao_qbittorrent(
            self.entry_qb_url.text().strip(),
            self.entry_qb_user.text().strip(),
            self.entry_qb_pass.text(),
            _fim,
        )

    def modo_selecionado(self) -> str:
        return self._modo_atual

    def exe_path_selecionado(self) -> str:
        return self._qb_exe_path

    def profile_dir_selecionado(self) -> str:
        return self._qb_profile_dir

    def encerrar_ao_sair_selecionado(self) -> bool:
        return not self.chk_qb_manter_seeding.isChecked()
