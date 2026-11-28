"""Card individual de anime em PySide6 exibido na Grade Semanal."""
from __future__ import annotations

from dataclasses import replace
import os
from typing import Callable, Mapping, Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from ...contratos_ui import AnimeSeasonCardDTO
from ...presentation.anime_card_presenter import AnimeCardVM, apresentar_card_anime
from ...presentation.theme_tokens import TEMAS
from .carregador_capas_qt import CarregadorCapasQt, obter_carregador_capas_qt
from .seguranca_qt import widget_qt_valido
from .tema_qss import aplicar_propriedade

_LARGURA_CAPA = 110
_ALTURA_CAPA = 155


class _LabelSinopseQt(QLabel):
    """QLabel clicavel que notifica o card para expandir ou recolher a sinopse."""

    def __init__(self, parent=None, on_click: Optional[Callable[[], None]] = None) -> None:
        super().__init__(parent)
        self._on_click = on_click

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._on_click is not None:
            self._on_click()
            event.accept()
            return
        super().mousePressEvent(event)


class CardAnimeQt(QFrame):
    """Cartao horizontal de anime da Grade Semanal usando layout Qt nativo."""

    def __init__(
        self,
        parent=None,
        dto: Optional[AnimeSeasonCardDTO] = None,
        on_track_click: Optional[Callable[[AnimeSeasonCardDTO], None]] = None,
        agendar_ui: Optional[Callable[[Callable[[], None]], None]] = None,
        carregador_capas: Optional[CarregadorCapasQt] = None,
        modo_desenvolvedor: bool = False,
        on_expand_synopsis: Optional[Callable[[AnimeSeasonCardDTO], None]] = None,
    ) -> None:
        super().__init__(parent)
        self.setProperty("variant", "card")
        self._dto = dto or AnimeSeasonCardDTO(0, "", None, None, 0, "--:--", None, None, None)
        self._on_track_click = on_track_click
        self._agendar_ui = agendar_ui
        self._carregador = carregador_capas or obter_carregador_capas_qt()
        self._modo_dev = bool(modo_desenvolvedor)
        self._on_expand_synopsis = on_expand_synopsis
        self._paleta_atual: Mapping[str, str | int] = TEMAS["escuro"]
        self._caminho_solicitado: Optional[str] = None
        self._caminho_capa_atual: Optional[str] = None
        self._versao_capa = 0
        self._sinopse_expandida = False
        self._vm_atual: Optional[AnimeCardVM] = None
        self._construir_widgets()
        self.atualizar_dto(self._dto)

    @property
    def dto(self) -> AnimeSeasonCardDTO:
        """Retorna o DTO atual associado ao card de anime."""
        return self._dto

    def _construir_widgets(self) -> None:
        raiz = QHBoxLayout(self)
        raiz.setContentsMargins(10, 10, 10, 10)
        raiz.setSpacing(10)

        self.lbl_capa = QLabel("[Sem Capa]", self)
        self.lbl_capa.setProperty("role", "capa")
        self.lbl_capa.setFixedSize(_LARGURA_CAPA, _ALTURA_CAPA)
        self.lbl_capa.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_capa.setScaledContents(False)
        raiz.addWidget(self.lbl_capa, 0, Qt.AlignmentFlag.AlignTop)

        col = QVBoxLayout()
        col.setSpacing(4)

        self.lbl_titulo = QLabel("", self)
        self.lbl_titulo.setWordWrap(True)
        self.lbl_titulo.setProperty("typo", "titulo_card")
        col.addWidget(self.lbl_titulo)

        linha_meta = QHBoxLayout()
        linha_meta.setSpacing(6)
        self.lbl_estudio = QLabel("", self)
        self.lbl_estudio.setProperty("role", "secundario")
        self.lbl_estudio.setProperty("typo", "meta")
        self.lbl_estudio.setWordWrap(True)
        self.lbl_meta = self.lbl_estudio
        linha_meta.addWidget(self.lbl_estudio, 1)

        self.lbl_horario_badge = QLabel("", self)
        self.lbl_horario_badge.setProperty("variant", "chip")
        linha_meta.addWidget(self.lbl_horario_badge, 0, Qt.AlignmentFlag.AlignRight)
        col.addLayout(linha_meta)

        self.lbl_dev_id = QLabel("", self)
        self.lbl_dev_id.setProperty("role", "escuro")
        self.lbl_dev_id.setProperty("typo", "mono_sm")
        self.lbl_dev_id.setVisible(False)
        col.addWidget(self.lbl_dev_id)

        linha_badges = QHBoxLayout()
        linha_badges.setSpacing(6)
        self.lbl_badge_ep = QLabel("", self)
        self.lbl_badge_ep.setProperty("typo", "mono_bold")
        self.lbl_badge_ep.setSizePolicy(self.lbl_badge_ep.sizePolicy())
        linha_badges.addWidget(self.lbl_badge_ep)

        self.lbl_badge_acompanhando = QLabel("Acompanhando", self)
        self.lbl_badge_acompanhando.setProperty("variant", "chip_sucesso")
        self.lbl_badge_acompanhando.setVisible(False)
        linha_badges.addWidget(self.lbl_badge_acompanhando)
        linha_badges.addStretch(1)
        col.addLayout(linha_badges)

        self.lbl_sinopse = _LabelSinopseQt(self, on_click=self.alternar_sinopse)
        self.lbl_sinopse.setProperty("role", "secundario")
        self.lbl_sinopse.setProperty("typo", "meta")
        self.lbl_sinopse.setWordWrap(True)
        self.lbl_sinopse.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        col.addWidget(self.lbl_sinopse, 1)

        self.lbl_dica_sinopse = _LabelSinopseQt(self, on_click=self.alternar_sinopse)
        self.lbl_dica_sinopse.setProperty("role", "secundario")
        self.lbl_dica_sinopse.setProperty("typo", "dica")
        self.lbl_dica_sinopse.setCursor(Qt.CursorShape.PointingHandCursor)
        self.lbl_dica_sinopse.setVisible(False)
        col.addWidget(self.lbl_dica_sinopse, 0, Qt.AlignmentFlag.AlignLeft)

        self.btn_acao = QPushButton("Acompanhar", self)
        self.btn_acao.clicked.connect(self._ao_clicar_acao)
        col.addWidget(self.btn_acao)

        raiz.addLayout(col, 1)

    def _ao_clicar_acao(self) -> None:
        if self._on_track_click is not None:
            self._on_track_click(self._dto)

    def alternar_sinopse(self) -> None:
        """Expande ou recolhe a sinopse completa in-place ao clicar no texto."""
        vm = self._vm_atual
        if vm is None:
            return
        pode_alternar = vm.sinopse_truncada or (
            bool(self._dto.synopsis_short) and not vm.sinopse_traduzida
        )
        if not pode_alternar:
            return
        self._sinopse_expandida = not self._sinopse_expandida
        self._aplicar_texto_sinopse(vm)
        if self._sinopse_expandida and not vm.sinopse_traduzida and self._on_expand_synopsis is not None:
            self._on_expand_synopsis(self._dto)

    def _aplicar_texto_sinopse(self, vm: AnimeCardVM) -> None:
        if self._sinopse_expandida:
            self.lbl_sinopse.setText(vm.sinopse_completa)
        else:
            self.lbl_sinopse.setText(vm.sinopse_texto)
        if vm.sinopse_truncada:
            self.lbl_sinopse.setCursor(Qt.CursorShape.PointingHandCursor)
            self.lbl_dica_sinopse.setText(
                "Recolher sinopse" if self._sinopse_expandida else "Clique para ler sinopse completa"
            )
            self.lbl_dica_sinopse.setVisible(True)
        else:
            self.lbl_sinopse.setCursor(Qt.CursorShape.ArrowCursor)
            self.lbl_dica_sinopse.setVisible(False)
        self.updateGeometry()

    def _tamanho_fisico(self) -> tuple[int, int]:
        dpr = max(1.0, min(2.5, float(self.devicePixelRatioF() or 1.0)))
        return (max(1, round(_LARGURA_CAPA * dpr)), max(1, round(_ALTURA_CAPA * dpr)))

    def atualizar_dto(
        self, dto: AnimeSeasonCardDTO, cores: Optional[Mapping[str, str | int]] = None
    ) -> None:
        """Atualiza todos os campos visuais do card a partir do AnimeSeasonCardDTO."""
        mudou_id = dto.anilist_id != self._dto.anilist_id
        if mudou_id:
            self._sinopse_expandida = False
        self._dto = dto
        paleta = cores if cores is not None else self._paleta_atual
        self._paleta_atual = paleta
        vm = apresentar_card_anime(dto, paleta, self._modo_dev)
        self._vm_atual = vm

        self.lbl_titulo.setText(vm.titulo)
        self.lbl_estudio.setText(vm.estudio_texto)
        self.lbl_horario_badge.setText(vm.horario_texto)
        aplicar_propriedade(
            self.lbl_horario_badge,
            "variant",
            "chip_hoje" if vm.exibe_hoje else "chip",
        )
        self._aplicar_texto_sinopse(vm)
        self.lbl_badge_ep.setText(vm.badge_texto)
        raio = int(paleta["raio_card"])
        self.lbl_badge_ep.setStyleSheet(
            f"background-color: {vm.badge_bg}; color: {vm.badge_txt}; "
            f"border-radius: {raio}px; padding: 2px 8px;"
        )
        self.lbl_badge_acompanhando.setVisible(bool(vm.badge_acompanhando))
        aplicar_propriedade(
            self,
            "variant",
            "card_acompanhado" if vm.is_tracked else "card",
        )
        self.btn_acao.setText(vm.acao_texto)
        aplicar_propriedade(self.btn_acao, "variant", "secundario" if vm.is_tracked else "primario")

        if self._modo_dev and vm.dev_id_texto:
            self.lbl_dev_id.setText(vm.dev_id_texto)
            self.lbl_dev_id.setVisible(True)
        else:
            self.lbl_dev_id.setVisible(False)

        caminho = dto.cover_local_path or ""
        if caminho != (self._caminho_solicitado or ""):
            self.atualizar_capa(caminho)

    def atualizar_sinopse(self, synopsis_pt: str) -> None:
        """Atualiza apenas o texto traduzido preservando o estado de expansao e a capa."""
        if not synopsis_pt or synopsis_pt == self._dto.synopsis_pt:
            return
        self._dto = replace(self._dto, synopsis_pt=synopsis_pt)
        vm = apresentar_card_anime(self._dto, self._paleta_atual, self._modo_dev)
        self._vm_atual = vm
        self._aplicar_texto_sinopse(vm)

    def definir_modo_desenvolvedor(self, ativo: bool) -> None:
        """Alterna exibicao do AniList ID tecnico."""
        novo = bool(ativo)
        if novo == self._modo_dev:
            return
        self._modo_dev = novo
        self.atualizar_dto(self._dto)

    def atualizar_capa(self, image_path: str) -> None:
        """Exibe capa via cache LRU de QPixmap ou agenda decodificacao assincrona."""
        if image_path and image_path == self._caminho_capa_atual:
            return
        self._versao_capa += 1
        versao_esperada = self._versao_capa
        self._caminho_solicitado = image_path or None

        if not image_path or not os.path.isfile(image_path):
            self._caminho_capa_atual = None
            self.lbl_capa.clear()
            self.lbl_capa.setText("[Sem Capa]")
            return

        tamanho_fisico = self._tamanho_fisico()
        pixmap_cache = self._carregador.obter_pixmap_cache(image_path, tamanho_fisico)
        if pixmap_cache is not None:
            pixmap_cache.setDevicePixelRatio(max(1.0, tamanho_fisico[0] / _LARGURA_CAPA))
            self._caminho_capa_atual = image_path
            self.lbl_capa.setText("")
            self.lbl_capa.setPixmap(pixmap_cache)
            return

        self._caminho_capa_atual = None
        self.lbl_capa.clear()
        self.lbl_capa.setText("[Sem Capa]")

        def _aplicar_na_main(caminho_ret: str, img_pil: Optional[object]) -> None:
            if not (widget_qt_valido(self) and widget_qt_valido(self.lbl_capa)):
                return
            if self._versao_capa != versao_esperada:
                return
            if img_pil is None:
                self._caminho_capa_atual = None
                self.lbl_capa.clear()
                self.lbl_capa.setText("[Capa Invalida]")
                return
            pixmap = self._carregador.converter_pil_para_pixmap(caminho_ret, tamanho_fisico, img_pil)
            if pixmap is None:
                self._caminho_capa_atual = None
                self.lbl_capa.clear()
                self.lbl_capa.setText("[Capa Invalida]")
                return
            pixmap.setDevicePixelRatio(max(1.0, tamanho_fisico[0] / _LARGURA_CAPA))
            self._caminho_capa_atual = caminho_ret
            self.lbl_capa.setText("")
            self.lbl_capa.setPixmap(pixmap)

        def _ao_decodificar(caminho_ret: str, img_pil: Optional[object]) -> None:
            if self._agendar_ui is not None:
                self._agendar_ui(lambda: _aplicar_na_main(caminho_ret, img_pil))

        self._carregador.solicitar_imagem(image_path, tamanho_fisico, _ao_decodificar)

    def aplicar_tema(self, cores: Mapping[str, str | int]) -> None:
        """Atualiza cores do card preservando a capa carregada."""
        self.atualizar_dto(self._dto, cores=cores)
