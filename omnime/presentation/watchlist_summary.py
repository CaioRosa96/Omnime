"""Calculos puros (Zero-GUI) de resumo de blocos recolhidos e ordenacao da Watchlist."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Sequence

from ..domain.formatadores import formatar_tamanho_bytes
from .contracts import EpisodeViewDTO, TrackedAnimeDTO
from .episode_card_presenter import ESTADOS_UI_EM_ANDAMENTO, formatar_numero_episodio

OPCOES_ORDENACAO_WATCHLIST: tuple[tuple[str, str], ...] = (
    ("padrao", "Padrao"),
    ("alfabetica", "A-Z"),
    ("recente", "Mais recente"),
    ("espaco", "Maior espaco"),
)

_ESTADOS_COM_ARQUIVO_PRONTO = frozenset({"PRONTO", "PRONTO_PARA_ASSISTIR", "EM_ANDAMENTO"})


@dataclass(frozen=True, slots=True)
class ResumoBlocoWatchlistVM:
    """ViewModel imutavel com metricas resumidas e acoes rapidas de um anime na Watchlist."""

    baixados_count: int
    total_episodios: int
    texto_baixados: str
    texto_posicao: str
    texto_espaco: str
    texto_resumo_completo: str
    episodio_continuar_id: Optional[str] = None
    botao_continuar_texto: Optional[str] = None
    assistidos_com_video_count: int = 0
    botao_limpar_assistidos_texto: Optional[str] = None


def _eh_episodio_baixado(ep: EpisodeViewDTO) -> bool:
    if ep.processed_file_path or ep.raw_file_path:
        return True
    return str(ep.status).upper() in _ESTADOS_COM_ARQUIVO_PRONTO


def calcular_resumo_bloco_watchlist(anime: TrackedAnimeDTO) -> ResumoBlocoWatchlistVM:
    """Calcula contagem de baixados, episodio atual/proximo, uso em disco e acao rapida."""
    eps = anime.episodes
    baixados = sum(1 for ep in eps if _eh_episodio_baixado(ep))
    total = anime.total_episodes if anime.total_episodes is not None and anime.total_episodes > 0 else len(eps)
    texto_baixados = f"{baixados}/{total} baixados"

    em_progresso = next(
        (
            ep
            for ep in eps
            if not ep.is_watched
            and (str(ep.status).upper() == "EM_ANDAMENTO" or ep.playback_position_ms > 0)
            and bool(ep.processed_file_path)
        ),
        None,
    )
    pronto = next(
        (
            ep
            for ep in eps
            if not ep.is_watched
            and str(ep.status).upper() in ESTADOS_UI_EM_ANDAMENTO
            and bool(ep.processed_file_path)
        ),
        None,
    )

    ep_continuar_id: Optional[str] = None
    btn_continuar_txt: Optional[str] = None
    if em_progresso is not None:
        pct = round(em_progresso.playback_ratio * 100)
        ep_label = formatar_numero_episodio(em_progresso.episode_number)
        texto_posicao = f"Atual: {ep_label} ({pct}%)"
        ep_continuar_id = em_progresso.episode_id
        btn_continuar_txt = f"Continuar {ep_label}"
    elif pronto is not None:
        ep_label = formatar_numero_episodio(pronto.episode_number)
        texto_posicao = f"Proximo: {ep_label}"
        ep_continuar_id = pronto.episode_id
        btn_continuar_txt = f"Assistir {ep_label}"
    else:
        prox = next((ep for ep in eps if not ep.is_watched), None)
        if prox is not None:
            texto_posicao = f"Proximo: {formatar_numero_episodio(prox.episode_number)}"
        elif eps:
            texto_posicao = "Concluido"
        else:
            texto_posicao = "Sem episodios ativos"

    texto_espaco = formatar_tamanho_bytes(anime.disk_usage_bytes)
    texto_resumo = f"{texto_baixados}  |  {texto_posicao}  |  {texto_espaco}"

    assistidos_com_video = sum(
        1 for ep in eps if ep.is_watched and bool(ep.processed_file_path)
    )
    btn_limpar: Optional[str] = None
    if assistidos_com_video > 0:
        if anime.watched_disk_usage_bytes > 0:
            btn_limpar = f"Limpar assistidos ({formatar_tamanho_bytes(anime.watched_disk_usage_bytes)})"
        else:
            btn_limpar = f"Limpar assistidos ({assistidos_com_video} ep.)"

    return ResumoBlocoWatchlistVM(
        baixados_count=baixados,
        total_episodios=total,
        texto_baixados=texto_baixados,
        texto_posicao=texto_posicao,
        texto_espaco=texto_espaco,
        texto_resumo_completo=texto_resumo,
        episodio_continuar_id=ep_continuar_id,
        botao_continuar_texto=btn_continuar_txt,
        assistidos_com_video_count=assistidos_com_video,
        botao_limpar_assistidos_texto=btn_limpar,
    )


def _chave_atividade_recente(anime: TrackedAnimeDTO) -> str:
    datas = [ep.airing_at_utc for ep in anime.episodes if ep.airing_at_utc]
    return max(datas) if datas else ""


def ordenar_animes_watchlist(
    animes: Sequence[TrackedAnimeDTO], criterio: str = "padrao"
) -> list[TrackedAnimeDTO]:
    """Ordena obras da Watchlist conforme criterio visual sem alterar a lista original."""
    lista = list(animes)
    if criterio == "alfabetica":
        return sorted(lista, key=lambda a: a.canonical_title.lower())
    if criterio == "recente":
        return sorted(
            lista,
            key=lambda a: (_chave_atividade_recente(a), a.anilist_id),
            reverse=True,
        )
    if criterio == "espaco":
        return sorted(
            lista,
            key=lambda a: (a.disk_usage_bytes, -a.anilist_id),
            reverse=True,
        )
    return lista
