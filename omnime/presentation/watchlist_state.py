"""Logica pura de filtragem, compactacao e plano de exibicao da Watchlist (Zero-GUI)."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import AbstractSet, Optional, Sequence

from .contracts import EpisodeViewDTO, TrackedAnimeDTO
from .episode_card_presenter import (
    ESTADOS_UI_AGUARDANDO,
    ESTADOS_UI_ASSISTIDO,
    ESTADOS_UI_EM_ANDAMENTO,
    ESTADOS_UI_PIPELINE_ATIVO,
)
from .watchlist_summary import ordenar_animes_watchlist

TITULOS_MODO_WATCHLIST: dict[str, str] = {
    "todos": "Minha Watchlist",
    "em_andamento": "Prontos para Assistir",
    "downloads": "Downloads em Andamento",
}


@dataclass(frozen=True, slots=True)
class EstadoVazioWatchlistVM:
    """Mensagem e acao contextual para abas sem blocos visiveis na Watchlist."""

    titulo: str
    descricao: str
    acao_texto: Optional[str] = None


def obter_estado_vazio_watchlist(
    modo: str, tem_busca: bool, total_animes: int
) -> EstadoVazioWatchlistVM:
    """Define texto orientativo e CTA opcional para o estado vazio da Watchlist."""
    if tem_busca:
        return EstadoVazioWatchlistVM(
            titulo="Nenhum resultado para a busca",
            descricao="Tente outro título ou limpe o campo de filtro para ver todos os itens.",
        )
    if modo == "em_andamento":
        return EstadoVazioWatchlistVM(
            titulo="Nenhum episódio pronto para assistir",
            descricao=(
                "Assim que novos episódios forem baixados e preparados, "
                "eles aparecerão automaticamente aqui."
            ),
        )
    if modo == "downloads":
        return EstadoVazioWatchlistVM(
            titulo="Nenhum download em andamento",
            descricao="Não há buscas, downloads ou traduções em execução neste momento.",
        )
    if total_animes == 0:
        return EstadoVazioWatchlistVM(
            titulo="Sua Watchlist está vazia",
            descricao="Escolha seus animes favoritos na Grade Semanal para começar a acompanhar automaticamente.",
            acao_texto="Explorar Grade da Temporada",
        )
    return EstadoVazioWatchlistVM(
        titulo="Nenhum anime encontrado nesta visão",
        descricao="Ajuste os filtros ou acompanhe novos títulos pela Grade Semanal.",
    )


@dataclass(frozen=True, slots=True)
class WatchlistBlocoPlano:
    """Item planejado de exibicao de um anime seguido na Watchlist."""

    anime: TrackedAnimeDTO
    episodios: tuple[EpisodeViewDTO, ...]
    total_filtrados: int
    mostrar_expandir: bool
    expandido: bool
    recolhido: bool = False


def compactar_episodios_watchlist(eps: tuple[EpisodeViewDTO, ...]) -> tuple[EpisodeViewDTO, ...]:
    """Seleciona ultimo assistido, ativos e proximo aguardando quando lista longa esta recolhida."""
    ultimo_assistido = next(
        (e for e in reversed(eps) if str(e.status).upper() in ESTADOS_UI_ASSISTIDO or e.is_watched),
        None,
    )
    proximo_aguardando = next(
        (e for e in eps if str(e.status).upper() in ESTADOS_UI_AGUARDANDO and not e.is_watched),
        None,
    )
    ativos_ids = {
        e.episode_id
        for e in eps
        if (str(e.status).upper() not in ESTADOS_UI_AGUARDANDO and str(e.status).upper() not in ESTADOS_UI_ASSISTIDO)
        or (e.playback_position_ms > 0 and not e.is_watched)
    }
    if ultimo_assistido is not None:
        ativos_ids.add(ultimo_assistido.episode_id)
    if proximo_aguardando is not None:
        ativos_ids.add(proximo_aguardando.episode_id)
    selecionados = tuple(e for e in eps if e.episode_id in ativos_ids)
    return selecionados or eps[:4]


def filtrar_episodios_watchlist(
    anime: TrackedAnimeDTO, modo_filtro: str, termo_busca: str
) -> tuple[EpisodeViewDTO, ...]:
    """Filtra episodios de um anime pelo modo de visualizacao e termo de pesquisa."""
    termo = termo_busca.strip().lower()
    titulo_bate = bool(termo and termo in anime.canonical_title.lower())
    selecionados: list[EpisodeViewDTO] = []
    for ep in anime.episodes:
        if termo and not titulo_bate and termo not in ep.title.lower():
            continue
        st = str(ep.status).upper()
        if modo_filtro == "em_andamento":
            if st not in ESTADOS_UI_EM_ANDAMENTO and not (ep.playback_position_ms > 0 and not ep.is_watched):
                continue
        elif modo_filtro == "downloads" and st not in ESTADOS_UI_PIPELINE_ATIVO:
            continue
        selecionados.append(ep)
    return tuple(selecionados)


def selecionar_episodios_exibicao_watchlist(
    anime: TrackedAnimeDTO,
    modo_filtro: str,
    termo_busca: str,
    animes_expandidos: AbstractSet[int],
    animes_recolhidos: AbstractSet[int] = frozenset(),
) -> tuple[tuple[EpisodeViewDTO, ...], int, bool, bool, bool]:
    """Determina episodios exibidos, total filtrado e flags de expansao/recolhimento do bloco."""
    eps = filtrar_episodios_watchlist(anime, modo_filtro, termo_busca)
    total_filtrados = len(eps)
    recolhido = anime.anilist_id in animes_recolhidos
    if recolhido:
        return (), total_filtrados, False, False, True
    mostrar_exp = modo_filtro == "todos" and not termo_busca.strip() and total_filtrados > 4
    expandido = anime.anilist_id in animes_expandidos
    if mostrar_exp and not expandido:
        eps = compactar_episodios_watchlist(eps)
    return eps, total_filtrados, mostrar_exp, expandido, False


def montar_plano_watchlist(
    animes: Sequence[TrackedAnimeDTO],
    modo_filtro: str,
    termo_busca: str,
    animes_expandidos: AbstractSet[int],
    animes_recolhidos: AbstractSet[int] = frozenset(),
    ordenacao: str = "padrao",
) -> tuple[list[WatchlistBlocoPlano], str]:
    """Gera o plano completo de blocos visiveis e texto de contagem da Watchlist."""
    termo = termo_busca.strip().lower()
    plano: list[WatchlistBlocoPlano] = []
    for anime in ordenar_animes_watchlist(animes, ordenacao):
        eps, total_filtrados, mostrar_exp, expandido, recolhido = selecionar_episodios_exibicao_watchlist(
            anime, modo_filtro, termo, animes_expandidos, animes_recolhidos=animes_recolhidos
        )
        if modo_filtro != "todos" and total_filtrados == 0:
            continue
        if termo and termo not in anime.canonical_title.lower() and total_filtrados == 0:
            continue
        plano.append(WatchlistBlocoPlano(anime, eps, total_filtrados, mostrar_exp, expandido, recolhido))
    visiveis = len(plano)
    texto_contagem = f"{visiveis} {'anime' if visiveis == 1 else 'animes'}"
    return plano, texto_contagem


def episodio_mudou_criterio_filtro(
    ep_antigo: Optional[EpisodeViewDTO], ep_novo: EpisodeViewDTO
) -> bool:
    """Indica se a mudanca no episodio altera sua elegibilidade nos filtros da Watchlist."""
    return (
        ep_antigo is None
        or ep_antigo.status != ep_novo.status
        or ep_antigo.is_watched != ep_novo.is_watched
        or (ep_antigo.playback_position_ms > 0) != (ep_novo.playback_position_ms > 0)
    )


def atualizar_episodio_em_animes(
    animes: list[TrackedAnimeDTO], episode: EpisodeViewDTO
) -> Optional[EpisodeViewDTO]:
    """Substitui in-place o DTO de episodio correspondente e atualiza o espaco da obra."""
    for idx_anime, anime in enumerate(animes):
        for ep in anime.episodes:
            if ep.episode_id == episode.episode_id:
                novos_eps = tuple(
                    episode if item.episode_id == episode.episode_id else item
                    for item in anime.episodes
                )
                if episode.anime_disk_usage_bytes is not None:
                    novo_disk = max(0, int(episode.anime_disk_usage_bytes))
                elif episode.file_size_bytes != ep.file_size_bytes:
                    novo_disk = max(0, anime.disk_usage_bytes - ep.file_size_bytes + episode.file_size_bytes)
                else:
                    novo_disk = anime.disk_usage_bytes

                if episode.anime_watched_disk_usage_bytes is not None:
                    novo_watched = max(0, int(episode.anime_watched_disk_usage_bytes))
                else:
                    antigo_w = ep.file_size_bytes if ep.is_watched else 0
                    novo_w = episode.file_size_bytes if episode.is_watched else 0
                    novo_watched = max(0, anime.watched_disk_usage_bytes - antigo_w + novo_w)

                animes[idx_anime] = replace(
                    anime,
                    episodes=novos_eps,
                    disk_usage_bytes=novo_disk,
                    watched_disk_usage_bytes=novo_watched,
                )
                return ep
    return None
