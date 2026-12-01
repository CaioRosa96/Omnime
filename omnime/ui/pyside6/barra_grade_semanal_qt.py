"""Barra superior PySide6 de controles da Grade Semanal (dias, filtro, estacao e ordenacao)."""
from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ...presentation.profile_options import ESTACOES_TRIMESTRE_PT, gerar_opcoes_anos
from ...presentation.season_grid_state import OPCOES_DIA_SEMANA, OPCOES_ORDENACAO_GRADE
from .tema_qss import aplicar_propriedade


class BarraGradeSemanalQt(QWidget):
    """Agrupa seletores de dia, busca textual, estacao/ano e ordenacao da Grade Semanal."""

    def __init__(
        self,
        parent: QWidget,
        dia_inicial: str,
        est_atual: str,
        ano_atual: int,
        on_select_day: Callable[[str], None],
        on_filter_text_changed: Callable[[str], None],
        on_sync: Callable[[bool], None],
        on_order_changed: Callable[[int], None],
        on_toggle_hide_tracked: Callable[[bool], None],
    ) -> None:
        super().__init__(parent)
        self._botoes_dia: dict[str, QPushButton] = {}
        self._construir(
            dia_inicial=dia_inicial,
            est_atual=est_atual,
            ano_atual=ano_atual,
            on_select_day=on_select_day,
            on_filter_text_changed=on_filter_text_changed,
            on_sync=on_sync,
            on_order_changed=on_order_changed,
            on_toggle_hide_tracked=on_toggle_hide_tracked,
        )

    def _construir(
        self,
        dia_inicial: str,
        est_atual: str,
        ano_atual: int,
        on_select_day: Callable[[str], None],
        on_filter_text_changed: Callable[[str], None],
        on_sync: Callable[[bool], None],
        on_order_changed: Callable[[int], None],
        on_toggle_hide_tracked: Callable[[bool], None],
    ) -> None:
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(6)

        topo = QHBoxLayout()
        topo.setSpacing(4)
        self._grupo_dias = QButtonGroup(self)
        self._grupo_dias.setExclusive(True)
        for dia in OPCOES_DIA_SEMANA:
            btn = QPushButton(dia, self)
            btn.setCheckable(True)
            ativo = dia == dia_inicial
            btn.setChecked(ativo)
            btn.setProperty("variant", "dia_ativo" if ativo else "dia")
            btn.clicked.connect(lambda _chk=False, d=dia: on_select_day(d))
            self._grupo_dias.addButton(btn)
            topo.addWidget(btn)
            self._botoes_dia[dia] = btn

        self.entry_filtro = QLineEdit(self)
        self.entry_filtro.setPlaceholderText("Filtrar nesta temporada...")
        self.entry_filtro.setClearButtonEnabled(True)
        self.entry_filtro.setMinimumWidth(140)
        self.entry_filtro.textChanged.connect(on_filter_text_changed)
        topo.addWidget(self.entry_filtro, 1)

        self.combo_estacao = QComboBox(self)
        for codigo, rotulo in ESTACOES_TRIMESTRE_PT:
            self.combo_estacao.addItem(rotulo, userData=codigo)
        idx_est = self.combo_estacao.findData(str(est_atual or "").strip().upper())
        if idx_est >= 0:
            self.combo_estacao.setCurrentIndex(idx_est)
        self.combo_estacao.setFixedWidth(104)
        self.combo_estacao.activated.connect(lambda _: on_sync(False))
        topo.addWidget(self.combo_estacao)

        anos = gerar_opcoes_anos(ano_atual)
        self.combo_ano = QComboBox(self)
        self.combo_ano.addItems(anos)
        self.combo_ano.setMaxVisibleItems(14)
        self.combo_ano.setCurrentText(str(ano_atual))
        self.combo_ano.setFixedWidth(74)
        self.combo_ano.activated.connect(lambda _: on_sync(False))
        topo.addWidget(self.combo_ano)

        self.btn_sync = QPushButton("Atualizar", self)
        self.btn_sync.setProperty("variant", "primario")
        self.btn_sync.setToolTip("Atualizar grade da temporada (F5)")
        self.btn_sync.clicked.connect(lambda: on_sync(True))
        topo.addWidget(self.btn_sync)
        raiz.addLayout(topo)

        barra_aux = QHBoxLayout()
        barra_aux.setSpacing(8)
        self.lbl_escopo_filtro = QLabel("Buscando em todos os dias da temporada", self)
        self.lbl_escopo_filtro.setProperty("role", "secundario")
        self.lbl_escopo_filtro.setVisible(False)
        barra_aux.addWidget(self.lbl_escopo_filtro)

        lbl_ord = QLabel("Ordenar:", self)
        lbl_ord.setProperty("role", "secundario")
        barra_aux.addWidget(lbl_ord)

        self.combo_ordenacao = QComboBox(self)
        for chave, rotulo in OPCOES_ORDENACAO_GRADE:
            self.combo_ordenacao.addItem(rotulo, userData=chave)
        self.combo_ordenacao.setFixedWidth(122)
        self.combo_ordenacao.currentIndexChanged.connect(on_order_changed)
        barra_aux.addWidget(self.combo_ordenacao)

        self.chk_ocultar_acompanhados = QCheckBox("Ocultar acompanhados", self)
        self.chk_ocultar_acompanhados.toggled.connect(on_toggle_hide_tracked)
        barra_aux.addWidget(self.chk_ocultar_acompanhados)

        barra_aux.addStretch(1)
        self.lbl_contagem = QLabel("0 animes", self)
        self.lbl_contagem.setProperty("role", "secundario")
        barra_aux.addWidget(self.lbl_contagem)
        raiz.addLayout(barra_aux)

    def atualizar_botoes_dia(self, dia_selecionado: str) -> None:
        """Atualiza visualmente os botoes de dia da semana."""
        for chave, btn in self._botoes_dia.items():
            ativo = chave == dia_selecionado
            btn.setChecked(ativo)
            aplicar_propriedade(btn, "variant", "dia_ativo" if ativo else "dia")
