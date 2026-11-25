"""Bloco visual persistente de um anime na Watchlist com reuso de CardEpisodio."""
from __future__ import annotations

import tkinter as tk
from typing import Any, Callable, Optional

from ...contratos_ui import EpisodeViewDTO, TrackedAnimeDTO
from .card_episodio import CardEpisodio
from .tema import CORES
from .widgets_leves import BotaoLeve, LabelLeve

_LIMITE_CARDS_OCULTOS_POR_BLOCO = 26


class BlocoAnimeWatchlist(tk.Frame):
    """Agrupa cabecalho e cards de episodios de um anime com cache e reuso in-place."""

    def __init__(
        self,
        master: Any,
        anime: TrackedAnimeDTO,
        on_edit_profile: Optional[Callable[[TrackedAnimeDTO], None]] = None,
        on_remove_anime: Optional[Callable[[TrackedAnimeDTO], None]] = None,
        on_toggle_expand: Optional[Callable[[int], None]] = None,
        on_play_episode: Optional[Callable[[str, bool], None]] = None,
        on_toggle_watched: Optional[Callable[[str, bool], None]] = None,
        on_open_folder: Optional[Callable[[str], None]] = None,
        on_search_episode: Optional[Callable[[str], None]] = None,
        on_concluir_episodio: Optional[Callable[[EpisodeViewDTO], None]] = None,
        on_retranslate_episode: Optional[Callable[[str], None]] = None,
        controller: Optional[Any] = None,
        modo_desenvolvedor: bool = False,
        on_force_search_episode: Optional[Callable[[str], None]] = None,
        on_reset_error_episode: Optional[Callable[[str], None]] = None,
    ) -> None:
        bg_card = str(CORES["bg_card"])
        borda_cor = str(CORES["borda_card"])
        borda_larg = int(CORES["borda_largura"])
        super().__init__(
            master,
            bg=bg_card,
            highlightbackground=borda_cor,
            highlightcolor=borda_cor,
            highlightthickness=borda_larg,
            bd=0,
        )
        self._anime = anime
        self._on_edit_profile = on_edit_profile
        self._on_remove_anime = on_remove_anime
        self._on_toggle_expand = on_toggle_expand
        self._on_play_episode = on_play_episode
        self._on_toggle_watched = on_toggle_watched
        self._on_open_folder = on_open_folder
        self._on_search_episode = on_search_episode
        self._on_concluir_episodio = on_concluir_episodio
        self._on_retranslate_episode = on_retranslate_episode
        self._on_force_search_episode = on_force_search_episode
        self._on_reset_error_episode = on_reset_error_episode
        self._controller = controller
        self._modo_dev = bool(modo_desenvolvedor)
        self._cards_por_id: dict[str, CardEpisodio] = {}
        self._ids_visiveis_ordem: list[str] = []
        self._ultimo_wrap_titulo: int = 360
        self._construir_cabecalho()

    def _formatar_texto_perfil(self, anime: TrackedAnimeDTO) -> str:
        base = f"{anime.profile.resolution} | {anime.profile.target_subtitle_lang}"
        if self._modo_dev:
            return f"[{base} | ID: {anime.anilist_id} | Modo: {anime.profile.modo_download}]"
        return f"[{base}]"

    def _construir_cabecalho(self) -> None:
        fonte = str(CORES["fonte_ui"])
        bg_card = str(CORES["bg_card"])

        self._cabecalho = tk.Frame(self, bg=bg_card, bd=0, highlightthickness=0)
        self._cabecalho.pack(fill="x", padx=12, pady=(10, 6))

        self._acoes_cabecalho = tk.Frame(self._cabecalho, bg=bg_card, bd=0, highlightthickness=0)
        self._acoes_cabecalho.pack(side="right", padx=(8, 0), anchor="n")

        self.lbl_perfil = LabelLeve(
            self._acoes_cabecalho,
            text=self._formatar_texto_perfil(self._anime),
            font=("Consolas", 10),
            fg_color=bg_card,
            text_color=str(CORES["texto_secundario"]),
        )
        self.lbl_perfil.pack(side="left", padx=(0, 8))

        self.btn_remover = BotaoLeve(
            self._acoes_cabecalho,
            text="Remover",
            command=lambda: self._on_remove_anime and self._on_remove_anime(self._anime),
            fg_color=str(CORES["destaque_vermelho"]),
            hover_color=str(CORES["destaque_vermelho_hover"]),
            text_color=str(CORES["btn_destaque_txt"]),
            font=(fonte, 11, "bold"),
            border_width=0,
            padx=10,
            pady=2,
        )
        self.btn_remover.pack(side="right", padx=(4, 0))

        self.btn_editar = BotaoLeve(
            self._acoes_cabecalho,
            text="Editar Perfil",
            command=lambda: self._on_edit_profile and self._on_edit_profile(self._anime),
            fg_color=str(CORES["bg_card_hover"]),
            hover_color=str(CORES["destaque_azul"]),
            text_color=str(CORES["texto_principal"]),
            border_color=str(CORES["borda_card"]),
            border_width=int(CORES["borda_largura"]),
            font=(fonte, 11),
            padx=10,
            pady=2,
        )
        self.btn_editar.pack(side="right", padx=4)

        self.btn_reconciliar = BotaoLeve(
            self._acoes_cabecalho,
            text="Reconciliar Batch",
            command=self._acionar_reconciliacao_batch,
            fg_color=str(CORES["bg_card_hover"]),
            hover_color=str(CORES["destaque_azul"]),
            text_color=str(CORES["texto_principal"]),
            border_color=str(CORES["borda_card"]),
            border_width=int(CORES["borda_largura"]),
            font=(fonte, 11),
            padx=10,
            pady=2,
        )
        self.btn_reconciliar.pack(side="right", padx=4)

        self.btn_expandir = BotaoLeve(
            self._acoes_cabecalho,
            text="Ver todos",
            command=lambda: self._on_toggle_expand and self._on_toggle_expand(self._anime.anilist_id),
            fg_color=str(CORES["bg_card_hover"]),
            hover_color=str(CORES["destaque_azul"]),
            text_color=str(CORES["texto_principal"]),
            border_color=str(CORES["borda_card"]),
            border_width=int(CORES["borda_largura"]),
            font=(fonte, 11),
            padx=10,
            pady=2,
        )

        self.lbl_titulo = LabelLeve(
            self._cabecalho,
            text=self._anime.canonical_title,
            font=(fonte, 14, "bold"),
            fg_color=bg_card,
            text_color=str(CORES["texto_principal"]),
            anchor="w",
            justify="left",
            wraplength=self._ultimo_wrap_titulo,
        )
        self.lbl_titulo.pack(side="left", fill="x", expand=True)
        self._cabecalho.bind("<Configure>", self._ao_redimensionar_cabecalho)

        self.lbl_sem_episodios = LabelLeve(
            self,
            text="Nenhum episodio rastreado ainda para este titulo.",
            font=(fonte, 11),
            fg_color=bg_card,
            text_color=str(CORES["texto_escuro"]),
            anchor="w",
        )
        self.lbl_feedback_batch = LabelLeve(
            self,
            text="",
            font=(fonte, 10),
            fg_color=bg_card,
            text_color=str(CORES["texto_secundario"]),
            anchor="w",
        )

    def _acionar_reconciliacao_batch(self) -> None:
        """Aciona reconciliacao local de Batch da obra exibindo feedback inline."""
        reconciliar = getattr(self._controller, "reconciliar_batch_obra", None)
        if not callable(reconciliar):
            return
        self.btn_reconciliar.configure(text="Reconciliando...", state="disabled")
        self.lbl_feedback_batch.configure(text="Verificando arquivos locais do pacote Batch...")
        if self.lbl_feedback_batch.winfo_manager() != "pack":
            self.lbl_feedback_batch.pack(fill="x", padx=12, pady=(0, 6), after=self._cabecalho)

        def _ao_concluir(res: Any) -> None:
            if not self.winfo_exists():
                return
            self.btn_reconciliar.configure(text="Reconciliar Batch", state="normal")
            msg = getattr(res, "mensagem", None) or "Reconciliacao concluida."
            self.lbl_feedback_batch.configure(text=str(msg))

        reconciliar(self._anime.anilist_id, _ao_concluir)

    def _ao_redimensionar_cabecalho(self, event: Any) -> None:
        self._atualizar_wrap_titulo(getattr(event, "width", None))

    def _atualizar_wrap_titulo(self, largura_cabecalho: Optional[int] = None) -> None:
        largura = int(largura_cabecalho) if largura_cabecalho is not None else int(self._cabecalho.winfo_width())
        if largura <= 1:
            return
        largura_acoes = int(self._acoes_cabecalho.winfo_reqwidth())
        novo_wrap = max(140, largura - largura_acoes - 20)
        if abs(novo_wrap - self._ultimo_wrap_titulo) >= 4:
            self._ultimo_wrap_titulo = novo_wrap
            self.lbl_titulo.configure(wraplength=novo_wrap)

    def atualizar_cabecalho(
        self,
        anime: TrackedAnimeDTO,
        total_filtrados: int,
        mostrar_btn_expandir: bool,
        expandido: bool,
    ) -> None:
        """Atualiza titulo, perfil e botao de expansao do bloco in-place."""
        self._anime = anime
        self.lbl_titulo.configure(text=anime.canonical_title)
        self.lbl_perfil.configure(text=self._formatar_texto_perfil(anime))

        if mostrar_btn_expandir:
            texto_exp = "Compactar" if expandido else f"Ver todos ({total_filtrados})"
            self.btn_expandir.configure(text=texto_exp)
            if self.btn_expandir.winfo_manager() != "pack":
                self.btn_expandir.pack(side="right", padx=4)
        elif self.btn_expandir.winfo_manager() == "pack":
            self.btn_expandir.pack_forget()
        self._atualizar_wrap_titulo()

    def contar_cards_faltantes(self, episodios: tuple[EpisodeViewDTO, ...]) -> int:
        """Retorna quantos episodios da lista ainda nao possuem widget instanciado."""
        return sum(1 for ep in episodios if ep.episode_id not in self._cards_por_id)

    def _criar_card_episodio(self, ep: EpisodeViewDTO) -> CardEpisodio:
        return CardEpisodio(
            self,
            dto=ep,
            on_play=self._on_play_episode,
            on_toggle_watched=self._on_toggle_watched,
            on_open_folder=self._on_open_folder,
            on_search_now=self._on_search_episode,
            on_concluir=self._on_concluir_episodio,
            on_retranslate=self._on_retranslate_episode,
            controller=self._controller,
            modo_desenvolvedor=self._modo_dev,
            on_force_search=self._on_force_search_episode,
            on_reset_error=self._on_reset_error_episode,
        )

    def _podar_cards_invalidos_e_excedentes(
        self, ids_validos_anime: set[str], ids_visiveis: set[str]
    ) -> None:
        for eid in list(self._cards_por_id.keys()):
            if eid not in ids_validos_anime:
                card = self._cards_por_id.pop(eid)
                if eid in self._ids_visiveis_ordem:
                    self._ids_visiveis_ordem.remove(eid)
                card.destroy()

        ocultos = [eid for eid in self._cards_por_id if eid not in ids_visiveis]
        excesso = len(ocultos) - _LIMITE_CARDS_OCULTOS_POR_BLOCO
        for eid in ocultos[: max(0, excesso)]:
            card = self._cards_por_id.pop(eid)
            card.destroy()

    def sincronizar_episodios(
        self,
        episodios: tuple[EpisodeViewDTO, ...],
        ids_validos_anime: set[str],
        controller: Any,
    ) -> dict[str, CardEpisodio]:
        """Sincroniza os cards visiveis do anime reaproveitando widgets ja construidos."""
        self._controller = controller
        novos_ids = [ep.episode_id for ep in episodios]
        novos_set = set(novos_ids)
        self._podar_cards_invalidos_e_excedentes(ids_validos_anime, novos_set)

        if not episodios:
            for eid in self._ids_visiveis_ordem:
                card = self._cards_por_id.get(eid)
                if card is not None and card.winfo_manager() == "pack":
                    card.pack_forget()
            self._ids_visiveis_ordem = []
            if self.lbl_sem_episodios.winfo_manager() != "pack":
                self.lbl_sem_episodios.pack(fill="x", padx=12, pady=(0, 10))
            return {}

        if self.lbl_sem_episodios.winfo_manager() == "pack":
            self.lbl_sem_episodios.pack_forget()

        if novos_ids == self._ids_visiveis_ordem:
            visiveis: dict[str, CardEpisodio] = {}
            for ep in episodios:
                card = self._cards_por_id[ep.episode_id]
                if card._dto != ep:
                    card.atualizar_dados(ep)
                visiveis[ep.episode_id] = card
            return visiveis

        for eid in self._ids_visiveis_ordem:
            card = self._cards_por_id.get(eid)
            if card is not None and card.winfo_manager() == "pack":
                card.pack_forget()

        visiveis = {}
        for ep in episodios:
            card = self._cards_por_id.get(ep.episode_id)
            if card is None:
                card = self._criar_card_episodio(ep)
                self._cards_por_id[ep.episode_id] = card
            elif card._dto != ep:
                card.atualizar_dados(ep)
            card.pack(fill="x", padx=10, pady=(0, 8))
            visiveis[ep.episode_id] = card

        self._ids_visiveis_ordem = novos_ids
        self._podar_cards_invalidos_e_excedentes(ids_validos_anime, novos_set)
        return visiveis

    def atualizar_card_episodio(self, episode: EpisodeViewDTO) -> bool:
        """Atualiza um card especifico em cache (visivel ou oculto) in-place."""
        card = self._cards_por_id.get(episode.episode_id)
        if card is None:
            return False
        card.atualizar_dados(episode)
        return True

    def definir_controller(self, controller: Any) -> None:
        """Propaga o controlador atualizado para todos os cards do bloco."""
        self._controller = controller
        for card in self._cards_por_id.values():
            card.definir_controller(controller)

    def definir_modo_desenvolvedor(self, ativo: bool) -> None:
        """Atualiza metadados do cabecalho e propaga Modo Desenvolvedor para os cards."""
        self._modo_dev = bool(ativo)
        self.lbl_perfil.configure(text=self._formatar_texto_perfil(self._anime))
        self._atualizar_wrap_titulo()
        for card in self._cards_por_id.values():
            card.definir_modo_desenvolvedor(self._modo_dev)

    def aplicar_tema(self, cores: dict[str, str | int]) -> None:
        """Atualiza cores e tipografia do bloco e de todos os cards em cache sem recria-los."""
        fonte = str(cores["fonte_ui"])
        bg_card = str(cores["bg_card"])
        borda_cor = str(cores["borda_card"])
        borda_larg = int(cores["borda_largura"])
        self.configure(
            bg=bg_card,
            highlightbackground=borda_cor,
            highlightcolor=borda_cor,
            highlightthickness=borda_larg,
        )
        self._cabecalho.configure(bg=bg_card)
        self._acoes_cabecalho.configure(bg=bg_card)
        self.lbl_titulo.configure(font=(fonte, 14, "bold"), fg_color=bg_card, text_color=str(cores["texto_principal"]))
        self.lbl_perfil.configure(fg_color=bg_card, text_color=str(cores["texto_secundario"]))
        self.lbl_sem_episodios.configure(font=(fonte, 11), fg_color=bg_card, text_color=str(cores["texto_escuro"]))
        self.lbl_feedback_batch.configure(font=(fonte, 10), fg_color=bg_card, text_color=str(cores["texto_secundario"]))
        self.btn_remover.configure(
            fg_color=str(cores["destaque_vermelho"]),
            hover_color=str(cores["destaque_vermelho_hover"]),
            text_color=str(cores["btn_destaque_txt"]),
            font=(fonte, 11, "bold"),
        )
        estilo_sec = {
            "fg_color": str(cores["bg_card_hover"]),
            "hover_color": str(cores["destaque_azul"]),
            "text_color": str(cores["texto_principal"]),
            "border_color": borda_cor,
            "border_width": borda_larg,
            "font": (fonte, 11),
        }
        self.btn_editar.configure(**estilo_sec)
        self.btn_reconciliar.configure(**estilo_sec)
        self.btn_expandir.configure(**estilo_sec)
        for card in self._cards_por_id.values():
            card.aplicar_tema(cores)
