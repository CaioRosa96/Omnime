"""Painel de Watchlist com containers dedicados por modo, cache persistente e lotes."""
from __future__ import annotations

from typing import Any, Callable, Optional
import customtkinter as ctk

from ...contratos_ui import EpisodeViewDTO, TrackedAnimeDTO
from ...presentation.watchlist_state import (
    TITULOS_MODO_WATCHLIST,
    atualizar_episodio_em_animes,
    compactar_episodios_watchlist,
    episodio_mudou_criterio_filtro,
    filtrar_episodios_watchlist,
    montar_plano_watchlist,
    selecionar_episodios_exibicao_watchlist,
)
from .bloco_anime_watchlist import BlocoAnimeWatchlist
from .card_episodio import CardEpisodio
from .container_modo_watchlist import ContainerModoWatchlist
from .tema import CORES

_TITULOS_MODO = TITULOS_MODO_WATCHLIST
_CARDS_POR_LOTE_INICIAL = 12
_CARDS_POR_LOTE = 24
_INTERVALO_LOTE_MS = 10


class PainelWatchlistView(ctk.CTkFrame):
    """Gerencia a visualizacao dos animes seguidos, episodios e filtros rapidos."""

    def __init__(
        self,
        master,
        on_edit_profile: Optional[Callable[[TrackedAnimeDTO], None]] = None,
        on_remove_anime: Optional[Callable[[TrackedAnimeDTO], None]] = None,
        on_play_episode: Optional[Callable[[str, bool], None]] = None,
        on_toggle_watched: Optional[Callable[[str, bool], None]] = None,
        on_open_folder: Optional[Callable[[str], None]] = None,
        on_search_episode: Optional[Callable[[str], None]] = None,
        on_concluir_episodio: Optional[Callable[[EpisodeViewDTO], None]] = None,
        on_retranslate_episode: Optional[Callable[[str], None]] = None,
        on_force_search_episode: Optional[Callable[[str], None]] = None,
        on_reset_error_episode: Optional[Callable[[str], None]] = None,
    ) -> None:
        super().__init__(master, fg_color=str(CORES["bg_janela"]), corner_radius=0)
        self._on_edit_profile, self._on_remove_anime = on_edit_profile, on_remove_anime
        self._on_play_episode, self._on_toggle_watched = on_play_episode, on_toggle_watched
        self._on_open_folder, self._on_search_episode = on_open_folder, on_search_episode
        self._on_concluir_episodio, self._on_retranslate_episode = on_concluir_episodio, on_retranslate_episode
        self._on_force_search_episode = on_force_search_episode
        self._on_reset_error_episode = on_reset_error_episode
        self._animes: list[TrackedAnimeDTO] = []
        self._modo_filtro = "todos"
        self._termo_busca = ""
        self._animes_expandidos: set[int] = set()
        self._render_job_id: Optional[str] = None
        self._controller: Optional[Any] = None
        self._modo_dev = False
        self._construir_widgets()

    def _criar_bloco_para_container(self, master_scroll: Any, anime: TrackedAnimeDTO) -> BlocoAnimeWatchlist:
        return BlocoAnimeWatchlist(
            master_scroll,
            anime=anime,
            on_edit_profile=self._on_edit_profile,
            on_remove_anime=self._on_remove_anime,
            on_toggle_expand=self._alternar_expansao_anime,
            on_play_episode=self._on_play_episode,
            on_toggle_watched=self._on_toggle_watched,
            on_open_folder=self._on_open_folder,
            on_search_episode=self._on_search_episode,
            on_concluir_episodio=self._on_concluir_episodio,
            on_retranslate_episode=self._on_retranslate_episode,
            controller=self._controller,
            modo_desenvolvedor=self._modo_dev,
            on_force_search_episode=self._on_force_search_episode,
            on_reset_error_episode=self._on_reset_error_episode,
        )

    def _construir_widgets(self) -> None:
        fonte = str(CORES["fonte_ui"])
        topo = ctk.CTkFrame(self, fg_color="transparent")
        topo.pack(fill="x", padx=14, pady=(12, 6))

        self.lbl_titulo_painel = ctk.CTkLabel(
            topo, text="Minha Watchlist", font=(fonte, 15, "bold"), text_color=str(CORES["texto_principal"])
        )
        self.lbl_titulo_painel.pack(side="left")
        self.lbl_contagem = ctk.CTkLabel(
            topo, text="0 animes", font=(fonte, 11), text_color=str(CORES["texto_secundario"])
        )
        self.lbl_contagem.pack(side="right")

        self._containers: dict[str, ContainerModoWatchlist] = {
            modo: ContainerModoWatchlist(self, modo, self._criar_bloco_para_container)
            for modo in _TITULOS_MODO
        }
        inicial = self._containers["todos"]
        inicial.mostrar()
        self.scroll_lista = inicial.scroll
        self.lbl_vazio = inicial.lbl_vazio

    @property
    def _container_ativo(self) -> ContainerModoWatchlist:
        return self._containers[self._modo_filtro]

    @property
    def _blocos_anime(self) -> list[BlocoAnimeWatchlist]:
        return self._container_ativo.blocos_visiveis

    @property
    def _blocos_por_anime(self) -> dict[int, BlocoAnimeWatchlist]:
        return self._container_ativo.blocos_por_anime

    @property
    def _ids_blocos_visiveis(self) -> list[int]:
        return self._container_ativo.ids_blocos_visiveis

    @property
    def _cards_episodios(self) -> dict[str, CardEpisodio]:
        return self._container_ativo.cards_visiveis

    @property
    def _ultimo_render_chave(self) -> Optional[tuple[Any, ...]]:
        return self._container_ativo.ultimo_render_chave

    @_ultimo_render_chave.setter
    def _ultimo_render_chave(self, val: Optional[tuple[Any, ...]]) -> None:
        self._container_ativo.ultimo_render_chave = val

    @property
    def _render_incompleto(self) -> bool:
        return self._container_ativo.render_incompleto

    @_render_incompleto.setter
    def _render_incompleto(self, val: bool) -> None:
        self._container_ativo.render_incompleto = val

    def definir_controller(self, controller: Any) -> None:
        """Injeta o controlador nos blocos e cards em cache de todos os modos."""
        self._controller = controller
        for container in self._containers.values():
            container.definir_controller(controller)

    def obter_animes(self) -> list[TrackedAnimeDTO]:
        """Retorna copia da lista de animes atualmente mantida pelo painel."""
        return list(self._animes)

    def definir_modo_desenvolvedor(self, ativo: bool) -> None:
        """Propaga o Modo Desenvolvedor para todos os containers e blocos da Watchlist."""
        self._modo_dev = bool(ativo)
        for container in self._containers.values():
            container.definir_modo_desenvolvedor(self._modo_dev)

    def _chave_estado_modo(self, modo: str, animes: list[TrackedAnimeDTO]) -> tuple[Any, ...]:
        expandidos = tuple(sorted(self._animes_expandidos)) if modo == "todos" else ()
        return (tuple(animes), modo, self._termo_busca, expandidos)

    def _cancelar_job_lote(self) -> bool:
        havia_job = self._render_job_id is not None
        if self._render_job_id is not None:
            try:
                self.after_cancel(self._render_job_id)
            except Exception:
                pass
            self._render_job_id = None
        return havia_job

    def cancelar_render_pendente(self) -> bool:
        """Cancela renderizacao em lotes pendente ao sair da aba, sinalizando se ficou incompleta."""
        havia_job = self._cancelar_job_lote()
        c = self._container_ativo
        incompleto = havia_job or c.render_incompleto
        if incompleto:
            c.ultimo_render_chave = None
            c.render_incompleto = True
        return incompleto

    def definir_dados_sem_renderizar(self, animes: list[TrackedAnimeDTO]) -> None:
        """Atualiza o cache de dados da Watchlist sem construir widgets imediatamente."""
        self._cancelar_job_lote()
        self._animes = list(animes)
        for container in self._containers.values():
            container.ultimo_render_chave = None
            container.render_incompleto = False

    def renderizar_watchlist(self, animes: list[TrackedAnimeDTO]) -> None:
        """Atualiza a lista completa de animes acompanhados e sincroniza o modo ativo se mudou."""
        lista = list(animes)
        c = self._container_ativo
        if (
            self._render_job_id is None
            and not c.render_incompleto
            and self._chave_estado_modo(self._modo_filtro, lista) == c.ultimo_render_chave
        ):
            return
        self._animes = lista
        self._reconstruir_lista()

    def definir_modo_filtro(self, modo: str, reconstruir: bool = True) -> None:
        """Alterna o container de modo entre 'todos', 'em_andamento' e 'downloads' sem destruir widgets."""
        if modo not in _TITULOS_MODO:
            return
        if modo != self._modo_filtro:
            anterior = self._container_ativo
            if self._cancelar_job_lote():
                anterior.render_incompleto = True
                anterior.ultimo_render_chave = None
            anterior.ocultar()
            self._modo_filtro = modo
            novo = self._container_ativo
            self.scroll_lista = novo.scroll
            self.lbl_vazio = novo.lbl_vazio
            self.lbl_titulo_painel.configure(text=_TITULOS_MODO[modo])
            self.lbl_contagem.configure(text=novo.contagem_texto)
            novo.mostrar()

        if not reconstruir:
            return
        c = self._container_ativo
        if not c.render_incompleto and self._chave_estado_modo(modo, self._animes) == c.ultimo_render_chave:
            return
        c.rolar_para_topo()
        self._reconstruir_lista()

    def filtrar_por_texto(self, termo: str, reconstruir: bool = True) -> None:
        """Filtra os animes e episodios exibidos por texto de busca."""
        termo_norm = termo.strip().lower()
        if termo_norm == self._termo_busca:
            if not (reconstruir and self._container_ativo.render_incompleto):
                return
        self._termo_busca = termo_norm
        if reconstruir:
            self._container_ativo.rolar_para_topo()
            self._reconstruir_lista()

    def _alternar_expansao_anime(self, anilist_id: int) -> None:
        if anilist_id in self._animes_expandidos:
            self._animes_expandidos.remove(anilist_id)
        else:
            self._animes_expandidos.add(anilist_id)

        c = self._container_ativo
        bloco = c.blocos_por_anime.get(anilist_id)
        if (
            bloco is not None
            and self._render_job_id is None
            and not c.render_incompleto
            and anilist_id in c.ids_blocos_visiveis
        ):
            anime = next((a for a in self._animes if a.anilist_id == anilist_id), None)
            if anime is not None:
                eps, total_filtrados, mostrar_exp, expandido, _recolhido = self._selecionar_episodios_exibicao(anime)
                bloco.atualizar_cabecalho(anime, total_filtrados, mostrar_exp, expandido)
                for ep_antigo in anime.episodes:
                    c.cards_visiveis.pop(ep_antigo.episode_id, None)
                novos = bloco.sincronizar_episodios(
                    eps, {e.episode_id for e in anime.episodes}, self._controller
                )
                c.cards_visiveis.update(novos)
                c.ultimo_render_chave = self._chave_estado_modo(self._modo_filtro, self._animes)
                return

        self._reconstruir_lista()

    @staticmethod
    def _compactar_episodios(eps: tuple[EpisodeViewDTO, ...]) -> tuple[EpisodeViewDTO, ...]:
        return compactar_episodios_watchlist(eps)

    def atualizar_card_episodio(self, episode: EpisodeViewDTO) -> None:
        """Atualiza o card do episodio especifico in-place em todos os containers e sincroniza cache."""
        ep_antigo = atualizar_episodio_em_animes(self._animes, episode)
        mudou_filtro = episodio_mudou_criterio_filtro(ep_antigo, episode)
        for modo_nome, container in self._containers.items():
            container.atualizar_card_episodio(episode)
            if mudou_filtro:
                container.ultimo_render_chave = None
            elif container.ultimo_render_chave is not None:
                container.ultimo_render_chave = self._chave_estado_modo(modo_nome, self._animes)

    def _filtrar_episodios(self, anime: TrackedAnimeDTO) -> tuple[EpisodeViewDTO, ...]:
        return filtrar_episodios_watchlist(anime, self._modo_filtro, self._termo_busca)

    def _selecionar_episodios_exibicao(
        self, anime: TrackedAnimeDTO
    ) -> tuple[tuple[EpisodeViewDTO, ...], int, bool, bool, bool]:
        return selecionar_episodios_exibicao_watchlist(
            anime, self._modo_filtro, self._termo_busca, self._animes_expandidos
        )

    def _reconstruir_lista(self) -> None:
        self._cancelar_job_lote()
        c = self._container_ativo
        modo_atual = self._modo_filtro
        c.podar_animes_removidos({a.anilist_id for a in self._animes})

        plano_vms, contagem_texto = montar_plano_watchlist(
            self._animes, modo_atual, self._termo_busca, self._animes_expandidos
        )
        plano = [
            (p.anime, p.episodios, p.total_filtrados, p.mostrar_expandir, p.expandido)
            for p in plano_vms
        ]
        c.contagem_texto = contagem_texto
        self.lbl_contagem.configure(text=c.contagem_texto)

        if not plano:
            c.ocultar_todos_blocos()
            c.render_incompleto = False
            c.ultimo_render_chave = self._chave_estado_modo(modo_atual, self._animes)
            c.lbl_vazio.pack(pady=40)
            return

        if c.lbl_vazio.winfo_manager() == "pack":
            c.lbl_vazio.pack_forget()

        if c.contar_cards_faltantes(plano) <= _CARDS_POR_LOTE_INICIAL:
            novos_ids = [anime.anilist_id for anime, *_ in plano]
            ordem_igual = novos_ids == c.ids_blocos_visiveis
            if not ordem_igual:
                for bloco_antigo in c.blocos_visiveis:
                    if bloco_antigo.winfo_manager() == "pack":
                        bloco_antigo.pack_forget()
            c.cards_visiveis.clear()
            novos_blocos: list[BlocoAnimeWatchlist] = []
            for anime, eps, total_filtrados, mostrar_exp, expandido in plano:
                bloco = c.sincronizar_e_empacotar_bloco(
                    anime, eps, total_filtrados, mostrar_exp, expandido, self._controller, forcar_pack=not ordem_igual
                )
                novos_blocos.append(bloco)
            c.blocos_visiveis = novos_blocos
            c.ids_blocos_visiveis = novos_ids
            c.render_incompleto = False
            c.ultimo_render_chave = self._chave_estado_modo(modo_atual, self._animes)
            return

        c.ocultar_todos_blocos()
        c.render_incompleto = True
        c.ultimo_render_chave = None

        def _processar_lote(idx_inicio: int) -> None:
            self._render_job_id = None
            if not self.winfo_exists() or self._modo_filtro != modo_atual:
                return
            cards_criados = 0
            idx = idx_inicio
            while idx < len(plano):
                anime, eps, total_filtrados, mostrar_exp, expandido = plano[idx]
                bloco_cache = c.blocos_por_anime.get(anime.anilist_id)
                novos_neste_bloco = len(eps) if bloco_cache is None else bloco_cache.contar_cards_faltantes(eps)
                if idx > idx_inicio and cards_criados + novos_neste_bloco > _CARDS_POR_LOTE:
                    break
                bloco = c.sincronizar_e_empacotar_bloco(
                    anime, eps, total_filtrados, mostrar_exp, expandido, self._controller, forcar_pack=True
                )
                c.blocos_visiveis.append(bloco)
                c.ids_blocos_visiveis.append(anime.anilist_id)
                cards_criados += novos_neste_bloco
                idx += 1
            if idx < len(plano):
                self._render_job_id = self.after(_INTERVALO_LOTE_MS, lambda prox=idx: _processar_lote(prox))
            else:
                c.render_incompleto = False
                c.ultimo_render_chave = self._chave_estado_modo(modo_atual, self._animes)

        _processar_lote(0)

    def aplicar_tema(self, cores: dict[str, str | int]) -> None:
        """Propaga o tema ativo para o painel e todos os containers/blocos/cards in-place."""
        fonte = str(cores["fonte_ui"])
        self.configure(fg_color=str(cores["bg_janela"]))
        self.lbl_titulo_painel.configure(font=(fonte, 15, "bold"), text_color=str(cores["texto_principal"]))
        self.lbl_contagem.configure(font=(fonte, 11), text_color=str(cores["texto_secundario"]))
        for container in self._containers.values():
            container.aplicar_tema(cores)
