"""Modal de busca global de animes no AniList (qualquer ano ou epoca)."""
from __future__ import annotations

from typing import Any, Callable, Optional
import customtkinter as ctk

from ...contratos_ui import AnimeSeasonCardDTO, SearchProfileDTO
from .base_modal import BaseModalToplevel
from .fabrica_componentes import criar_botao, criar_frame_card
from .modal_selecao_download import ModalSelecaoDownload
from .tema import CORES


class ModalBuscaGlobal(BaseModalToplevel):
    """Permite buscar titulos livres no AniList e selecionar o modo de acompanhamento."""

    def __init__(
        self,
        master: Any,
        termo_inicial: str,
        controller: Any,
        on_add_anime: Optional[Callable[[int, SearchProfileDTO], None]] = None,
    ) -> None:
        super().__init__(
            master,
            titulo="Buscar Obras no AniList - Omnime",
            largura=640,
            altura=560,
            min_largura=560,
            min_altura=480,
            redimensionavel=True,
        )
        self._controller = controller
        self._on_add_anime = on_add_anime
        self._resultados: list[AnimeSeasonCardDTO] = []

        self._construir_interface(termo_inicial)
        if termo_inicial.strip():
            self._disparar_busca()

    def _construir_interface(self, termo_inicial: str) -> None:
        fonte, raio = str(CORES["fonte_ui"]), int(CORES["raio_card"])

        topo = ctk.CTkFrame(self, fg_color="transparent")
        topo.pack(fill="x", padx=16, pady=(14, 8))

        self.entry_busca = ctk.CTkEntry(
            topo, placeholder_text="Digite o nome do anime (ex: One Piece, Naruto, Bleach)...",
            font=(fonte, 12), height=32, corner_radius=raio,
        )
        self.entry_busca.insert(0, termo_inicial)
        self.entry_busca.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.entry_busca.bind("<Return>", lambda _: self._disparar_busca())

        criar_botao(topo, "Buscar", self._disparar_busca, estilo="primario", largura=90, altura=32).pack(side="right")

        self.lbl_status = ctk.CTkLabel(
            self, text="Pressione Enter ou clique em Buscar para consultar o AniList.",
            font=(fonte, 10), text_color=str(CORES["texto_secundario"]), anchor="w",
        )
        self.lbl_status.pack(fill="x", padx=16, pady=(0, 4))

        self.scroll_resultados = ctk.CTkScrollableFrame(
            self, fg_color=str(CORES["bg_sidebar"]), corner_radius=raio,
        )
        self.scroll_resultados.pack(fill="both", expand=True, padx=16, pady=4)

        rodape = ctk.CTkFrame(self, fg_color="transparent")
        rodape.pack(fill="x", side="bottom", padx=16, pady=10)
        criar_botao(rodape, "Fechar", self.destroy, estilo="secundario", largura=90, altura=28).pack(side="right")

    def _disparar_busca(self) -> None:
        termo = self.entry_busca.get().strip()
        if not termo:
            return
        self.lbl_status.configure(text=f"Consultando AniList por '{termo}'...")
        for w in self.scroll_resultados.winfo_children():
            w.destroy()

        def _concluido(cards: list[AnimeSeasonCardDTO]) -> None:
            try:
                if not self.winfo_exists():
                    return
            except Exception:
                return
            self._resultados = cards
            self._renderizar_resultados(cards)

        if self._controller and hasattr(self._controller, "buscar_animes_por_texto"):
            self._controller.buscar_animes_por_texto(termo, _concluido)

    def _renderizar_resultados(self, cards: list[AnimeSeasonCardDTO]) -> None:
        fonte = str(CORES["fonte_ui"])
        if not cards:
            self.lbl_status.configure(text="Nenhum anime encontrado para o termo pesquisado.")
            ctk.CTkLabel(
                self.scroll_resultados, text="Nenhum resultado retornado pelo AniList.",
                font=(fonte, 12), text_color=str(CORES["texto_escuro"]),
            ).pack(pady=20)
            return

        self.lbl_status.configure(text=f"{len(cards)} obra(s) encontrada(s) no AniList:")
        for card in cards:
            self._criar_item_resultado(card)

    def _criar_item_resultado(self, card: AnimeSeasonCardDTO) -> None:
        fonte = str(CORES["fonte_ui"])
        item_frame = criar_frame_card(self.scroll_resultados)
        item_frame.pack(fill="x", padx=6, pady=4)

        col_txt = ctk.CTkFrame(item_frame, fg_color="transparent")
        col_txt.pack(side="left", fill="both", expand=True, padx=10, pady=8)

        ctk.CTkLabel(
            col_txt, text=card.canonical_title, font=(fonte, 12, "bold"),
            text_color=str(CORES["texto_principal"]), anchor="w",
        ).pack(fill="x")

        detalhe = f"{card.studio or 'Estudio N/A'} | {card.total_episodes or '?'} episódios"
        if card.subtitle_romaji:
            detalhe = f"{card.subtitle_romaji} | {detalhe}"
        ctk.CTkLabel(
            col_txt, text=detalhe, font=(fonte, 10),
            text_color=str(CORES["texto_secundario"]), anchor="w",
        ).pack(fill="x")

        def _abrir_config(c: AnimeSeasonCardDTO = card) -> None:
            def _on_confirm(profile: SearchProfileDTO) -> None:
                if self._on_add_anime:
                    self._on_add_anime(c.anilist_id, profile)
                self.destroy()

            ModalSelecaoDownload(
                master=self,
                canonical_title=c.canonical_title,
                total_episodes=c.total_episodes,
                on_confirm=_on_confirm,
            )

        btn_txt = "Acompanhando" if card.is_tracked else "Acompanhar..."
        btn_estilo = "secundario" if card.is_tracked else "primario"
        criar_botao(
            item_frame, btn_txt, _abrir_config,
            estilo=btn_estilo, largura=110, altura=28,
        ).pack(side="right", padx=10, pady=8)
