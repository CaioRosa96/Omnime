"""Aba PySide6 Sobre com versao, creditos e licenciamento sidecar."""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ...contratos_ui import ControladorViewPort
from ...versao import InfoVersao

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
        "Utilitários externos (MPC-HC, MKVToolNix e TradutorLegendas26) operam como processos "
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
