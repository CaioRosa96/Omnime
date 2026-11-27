"""Gerenciador inline PySide6 do fluxo de busca e substituicao por legenda PT."""
from __future__ import annotations

from typing import Callable, Mapping, Optional

from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ...contratos_ui import EpisodeViewDTO, ReleaseCandidateDTO
from ...presentation.episode_card_presenter import EpisodeCardVM, apresentar_card_episodio
from ...presentation.theme_tokens import TEMAS
from .seguranca_qt import widget_qt_valido
from .tema_qss import aplicar_propriedade

_MAPA_ESTILO_PT = {
    "primario": "primario",
    "ambar": "ambar",
    "danger": "perigo",
}


class GestorSubstituicaoPtQt:
    """Coordena o badge de fonte, o botao Buscar PT e a faixa inline de confirmacao/erro."""

    def __init__(
        self,
        parent: QWidget,
        btn_pt: QPushButton,
        lbl_fonte: QLabel,
        layout_destino: Optional[QVBoxLayout] = None,
        on_search_pt: Optional[
            Callable[[str, Callable[[Optional[ReleaseCandidateDTO], Optional[str]], None]], None]
        ] = None,
        on_confirm_pt: Optional[Callable[[str, ReleaseCandidateDTO], None]] = None,
        on_cancel_pt: Optional[Callable[[str], None]] = None,
    ) -> None:
        self._parent = parent
        self._btn_pt = btn_pt
        self._lbl_fonte = lbl_fonte
        self._on_search_pt = on_search_pt
        self._on_confirm_pt = on_confirm_pt
        self._on_cancel_pt = on_cancel_pt
        self._dto: Optional[EpisodeViewDTO] = None
        self._estado_busca: str = "NEUTRO"
        self._texto_vermelho: str = "Nao Encontrado"
        self._acao_atual: str = "buscar_pt"
        self._candidato_pendente: Optional[ReleaseCandidateDTO] = None
        self._cores: Mapping[str, str | int] = TEMAS["escuro"]
        self._construir_faixa_confirmacao(layout_destino)
        self._btn_pt.clicked.connect(self._ao_clicar_btn_pt)

    def _construir_faixa_confirmacao(self, layout_destino: Optional[QVBoxLayout]) -> None:
        self.frame_confirmacao = QFrame(self._parent)
        self.frame_confirmacao.setProperty("variant", "card")
        box = QHBoxLayout(self.frame_confirmacao)
        box.setContentsMargins(8, 6, 8, 6)
        box.setSpacing(6)

        self.lbl_mensagem_pt = QLabel("", self.frame_confirmacao)
        self.lbl_mensagem_pt.setProperty("role", "secundario")
        self.lbl_mensagem_pt.setProperty("typo", "meta")
        self.lbl_mensagem_pt.setWordWrap(True)
        box.addWidget(self.lbl_mensagem_pt, 1)

        self.btn_confirmar_pt = QPushButton("Baixar e Substituir", self.frame_confirmacao)
        self.btn_confirmar_pt.setProperty("variant", "sucesso")
        self.btn_confirmar_pt.clicked.connect(self._confirmar_release_inline)
        box.addWidget(self.btn_confirmar_pt)

        self.btn_cancelar_pt = QPushButton("Cancelar", self.frame_confirmacao)
        self.btn_cancelar_pt.setProperty("variant", "secundario")
        self.btn_cancelar_pt.clicked.connect(self._cancelar_release_inline)
        box.addWidget(self.btn_cancelar_pt)

        self.frame_confirmacao.setVisible(False)
        if layout_destino is not None:
            layout_destino.addWidget(self.frame_confirmacao)

    def obter_estado_apresentacao(self, dto: EpisodeViewDTO) -> tuple[str, str]:
        """Normaliza o estado de busca PT e retorna (estado_busca_pt, texto_vermelho_pt)."""
        if not dto.em_substituicao and self._estado_busca == "BUSCANDO":
            self._estado_busca = "NEUTRO"
        return self._estado_busca, self._texto_vermelho

    def atualizar(
        self,
        dto: EpisodeViewDTO,
        cores: Optional[Mapping[str, str | int]] = None,
        vm: Optional[EpisodeCardVM] = None,
    ) -> None:
        """Sincroniza badge de fonte e estado do botao PT reutilizando EpisodeCardVM."""
        mudou_ep = self._dto is not None and self._dto.episode_id != dto.episode_id
        self._dto = dto
        if mudou_ep:
            self._ocultar_confirmacao_inline()
        if cores is not None:
            self._cores = cores
        self.obter_estado_apresentacao(dto)
        self._aplicar_visual(vm=vm)

    def aplicar_tema(self, cores: Mapping[str, str | int]) -> None:
        """Reaplica paleta de cores do tema ativo no badge e botao PT."""
        self._cores = cores
        if self._dto is not None:
            self._aplicar_visual()

    def _aplicar_visual(self, vm: Optional[EpisodeCardVM] = None) -> None:
        if self._dto is None:
            return
        if vm is None:
            vm = apresentar_card_episodio(
                self._dto,
                paleta=self._cores,
                estado_busca_pt=self._estado_busca,
                texto_vermelho_pt=self._texto_vermelho,
            )
        self._acao_atual = vm.btn_pt_acao
        raio = int(self._cores["raio_card"])
        if vm.mostrar_badge_pt:
            self._lbl_fonte.setText(vm.badge_pt_texto)
            self._lbl_fonte.setStyleSheet(
                f"background-color: {vm.badge_pt_bg}; color: {vm.badge_pt_txt}; "
                f"border-radius: {raio}px; padding: 2px 6px;"
            )
            self._lbl_fonte.setVisible(True)
        else:
            self._lbl_fonte.setVisible(False)

        if vm.mostrar_btn_pt:
            self._btn_pt.setText(vm.btn_pt_texto)
            self._btn_pt.setEnabled(vm.btn_pt_habilitado)
            variante = _MAPA_ESTILO_PT.get(vm.btn_pt_estilo, "primario")
            aplicar_propriedade(self._btn_pt, "variant", variante)
            self._btn_pt.setVisible(True)
        else:
            self._btn_pt.setVisible(False)

    def _ao_clicar_btn_pt(self) -> None:
        if self._dto is None:
            return
        acao = self._acao_atual
        if acao == "cancelar_substituicao":
            self._ocultar_confirmacao_inline()
            if self._on_cancel_pt is not None:
                self._on_cancel_pt(self._dto.episode_id)
            return
        if acao == "restaurar_neutro":
            self._ocultar_confirmacao_inline()
            self._estado_busca = "NEUTRO"
            self._aplicar_visual()
            return
        if acao == "buscar_pt":
            self._iniciar_busca_pt(self._dto.episode_id)

    def _iniciar_busca_pt(self, episode_id: str) -> None:
        if self._on_search_pt is None:
            return
        self._ocultar_confirmacao_inline()
        self._estado_busca = "BUSCANDO"
        self._aplicar_visual()
        self._on_search_pt(
            episode_id,
            lambda candidato, erro: self._ao_concluir_busca_pt(episode_id, candidato, erro),
        )

    def _ocultar_confirmacao_inline(self) -> None:
        self._candidato_pendente = None
        if widget_qt_valido(self.frame_confirmacao):
            self.frame_confirmacao.setVisible(False)

    def _ao_concluir_busca_pt(
        self,
        episode_id: str,
        candidato: Optional[ReleaseCandidateDTO],
        erro: Optional[str],
    ) -> None:
        if not (widget_qt_valido(self._parent) and widget_qt_valido(self._btn_pt)):
            return
        if self._dto is None or self._dto.episode_id != episode_id:
            return
        if candidato is None:
            self._candidato_pendente = None
            self._estado_busca = "VERMELHO"
            self._texto_vermelho = "Erro na Busca" if erro else "Nao Encontrado"
            self._aplicar_visual()
            if erro:
                aplicar_propriedade(self.lbl_mensagem_pt, "role", "erro")
                self.lbl_mensagem_pt.setText(f"Erro na busca PT: {erro}")
                self.btn_confirmar_pt.setVisible(False)
                self.btn_cancelar_pt.setText("Fechar")
                self.frame_confirmacao.setVisible(True)
            else:
                self._ocultar_confirmacao_inline()
            return

        self._estado_busca = "NEUTRO"
        self._aplicar_visual()
        self._candidato_pendente = candidato
        aplicar_propriedade(self.lbl_mensagem_pt, "role", "secundario")
        self.lbl_mensagem_pt.setText(
            f"Release PT encontrado: {candidato.raw_title} "
            f"(Grupo: {candidato.group or '-'} | Resolucao: {candidato.resolution or '-'}). "
            "Baixar e substituir arquivo atual?"
        )
        self.btn_confirmar_pt.setVisible(True)
        self.btn_cancelar_pt.setText("Cancelar")
        self.frame_confirmacao.setVisible(True)

    def _confirmar_release_inline(self) -> None:
        cand = self._candidato_pendente
        dto = self._dto
        self._ocultar_confirmacao_inline()
        if dto is not None and cand is not None and self._on_confirm_pt is not None:
            self._on_confirm_pt(dto.episode_id, cand)

    def _cancelar_release_inline(self) -> None:
        teve_candidato = self._candidato_pendente is not None
        dto = self._dto
        self._ocultar_confirmacao_inline()
        if teve_candidato and dto is not None and self._on_cancel_pt is not None:
            self._on_cancel_pt(dto.episode_id)
