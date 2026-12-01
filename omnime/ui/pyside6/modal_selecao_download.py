"""Modal PySide6 para escolha do modo de download e perfil inicial ao acompanhar anime."""
from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
)

from ...presentation.contracts import SearchProfileDTO
from ...presentation.profile_options import (
    CODECS_SELECAO_DOWNLOAD,
    RESOLUCOES_SELECAO_DOWNLOAD,
    construir_perfil_selecao_download,
    preferir_batch_padrao_por_modo,
    resolver_preferir_batch_dto,
)
from .secao_expansivel_qt import SecaoExpansivelQt


class ModalSelecaoDownloadQt(QDialog):
    """Permite escolher On Demand, Faixa Customizada ou Padrao antes de rastrear."""

    def __init__(
        self,
        parent=None,
        anime_title: str = "",
        total_episodes: int | None = None,
        perfil_inicial: SearchProfileDTO | None = None,
        on_confirm: Callable[[SearchProfileDTO], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Configurar Acompanhamento")
        self.setModal(True)
        self.setMinimumWidth(460)
        self._anime_title = anime_title
        self._total_episodes = total_episodes
        self._perfil_inicial = perfil_inicial
        self._on_confirm = on_confirm
        self._modo_atual = perfil_inicial.modo_download if perfil_inicial else "ON_DEMAND"
        self._construir_widgets()
        self._preencher_valores_iniciais()

    def _construir_widgets(self) -> None:
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(16, 16, 16, 16)
        raiz.setSpacing(10)

        self.lbl_titulo = QLabel(self._anime_title or "Selecionar Modo de Download", self)
        self.lbl_titulo.setWordWrap(True)
        self.lbl_titulo.setProperty("typo", "titulo_modal")
        raiz.addWidget(self.lbl_titulo)

        total_txt = (
            f"Total previsto: {self._total_episodes} ep."
            if self._total_episodes
            else "Total de episódios: em aberto"
        )
        self.lbl_info = QLabel(total_txt, self)
        self.lbl_info.setProperty("role", "secundario")
        raiz.addWidget(self.lbl_info)

        card_modos = QFrame(self)
        card_modos.setProperty("variant", "card")
        box_modos = QVBoxLayout(card_modos)
        box_modos.setContentsMargins(12, 10, 12, 10)
        box_modos.setSpacing(6)

        self._grupo_modos = QButtonGroup(self)
        self.radio_on_demand = QRadioButton(
            "Econômico (Recomendado — mantém até 3 episódios baixados por vez)", card_modos
        )
        self.radio_faixa = QRadioButton(
            "Intervalo específico (escolher do episódio inicial ao final)", card_modos
        )
        self.radio_padrao = QRadioButton(
            "Temporada completa (baixa todos os episódios disponíveis)", card_modos
        )

        for rb, modo in (
            (self.radio_on_demand, "ON_DEMAND"),
            (self.radio_faixa, "FAIXA"),
            (self.radio_padrao, "PADRAO"),
        ):
            self._grupo_modos.addButton(rb)
            rb.toggled.connect(lambda checked, m=modo: self.selecionar_modo(m) if checked else None)
            box_modos.addWidget(rb)

        linha_faixa = QHBoxLayout()
        linha_faixa.setContentsMargins(22, 0, 0, 4)
        linha_faixa.setSpacing(8)
        linha_faixa.addWidget(QLabel("De:", card_modos))
        self.entry_inicio = QLineEdit(card_modos)
        self.entry_inicio.setFixedWidth(70)
        linha_faixa.addWidget(self.entry_inicio)
        linha_faixa.addWidget(QLabel("Até:", card_modos))
        self.entry_fim = QLineEdit(card_modos)
        self.entry_fim.setFixedWidth(70)
        self.entry_fim.setPlaceholderText("Fim")
        linha_faixa.addWidget(self.entry_fim)
        linha_faixa.addStretch(1)
        box_modos.addLayout(linha_faixa)
        raiz.addWidget(card_modos)

        self.secao_avancada = SecaoExpansivelQt(
            self,
            titulo_fechado="Qualidade e filtros avançados ▸",
            titulo_aberto="Qualidade e filtros avançados ▾",
            expandida=False,
        )
        av_box = self.secao_avancada.layout_conteudo

        linha_filtros = QHBoxLayout()
        linha_filtros.setSpacing(10)
        linha_filtros.addWidget(QLabel("Resolução:", self.secao_avancada.conteudo))
        self.combo_resolucao = QComboBox(self.secao_avancada.conteudo)
        self.combo_resolucao.addItems(RESOLUCOES_SELECAO_DOWNLOAD)
        self.combo_resolucao.currentTextChanged.connect(lambda _t: self._atualizar_resumo_avancado())
        linha_filtros.addWidget(self.combo_resolucao, 1)

        linha_filtros.addWidget(QLabel("Codec:", self.secao_avancada.conteudo))
        self.combo_codec = QComboBox(self.secao_avancada.conteudo)
        self.combo_codec.addItems(CODECS_SELECAO_DOWNLOAD)
        self.combo_codec.currentTextChanged.connect(lambda _t: self._atualizar_resumo_avancado())
        linha_filtros.addWidget(self.combo_codec, 1)
        av_box.addLayout(linha_filtros)

        self.chk_preferir_batch = QCheckBox(
            "Priorizar pacotes Batch (temporada/cour completo)", self.secao_avancada.conteudo
        )
        self.chk_preferir_batch.toggled.connect(lambda _c: self._atualizar_resumo_avancado())
        av_box.addWidget(self.chk_preferir_batch)
        raiz.addWidget(self.secao_avancada)

        rodape = QHBoxLayout()
        rodape.addStretch(1)
        self.btn_cancelar = QPushButton("Cancelar", self)
        self.btn_cancelar.setProperty("variant", "secundario")
        self.btn_cancelar.clicked.connect(self.reject)
        rodape.addWidget(self.btn_cancelar)

        self.btn_confirmar = QPushButton("Confirmar", self)
        self.btn_confirmar.setProperty("variant", "sucesso")
        self.btn_confirmar.clicked.connect(self._confirmar)
        rodape.addWidget(self.btn_confirmar)
        raiz.addLayout(rodape)

    def _preencher_valores_iniciais(self) -> None:
        base = self._perfil_inicial
        if base is not None:
            self.combo_resolucao.setCurrentText(base.resolution)
            self.combo_codec.setCurrentText(base.codec)
            self.entry_inicio.setText(str(base.faixa_inicio or 1))
            if base.faixa_fim is not None:
                self.entry_fim.setText(str(base.faixa_fim))
            elif self._total_episodes:
                self.entry_fim.setText(str(self._total_episodes))
        else:
            self.entry_inicio.setText("1")
            if self._total_episodes:
                self.entry_fim.setText(str(self._total_episodes))

        mapa_radio = {
            "ON_DEMAND": self.radio_on_demand,
            "FAIXA": self.radio_faixa,
            "PADRAO": self.radio_padrao,
        }
        radio = mapa_radio.get(self._modo_atual, self.radio_on_demand)
        radio.blockSignals(True)
        radio.setChecked(True)
        radio.blockSignals(False)
        self._atualizar_campos_faixa()
        pref_batch = (
            resolver_preferir_batch_dto(base)
            if base is not None
            else preferir_batch_padrao_por_modo(self._modo_atual)
        )
        self.chk_preferir_batch.setChecked(pref_batch)
        self._atualizar_resumo_avancado()

    def _atualizar_resumo_avancado(self) -> None:
        res = self.combo_resolucao.currentText() or "1080p"
        codec = self.combo_codec.currentText() or "Qualquer"
        batch_txt = "Batch priorizado" if self.chk_preferir_batch.isChecked() else "Episódio a episódio"
        self.secao_avancada.definir_resumo(f"{res} • Codec: {codec} • {batch_txt}")

    def _atualizar_campos_faixa(self) -> None:
        habilitado = self._modo_atual == "FAIXA"
        self.entry_inicio.setEnabled(habilitado)
        self.entry_fim.setEnabled(habilitado)

    def selecionar_modo(self, modo: str) -> None:
        """Atualiza o modo selecionado e sincroniza faixa e preferencia de Batch."""
        if modo not in ("ON_DEMAND", "FAIXA", "PADRAO"):
            return
        self._modo_atual = modo
        mapa_radio = {
            "ON_DEMAND": self.radio_on_demand,
            "FAIXA": self.radio_faixa,
            "PADRAO": self.radio_padrao,
        }
        rb = mapa_radio[modo]
        if not rb.isChecked():
            rb.blockSignals(True)
            rb.setChecked(True)
            rb.blockSignals(False)
        self._atualizar_campos_faixa()
        self.chk_preferir_batch.setChecked(preferir_batch_padrao_por_modo(modo))
        self._atualizar_resumo_avancado()

    def obter_perfil_construido(self) -> SearchProfileDTO:
        """Constroi SearchProfileDTO validado a partir das selecoes do modal."""
        return construir_perfil_selecao_download(
            self._perfil_inicial,
            self._modo_atual,
            self.entry_inicio.text(),
            self.entry_fim.text(),
            self.combo_resolucao.currentText(),
            self.combo_codec.currentText(),
            preferir_batch=self.chk_preferir_batch.isChecked(),
        )

    def _confirmar(self) -> None:
        perfil = self.obter_perfil_construido()
        if self._on_confirm is not None:
            self._on_confirm(perfil)
        self.accept()
