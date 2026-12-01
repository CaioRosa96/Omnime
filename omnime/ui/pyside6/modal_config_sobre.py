"""Aba PySide6 Sobre com versao, verificacao de atualizacoes e licenciamento sidecar."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ...presentation.contracts import (
    AtualizacaoControllerPort,
    ConfiguracaoControllerPort,
    ControladorViewPort,
    ToolActionResultDTO,
    UpdateInfoDTO,
    resolver_subcontrolador_isp,
)
from ...presentation.update_presenter import formatar_status_atualizacao_sobre
from ...versao import InfoVersao
from .seguranca_qt import widget_qt_valido

_URL_REPOSITORIO = InfoVersao.URL_REPOSITORIO


class _BlocoAtualizacoesSobreQt(QFrame):
    """Cartao isolado da aba Sobre para checar e aplicar atualizacoes via ISP."""

    def __init__(
        self,
        parent: QWidget,
        atualizacao_ctrl: AtualizacaoControllerPort | None,
        config_ctrl: ConfiguracaoControllerPort | None,
    ) -> None:
        super().__init__(parent)
        self.setProperty("variant", "card")
        self._atualizacao_ctrl = atualizacao_ctrl
        self._config_ctrl = config_ctrl
        self._estado: dict[str, UpdateInfoDTO | None] = {"app": None, "tdl": None}
        self._construir_widgets()

    def _construir_widgets(self) -> None:
        box_upd = QVBoxLayout(self)
        box_upd.setContentsMargins(14, 12, 14, 12)
        box_upd.setSpacing(6)

        lbl_titulo = QLabel("Atualizações", self)
        lbl_titulo.setProperty("typo", "titulo_card")
        box_upd.addWidget(lbl_titulo)

        txt_app, txt_tdl = formatar_status_atualizacao_sobre(None, None)
        self.lbl_status_app = QLabel(txt_app, self)
        self.lbl_status_app.setObjectName("lbl_status_atualizacao_omnime")
        self.lbl_status_app.setProperty("role", "secundario")
        self.lbl_status_app.setWordWrap(True)
        box_upd.addWidget(self.lbl_status_app)

        self.lbl_status_tdl = QLabel(txt_tdl, self)
        self.lbl_status_tdl.setObjectName("lbl_status_atualizacao_tradutor")
        self.lbl_status_tdl.setProperty("role", "secundario")
        self.lbl_status_tdl.setWordWrap(True)
        box_upd.addWidget(self.lbl_status_tdl)

        self.progress = QProgressBar(self)
        self.progress.setRange(0, 1000)
        self.progress.setFixedHeight(6)
        self.progress.setTextVisible(False)
        self.progress.setVisible(False)
        box_upd.addWidget(self.progress)

        botoes = QHBoxLayout()
        self.btn_verificar = QPushButton("Verificar Atualizações", self)
        self.btn_verificar.setObjectName("btn_verificar_atualizacoes")
        self.btn_verificar.setProperty("variant", "secundario")
        botoes.addWidget(self.btn_verificar)

        self.btn_atualizar_app = QPushButton("Atualizar e Reiniciar", self)
        self.btn_atualizar_app.setObjectName("btn_atualizar_omnime")
        self.btn_atualizar_app.setProperty("variant", "primario")
        self.btn_atualizar_app.setVisible(False)
        botoes.addWidget(self.btn_atualizar_app)

        self.btn_atualizar_tdl = QPushButton("Atualizar Tradutor", self)
        self.btn_atualizar_tdl.setObjectName("btn_atualizar_tradutor_sobre")
        self.btn_atualizar_tdl.setProperty("variant", "primario")
        self.btn_atualizar_tdl.setVisible(False)
        botoes.addWidget(self.btn_atualizar_tdl)
        botoes.addStretch(1)
        box_upd.addLayout(botoes)

        self.btn_verificar.clicked.connect(self._disparar_verificacao)
        self.btn_atualizar_app.clicked.connect(self._ao_aplicar_app)
        self.btn_atualizar_tdl.clicked.connect(self._ao_atualizar_tdl)

    def _definir_ocupado(self, ocupado: bool) -> None:
        self.btn_verificar.setEnabled(not ocupado)
        self.btn_atualizar_app.setEnabled(not ocupado)
        self.btn_atualizar_tdl.setEnabled(not ocupado)

    def _atualizar_progresso(self, destino: QLabel, frac: float, msg: str) -> None:
        if not widget_qt_valido(self):
            return
        self.progress.setVisible(True)
        self.progress.setValue(int(round(max(0.0, min(1.0, frac)) * 1000)))
        destino.setText(msg)

    def _ao_verificar_concluir(
        self, info_app: UpdateInfoDTO, info_tdl: UpdateInfoDTO | None
    ) -> None:
        if not widget_qt_valido(self):
            return
        self._definir_ocupado(False)
        self._estado["app"] = info_app
        self._estado["tdl"] = info_tdl
        t_app, t_tdl = formatar_status_atualizacao_sobre(info_app, info_tdl)
        self.lbl_status_app.setText(t_app)
        self.lbl_status_tdl.setText(t_tdl)
        if info_app.disponivel:
            self.btn_atualizar_app.setText(
                "Atualizar e Reiniciar" if info_app.pode_auto_atualizar else "Abrir Releases"
            )
            self.btn_atualizar_app.setVisible(True)
        else:
            self.btn_atualizar_app.setVisible(False)
        self.btn_atualizar_tdl.setVisible(
            bool(info_tdl and info_tdl.disponivel and info_tdl.pode_auto_atualizar)
        )

    def _disparar_verificacao(self) -> None:
        if self._atualizacao_ctrl is None:
            return
        self._definir_ocupado(True)
        self.lbl_status_app.setText("Consultando atualizações no GitHub Releases...")
        self._atualizacao_ctrl.verificar_atualizacoes(
            manual=True, ao_concluir=self._ao_verificar_concluir
        )

    def _ao_aplicar_app(self) -> None:
        info_app = self._estado.get("app")
        if info_app is not None and not info_app.pode_auto_atualizar:
            if info_app.url_release and self._config_ctrl is not None:
                self._config_ctrl.abrir_url_externa(info_app.url_release)
            return
        if self._atualizacao_ctrl is None:
            return
        self._definir_ocupado(True)
        self.progress.setVisible(True)
        self.progress.setValue(0)

        def _fim(sucesso: bool, msg: str) -> None:
            if not widget_qt_valido(self):
                return
            self._definir_ocupado(False)
            self.lbl_status_app.setText(msg)
            if sucesso:
                self.progress.setValue(1000)

        self._atualizacao_ctrl.aplicar_atualizacao_omnime(
            lambda f, m: self._atualizar_progresso(self.lbl_status_app, f, m),
            _fim,
        )

    def _ao_atualizar_tdl(self) -> None:
        if self._atualizacao_ctrl is None:
            return
        self._definir_ocupado(True)
        self.progress.setVisible(True)
        self.progress.setValue(0)

        def _fim_tdl(res: ToolActionResultDTO) -> None:
            if not widget_qt_valido(self):
                return
            self._definir_ocupado(False)
            self.progress.setValue(1000 if res.sucesso else 0)
            self.lbl_status_tdl.setText(res.mensagem)
            if res.sucesso:
                self.btn_atualizar_tdl.setVisible(False)

        self._atualizacao_ctrl.atualizar_tradutor_bin(
            lambda f, m: self._atualizar_progresso(self.lbl_status_tdl, f, m),
            _fim_tdl,
        )


def construir_aba_sobre_qt(
    parent: QWidget,
    layout_destino: QVBoxLayout,
    controller: ControladorViewPort | None = None,
    *,
    config_controller: ConfiguracaoControllerPort | None = None,
    atualizacao_controller: AtualizacaoControllerPort | None = None,
) -> None:
    """Preenche a aba Sobre do modal de configuracoes."""
    config_ctrl: ConfiguracaoControllerPort | None = (
        config_controller
        if config_controller is not None
        else resolver_subcontrolador_isp(controller, "configuracao", ConfiguracaoControllerPort)
    )
    atualizacao_ctrl: AtualizacaoControllerPort | None = (
        atualizacao_controller
        if atualizacao_controller is not None
        else resolver_subcontrolador_isp(controller, "atualizacao", AtualizacaoControllerPort)
    )
    layout_destino.setAlignment(Qt.AlignmentFlag.AlignTop)

    card = QFrame(parent)
    card.setProperty("variant", "card")
    box = QVBoxLayout(card)
    box.setContentsMargins(14, 12, 14, 12)
    box.setSpacing(8)

    lbl_nome = QLabel(InfoVersao.rotulo_sobre(), card)
    lbl_nome.setProperty("typo", "titulo_painel")
    box.addWidget(lbl_nome)

    lbl_desc = QLabel(
        "Organize sua temporada de animes com acompanhamento semanal automático, "
        "download de episódios, tradução de legendas e controle do que já foi assistido.",
        card,
    )
    lbl_desc.setProperty("role", "secundario")
    lbl_desc.setWordWrap(True)
    box.addWidget(lbl_desc)

    lbl_lic = QLabel(
        "Utilitários externos (MPC-HC, MKVToolNix e TradutorDeLegendas) operam como processos "
        "independentes fora do núcleo para respeitar suas licenças originais.",
        card,
    )
    lbl_lic.setProperty("role", "escuro")
    lbl_lic.setWordWrap(True)
    box.addWidget(lbl_lic)

    linha = QHBoxLayout()
    btn_repo = QPushButton("Abrir Repositório GitHub", card)
    btn_repo.setProperty("variant", "primario")
    btn_repo.clicked.connect(
        lambda: config_ctrl.abrir_url_externa(_URL_REPOSITORIO) if config_ctrl is not None else None
    )
    linha.addWidget(btn_repo)
    linha.addStretch(1)
    box.addLayout(linha)
    layout_destino.addWidget(card)

    layout_destino.addWidget(_BlocoAtualizacoesSobreQt(parent, atualizacao_ctrl, config_ctrl))
