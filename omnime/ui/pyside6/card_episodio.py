"""Card individual de episodio em PySide6 exibido dentro da Watchlist."""
from __future__ import annotations

from typing import Callable, Mapping, Optional

from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
)

from ...contratos_ui import EpisodeViewDTO, ReleaseCandidateDTO
from ...presentation.episode_card_presenter import EpisodeCardVM, apresentar_card_episodio
from ...presentation.theme_tokens import TEMAS
from .gestor_substituicao_pt import GestorSubstituicaoPtQt
from .tema_qss import aplicar_propriedade

_MAPA_ESTILO_PRIMARIO = {
    "primario": "primario",
    "sucesso": "sucesso",
    "ambar": "ambar",
    "desabilitado": "secundario",
}


class CardEpisodioQt(QFrame):
    """Linha de episodio na Watchlist com badge de status, progresso e controles."""

    def __init__(
        self,
        parent=None,
        dto: Optional[EpisodeViewDTO] = None,
        on_play: Optional[Callable[[str, bool], None]] = None,
        on_toggle_watched: Optional[Callable[[str, bool], None]] = None,
        on_open_conclusion_modal: Optional[Callable[[EpisodeViewDTO], None]] = None,
        on_force_translate: Optional[Callable[[str], None]] = None,
        on_trigger_search: Optional[Callable[[str, bool], None]] = None,
        on_reset_error: Optional[Callable[[str], None]] = None,
        on_open_folder: Optional[Callable[[str], None]] = None,
        on_search_pt: Optional[
            Callable[[str, Callable[[Optional[ReleaseCandidateDTO], Optional[str]], None]], None]
        ] = None,
        on_confirm_pt: Optional[Callable[[str, ReleaseCandidateDTO], None]] = None,
        on_cancel_pt: Optional[Callable[[str], None]] = None,
        modo_desenvolvedor: bool = False,
    ) -> None:
        super().__init__(parent)
        self.setProperty("variant", "card_sub")
        self._dto = dto or EpisodeViewDTO("", 0, 1.0, "Episodio", "--", "AGUARDANDO")
        self._on_play = on_play
        self._on_toggle_watched = on_toggle_watched
        self._on_open_conclusion_modal = on_open_conclusion_modal
        self._on_force_translate = on_force_translate
        self._on_trigger_search = on_trigger_search
        self._on_reset_error = on_reset_error
        self._on_open_folder = on_open_folder
        self._modo_dev = bool(modo_desenvolvedor)
        self._paleta_atual: Mapping[str, str | int] = TEMAS["escuro"]
        self._vm_atual: Optional[EpisodeCardVM] = None
        self._construir_widgets(on_search_pt, on_confirm_pt, on_cancel_pt)
        self.atualizar_dados(self._dto)

    @property
    def dto(self) -> EpisodeViewDTO:
        """Retorna o DTO atual associado ao card de episodio."""
        return self._dto

    def _construir_widgets(
        self,
        on_search_pt: Optional[
            Callable[[str, Callable[[Optional[ReleaseCandidateDTO], Optional[str]], None]], None]
        ],
        on_confirm_pt: Optional[Callable[[str, ReleaseCandidateDTO], None]],
        on_cancel_pt: Optional[Callable[[str], None]],
    ) -> None:
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(10, 8, 10, 8)
        raiz.setSpacing(6)

        topo = QHBoxLayout()
        topo.setSpacing(6)
        self.lbl_titulo = QLabel("", self)
        self.lbl_titulo.setProperty("typo", "titulo_episodio")
        topo.addWidget(self.lbl_titulo, 1)

        self.lbl_fonte_legenda = QLabel("", self)
        self.lbl_fonte_legenda.setProperty("typo", "mono_bold")
        self.lbl_fonte_legenda.setVisible(False)
        topo.addWidget(self.lbl_fonte_legenda)

        self.lbl_status = QLabel("", self)
        self.lbl_status.setProperty("typo", "mono_bold")
        topo.addWidget(self.lbl_status)

        self.lbl_exibicao = QLabel("", self)
        self.lbl_exibicao.setProperty("role", "secundario")
        self.lbl_exibicao.setProperty("typo", "meta")
        topo.addWidget(self.lbl_exibicao)
        raiz.addLayout(topo)

        self.lbl_dev_meta = QLabel("", self)
        self.lbl_dev_meta.setProperty("role", "escuro")
        self.lbl_dev_meta.setProperty("typo", "mono_sm")
        self.lbl_dev_meta.setVisible(False)
        raiz.addWidget(self.lbl_dev_meta)

        linha_prog = QHBoxLayout()
        linha_prog.setSpacing(8)
        self.progress_bar = QProgressBar(self)
        self.progress_bar.setRange(0, 1000)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedHeight(6)
        linha_prog.addWidget(self.progress_bar, 1)

        self.lbl_progresso = QLabel("", self)
        self.lbl_progresso.setProperty("role", "secundario")
        self.lbl_progresso.setProperty("typo", "mono_sm")
        linha_prog.addWidget(self.lbl_progresso)
        raiz.addLayout(linha_prog)

        self.lbl_erro = QLabel("", self)
        self.lbl_erro.setProperty("role", "erro")
        self.lbl_erro.setProperty("typo", "meta")
        self.lbl_erro.setWordWrap(True)
        self.lbl_erro.setVisible(False)
        raiz.addWidget(self.lbl_erro)

        acoes = QHBoxLayout()
        acoes.setSpacing(6)

        self.btn_primario = QPushButton("Assistir", self)
        self.btn_primario.clicked.connect(self._ao_clicar_primario)
        acoes.addWidget(self.btn_primario)

        self.btn_recomecar = QPushButton("Recomeçar do 00:00", self)
        self.btn_recomecar.setProperty("variant", "secundario")
        self.btn_recomecar.clicked.connect(self._ao_clicar_recomecar)
        acoes.addWidget(self.btn_recomecar)

        self.btn_watched = QPushButton("Marcar como Assistido", self)
        self.btn_watched.setProperty("variant", "secundario")
        self.btn_watched.clicked.connect(self._ao_clicar_watched)
        acoes.addWidget(self.btn_watched)

        self.btn_retraduzir = QPushButton("Retraduzir Legenda", self)
        self.btn_retraduzir.setProperty("variant", "ambar")
        self.btn_retraduzir.clicked.connect(self._ao_clicar_retraduzir)
        acoes.addWidget(self.btn_retraduzir)

        self.btn_pt = QPushButton("Buscar PT", self)
        self.btn_pt.setProperty("variant", "primario")
        acoes.addWidget(self.btn_pt)

        self.btn_reset_erro = QPushButton("Resetar Erro", self)
        self.btn_reset_erro.setProperty("variant", "perigo")
        self.btn_reset_erro.clicked.connect(self._ao_clicar_reset_erro)
        acoes.addWidget(self.btn_reset_erro)

        acoes.addStretch(1)

        self.btn_pasta = QPushButton("Pasta", self)
        self.btn_pasta.setProperty("variant", "secundario")
        self.btn_pasta.clicked.connect(self._ao_clicar_pasta)
        acoes.addWidget(self.btn_pasta)
        raiz.addLayout(acoes)

        self._gestor_pt = GestorSubstituicaoPtQt(
            parent=self,
            btn_pt=self.btn_pt,
            lbl_fonte=self.lbl_fonte_legenda,
            layout_destino=raiz,
            on_search_pt=on_search_pt,
            on_confirm_pt=on_confirm_pt,
            on_cancel_pt=on_cancel_pt,
        )

    def atualizar_dados(
        self, dto: EpisodeViewDTO, cores: Optional[Mapping[str, str | int]] = None
    ) -> None:
        """Atualiza todos os widgets do card de episodio a partir de EpisodeViewDTO."""
        self._dto = dto
        paleta = cores if cores is not None else self._paleta_atual
        self._paleta_atual = paleta
        estado_pt, texto_verm_pt = self._gestor_pt.obter_estado_apresentacao(dto)
        vm = apresentar_card_episodio(
            dto,
            paleta=paleta,
            estado_busca_pt=estado_pt,
            texto_vermelho_pt=texto_verm_pt,
            modo_dev=self._modo_dev,
        )
        self._vm_atual = vm

        self.lbl_titulo.setText(vm.titulo_formatado)
        self.lbl_exibicao.setText(vm.airing_label)

        raio = int(paleta["raio_card"])
        self.lbl_status.setText(vm.status_texto)
        self.lbl_status.setStyleSheet(
            f"background-color: {vm.badge_bg}; color: {vm.badge_txt}; "
            f"border-radius: {raio}px; padding: 2px 6px;"
        )

        self.progress_bar.setValue(int(round(vm.progresso_valor * 1000)))
        self.progress_bar.setStyleSheet(
            f"QProgressBar {{ background-color: {paleta['progressbar_bg']}; border: none; }} "
            f"QProgressBar::chunk {{ background-color: {vm.progresso_cor}; }}"
        )
        self.progress_bar.setVisible(vm.mostrar_barra_progresso)
        self.lbl_progresso.setText(vm.progresso_texto)
        self.lbl_progresso.setVisible(bool(vm.progresso_texto))

        if vm.erro_texto:
            self.lbl_erro.setText(vm.erro_texto)
            self.lbl_erro.setVisible(True)
        else:
            self.lbl_erro.setVisible(False)

        if vm.dev_meta_texto:
            self.lbl_dev_meta.setText(vm.dev_meta_texto)
            self.lbl_dev_meta.setVisible(True)
        else:
            self.lbl_dev_meta.setVisible(False)

        self.btn_primario.setText(vm.primario_texto)
        self.btn_primario.setEnabled(vm.primario_habilitado)
        aplicar_propriedade(
            self.btn_primario,
            "variant",
            _MAPA_ESTILO_PRIMARIO.get(vm.primario_estilo, "secundario"),
        )

        self.btn_recomecar.setText(vm.recomecar_texto or "Recomeçar do 00:00")
        self.btn_recomecar.setVisible(vm.mostrar_recomecar)
        self.btn_recomecar.setEnabled(vm.controles_habilitados and vm.mostrar_recomecar)

        self.btn_watched.setText(vm.watched_texto)
        self.btn_watched.setEnabled(vm.controles_habilitados)

        self.btn_retraduzir.setVisible(vm.mostrar_retraduzir)
        self.btn_retraduzir.setEnabled(vm.controles_habilitados and vm.mostrar_retraduzir)

        self.btn_reset_erro.setVisible(vm.mostrar_reset_erro)
        self.btn_reset_erro.setEnabled(vm.reset_erro_habilitado)

        self.btn_pasta.setEnabled(vm.controles_habilitados)
        self._gestor_pt.atualizar(dto, cores=paleta, vm=vm)

    def definir_modo_desenvolvedor(self, ativo: bool) -> None:
        """Alterna exibicao dos metadados tecnicos e acoes Dev no card."""
        novo = bool(ativo)
        if novo == self._modo_dev:
            return
        self._modo_dev = novo
        self.atualizar_dados(self._dto)

    def aplicar_tema(self, cores: Mapping[str, str | int]) -> None:
        """Reaplica cores do tema ativo no card de episodio."""
        self.atualizar_dados(self._dto, cores=cores)

    def _ao_clicar_primario(self) -> None:
        if self._vm_atual is None:
            return
        acao = self._vm_atual.primario_acao
        if acao == "play" and self._on_play is not None:
            self._on_play(self._dto.episode_id, bool(self._dto.is_watched))
        elif acao == "busca_forcada" and self._on_trigger_search is not None:
            self._on_trigger_search(self._dto.episode_id, True)
        elif acao == "tentar_novamente":
            if self._on_reset_error is not None:
                self._on_reset_error(self._dto.episode_id)
            if self._on_trigger_search is not None:
                self._on_trigger_search(self._dto.episode_id, False)
        elif acao == "buscar_agora" and self._on_trigger_search is not None:
            self._on_trigger_search(self._dto.episode_id, False)

    def _ao_clicar_recomecar(self) -> None:
        if self._vm_atual is None:
            return
        if self._vm_atual.recomecar_acao == "recomecar" and self._on_play is not None:
            self._on_play(self._dto.episode_id, True)
        elif self._vm_atual.recomecar_acao == "concluir":
            self._abrir_confirmacao_conclusao()

    def _ao_clicar_watched(self) -> None:
        if not self._dto.is_watched and (
            self._dto.processed_file_path or str(self._dto.status).upper() in ("PRONTO", "EM_ANDAMENTO")
        ):
            self._abrir_confirmacao_conclusao()
            return
        if self._on_toggle_watched is not None:
            self._on_toggle_watched(self._dto.episode_id, not self._dto.is_watched)

    def _abrir_confirmacao_conclusao(self) -> None:
        if self._on_open_conclusion_modal is not None:
            self._on_open_conclusion_modal(self._dto)
        elif self._on_toggle_watched is not None:
            self._on_toggle_watched(self._dto.episode_id, True)

    def _ao_clicar_retraduzir(self) -> None:
        if self._on_force_translate is not None:
            self._on_force_translate(self._dto.episode_id)

    def _ao_clicar_reset_erro(self) -> None:
        if self._on_reset_error is not None:
            self._on_reset_error(self._dto.episode_id)

    def _ao_clicar_pasta(self) -> None:
        if self._on_open_folder is not None:
            self._on_open_folder(self._dto.episode_id)
