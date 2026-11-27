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

from ... import __version__
from ...contratos_ui import ControladorViewPort

_URL_REPOSITORIO = "https://github.com/CaioRosa96/Omnime"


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

    lbl_nome = QLabel(f"Omnime v{__version__}", card)
    lbl_nome.setProperty("typo", "titulo_painel")
    box.addWidget(lbl_nome)

    lbl_desc = QLabel(
        "Gerenciador automatico de animes com integracao AniList, Nyaa, qBittorrent WebUI, "
        "TradutorLegendas26 e MPC-HC em arquitetura sidecar desacoplada.",
        card,
    )
    lbl_desc.setProperty("role", "secundario")
    lbl_desc.setWordWrap(True)
    box.addWidget(lbl_desc)

    lbl_lic = QLabel(
        "Dependencias externas GPL/LGPLv3 residem isoladas fora do nucleo para manter "
        "fronteira limpa de processos e conformidade de licencas.",
        card,
    )
    lbl_lic.setProperty("role", "escuro")
    lbl_lic.setWordWrap(True)
    box.addWidget(lbl_lic)

    linha = QHBoxLayout()
    btn_repo = QPushButton("Abrir Repositorio GitHub", card)
    btn_repo.setProperty("variant", "primario")
    btn_repo.clicked.connect(
        lambda: controller.abrir_url_externa(_URL_REPOSITORIO) if controller is not None else None
    )
    linha.addWidget(btn_repo)
    linha.addStretch(1)
    box.addLayout(linha)

    layout_destino.addWidget(card)
