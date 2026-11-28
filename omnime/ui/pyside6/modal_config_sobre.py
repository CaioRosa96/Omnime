"""Aba PySide6 Sobre com versao, verificacao de atualizacoes e licenciamento sidecar."""
from __future__ import annotations

from typing import Optional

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

from ...contratos_ui import ControladorViewPort, ToolActionResultDTO, UpdateInfoDTO
from ...presentation.update_presenter import formatar_status_atualizacao_sobre
from ...versao import InfoVersao
from .seguranca_qt import widget_qt_valido

_URL_REPOSITORIO = InfoVersao.URL_REPOSITORIO


def construir_aba_sobre_qt(
    parent: QWidget,
    layout_destino: QVBoxLayout,
    controller: Optional[ControladorViewPort],
) -> None:
    """Preenche a aba Sobre do modal de configuracoes."""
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
        lambda: controller.abrir_url_externa(_URL_REPOSITORIO) if controller is not None else None
    )
    linha.addWidget(btn_repo)
    linha.addStretch(1)
    box.addLayout(linha)
    layout_destino.addWidget(card)

    _construir_bloco_atualizacoes_qt(parent, layout_destino, controller)


def _construir_bloco_atualizacoes_qt(
    parent: QWidget,
    layout_destino: QVBoxLayout,
    controller: Optional[ControladorViewPort],
) -> None:
    card_upd = QFrame(parent)
    card_upd.setProperty("variant", "card")
    box_upd = QVBoxLayout(card_upd)
    box_upd.setContentsMargins(14, 12, 14, 12)
    box_upd.setSpacing(6)

    lbl_titulo = QLabel("Atualizações", card_upd)
    lbl_titulo.setProperty("typo", "titulo_card")
    box_upd.addWidget(lbl_titulo)

    txt_app, txt_tdl = formatar_status_atualizacao_sobre(None, None)
    lbl_status_app = QLabel(txt_app, card_upd)
    lbl_status_app.setObjectName("lbl_status_atualizacao_omnime")
    lbl_status_app.setProperty("role", "secundario")
    lbl_status_app.setWordWrap(True)
    box_upd.addWidget(lbl_status_app)

    lbl_status_tdl = QLabel(txt_tdl, card_upd)
    lbl_status_tdl.setObjectName("lbl_status_atualizacao_tradutor")
    lbl_status_tdl.setProperty("role", "secundario")
    lbl_status_tdl.setWordWrap(True)
    box_upd.addWidget(lbl_status_tdl)

    progress = QProgressBar(card_upd)
    progress.setRange(0, 1000)
    progress.setFixedHeight(6)
    progress.setTextVisible(False)
    progress.setVisible(False)
    box_upd.addWidget(progress)

    botoes = QHBoxLayout()
    btn_verificar = QPushButton("Verificar Atualizações", card_upd)
    btn_verificar.setObjectName("btn_verificar_atualizacoes")
    btn_verificar.setProperty("variant", "secundario")
    botoes.addWidget(btn_verificar)

    btn_atualizar_app = QPushButton("Atualizar e Reiniciar", card_upd)
    btn_atualizar_app.setObjectName("btn_atualizar_omnime")
    btn_atualizar_app.setProperty("variant", "primario")
    btn_atualizar_app.setVisible(False)
    botoes.addWidget(btn_atualizar_app)

    btn_atualizar_tdl = QPushButton("Atualizar Tradutor", card_upd)
    btn_atualizar_tdl.setObjectName("btn_atualizar_tradutor_sobre")
    btn_atualizar_tdl.setProperty("variant", "primario")
    btn_atualizar_tdl.setVisible(False)
    botoes.addWidget(btn_atualizar_tdl)
    botoes.addStretch(1)
    box_upd.addLayout(botoes)

    estado: dict[str, Optional[UpdateInfoDTO]] = {"app": None, "tdl": None}

    def _definir_ocupado(ocupado: bool) -> None:
        btn_verificar.setEnabled(not ocupado)
        btn_atualizar_app.setEnabled(not ocupado)
        btn_atualizar_tdl.setEnabled(not ocupado)

    def _ao_verificar_concluir(
        info_app: UpdateInfoDTO, info_tdl: Optional[UpdateInfoDTO]
    ) -> None:
        if not widget_qt_valido(card_upd):
            return
        _definir_ocupado(False)
        estado["app"] = info_app
        estado["tdl"] = info_tdl
        t_app, t_tdl = formatar_status_atualizacao_sobre(info_app, info_tdl)
        lbl_status_app.setText(t_app)
        lbl_status_tdl.setText(t_tdl)
        if info_app.disponivel:
            btn_atualizar_app.setText(
                "Atualizar e Reiniciar" if info_app.pode_auto_atualizar else "Abrir Releases"
            )
            btn_atualizar_app.setVisible(True)
        else:
            btn_atualizar_app.setVisible(False)
        btn_atualizar_tdl.setVisible(bool(info_tdl and info_tdl.disponivel and info_tdl.pode_auto_atualizar))

    def _disparar_verificacao() -> None:
        if controller is None:
            return
        _definir_ocupado(True)
        lbl_status_app.setText("Consultando atualizações no GitHub Releases...")
        controller.verificar_atualizacoes(manual=True, ao_concluir=_ao_verificar_concluir)

    def _ao_progredir(frac: float, msg: str) -> None:
        if not widget_qt_valido(card_upd):
            return
        progress.setVisible(True)
        progress.setValue(int(round(max(0.0, min(1.0, frac)) * 1000)))
        lbl_status_app.setText(msg)

    def _ao_aplicar_app() -> None:
        if controller is None:
            return
        info_app = estado.get("app")
        if info_app is not None and not info_app.pode_auto_atualizar:
            if info_app.url_release:
                controller.abrir_url_externa(info_app.url_release)
            return
        _definir_ocupado(True)
        progress.setVisible(True)
        progress.setValue(0)

        def _fim(sucesso: bool, msg: str) -> None:
            if not widget_qt_valido(card_upd):
                return
            _definir_ocupado(False)
            lbl_status_app.setText(msg)
            if sucesso:
                progress.setValue(1000)

        controller.aplicar_atualizacao_omnime(_ao_progredir, _fim)

    def _ao_atualizar_tdl() -> None:
        if controller is None:
            return
        _definir_ocupado(True)
        progress.setVisible(True)
        progress.setValue(0)

        def _prog_tdl(frac: float, msg: str) -> None:
            if not widget_qt_valido(card_upd):
                return
            progress.setVisible(True)
            progress.setValue(int(round(max(0.0, min(1.0, frac)) * 1000)))
            lbl_status_tdl.setText(msg)

        def _fim_tdl(res: ToolActionResultDTO) -> None:
            if not widget_qt_valido(card_upd):
                return
            _definir_ocupado(False)
            progress.setValue(1000 if res.sucesso else 0)
            lbl_status_tdl.setText(res.mensagem)
            if res.sucesso:
                btn_atualizar_tdl.setVisible(False)

        controller.atualizar_tradutor_bin(_prog_tdl, _fim_tdl)

    btn_verificar.clicked.connect(_disparar_verificacao)
    btn_atualizar_app.clicked.connect(_ao_aplicar_app)
    btn_atualizar_tdl.clicked.connect(_ao_atualizar_tdl)
    layout_destino.addWidget(card_upd)
