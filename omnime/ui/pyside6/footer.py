"""Rodape PySide6 com barra de progresso, ciclo manual e gaveta retratil de logs."""
from __future__ import annotations

from typing import Callable, Mapping, Optional

from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .tema_qss import aplicar_propriedade

_MAX_LINHAS_CONSOLE = 400


class FooterQt(QFrame):
    """Rodape sanfonado em Qt com barra de progresso global e console dev."""

    def __init__(
        self,
        parent=None,
        on_trigger_scheduler: Optional[Callable[[], None]] = None,
        on_open_logs_folder: Optional[Callable[[], None]] = None,
        on_open_dev_tools: Optional[Callable[[], None]] = None,
        on_change_log_level: Optional[Callable[[str], None]] = None,
        dev_mode: bool = False,
    ) -> None:
        super().__init__(parent)
        self.setProperty("variant", "sidebar")
        self._on_trigger_scheduler = on_trigger_scheduler
        self._on_open_logs_folder = on_open_logs_folder
        self._on_open_dev_tools = on_open_dev_tools
        self._on_change_log_level = on_change_log_level
        self._dev_mode = bool(dev_mode)
        self._logs_visiveis = False
        self._construir_widgets()

    def _construir_widgets(self) -> None:
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(10, 6, 10, 6)
        raiz.setSpacing(6)

        self.progressbar = QProgressBar(self)
        self.progressbar.setRange(0, 1000)
        self.progressbar.setValue(0)
        self.progressbar.setTextVisible(False)
        self.progressbar.setFixedHeight(6)
        self.progressbar.setVisible(False)
        raiz.addWidget(self.progressbar)

        linha = QHBoxLayout()
        linha.setSpacing(6)

        self._grupo_dev = QWidget(self)
        box_dev = QHBoxLayout(self._grupo_dev)
        box_dev.setContentsMargins(0, 0, 6, 0)
        box_dev.setSpacing(6)

        self.btn_logs = QPushButton("Console de Logs", self._grupo_dev)
        self.btn_logs.setProperty("variant", "secundario")
        self.btn_logs.clicked.connect(self.toggle_logs)
        box_dev.addWidget(self.btn_logs)

        self.btn_pasta_logs = QPushButton("Pasta de Logs", self._grupo_dev)
        self.btn_pasta_logs.setProperty("variant", "secundario")
        self.btn_pasta_logs.clicked.connect(self._abrir_pasta_logs)
        box_dev.addWidget(self.btn_pasta_logs)

        self.btn_ferramentas_dev = QPushButton("Ferramentas Dev", self._grupo_dev)
        self.btn_ferramentas_dev.setProperty("variant", "secundario")
        self.btn_ferramentas_dev.clicked.connect(self._abrir_ferramentas_dev)
        box_dev.addWidget(self.btn_ferramentas_dev)
        linha.addWidget(self._grupo_dev)

        self.lbl_status = QLabel("Automação pronta — clique em Verificar Agora para checar novidades", self)
        self.lbl_status.setProperty("role", "secundario")
        linha.addWidget(self.lbl_status, 1)

        self.lbl_porcentagem = QLabel("", self)
        self.lbl_porcentagem.setProperty("typo", "mono_bold")
        self.lbl_porcentagem.setVisible(False)
        linha.addWidget(self.lbl_porcentagem)

        self.btn_verificar = QPushButton("Verificar Agora", self)
        self.btn_verificar.setProperty("variant", "sucesso")
        self.btn_verificar.clicked.connect(self._disparar_verificacao)
        linha.addWidget(self.btn_verificar)

        raiz.addLayout(linha)

        self.frame_gaveta = QFrame(self)
        self.frame_gaveta.setProperty("variant", "console")
        box_gaveta = QVBoxLayout(self.frame_gaveta)
        box_gaveta.setContentsMargins(6, 6, 6, 6)
        box_gaveta.setSpacing(4)

        topo_gaveta = QHBoxLayout()
        self.lbl_nivel_log = QLabel("Nível de Log:", self.frame_gaveta)
        self.lbl_nivel_log.setProperty("role", "secundario")
        topo_gaveta.addWidget(self.lbl_nivel_log)

        self._grupo_nivel = QButtonGroup(self)
        self._grupo_nivel.setExclusive(True)
        self.btn_nivel_info = QPushButton("INFO", self.frame_gaveta)
        self.btn_nivel_debug = QPushButton("DEBUG", self.frame_gaveta)
        for nivel, btn in (("INFO", self.btn_nivel_info), ("DEBUG", self.btn_nivel_debug)):
            btn.setCheckable(True)
            btn.setChecked(nivel == "INFO")
            btn.setProperty("variant", "dia_ativo" if nivel == "INFO" else "dia")
            btn.clicked.connect(lambda _chk=False, n=nivel: self._ao_alterar_nivel_log(n))
            self._grupo_nivel.addButton(btn)
            topo_gaveta.addWidget(btn)

        topo_gaveta.addStretch(1)
        self.btn_limpar_console = QPushButton("Limpar Console", self.frame_gaveta)
        self.btn_limpar_console.setProperty("variant", "secundario")
        self.btn_limpar_console.clicked.connect(self.limpar_console)
        topo_gaveta.addWidget(self.btn_limpar_console)
        box_gaveta.addLayout(topo_gaveta)

        self.txt_console = QPlainTextEdit(self.frame_gaveta)
        self.txt_console.setReadOnly(True)
        self.txt_console.setMaximumBlockCount(_MAX_LINHAS_CONSOLE)
        self.txt_console.setFixedHeight(125)
        box_gaveta.addWidget(self.txt_console)

        self.frame_gaveta.setVisible(False)
        raiz.addWidget(self.frame_gaveta)
        self.definir_modo_desenvolvedor(self._dev_mode)

    def _disparar_verificacao(self) -> None:
        if self._on_trigger_scheduler is not None:
            self._on_trigger_scheduler()

    def _abrir_pasta_logs(self) -> None:
        if self._on_open_logs_folder is not None:
            self._on_open_logs_folder()

    def _abrir_ferramentas_dev(self) -> None:
        if self._on_open_dev_tools is not None:
            self._on_open_dev_tools()

    def _ao_alterar_nivel_log(self, nivel: str) -> None:
        aplicar_propriedade(self.btn_nivel_info, "variant", "dia_ativo" if nivel == "INFO" else "dia")
        aplicar_propriedade(self.btn_nivel_debug, "variant", "dia_ativo" if nivel == "DEBUG" else "dia")
        self.btn_nivel_info.setChecked(nivel == "INFO")
        self.btn_nivel_debug.setChecked(nivel == "DEBUG")
        if self._on_change_log_level is not None:
            self._on_change_log_level(nivel)

    def definir_modo_desenvolvedor(self, ativo: bool) -> None:
        """Exibe ou oculta os controles de diagnostico e log do Modo Desenvolvedor."""
        self._dev_mode = bool(ativo)
        self._grupo_dev.setVisible(self._dev_mode)
        if not self._dev_mode:
            if self._logs_visiveis:
                self.toggle_logs()
            self.btn_nivel_info.setChecked(True)
            aplicar_propriedade(self.btn_nivel_info, "variant", "dia_ativo")
            aplicar_propriedade(self.btn_nivel_debug, "variant", "dia")

    def limpar_console(self) -> None:
        """Esvazia o historico exibido no console do rodape."""
        self.txt_console.clear()

    def toggle_logs(self) -> None:
        """Alterna a exibicao da gaveta retratil de logs."""
        self._logs_visiveis = not self._logs_visiveis
        self.frame_gaveta.setVisible(self._logs_visiveis)
        self.btn_logs.setText("Ocultar Logs" if self._logs_visiveis else "Console de Logs")

    def escrever_log(self, msg: str) -> None:
        """Anexa uma linha ao console respeitando o teto de 400 blocos."""
        self.txt_console.appendPlainText(str(msg))

    def set_status(self, msg: str) -> None:
        """Atualiza o texto descritivo da barra de status."""
        self.lbl_status.setText(msg)

    def set_progresso(self, atual: int, total: int, msg_status: Optional[str] = None) -> None:
        """Exibe barra de progresso durante execucoes ativas e oculta quando ocioso."""
        em_andamento = total > 0 and atual < total
        razao = 0.0 if total <= 0 else min(1.0, max(0.0, atual / total))
        self.progressbar.setValue(int(round(razao * 1000)) if em_andamento else 0)
        self.lbl_porcentagem.setText(f"{int(round(razao * 100))}%" if em_andamento else "")
        self.progressbar.setVisible(em_andamento)
        self.lbl_porcentagem.setVisible(em_andamento)
        if msg_status is not None:
            self.set_status(msg_status)

    def aplicar_tema(self, cores: Mapping[str, str | int]) -> None:
        """Reaplica paleta ativa aos badges/textos do rodape."""
        _ = cores
