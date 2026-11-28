"""Faixa discreta inline de notificacao de nova versao disponivel do Omnime."""
from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ...contratos_ui import UpdateInfoDTO
from ...presentation.update_presenter import apresentar_banner_atualizacao
from .seguranca_qt import widget_qt_valido


class BannerAtualizacaoQt(QFrame):
    """Banner inline nao-bloqueante para alertar e aplicar atualizacoes seguras."""

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        on_apply_update: Optional[
            Callable[[Callable[[float, str], None], Callable[[bool, str], None]], None]
        ] = None,
        on_open_release: Optional[Callable[[str], None]] = None,
        on_ignore_version: Optional[Callable[[str], None]] = None,
    ) -> None:
        super().__init__(parent)
        self.setProperty("variant", "card")
        self._on_apply_update = on_apply_update
        self._on_open_release = on_open_release
        self._on_ignore_version = on_ignore_version
        self._versao_atual_banner = ""
        self._url_atual_banner = ""
        self._pode_auto_atualizar = False
        self._construir_widgets()
        self.setVisible(False)

    def _construir_widgets(self) -> None:
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(12, 8, 12, 8)
        raiz.setSpacing(6)

        linha = QHBoxLayout()
        linha.setSpacing(8)

        textos = QVBoxLayout()
        textos.setSpacing(2)
        self.lbl_titulo = QLabel("", self)
        self.lbl_titulo.setProperty("typo", "titulo_card")
        textos.addWidget(self.lbl_titulo)

        self.lbl_subtitulo = QLabel("", self)
        self.lbl_subtitulo.setProperty("role", "secundario")
        self.lbl_subtitulo.setProperty("typo", "meta")
        self.lbl_subtitulo.setWordWrap(True)
        textos.addWidget(self.lbl_subtitulo)
        linha.addLayout(textos, 1)

        self.btn_acao_principal = QPushButton("Atualizar e Reiniciar", self)
        self.btn_acao_principal.setProperty("variant", "primario")
        self.btn_acao_principal.clicked.connect(self._ao_clicar_principal)
        linha.addWidget(self.btn_acao_principal)

        self.btn_depois = QPushButton("Depois", self)
        self.btn_depois.setProperty("variant", "secundario")
        self.btn_depois.clicked.connect(self._ao_clicar_depois)
        linha.addWidget(self.btn_depois)

        self.btn_ignorar = QPushButton("Ignorar versão", self)
        self.btn_ignorar.setProperty("variant", "secundario")
        self.btn_ignorar.clicked.connect(self._ao_clicar_ignorar)
        linha.addWidget(self.btn_ignorar)

        raiz.addLayout(linha)

        self.progress_bar = QProgressBar(self)
        self.progress_bar.setRange(0, 1000)
        self.progress_bar.setFixedHeight(6)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setVisible(False)
        raiz.addWidget(self.progress_bar)

    def exibir_atualizacao(self, info: UpdateInfoDTO) -> None:
        """Atualiza textos e exibe o banner caso haja versao elegivel."""
        vm = apresentar_banner_atualizacao(info)
        if not vm.visivel:
            self.setVisible(False)
            return
        self._versao_atual_banner = vm.versao_alvo
        self._url_atual_banner = vm.url_release
        self._pode_auto_atualizar = vm.pode_auto_atualizar
        self.lbl_titulo.setText(vm.titulo)
        self.lbl_subtitulo.setText(vm.subtitulo)
        self.btn_acao_principal.setText(vm.rotulo_acao)
        self.btn_acao_principal.setEnabled(True)
        self.btn_depois.setEnabled(True)
        self.btn_ignorar.setEnabled(True)
        self.progress_bar.setVisible(False)
        self.progress_bar.setValue(0)
        self.setVisible(True)

    def _ao_clicar_principal(self) -> None:
        if self._pode_auto_atualizar and self._on_apply_update is not None:
            self.btn_acao_principal.setEnabled(False)
            self.btn_depois.setEnabled(False)
            self.btn_ignorar.setEnabled(False)
            self.progress_bar.setVisible(True)
            self.progress_bar.setValue(0)
            self._on_apply_update(self._ao_progredir, self._ao_concluir)
            return
        if self._url_atual_banner and self._on_open_release is not None:
            self._on_open_release(self._url_atual_banner)

    def _ao_clicar_depois(self) -> None:
        self.setVisible(False)

    def _ao_clicar_ignorar(self) -> None:
        versao = self._versao_atual_banner
        self.setVisible(False)
        if versao and self._on_ignore_version is not None:
            self._on_ignore_version(versao)

    def _ao_progredir(self, fracao: float, msg: str) -> None:
        if not widget_qt_valido(self):
            return
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(int(round(max(0.0, min(1.0, fracao)) * 1000)))
        self.lbl_subtitulo.setText(msg)

    def _ao_concluir(self, sucesso: bool, msg: str) -> None:
        if not widget_qt_valido(self):
            return
        self.lbl_subtitulo.setText(msg)
        if sucesso:
            self.progress_bar.setValue(1000)
        else:
            self.btn_acao_principal.setEnabled(True)
            self.btn_depois.setEnabled(True)
            self.btn_ignorar.setEnabled(True)
