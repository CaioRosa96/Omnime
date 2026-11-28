"""Painel PySide6 da Grade Semanal com dias, filtro local, estacao/ano e cache LRU."""
from __future__ import annotations

from typing import Callable, Mapping, Optional

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import (
    QGridLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ...contratos_ui import AnimeSeasonCardDTO
from ...presentation.profile_options import normalizar_codigo_estacao, obter_temporada_atual
from ...presentation.season_grid_state import (
    OPCOES_DIA_SEMANA,
    atualizar_capa_em_lista_grade,
    atualizar_sinopse_em_lista_grade,
    dia_atual_padrao,
    escolher_dia_inicial_temporada,
    filtrar_animes_grade,
    formatar_contagem_grade,
)
from ...presentation.theme_tokens import TEMAS
from .barra_grade_semanal_qt import BarraGradeSemanalQt
from .card_anime import CardAnimeQt

_LIMITE_PAGINA_GRADE = 24
_DEBOUNCE_FILTRO_MS = 200
_LIMITE_CACHE_CARDS_GRADE = 120


class PainelGradeSemanalQt(QWidget):
    """Exibe os animes da temporada organizados por dia, filtro local e seletor de estacao/ano."""

    def __init__(
        self,
        parent=None,
        on_anime_action: Optional[Callable[[AnimeSeasonCardDTO], None]] = None,
        agendar_ui: Optional[Callable[[Callable[[], None]], None]] = None,
        on_sync_season: Optional[Callable[[str, int, bool], None]] = None,
        on_request_translate: Optional[Callable[[list[tuple[int, str]], bool], None]] = None,
    ) -> None:
        super().__init__(parent)
        self._on_anime_action = on_anime_action
        self._agendar_ui = agendar_ui
        self._on_sync_season = on_sync_season
        self._on_request_translate = on_request_translate

        self._animes: list[AnimeSeasonCardDTO] = []
        self._dia_padrao = dia_atual_padrao()
        self._dia_selecionado = self._dia_padrao
        self._termo_busca = ""
        self._ordenacao = "popularidade"
        self._ocultar_acompanhados = False

        est_atual, ano_atual = obter_temporada_atual()
        self._temporada_ativa: tuple[str, int] = (est_atual.upper(), ano_atual)
        self._temporada_ajustada_para: Optional[tuple[str, int]] = None

        self._cards_por_id: dict[int, CardAnimeQt] = {}
        self._cards_visiveis: dict[int, CardAnimeQt] = {}
        self._ids_renderizados_ordem: list[int] = []
        self._filtrados_atuais: list[AnimeSeasonCardDTO] = []
        self._limite_exibicao = _LIMITE_PAGINA_GRADE
        self._modo_dev = False
        self._paleta_atual: Mapping[str, str | int] = TEMAS["escuro"]

        self._timer_filtro = QTimer(self)
        self._timer_filtro.setSingleShot(True)
        self._timer_filtro.timeout.connect(self._aplicar_filtro_debounced)
        self._construir_widgets(est_atual, ano_atual)

    def _construir_widgets(self, est_atual: str, ano_atual: int) -> None:
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(14, 10, 10, 8)
        raiz.setSpacing(6)

        self._barra = BarraGradeSemanalQt(
            self,
            dia_inicial=self._dia_selecionado,
            est_atual=est_atual,
            ano_atual=ano_atual,
            on_select_day=self.selecionar_dia,
            on_filter_text_changed=self._ao_digitar_filtro,
            on_sync=lambda forcar: self._disparar_sync(forcar_rede=forcar),
            on_order_changed=self._ao_mudar_ordenacao,
            on_toggle_hide_tracked=self._ao_alternar_ocultar,
        )
        self._botoes_dia = self._barra._botoes_dia
        self.entry_filtro = self._barra.entry_filtro
        self.combo_estacao = self._barra.combo_estacao
        self.combo_ano = self._barra.combo_ano
        self.btn_sync = self._barra.btn_sync
        self.lbl_escopo_filtro = self._barra.lbl_escopo_filtro
        self.combo_ordenacao = self._barra.combo_ordenacao
        self.chk_ocultar_acompanhados = self._barra.chk_ocultar_acompanhados
        self.lbl_contagem = self._barra.lbl_contagem
        raiz.addWidget(self._barra)

        self.scroll_grade = QScrollArea(self)
        self.scroll_grade.setWidgetResizable(True)
        self._conteudo_scroll = QWidget(self.scroll_grade)
        self._conteudo_scroll.setObjectName("ScrollContent")
        self._grid = QGridLayout(self._conteudo_scroll)
        self._grid.setContentsMargins(2, 2, 6, 8)
        self._grid.setSpacing(10)
        self._grid.setColumnStretch(0, 1)
        self._grid.setColumnStretch(1, 1)

        self.lbl_vazio = QLabel(
            "Nenhum anime encontrado para os filtros selecionados.", self._conteudo_scroll
        )
        self.lbl_vazio.setProperty("role", "escuro")
        self.lbl_vazio.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_vazio.setVisible(False)

        self.btn_carregar_mais = QPushButton("Carregar mais", self._conteudo_scroll)
        self.btn_carregar_mais.setProperty("variant", "secundario")
        self.btn_carregar_mais.clicked.connect(self._carregar_proxima_pagina)
        self.btn_carregar_mais.setVisible(False)

        self.scroll_grade.setWidget(self._conteudo_scroll)
        raiz.addWidget(self.scroll_grade, 1)

    def _ao_digitar_filtro(self, _texto: str) -> None:
        self._timer_filtro.start(_DEBOUNCE_FILTRO_MS)

    def _aplicar_filtro_debounced(self) -> None:
        self.filtrar_por_texto(self.entry_filtro.text())

    def _ao_mudar_ordenacao(self, idx: int) -> None:
        chave = self.combo_ordenacao.itemData(idx)
        self._ordenacao = str(chave or "popularidade")
        self._limite_exibicao = _LIMITE_PAGINA_GRADE
        self._rolar_para_topo()
        self._reconstruir_grid()

    def _ao_alternar_ocultar(self, ativo: bool) -> None:
        self._ocultar_acompanhados = bool(ativo)
        self._limite_exibicao = _LIMITE_PAGINA_GRADE
        self._rolar_para_topo()
        self._reconstruir_grid()

    def _disparar_sync(self, forcar_rede: bool = True) -> None:
        season, year = self.obter_temporada_selecionada()
        self._temporada_ativa = (season, year)
        self._temporada_ajustada_para = None
        if self._on_sync_season is not None:
            self._on_sync_season(season, year, forcar_rede)

    def obter_temporada_selecionada(self) -> tuple[str, int]:
        """Retorna o par (estacao_uppercase, ano) selecionado nos seletores da Grade."""
        dado = self.combo_estacao.currentData()
        if dado:
            season = str(dado).strip().upper()
        else:
            season = normalizar_codigo_estacao(self.combo_estacao.currentText()) or "WINTER"
        ano_txt = self.combo_ano.currentText().strip()
        year = int(ano_txt) if ano_txt.isdigit() else self._temporada_ativa[1]
        return season, year

    def focar_filtro(self) -> None:
        """Move foco e seleciona texto na caixa de filtro da temporada."""
        self.entry_filtro.setFocus()
        self.entry_filtro.selectAll()

    def limpar_filtro(self) -> None:
        """Limpa o filtro textual da Grade Semanal e libera foco do campo."""
        self._timer_filtro.stop()
        if self.entry_filtro.text():
            self.entry_filtro.clear()
        self.entry_filtro.clearFocus()
        self.filtrar_por_texto("")

    def _rolar_para_topo(self) -> None:
        self.scroll_grade.verticalScrollBar().setValue(0)

    def renderizar_grade(self, cards: list[AnimeSeasonCardDTO]) -> None:
        """Atualiza a grade aplicando diff in-place e ajuste de dia para temporadas passadas."""
        self._animes = list(cards)
        season, year = self.obter_temporada_selecionada()
        if self._temporada_ajustada_para != (season, year) and self._animes:
            self._temporada_ajustada_para = (season, year)
            dia_sugerido = escolher_dia_inicial_temporada(
                self._animes, season, year, self._dia_selecionado
            )
            if dia_sugerido != self._dia_selecionado:
                self._dia_selecionado = dia_sugerido
                self._barra.atualizar_botoes_dia(self._dia_selecionado)

        novos_filtrados = filtrar_animes_grade(
            self._animes,
            self._dia_selecionado,
            self._termo_busca,
            ocultar_acompanhados=self._ocultar_acompanhados,
            ordenacao=self._ordenacao,
        )
        nova_pagina = novos_filtrados[: self._limite_exibicao]
        if self._cards_visiveis and [c.anilist_id for c in nova_pagina] == self._ids_renderizados_ordem:
            self._filtrados_atuais = novos_filtrados
            for dto in nova_pagina:
                card = self._cards_visiveis.get(dto.anilist_id)
                if card is not None and card.dto != dto:
                    card.atualizar_dto(dto, cores=self._paleta_atual)
            self._atualizar_rodape_paginacao()
            self._podar_cache_cards()
            self._solicitar_traducao_pagina(nova_pagina)
            return
        self._reconstruir_grid()

    def selecionar_dia(self, dia_label: str) -> None:
        """Filtra a grade pelo dia da semana selecionado."""
        if dia_label not in OPCOES_DIA_SEMANA:
            return
        self._dia_selecionado = dia_label
        self._barra.atualizar_botoes_dia(self._dia_selecionado)
        self._limite_exibicao = _LIMITE_PAGINA_GRADE
        self._rolar_para_topo()
        self._reconstruir_grid()

    def filtrar_por_texto(self, termo: str) -> None:
        """Aplica filtro instantaneo de titulo sobre toda a temporada carregada."""
        termo_norm = termo.strip().lower()
        if termo_norm == self._termo_busca:
            return
        self._termo_busca = termo_norm
        self.lbl_escopo_filtro.setVisible(
            bool(self._termo_busca) and self._dia_selecionado != "Todos"
        )
        self._limite_exibicao = _LIMITE_PAGINA_GRADE
        self._rolar_para_topo()
        self._reconstruir_grid()

    def atualizar_capa_card(self, anilist_id: int, image_path: str) -> None:
        """Atualiza em cache e no card visivel a capa recem-baixada."""
        atualizar_capa_em_lista_grade(self._animes, anilist_id, image_path)
        atualizar_capa_em_lista_grade(self._filtrados_atuais, anilist_id, image_path)
        card = self._cards_por_id.get(anilist_id)
        if card is not None:
            card.atualizar_capa(image_path)

    def atualizar_sinopse_card(self, anilist_id: int, synopsis_pt: str) -> None:
        """Atualiza em cache e no card visivel a sinopse traduzida para PT-BR."""
        atualizar_sinopse_em_lista_grade(self._animes, anilist_id, synopsis_pt)
        atualizar_sinopse_em_lista_grade(self._filtrados_atuais, anilist_id, synopsis_pt)
        card = self._cards_por_id.get(anilist_id)
        if card is not None:
            card.atualizar_sinopse(synopsis_pt)

    def definir_modo_desenvolvedor(self, ativo: bool) -> None:
        """Propaga Modo Desenvolvedor para todos os cards em cache."""
        self._modo_dev = bool(ativo)
        for card in self._cards_por_id.values():
            card.definir_modo_desenvolvedor(self._modo_dev)

    def _solicitar_traducao_pagina(self, pagina: list[AnimeSeasonCardDTO]) -> None:
        if self._on_request_translate is None:
            return
        pendentes = [
            (c.anilist_id, c.synopsis_short)
            for c in pagina
            if c.synopsis_short and not (c.synopsis_pt and c.synopsis_pt.strip())
        ]
        if pendentes:
            self._on_request_translate(pendentes, False)

    def _ao_expandir_sinopse_card(self, dto: AnimeSeasonCardDTO) -> None:
        if self._on_request_translate is not None and dto.synopsis_short and not dto.synopsis_pt:
            self._on_request_translate([(dto.anilist_id, dto.synopsis_short)], True)

    def _carregar_proxima_pagina(self) -> None:
        if self._limite_exibicao >= len(self._filtrados_atuais):
            return
        inicio = self._limite_exibicao
        self._limite_exibicao += _LIMITE_PAGINA_GRADE
        pagina = self._filtrados_atuais[: self._limite_exibicao]
        self._ids_renderizados_ordem = [c.anilist_id for c in pagina]
        for idx in range(inicio, len(pagina)):
            self._posicionar_card(idx, pagina[idx])
        self._atualizar_rodape_paginacao()
        self._podar_cache_cards()
        self._solicitar_traducao_pagina(pagina[inicio:])

    def _obter_ou_criar_card(self, dto: AnimeSeasonCardDTO) -> CardAnimeQt:
        card = self._cards_por_id.pop(dto.anilist_id, None)
        if card is None:
            card = CardAnimeQt(
                self._conteudo_scroll,
                dto=dto,
                on_track_click=self._on_anime_action,
                agendar_ui=self._agendar_ui,
                modo_desenvolvedor=self._modo_dev,
                on_expand_synopsis=self._ao_expandir_sinopse_card,
            )
            self._cards_por_id[dto.anilist_id] = card
        else:
            self._cards_por_id[dto.anilist_id] = card
            card.definir_modo_desenvolvedor(self._modo_dev)
            card.atualizar_dto(dto, cores=self._paleta_atual)
        return card

    def _podar_cache_cards(self) -> None:
        """Mantem o cache de widgets limitado removendo cards antigos fora da tela."""
        if len(self._cards_por_id) <= _LIMITE_CACHE_CARDS_GRADE:
            return
        ids_temporada = {c.anilist_id for c in self._animes}
        excluir_fora_temporada = [
            aid
            for aid in list(self._cards_por_id.keys())
            if aid not in self._cards_visiveis and aid not in ids_temporada
        ]
        for aid in excluir_fora_temporada:
            if len(self._cards_por_id) <= _LIMITE_CACHE_CARDS_GRADE:
                return
            card = self._cards_por_id.pop(aid)
            self._grid.removeWidget(card)
            card.setParent(None)
            card.deleteLater()

        for aid in list(self._cards_por_id.keys()):
            if len(self._cards_por_id) <= _LIMITE_CACHE_CARDS_GRADE:
                return
            if aid in self._cards_visiveis:
                continue
            card = self._cards_por_id.pop(aid)
            self._grid.removeWidget(card)
            card.setParent(None)
            card.deleteLater()

    def _posicionar_card(self, idx: int, dto: AnimeSeasonCardDTO) -> None:
        card = self._obter_ou_criar_card(dto)
        self._grid.addWidget(card, idx // 2, idx % 2, Qt.AlignmentFlag.AlignTop)
        card.setVisible(True)
        self._cards_visiveis[dto.anilist_id] = card

    def _atualizar_rodape_paginacao(self) -> None:
        exibidos = len(self._ids_renderizados_ordem)
        texto_contagem, texto_mais = formatar_contagem_grade(exibidos, len(self._filtrados_atuais))
        self.lbl_contagem.setText(texto_contagem)
        self._grid.removeWidget(self.btn_carregar_mais)
        if texto_mais is not None:
            self.btn_carregar_mais.setText(texto_mais)
            self._grid.addWidget(
                self.btn_carregar_mais,
                (exibidos + 1) // 2,
                0,
                1,
                2,
                Qt.AlignmentFlag.AlignCenter,
            )
            self.btn_carregar_mais.setVisible(True)
        else:
            self.btn_carregar_mais.setVisible(False)

    def _reconstruir_grid(self) -> None:
        self._conteudo_scroll.setUpdatesEnabled(False)
        pagina: list[AnimeSeasonCardDTO] = []
        try:
            for card in self._cards_visiveis.values():
                self._grid.removeWidget(card)
                card.setVisible(False)
            self._cards_visiveis.clear()
            self._grid.removeWidget(self.lbl_vazio)
            self._grid.removeWidget(self.btn_carregar_mais)
            self.lbl_vazio.setVisible(False)
            self.btn_carregar_mais.setVisible(False)

            self.lbl_escopo_filtro.setVisible(
                bool(self._termo_busca) and self._dia_selecionado != "Todos"
            )
            self._filtrados_atuais = filtrar_animes_grade(
                self._animes,
                self._dia_selecionado,
                self._termo_busca,
                ocultar_acompanhados=self._ocultar_acompanhados,
                ordenacao=self._ordenacao,
            )
            pagina = self._filtrados_atuais[: self._limite_exibicao]
            self._ids_renderizados_ordem = [c.anilist_id for c in pagina]

            if not pagina:
                self._grid.addWidget(self.lbl_vazio, 0, 0, 1, 2)
                self.lbl_vazio.setVisible(True)
                self.lbl_contagem.setText("0 animes")
                return

            for idx, dto in enumerate(pagina):
                self._posicionar_card(idx, dto)
            self._atualizar_rodape_paginacao()
        finally:
            self._podar_cache_cards()
            self._conteudo_scroll.setUpdatesEnabled(True)
        if pagina:
            self._solicitar_traducao_pagina(pagina)

    def aplicar_tema(self, cores: Mapping[str, str | int]) -> None:
        """Propaga o tema ativo para os cards visiveis e em cache."""
        self._paleta_atual = cores
        for card in self._cards_por_id.values():
            card.aplicar_tema(cores)
