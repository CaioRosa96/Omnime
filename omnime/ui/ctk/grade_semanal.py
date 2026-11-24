"""Painel da Grade Semanal da temporada com abas por dia, reciclagem de cards e paginacao."""
from __future__ import annotations

from typing import Callable, Optional
import customtkinter as ctk

from ...contratos_ui import AnimeSeasonCardDTO
from ...presentation.season_grid_state import (
    OPCOES_DIA_SEMANA,
    atualizar_capa_em_lista_grade,
    dia_atual_padrao,
    filtrar_animes_grade,
    formatar_contagem_grade,
)
from .card_anime import CardAnimeTemporada
from .tema import CORES

_OPCOES_DIA = list(OPCOES_DIA_SEMANA)
_TAMANHO_LOTE_SINCRONO = 6
_TAMANHO_LOTE = 4
_LIMITE_PAGINA_GRADE = 24
_LIMITE_POOL_CARDS = 36


class PainelGradeSemanalView(ctk.CTkFrame):
    """Exibe os animes da temporada organizados por dia, com pool de cards e paginacao."""

    def __init__(
        self,
        master,
        on_anime_action: Optional[Callable[[AnimeSeasonCardDTO], None]] = None,
        agendar_ui: Optional[Callable[[Callable[[], None]], None]] = None,
    ) -> None:
        super().__init__(master, fg_color=str(CORES["bg_janela"]), corner_radius=0)
        self._on_anime_action = on_anime_action
        self._agendar_ui = agendar_ui
        self._animes: list[AnimeSeasonCardDTO] = []
        self._dia_selecionado = dia_atual_padrao()
        self._termo_busca = ""
        self._cards_visiveis: dict[int, CardAnimeTemporada] = {}
        self._pool_cards_livres: list[CardAnimeTemporada] = []
        self._ids_renderizados_ordem: list[int] = []
        self._filtrados_atuais: list[AnimeSeasonCardDTO] = []
        self._limite_exibicao = _LIMITE_PAGINA_GRADE
        self._render_job_id: Optional[str] = None
        self._modo_dev = False
        self._construir_widgets()

    def _construir_widgets(self) -> None:
        fonte, raio, borda = str(CORES["fonte_ui"]), int(CORES["raio_card"]), int(CORES["borda_largura"])

        topo = ctk.CTkFrame(self, fg_color="transparent")
        topo.pack(fill="x", padx=14, pady=(12, 8))

        self.seg_dias = ctk.CTkSegmentedButton(
            topo,
            values=_OPCOES_DIA,
            command=self.selecionar_dia,
            corner_radius=raio,
            font=(fonte, 11, "bold"),
            fg_color=str(CORES["bg_sidebar"]),
            selected_color=str(CORES["destaque_azul"]),
            selected_hover_color=str(CORES["destaque_azul_hover"]),
            unselected_color=str(CORES["bg_card"]),
            unselected_hover_color=str(CORES["bg_card_hover"]),
            text_color=str(CORES["texto_principal"]),
        )
        self.seg_dias.set(self._dia_selecionado)
        self.seg_dias.pack(side="left")

        self.lbl_contagem = ctk.CTkLabel(
            topo, text="0 animes", font=(fonte, 11), text_color=str(CORES["texto_secundario"]),
        )
        self.lbl_contagem.pack(side="right", padx=4)

        self.scroll_grade = ctk.CTkScrollableFrame(
            self, fg_color=str(CORES["bg_janela"]), corner_radius=0,
        )
        self.scroll_grade.pack(fill="both", expand=True, padx=10, pady=(0, 8))
        self.scroll_grade.grid_columnconfigure((0, 1), weight=1)

        self.lbl_vazio = ctk.CTkLabel(
            self.scroll_grade,
            text="Nenhum anime encontrado para os filtros selecionados.",
            font=(fonte, 12),
            text_color=str(CORES["texto_escuro"]),
        )
        self.btn_carregar_mais = ctk.CTkButton(
            self.scroll_grade,
            text="Carregar mais",
            height=32,
            corner_radius=raio,
            font=(fonte, 11, "bold"),
            fg_color=str(CORES["bg_card"]),
            hover_color=str(CORES["bg_card_hover"]),
            text_color=str(CORES["texto_principal"]),
            border_width=borda,
            border_color=str(CORES["borda_card"]),
            command=self._carregar_proxima_pagina,
        )

    def renderizar_grade(self, cards: list[AnimeSeasonCardDTO]) -> None:
        """Atualiza a grade aplicando diff in-place quando estrutura e ordem se mantem."""
        self._animes = list(cards)
        novos_filtrados = self._filtrar_animes()
        nova_pagina = novos_filtrados[:self._limite_exibicao]
        if (
            self._render_job_id is None
            and self._cards_visiveis
            and [c.anilist_id for c in nova_pagina] == self._ids_renderizados_ordem
        ):
            self._filtrados_atuais = novos_filtrados
            for dto in nova_pagina:
                card = self._cards_visiveis.get(dto.anilist_id)
                if card is not None and card._dto != dto:
                    card.atualizar_dto(dto)
            self._atualizar_rodape_paginacao()
            return
        self._reconstruir_grid()

    def _rolar_para_topo(self) -> None:
        try:
            self.scroll_grade._parent_canvas.yview_moveto(0)
        except Exception:
            pass

    def selecionar_dia(self, dia_label: str) -> None:
        """Filtra a grade pelo dia da semana selecionado."""
        if dia_label in _OPCOES_DIA:
            self._dia_selecionado = dia_label
            if self.seg_dias.get() != dia_label:
                self.seg_dias.set(dia_label)
            self._limite_exibicao = _LIMITE_PAGINA_GRADE
            self._rolar_para_topo()
            self._reconstruir_grid()

    def filtrar_por_texto(self, termo: str) -> None:
        """Aplica filtro instantaneo de titulo sobre a grade atual."""
        termo_norm = termo.strip().lower()
        if termo_norm == self._termo_busca:
            return
        self._termo_busca = termo_norm
        self._limite_exibicao = _LIMITE_PAGINA_GRADE
        self._rolar_para_topo()
        self._reconstruir_grid()

    def atualizar_capa_card(self, anilist_id: int, image_path: str) -> None:
        """Atualiza em cache e no card visivel a capa recem-baixada de um anime."""
        atualizar_capa_em_lista_grade(self._animes, anilist_id, image_path)
        atualizar_capa_em_lista_grade(self._filtrados_atuais, anilist_id, image_path)
        card = self._cards_visiveis.get(anilist_id)
        if card is not None:
            card.atualizar_capa(image_path)

    def _filtrar_animes(self) -> list[AnimeSeasonCardDTO]:
        return filtrar_animes_grade(self._animes, self._dia_selecionado, self._termo_busca)

    def _reciclar_cards_visiveis(self) -> None:
        for card in self._cards_visiveis.values():
            card.grid_remove()
            card.preparar_para_pool()
            if len(self._pool_cards_livres) < _LIMITE_POOL_CARDS:
                self._pool_cards_livres.append(card)
            else:
                card.destroy()
        self._cards_visiveis.clear()
        self._ids_renderizados_ordem.clear()

    def _montar_card(self, idx: int, dto: AnimeSeasonCardDTO) -> None:
        if self._pool_cards_livres:
            card = self._pool_cards_livres.pop()
            card.definir_modo_desenvolvedor(self._modo_dev)
            card.atualizar_dto(dto)
        else:
            card = CardAnimeTemporada(
                self.scroll_grade,
                dto=dto,
                on_track_click=self._on_anime_action,
                agendar_ui=self._agendar_ui,
                modo_desenvolvedor=self._modo_dev,
            )
        card.grid(row=idx // 2, column=idx % 2, padx=6, pady=6, sticky="nsew")
        self._cards_visiveis[dto.anilist_id] = card

    def definir_modo_desenvolvedor(self, ativo: bool) -> None:
        """Propaga o Modo Desenvolvedor para os cards visiveis e reciclados no pool."""
        self._modo_dev = bool(ativo)
        for card in list(self._cards_visiveis.values()) + list(self._pool_cards_livres):
            card.definir_modo_desenvolvedor(self._modo_dev)

    def _atualizar_contagem_cabecalho(self) -> None:
        texto_contagem, _ = formatar_contagem_grade(
            len(self._ids_renderizados_ordem), len(self._filtrados_atuais)
        )
        self.lbl_contagem.configure(text=texto_contagem)

    def _atualizar_rodape_paginacao(self) -> None:
        exibidos = len(self._ids_renderizados_ordem)
        texto_contagem, texto_carregar_mais = formatar_contagem_grade(
            exibidos, len(self._filtrados_atuais)
        )
        self.lbl_contagem.configure(text=texto_contagem)
        if texto_carregar_mais is not None:
            self.btn_carregar_mais.configure(text=texto_carregar_mais)
            self.btn_carregar_mais.grid(row=(exibidos + 1) // 2, column=0, columnspan=2, pady=(8, 12))
        else:
            self.btn_carregar_mais.grid_forget()

    def _renderizar_intervalo_em_lotes(self, pagina: list[AnimeSeasonCardDTO], inicio_inicial: int) -> None:
        if len(pagina) - inicio_inicial <= _TAMANHO_LOTE_SINCRONO:
            for idx in range(inicio_inicial, len(pagina)):
                self._montar_card(idx, pagina[idx])
            self._atualizar_rodape_paginacao()
            return

        def _criar_lote(inicio: int) -> None:
            self._render_job_id = None
            if not self.winfo_exists():
                return
            passo = _TAMANHO_LOTE_SINCRONO if inicio == inicio_inicial else _TAMANHO_LOTE
            fim = min(inicio + passo, len(pagina))
            for idx in range(inicio, fim):
                self._montar_card(idx, pagina[idx])
            if fim < len(pagina):
                self._render_job_id = self.after(15, lambda prox=fim: _criar_lote(prox))
            else:
                self._atualizar_rodape_paginacao()

        _criar_lote(inicio_inicial)

    def _reconstruir_grid(self) -> None:
        if self._render_job_id is not None:
            try:
                self.after_cancel(self._render_job_id)
            except Exception:
                pass
            self._render_job_id = None

        self._reciclar_cards_visiveis()
        self.lbl_vazio.grid_forget()
        self.btn_carregar_mais.grid_forget()

        self._filtrados_atuais = self._filtrar_animes()
        pagina = self._filtrados_atuais[:self._limite_exibicao]
        self._ids_renderizados_ordem = [c.anilist_id for c in pagina]
        self._atualizar_contagem_cabecalho()

        if not pagina:
            self.lbl_vazio.grid(row=0, column=0, columnspan=2, pady=40)
            return

        self._renderizar_intervalo_em_lotes(pagina, 0)

    def _carregar_proxima_pagina(self) -> None:
        if self._render_job_id is not None:
            return
        inicio_antigo = len(self._ids_renderizados_ordem)
        self._limite_exibicao += _LIMITE_PAGINA_GRADE
        pagina = self._filtrados_atuais[:self._limite_exibicao]
        self._ids_renderizados_ordem = [c.anilist_id for c in pagina]
        self.btn_carregar_mais.grid_forget()
        if inicio_antigo >= len(pagina):
            self._atualizar_rodape_paginacao()
            return
        self._atualizar_contagem_cabecalho()
        self._renderizar_intervalo_em_lotes(pagina, inicio_antigo)

    def aplicar_tema(self, cores: dict[str, str | int]) -> None:
        """Propaga o tema ativo para a grade, botao de paginacao e cards (visiveis e em pool)."""
        fonte, raio, borda = str(cores["fonte_ui"]), int(cores["raio_card"]), int(cores["borda_largura"])
        self.configure(fg_color=str(cores["bg_janela"]))
        self.scroll_grade.configure(fg_color=str(cores["bg_janela"]))
        self.seg_dias.configure(
            corner_radius=raio,
            font=(fonte, 11, "bold"),
            fg_color=str(cores["bg_sidebar"]),
            selected_color=str(cores["destaque_azul"]),
            selected_hover_color=str(cores["destaque_azul_hover"]),
            unselected_color=str(cores["bg_card"]),
            unselected_hover_color=str(cores["bg_card_hover"]),
            text_color=str(cores["texto_principal"]),
        )
        self.lbl_contagem.configure(font=(fonte, 11), text_color=str(cores["texto_secundario"]))
        self.lbl_vazio.configure(font=(fonte, 12), text_color=str(cores["texto_escuro"]))
        self.btn_carregar_mais.configure(
            corner_radius=raio, font=(fonte, 11, "bold"),
            fg_color=str(cores["bg_card"]), hover_color=str(cores["bg_card_hover"]),
            text_color=str(cores["texto_principal"]), border_width=borda, border_color=str(cores["borda_card"]),
        )
        for card in list(self._cards_visiveis.values()) + list(self._pool_cards_livres):
            card.aplicar_tema(cores)
