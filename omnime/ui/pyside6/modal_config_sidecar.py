"""Secao PySide6 e controlador de acoes sidecar para MPC-HC e TradutorLegendas."""
from __future__ import annotations

from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ...presentation.contracts import (
    TOOL_MODE_PORTATIL,
    TOOL_MODE_WINGET,
    TOOL_MPCHC,
    TOOL_TRADUTOR,
    AtualizacaoControllerPort,
    ConfiguracaoControllerPort,
    ControladorViewPort,
    FerramentasControllerPort,
    SystemStatusDTO,
    ToolActionResultDTO,
    resolver_subcontrolador_isp,
)
from ...versao import InfoVersao
from .secao_expansivel_qt import SecaoExpansivelQt
from .seguranca_qt import widget_qt_valido

_URL_MPCHC_RELEASES = InfoVersao.URL_MPCHC_RELEASES
_URL_TRADUTOR_REPO = InfoVersao.URL_TRADUTOR_REPO


class GestorAcoesSidecarQt:
    """Coordena deteccao, download sidecar e persistencia imediata de MPC-HC e Tradutor."""

    def __init__(
        self,
        parent: QWidget,
        controller: ControladorViewPort | None,
        entry_mpchc: QLineEdit,
        entry_tradutor: QLineEdit,
        entry_tradutor_python: QLineEdit,
        lbl_status: QLabel,
        progress_bar: QProgressBar,
        *,
        ferramentas_controller: FerramentasControllerPort | None = None,
        config_controller: ConfiguracaoControllerPort | None = None,
        atualizacao_controller: AtualizacaoControllerPort | None = None,
    ) -> None:
        self._parent = parent
        self._ferramentas_ctrl: FerramentasControllerPort | None = (
            ferramentas_controller
            if ferramentas_controller is not None
            else resolver_subcontrolador_isp(controller, "ferramentas", FerramentasControllerPort)
        )
        self._config_ctrl: ConfiguracaoControllerPort | None = (
            config_controller
            if config_controller is not None
            else resolver_subcontrolador_isp(controller, "configuracao", ConfiguracaoControllerPort)
        )
        self._atualizacao_ctrl: AtualizacaoControllerPort | None = (
            atualizacao_controller
            if atualizacao_controller is not None
            else resolver_subcontrolador_isp(controller, "atualizacao", AtualizacaoControllerPort)
        )
        self._entry_mpchc = entry_mpchc
        self._entry_tradutor = entry_tradutor
        self._entry_tradutor_python = entry_tradutor_python
        self._lbl_status = lbl_status
        self._progress = progress_bar
        self._botoes: list[QPushButton] = []

    def registrar_botoes(self, botoes: list[QPushButton]) -> None:
        self._botoes = list(botoes)

    def _definir_ocupado(self, ocupado: bool) -> None:
        for btn in self._botoes:
            btn.setEnabled(not ocupado)

    def procurar_executavel(self, tipo: str) -> None:
        titulo = (
            "Selecionar executável do MPC-HC"
            if tipo == TOOL_MPCHC
            else "Selecionar executável do Tradutor"
        )
        caminho, _ = QFileDialog.getOpenFileName(
            self._parent, titulo, "", "Executáveis (*.exe *.py *.bat);;Todos (*.*)"
        )
        if caminho:
            self._persistir_caminho(tipo, caminho)

    def detectar(self, tipo: str) -> None:
        if self._ferramentas_ctrl is None:
            return
        self._definir_ocupado(True)
        self._lbl_status.setText("Detectando ferramenta externa no sistema...")
        self._ferramentas_ctrl.detectar_ferramenta(tipo, lambda res: self._ao_concluir(tipo, res))

    def obter(self, tipo: str, modo: str) -> None:
        if self._ferramentas_ctrl is None:
            return
        self._definir_ocupado(True)
        self._progress.setVisible(True)
        self._progress.setValue(0)
        self._ferramentas_ctrl.obter_ferramenta(
            tipo,
            modo,
            self._ao_progredir,
            lambda res: self._ao_concluir(tipo, res),
        )

    def abrir_site(self, url: str) -> None:
        if self._config_ctrl is not None:
            self._config_ctrl.abrir_url_externa(url)

    def atualizar_tradutor(self) -> None:
        if self._atualizacao_ctrl is None:
            return
        self._definir_ocupado(True)
        self._progress.setVisible(True)
        self._progress.setValue(0)
        self._lbl_status.setText("Verificando atualização do Tradutor de Legendas em bin/...")

        def _fim(res: ToolActionResultDTO) -> None:
            self._ao_concluir(TOOL_TRADUTOR, res)

        self._atualizacao_ctrl.atualizar_tradutor_bin(self._ao_progredir, _fim)

    def _ao_progredir(self, fracao: float, msg: str) -> None:
        if not (
            widget_qt_valido(self._parent)
            and widget_qt_valido(self._progress)
            and widget_qt_valido(self._lbl_status)
        ):
            return
        self._progress.setVisible(True)
        self._progress.setValue(int(round(max(0.0, min(1.0, fracao)) * 1000)))
        self._lbl_status.setText(msg)

    def _ao_concluir(self, tipo: str, res: ToolActionResultDTO) -> None:
        if not (
            widget_qt_valido(self._parent)
            and widget_qt_valido(self._progress)
            and widget_qt_valido(self._lbl_status)
        ):
            return
        self._definir_ocupado(False)
        self._progress.setValue(1000 if res.sucesso else 0)
        self._lbl_status.setText(res.mensagem)
        if res.sucesso and res.caminho:
            self._persistir_caminho(tipo, res.caminho, python_path=res.python_path)

    def _persistir_caminho(
        self, tipo: str, caminho: str, python_path: str | None = None
    ) -> None:
        """Atualiza o entry correspondente e persiste apenas o caminho da ferramenta."""
        if tipo == TOOL_MPCHC:
            self._entry_mpchc.setText(caminho)
        elif tipo == TOOL_TRADUTOR:
            self._entry_tradutor.setText(caminho)
            if python_path is not None:
                self._entry_tradutor_python.setText(python_path)
        if self._config_ctrl is not None:
            self._config_ctrl.registrar_caminho_ferramenta(
                tipo, caminho, python_path=python_path
            )


def _anexar_bloco_python_tradutor(
    secao_avancada: SecaoExpansivelQt,
    entry_tradutor: QLineEdit,
    entry_tradutor_python: QLineEdit,
) -> None:
    """Adiciona campo opcional do interpretador Python quando o tradutor aponta para script .py."""
    bloco_py = QWidget(secao_avancada.conteudo)
    box_py = QVBoxLayout(bloco_py)
    box_py.setContentsMargins(0, 0, 0, 0)
    box_py.setSpacing(4)
    lbl_py = QLabel("Interpretador Python do Tradutor (opcional):", bloco_py)
    lbl_py.setProperty("role", "secundario")
    box_py.addWidget(lbl_py)
    box_py.addWidget(entry_tradutor_python)
    secao_avancada.layout_conteudo.addWidget(bloco_py)

    ultimo_tradutor = entry_tradutor.text().strip()

    def _alternar_bloco_python(_texto: str = "") -> None:
        nonlocal ultimo_tradutor
        atual = entry_tradutor.text().strip()
        if atual != ultimo_tradutor:
            ultimo_tradutor = atual
            entry_tradutor_python.setText("")
        eh_script_py = atual.lower().endswith(".py")
        bloco_py.setVisible(eh_script_py)
        lbl_py.setVisible(eh_script_py)
        entry_tradutor_python.setVisible(eh_script_py)

    entry_tradutor.textChanged.connect(_alternar_bloco_python)
    _alternar_bloco_python()


def construir_secao_sidecar_qt(
    parent: QWidget,
    layout_destino: QVBoxLayout,
    controller: ControladorViewPort | None,
    entry_mpchc: QLineEdit,
    entry_tradutor: QLineEdit,
    entry_tradutor_python: QLineEdit,
    status_sistema: SystemStatusDTO | None = None,
    *,
    ferramentas_controller: FerramentasControllerPort | None = None,
    config_controller: ConfiguracaoControllerPort | None = None,
    atualizacao_controller: AtualizacaoControllerPort | None = None,
) -> GestorAcoesSidecarQt:
    """Monta os blocos MPC-HC e Tradutor de Legendas na aba Integracoes."""
    card_status = QFrame(parent)
    card_status.setProperty("variant", "card")
    box_st = QVBoxLayout(card_status)
    box_st.setContentsMargins(12, 10, 12, 10)
    box_st.setSpacing(6)

    lbl_status = QLabel(
        "Configure ou detecte automaticamente os programas auxiliares usados para tradução, download e reprodução.",
        card_status,
    )
    lbl_status.setProperty("role", "secundario")
    lbl_status.setWordWrap(True)
    progress = QProgressBar(card_status)
    progress.setRange(0, 1000)
    progress.setFixedHeight(6)
    progress.setTextVisible(False)
    progress.setVisible(False)

    gestor = GestorAcoesSidecarQt(
        parent,
        controller,
        entry_mpchc,
        entry_tradutor,
        entry_tradutor_python,
        lbl_status,
        progress,
        ferramentas_controller=ferramentas_controller,
        config_controller=config_controller,
        atualizacao_controller=atualizacao_controller,
    )
    botoes: list[QPushButton] = []

    disponibilidades: dict[str, bool | None] = {
        TOOL_MPCHC: status_sistema.mpchc_disponivel if status_sistema is not None else None,
        TOOL_TRADUTOR: status_sistema.tradutor_disponivel if status_sistema is not None else None,
    }

    for titulo, desc_curta, tipo, entry, modo_winget, url in (
        (
            "Player MPC-HC (clsid2/mpc-hc)",
            "Reproduz episódios e salva automaticamente o ponto onde você parou.",
            TOOL_MPCHC,
            entry_mpchc,
            True,
            _URL_MPCHC_RELEASES,
        ),
        (
            "Tradutor de Legendas (TradutorLegendas26)",
            "Traduz legendas para PT-BR automaticamente quando o release não possui idioma nativo.",
            TOOL_TRADUTOR,
            entry_tradutor,
            False,
            _URL_TRADUTOR_REPO,
        ),
    ):
        card = QFrame(parent)
        card.setProperty("variant", "card")
        box = QVBoxLayout(card)
        box.setContentsMargins(12, 10, 12, 10)
        box.setSpacing(6)

        topo_card = QHBoxLayout()
        lbl = QLabel(titulo, card)
        lbl.setProperty("typo", "titulo_card")
        topo_card.addWidget(lbl, 1)

        disp = disponibilidades.get(tipo)
        if disp is not None:
            badge = QLabel("● Pronto" if disp else "● Ausente", card)
            badge.setProperty("variant", "chip_sucesso" if disp else "chip")
            topo_card.addWidget(badge)
        box.addLayout(topo_card)

        lbl_desc = QLabel(desc_curta, card)
        lbl_desc.setProperty("role", "secundario")
        lbl_desc.setProperty("typo", "meta")
        lbl_desc.setWordWrap(True)
        box.addWidget(lbl_desc)

        acoes_principais = QHBoxLayout()
        btn_port = QPushButton("Instalar automaticamente", card)
        btn_port.setProperty("variant", "primario")
        btn_port.clicked.connect(lambda _c=False, t=tipo: gestor.obter(t, TOOL_MODE_PORTATIL))
        acoes_principais.addWidget(btn_port)
        if tipo == TOOL_TRADUTOR:
            btn_upd_tdl = QPushButton("Atualizar Tradutor", card)
            btn_upd_tdl.setObjectName("btn_atualizar_tradutor_sidecar")
            btn_upd_tdl.setProperty("variant", "secundario")
            btn_upd_tdl.clicked.connect(gestor.atualizar_tradutor)
            btn_upd_tdl.setVisible(bool(disp) or entry.text().strip().lower().endswith(".exe"))
            acoes_principais.addWidget(btn_upd_tdl)
            botoes.append(btn_upd_tdl)
        acoes_principais.addStretch(1)
        botoes.append(btn_port)
        box.addLayout(acoes_principais)

        secao_avancada = SecaoExpansivelQt(
            card,
            titulo_fechado="Opções avançadas ▸",
            titulo_aberto="Opções avançadas ▾",
            expandida=False,
        )
        av_box = secao_avancada.layout_conteudo

        linha_path = QHBoxLayout()
        linha_path.addWidget(entry, 1)
        btn_proc = QPushButton("Procurar", secao_avancada.conteudo)
        btn_proc.clicked.connect(lambda _c=False, t=tipo: gestor.procurar_executavel(t))
        linha_path.addWidget(btn_proc)
        botoes.append(btn_proc)
        av_box.addLayout(linha_path)

        if tipo == TOOL_TRADUTOR:
            _anexar_bloco_python_tradutor(secao_avancada, entry_tradutor, entry_tradutor_python)

        acoes = QHBoxLayout()
        btn_det = QPushButton("Auto-Detectar", secao_avancada.conteudo)
        btn_det.clicked.connect(lambda _c=False, t=tipo: gestor.detectar(t))
        acoes.addWidget(btn_det)
        botoes.append(btn_det)

        if modo_winget:
            btn_wg = QPushButton("Instalar via Winget", secao_avancada.conteudo)
            btn_wg.clicked.connect(lambda _c=False, t=tipo: gestor.obter(t, TOOL_MODE_WINGET))
            acoes.addWidget(btn_wg)
            botoes.append(btn_wg)

        btn_site = QPushButton("Site Oficial", secao_avancada.conteudo)
        btn_site.clicked.connect(lambda _c=False, u=url: gestor.abrir_site(u))
        acoes.addWidget(btn_site)
        acoes.addStretch(1)
        av_box.addLayout(acoes)

        box.addWidget(secao_avancada)
        layout_destino.addWidget(card)

    box_st.addWidget(lbl_status)
    box_st.addWidget(progress)
    layout_destino.addWidget(card_status)
    gestor.registrar_botoes(botoes)
    return gestor
