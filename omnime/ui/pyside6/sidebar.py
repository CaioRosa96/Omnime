"""Barra lateral PySide6 de navegacao e status de integracoes."""
from __future__ import annotations

from typing import Callable, Mapping, Optional

from PySide6.QtWidgets import QButtonGroup, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from ...contratos_ui import SystemStatusDTO
from ...presentation.sidebar_counters import (
    ABAS_NAVEGACAO,
    SERVICOS_UI,
    apresentar_status_sidebar,
    formatar_rotulo_aba_sidebar,
)
from ...presentation.theme_tokens import TEMAS
from .tema_qss import aplicar_propriedade


class SidebarQt(QFrame):
    """Painel esquerdo fixo em Qt com abas principais e indicadores de sistema."""

    def __init__(
        self,
        parent=None,
        on_select_tab: Optional[Callable[[str], None]] = None,
        on_toggle_scheduler: Optional[Callable[[bool], None]] = None,
        on_open_integrations: Optional[Callable[[], None]] = None,
    ) -> None:
        super().__init__(parent)
        self.setProperty("variant", "sidebar")
        self.setFixedWidth(234)
        self._on_select_tab = on_select_tab
        self._on_toggle_scheduler = on_toggle_scheduler
        self._on_open_integrations = on_open_integrations
        self._aba_ativa = "grade"
        self._scheduler_ativo = True
        self._ultimo_status: Optional[SystemStatusDTO] = None
        self._paleta_atual: Mapping[str, str | int] = TEMAS["escuro"]
        self._contadores = {"grade": 0, "watchlist": 0, "em_andamento": 0, "downloads": 0}
        self._labels_rotulo = dict(ABAS_NAVEGACAO)
        self._botoes_aba: dict[str, QPushButton] = {}
        self._labels_status: dict[str, QLabel] = {}
        self._construir_widgets()

    def _construir_widgets(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 14, 12, 12)
        layout.setSpacing(6)

        self.lbl_nav = QLabel("NAVEGAÇÃO", self)
        self.lbl_nav.setProperty("role", "escuro")
        self.lbl_nav.setProperty("typo", "titulo_episodio")
        layout.addWidget(self.lbl_nav)

        self._grupo_abas = QButtonGroup(self)
        self._grupo_abas.setExclusive(True)
        for chave, rotulo in ABAS_NAVEGACAO:
            btn = QPushButton(rotulo, self)
            btn.setCheckable(True)
            btn.setChecked(chave == self._aba_ativa)
            btn.setProperty("variant", "nav_ativo" if chave == self._aba_ativa else "nav")
            btn.clicked.connect(lambda _chk=False, c=chave: self._clicar_aba(c))
            self._grupo_abas.addButton(btn)
            layout.addWidget(btn)
            self._botoes_aba[chave] = btn

        layout.addStretch(1)

        self.frame_integracoes = QFrame(self)
        self.frame_integracoes.setProperty("variant", "card")
        box_int = QVBoxLayout(self.frame_integracoes)
        box_int.setContentsMargins(10, 10, 10, 10)
        box_int.setSpacing(6)

        self.lbl_titulo_int = QLabel("Serviços do Sistema", self.frame_integracoes)
        self.lbl_titulo_int.setProperty("typo", "titulo_card")
        box_int.addWidget(self.lbl_titulo_int)

        for chave_svc, nome_svc in SERVICOS_UI:
            linha = QHBoxLayout()
            lbl_nome = QLabel(nome_svc, self.frame_integracoes)
            lbl_nome.setProperty("role", "secundario")
            lbl_nome.setProperty("typo", "meta")
            lbl_val = QLabel("● --", self.frame_integracoes)
            lbl_val.setProperty("role", "escuro")
            lbl_val.setProperty("typo", "mono_sm")
            linha.addWidget(lbl_nome, 1)
            linha.addWidget(lbl_val)
            box_int.addLayout(linha)
            self._labels_status[chave_svc] = lbl_val

        self.btn_toggle_scheduler = QPushButton("Pausar Automação", self.frame_integracoes)
        self.btn_toggle_scheduler.setProperty("variant", "secundario")
        self.btn_toggle_scheduler.clicked.connect(self._alternar_scheduler)
        box_int.addWidget(self.btn_toggle_scheduler)

        self.btn_configurar_integracoes = QPushButton("Configurar serviços", self.frame_integracoes)
        self.btn_configurar_integracoes.setProperty("variant", "secundario")
        self.btn_configurar_integracoes.clicked.connect(self._abrir_config_integracoes)
        self.btn_configurar_integracoes.setVisible(False)
        box_int.addWidget(self.btn_configurar_integracoes)
        layout.addWidget(self.frame_integracoes)

    def _clicar_aba(self, aba: str) -> None:
        if aba == self._aba_ativa:
            return
        self.selecionar_aba(aba)
        if self._on_select_tab is not None:
            self._on_select_tab(aba)

    def _alternar_scheduler(self) -> None:
        if self._on_toggle_scheduler is not None:
            self._on_toggle_scheduler(not self._scheduler_ativo)

    def _abrir_config_integracoes(self) -> None:
        if self._on_open_integrations is not None:
            self._on_open_integrations()

    def selecionar_aba(self, aba: str) -> None:
        """Destaca visualmente a aba selecionada na navegacao lateral."""
        if aba not in self._botoes_aba:
            return
        self._aba_ativa = aba
        for chave, btn in self._botoes_aba.items():
            ativo = chave == aba
            btn.setChecked(ativo)
            aplicar_propriedade(btn, "variant", "nav_ativo" if ativo else "nav")

    def atualizar_contadores(
        self,
        total_grade: int,
        total_watchlist: int,
        total_downloads: int = 0,
        total_em_andamento: int = 0,
    ) -> None:
        """Atualiza os contadores exibidos nos botoes da navegacao."""
        self._contadores = {
            "grade": total_grade,
            "watchlist": total_watchlist,
            "em_andamento": total_em_andamento,
            "downloads": total_downloads,
        }
        for chave, btn in self._botoes_aba.items():
            btn.setText(formatar_rotulo_aba_sidebar(self._labels_rotulo[chave], self._contadores[chave]))

    def atualizar_status_sistema(self, status: SystemStatusDTO) -> None:
        """Atualiza os indicadores visuais das integracoes e do scheduler."""
        self._ultimo_status = status
        vm = apresentar_status_sidebar(status, self._paleta_atual)
        self._scheduler_ativo = vm.scheduler_ativo
        for chave, (texto, cor) in vm.badges.items():
            lbl = self._labels_status[chave]
            lbl.setText(texto)
            lbl.setStyleSheet(f"color: {cor};")
        if "qb" in self._labels_status:
            self._labels_status["qb"].setToolTip(status.qbittorrent_status_detalhe or "")
        self.btn_toggle_scheduler.setText(vm.botao_scheduler_texto)
        self.btn_configurar_integracoes.setVisible(vm.algum_servico_indisponivel)

    def aplicar_tema(self, cores: Mapping[str, str | int]) -> None:
        """Propaga o tema ativo para os indicadores da barra lateral."""
        self._paleta_atual = cores
        if self._ultimo_status is not None:
            self.atualizar_status_sistema(self._ultimo_status)
