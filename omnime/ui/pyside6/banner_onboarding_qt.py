"""Faixa PySide6 de Onboarding 1-Clique e recuperacao rapida de player ausente."""
from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ...presentation.contracts import TOOL_MODE_PORTATIL, TOOL_MPCHC, SystemStatusDTO, ToolActionResultDTO
from ...presentation.onboarding_presenter import apresentar_banner_onboarding
from .seguranca_qt import widget_qt_valido
from .tema_qss import aplicar_propriedade


class BannerOnboardingQt(QFrame):
    """Banner inline nao-bloqueante para preparar servicos em 1 clique ou instalar player."""

    def __init__(
        self,
        parent: QWidget | None = None,
        on_prepare_all: Callable[[Callable[[float, str], None], Callable[[bool, str], None]], None] | None = None,
        on_open_integrations: Callable[[], None] | None = None,
        on_dismiss: Callable[[], None] | None = None,
        on_install_mpchc: Callable[[str, str, Callable[[float, str], None], Callable[[ToolActionResultDTO], None]], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self.setProperty("variant", "card")
        self._on_prepare_all = on_prepare_all
        self._on_open_integrations = on_open_integrations
        self._on_dismiss = on_dismiss
        self._on_install_mpchc = on_install_mpchc
        self._ocupado = False
        self._dispensado = False
        self._ultimo_status: SystemStatusDTO | None = None
        self._chips: dict[str, QLabel] = {}
        self._construir_widgets()
        self.setVisible(False)

    def _construir_widgets(self) -> None:
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(14, 10, 14, 10)
        raiz.setSpacing(6)

        self.frame_onboarding = QWidget(self)
        box = QVBoxLayout(self.frame_onboarding)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(6)

        topo = QHBoxLayout()
        topo.setSpacing(8)
        self.lbl_titulo = QLabel("", self.frame_onboarding)
        self.lbl_titulo.setProperty("typo", "titulo_card")
        topo.addWidget(self.lbl_titulo, 1)

        for chave, nome in (
            ("qb", "Downloads"),
            ("mpchc", "Player"),
            ("tdl", "Legendas"),
            ("mkv", "MKVToolNix"),
        ):
            chip = QLabel(nome, self.frame_onboarding)
            chip.setProperty("variant", "chip")
            topo.addWidget(chip)
            self._chips[chave] = chip
        box.addLayout(topo)

        self.lbl_subtitulo = QLabel("", self.frame_onboarding)
        self.lbl_subtitulo.setProperty("role", "secundario")
        self.lbl_subtitulo.setProperty("typo", "meta")
        self.lbl_subtitulo.setWordWrap(True)
        box.addWidget(self.lbl_subtitulo)

        self.progressbar = QProgressBar(self.frame_onboarding)
        self.progressbar.setRange(0, 1000)
        self.progressbar.setFixedHeight(6)
        self.progressbar.setTextVisible(False)
        self.progressbar.setVisible(False)
        box.addWidget(self.progressbar)

        self.lbl_feedback = QLabel("", self.frame_onboarding)
        self.lbl_feedback.setProperty("role", "secundario")
        self.lbl_feedback.setProperty("typo", "meta")
        self.lbl_feedback.setWordWrap(True)
        self.lbl_feedback.setVisible(False)
        box.addWidget(self.lbl_feedback)

        acoes = QHBoxLayout()
        acoes.setSpacing(8)
        self.btn_preparar_tudo = QPushButton("Preparar tudo automaticamente", self.frame_onboarding)
        self.btn_preparar_tudo.setProperty("variant", "sucesso")
        self.btn_preparar_tudo.clicked.connect(self._clicar_preparar_tudo)
        acoes.addWidget(self.btn_preparar_tudo)

        self.btn_config_manual = QPushButton("Configurar manualmente", self.frame_onboarding)
        self.btn_config_manual.setProperty("variant", "secundario")
        self.btn_config_manual.clicked.connect(self._clicar_config_manual)
        acoes.addWidget(self.btn_config_manual)

        acoes.addStretch(1)
        self.btn_ocultar = QPushButton("Ocultar", self.frame_onboarding)
        self.btn_ocultar.setProperty("variant", "secundario")
        self.btn_ocultar.clicked.connect(self._clicar_ocultar)
        acoes.addWidget(self.btn_ocultar)
        box.addLayout(acoes)
        raiz.addWidget(self.frame_onboarding)

        self.frame_player_ausente = QWidget(self)
        box_pl = QHBoxLayout(self.frame_player_ausente)
        box_pl.setContentsMargins(0, 4, 0, 0)
        box_pl.setSpacing(8)
        self.lbl_player_ausente = QLabel(
            "Player MPC-HC não encontrado. Instale em 1 clique para reproduzir seus episódios:",
            self.frame_player_ausente,
        )
        self.lbl_player_ausente.setProperty("role", "erro")
        self.lbl_player_ausente.setWordWrap(True)
        box_pl.addWidget(self.lbl_player_ausente, 1)

        self.btn_instalar_mpchc = QPushButton("Instalar MPC-HC agora", self.frame_player_ausente)
        self.btn_instalar_mpchc.setProperty("variant", "primario")
        self.btn_instalar_mpchc.clicked.connect(self._clicar_instalar_mpchc)
        box_pl.addWidget(self.btn_instalar_mpchc)

        self.btn_fechar_alerta_player = QPushButton("Fechar", self.frame_player_ausente)
        self.btn_fechar_alerta_player.setProperty("variant", "secundario")
        self.btn_fechar_alerta_player.clicked.connect(self._ocultar_alerta_player)
        box_pl.addWidget(self.btn_fechar_alerta_player)
        self.frame_player_ausente.setVisible(False)
        raiz.addWidget(self.frame_player_ausente)

    def atualizar_status(self, status: SystemStatusDTO, dispensado: bool = False) -> None:
        """Atualiza os indicadores do banner de primeiro uso e oculta quando 3/3 prontos."""
        self._ultimo_status = status
        self._dispensado = bool(dispensado)
        vm = apresentar_banner_onboarding(status, dispensado=self._dispensado)
        self.frame_onboarding.setVisible(vm.visivel)
        if vm.visivel:
            self.lbl_titulo.setText(vm.titulo)
            self.lbl_subtitulo.setText(vm.subtitulo)
            self.btn_preparar_tudo.setText(vm.texto_botao_primario)
            for item in vm.itens:
                chip = self._chips.get(item.chave)
                if chip is not None:
                    chip.setText(f"● {item.titulo.split(' ')[0]}: {item.detalhe}")
                    aplicar_propriedade(chip, "variant", "chip_sucesso" if item.pronto else "chip")
        if status.mpchc_disponivel:
            self.frame_player_ausente.setVisible(False)
        self._atualizar_visibilidade_geral()

    def exibir_alerta_player_ausente(self) -> None:
        """Exibe aviso inline orientativo quando o usuario tenta assistir sem MPC-HC."""
        self.frame_player_ausente.setVisible(True)
        self.setVisible(True)

    def _ocultar_alerta_player(self) -> None:
        self.frame_player_ausente.setVisible(False)
        self._atualizar_visibilidade_geral()

    def _atualizar_visibilidade_geral(self) -> None:
        onboarding_vis = not self.frame_onboarding.isHidden()
        player_vis = not self.frame_player_ausente.isHidden()
        self.setVisible(self._ocupado or onboarding_vis or player_vis)

    def _clicar_preparar_tudo(self) -> None:
        if self._on_prepare_all is None or self._ocupado:
            return
        self._ocupado = True
        self.btn_preparar_tudo.setEnabled(False)
        self.btn_ocultar.setEnabled(False)
        self.progressbar.setVisible(True)
        self.progressbar.setValue(50)
        self.lbl_feedback.setText("Iniciando preparação automática...")
        self.lbl_feedback.setProperty("role", "secundario")
        self.lbl_feedback.setVisible(True)

        def _prog(frac: float, msg: str) -> None:
            if not widget_qt_valido(self):
                return
            self.progressbar.setVisible(True)
            self.progressbar.setValue(int(round(max(0.0, min(1.0, frac)) * 1000)))
            self.lbl_feedback.setText(msg)
            self.lbl_feedback.setVisible(True)

        def _fim(ok: bool, msg: str) -> None:
            if not widget_qt_valido(self):
                return
            self._ocupado = False
            self.btn_preparar_tudo.setEnabled(True)
            self.btn_ocultar.setEnabled(True)
            self.progressbar.setVisible(False)
            self.lbl_feedback.setProperty("role", "secundario" if ok else "erro")
            self.lbl_feedback.setText(msg)
            self.lbl_feedback.setVisible(True)
            self._atualizar_visibilidade_geral()

        self._on_prepare_all(_prog, _fim)

    def _clicar_instalar_mpchc(self) -> None:
        if self._on_install_mpchc is None:
            self._clicar_config_manual()
            return
        self.btn_instalar_mpchc.setEnabled(False)
        self.lbl_player_ausente.setText("Baixando MPC-HC portátil...")

        def _prog(_frac: float, msg: str) -> None:
            if widget_qt_valido(self):
                self.lbl_player_ausente.setText(msg)

        def _fim(res: ToolActionResultDTO) -> None:
            if not widget_qt_valido(self):
                return
            self.btn_instalar_mpchc.setEnabled(True)
            if res.sucesso:
                self.frame_player_ausente.setVisible(False)
                self._atualizar_visibilidade_geral()
            else:
                self.lbl_player_ausente.setText(res.mensagem)

        self._on_install_mpchc(TOOL_MPCHC, TOOL_MODE_PORTATIL, _prog, _fim)

    def _clicar_config_manual(self) -> None:
        if self._on_open_integrations is not None:
            self._on_open_integrations()

    def _clicar_ocultar(self) -> None:
        self._dispensado = True
        self.frame_onboarding.setVisible(False)
        self._atualizar_visibilidade_geral()
        if self._on_dismiss is not None:
            self._on_dismiss()
