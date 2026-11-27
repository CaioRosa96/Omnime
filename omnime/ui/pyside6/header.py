"""Barra superior PySide6 com Busca Global AniList e acoes globais."""
from __future__ import annotations

from typing import Callable, Mapping, Optional

from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton

from ...versao import InfoVersao


class HeaderQt(QFrame):
    """Cabecalho principal em Qt com busca global AniList, status e configuracoes."""

    def __init__(
        self,
        parent=None,
        on_open_theme: Optional[Callable[[], None]] = None,
        on_open_settings: Optional[Callable[[], None]] = None,
        on_global_search: Optional[Callable[[str], None]] = None,
    ) -> None:
        super().__init__(parent)
        self.setProperty("variant", "sidebar")
        self.setFixedHeight(54)
        self._on_open_theme = on_open_theme
        self._on_open_settings = on_open_settings
        self._on_global_search = on_global_search
        self._construir_widgets()

    def _construir_widgets(self) -> None:
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 8, 12, 8)
        layout.setSpacing(6)

        self.lbl_logo = QLabel("OMNIME", self)
        self.lbl_logo.setProperty("typo", "logo")
        layout.addWidget(self.lbl_logo)

        self.lbl_sep = QLabel("|", self)
        self.lbl_sep.setProperty("role", "escuro")
        layout.addWidget(self.lbl_sep)

        self.lbl_sub = QLabel("Gerenciador de Temporada", self)
        self.lbl_sub.setProperty("role", "secundario")
        layout.addWidget(self.lbl_sub)

        self.badge_versao = QLabel(InfoVersao.tag(), self)
        self.badge_versao.setProperty("role", "secundario")
        self.badge_versao.setProperty("typo", "mono")
        layout.addWidget(self.badge_versao)

        self.lbl_status = QLabel("Pronto", self)
        self.lbl_status.setProperty("role", "secundario")
        self.lbl_status.setProperty("typo", "mono")
        layout.addWidget(self.lbl_status, 1)

        self.entry_busca = QLineEdit(self)
        self.entry_busca.setPlaceholderText("Buscar qualquer anime no AniList... (Ctrl+K)")
        self.entry_busca.setClearButtonEnabled(True)
        self.entry_busca.setFixedWidth(250)
        self.entry_busca.returnPressed.connect(self._disparar_busca_global)
        layout.addWidget(self.entry_busca)

        self.btn_buscar_global = QPushButton("Buscar", self)
        self.btn_buscar_global.setProperty("variant", "primario")
        self.btn_buscar_global.clicked.connect(self._disparar_busca_global)
        layout.addWidget(self.btn_buscar_global)

        self.btn_tema = QPushButton("Tema", self)
        self.btn_tema.setProperty("variant", "secundario")
        self.btn_tema.clicked.connect(self._disparar_tema)
        layout.addWidget(self.btn_tema)

        self.btn_config = QPushButton("Config", self)
        self.btn_config.setProperty("variant", "secundario")
        self.btn_config.clicked.connect(self._disparar_settings)
        layout.addWidget(self.btn_config)

    def _disparar_busca_global(self) -> None:
        if self._on_global_search is not None:
            self._on_global_search(self.obter_termo_busca())

    def _disparar_tema(self) -> None:
        if self._on_open_theme is not None:
            self._on_open_theme()

    def _disparar_settings(self) -> None:
        if self._on_open_settings is not None:
            self._on_open_settings()

    def obter_termo_busca(self) -> str:
        """Retorna o texto atual da barra de busca global sem espacos nas pontas."""
        return self.entry_busca.text().strip()

    def set_status(self, texto: str, cor: Optional[str] = None) -> None:
        """Atualiza o rotulo de status rapido do cabecalho."""
        self.lbl_status.setText(texto)
        if cor:
            self.lbl_status.setStyleSheet(f"color: {cor};")
        else:
            self.lbl_status.setStyleSheet("")

    def aplicar_tema(self, cores: Mapping[str, str | int]) -> None:
        """Atualiza detalhes visuais complementares quando o tema muda."""
        bg_card = str(cores["bg_card"])
        txt_sec = str(cores["texto_secundario"])
        raio = int(cores["raio_card"])
        self.badge_versao.setStyleSheet(
            f"background-color: {bg_card}; color: {txt_sec}; "
            f"border-radius: {raio}px; padding: 2px 6px;"
        )
