"""Container dedicado por modo da Watchlist isolando scroll, blocos e cards em cache."""
from __future__ import annotations

from typing import Any, Callable, Optional, Sequence
import customtkinter as ctk

from ...contratos_ui import EpisodeViewDTO, TrackedAnimeDTO
from .bloco_anime_watchlist import BlocoAnimeWatchlist
from .card_episodio import CardEpisodio
from .tema import CORES


class ContainerModoWatchlist:
    """Encapsula um CTkScrollableFrame dedicado e seu estado em cache para um modo da Watchlist."""

    def __init__(
        self,
        master: Any,
        modo: str,
        fabrica_bloco: Callable[[Any, TrackedAnimeDTO], BlocoAnimeWatchlist],
    ) -> None:
        self.modo = modo
        self._fabrica_bloco = fabrica_bloco
        self.scroll = ctk.CTkScrollableFrame(master, fg_color=str(CORES["bg_janela"]), corner_radius=0)
        self.lbl_vazio = ctk.CTkLabel(
            self.scroll,
            text="Nenhum item para exibir nesta visualizacao.",
            font=(str(CORES["fonte_ui"]), 12),
            text_color=str(CORES["texto_escuro"]),
        )
        self.blocos_por_anime: dict[int, BlocoAnimeWatchlist] = {}
        self.blocos_visiveis: list[BlocoAnimeWatchlist] = []
        self.ids_blocos_visiveis: list[int] = []
        self.cards_visiveis: dict[str, CardEpisodio] = {}
        self.ultimo_render_chave: Optional[tuple[Any, ...]] = None
        self.render_incompleto = False
        self.contagem_texto = "0 animes"

    def mostrar(self) -> None:
        """Exibe o CTkScrollableFrame deste modo sem recriar widgets internos."""
        if self.scroll._parent_frame.winfo_manager() != "pack":
            self.scroll.pack(fill="both", expand=True, padx=10, pady=(0, 8))

    def ocultar(self) -> None:
        """Oculta o CTkScrollableFrame preservando todos os blocos e cards prontos."""
        if self.scroll._parent_frame.winfo_manager() == "pack":
            self.scroll.pack_forget()

    def rolar_para_topo(self) -> None:
        """Reposiciona a barra de rolagem no topo ao aplicar novo filtro ou busca."""
        try:
            self.scroll._parent_canvas.yview_moveto(0)
        except Exception:
            pass

    def podar_animes_removidos(self, ids_validos: set[int]) -> None:
        """Remove e destroi blocos de animes que nao estao mais na Watchlist."""
        for aid in list(self.blocos_por_anime.keys()):
            if aid not in ids_validos:
                removido = self.blocos_por_anime.pop(aid)
                if removido in self.blocos_visiveis:
                    self.blocos_visiveis.remove(removido)
                if aid in self.ids_blocos_visiveis:
                    self.ids_blocos_visiveis.remove(aid)
                for eid in list(removido._cards_por_id.keys()):
                    self.cards_visiveis.pop(eid, None)
                removido.destroy()

    def obter_ou_criar_bloco(self, anime: TrackedAnimeDTO) -> BlocoAnimeWatchlist:
        """Retorna bloco persistente em cache ou instancia um novo dentro deste scroll."""
        bloco = self.blocos_por_anime.get(anime.anilist_id)
        if bloco is None:
            bloco = self._fabrica_bloco(self.scroll, anime)
            self.blocos_por_anime[anime.anilist_id] = bloco
        return bloco

    def sincronizar_e_empacotar_bloco(
        self,
        anime: TrackedAnimeDTO,
        eps: tuple[EpisodeViewDTO, ...],
        total_filtrados: int,
        mostrar_exp: bool,
        expandido: bool,
        controller: Any,
        forcar_pack: bool,
    ) -> BlocoAnimeWatchlist:
        """Atualiza cabecalho, sincroniza cards e garante pack do bloco no container."""
        bloco = self.obter_ou_criar_bloco(anime)
        bloco.atualizar_cabecalho(anime, total_filtrados, mostrar_exp, expandido)
        cards_bloco = bloco.sincronizar_episodios(
            eps, {e.episode_id for e in anime.episodes}, controller
        )
        self.cards_visiveis.update(cards_bloco)
        if forcar_pack or bloco.winfo_manager() != "pack":
            bloco.pack(fill="x", padx=4, pady=6)
        return bloco

    def ocultar_todos_blocos(self) -> None:
        """Desempacota os blocos atualmente visiveis mantendo-os em cache."""
        for bloco in self.blocos_visiveis:
            if bloco.winfo_manager() == "pack":
                bloco.pack_forget()
        self.blocos_visiveis.clear()
        self.ids_blocos_visiveis.clear()
        self.cards_visiveis.clear()

    def contar_cards_faltantes(self, plano: Sequence[tuple[TrackedAnimeDTO, tuple[EpisodeViewDTO, ...], int, bool, bool]]) -> int:
        """Soma quantos CardEpisodio do plano ainda precisam ser construidos."""
        return sum(
            self.blocos_por_anime[anime.anilist_id].contar_cards_faltantes(eps)
            if anime.anilist_id in self.blocos_por_anime
            else len(eps)
            for anime, eps, *_ in plano
        )

    def atualizar_card_episodio(self, episode: EpisodeViewDTO) -> bool:
        """Atualiza card especifico em cache (visivel ou oculto) in-place."""
        bloco = self.blocos_por_anime.get(episode.anilist_id)
        if bloco is not None and bloco.atualizar_card_episodio(episode):
            return True
        card = self.cards_visiveis.get(episode.episode_id)
        if card is not None:
            card.atualizar_dados(episode)
            return True
        return False

    def definir_controller(self, controller: Any) -> None:
        """Propaga o controlador para todos os blocos em cache deste container."""
        for bloco in self.blocos_por_anime.values():
            bloco.definir_controller(controller)

    def definir_modo_desenvolvedor(self, ativo: bool) -> None:
        """Propaga o Modo Desenvolvedor para todos os blocos e cards do container."""
        for bloco in self.blocos_por_anime.values():
            bloco.definir_modo_desenvolvedor(ativo)

    def aplicar_tema(self, cores: dict[str, str | int]) -> None:
        """Propaga o tema ativo para scroll, aviso de vazio e blocos/cards em cache."""
        fonte = str(cores["fonte_ui"])
        self.scroll.configure(fg_color=str(cores["bg_janela"]))
        self.lbl_vazio.configure(font=(fonte, 12), text_color=str(cores["texto_escuro"]))
        for bloco in self.blocos_por_anime.values():
            bloco.aplicar_tema(cores)
