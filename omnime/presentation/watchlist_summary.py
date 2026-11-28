"""Calculos puros (Zero-GUI) de resumo de blocos recolhidos e ordenacao da Watchlist."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Sequence

from ..domain.formatadores import formatar_tamanho_bytes
from .contracts import EpisodeViewDTO, TrackedAnimeDTO
from .episode_card_presenter import ESTADOS_UI_EM_ANDAMENTO, formatar_numero_episodio

OPCOES_ORDENACAO_WATCHLIST: tuple[tuple[str, str], ...] = (
    ("padrao", "Padrão"),
    ("alfabetica", "A-Z"),
    ("recente", "Mais recente"),
    ("espaco", "Maior espaço"),
)

_ESTADOS_COM_ARQUIVO_PRONTO = frozenset({"PRONTO", "PRONTO_PARA_ASSISTIR", "EM_ANDAMENTO"})
_ROTULOS_MODO_CHIP: dict[str, str] = {
    "PADRAO": "Padrão",
    "ON_DEMAND": "Sob Demanda",
}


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
    assistidos_count: int = 0
    progresso_assistidos_ratio: float = 0.0
    tem_espaco_disco: bool = False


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
        texto_posicao = f"Próximo: {ep_label}"
        ep_continuar_id = pronto.episode_id
        btn_continuar_txt = f"Assistir {ep_label}"
    else:
        prox = next((ep for ep in eps if not ep.is_watched), None)
        if prox is not None:
            texto_posicao = f"Próximo: {formatar_numero_episodio(prox.episode_number)}"
        elif eps:
            texto_posicao = "Concluído"
        else:
            texto_posicao = "Sem episódios ativos"

    tem_espaco = int(anime.disk_usage_bytes) > 0
    texto_espaco = formatar_tamanho_bytes(anime.disk_usage_bytes)
    texto_resumo = (
        f"{texto_baixados}  |  {texto_posicao}  |  {texto_espaco}"
        if tem_espaco
        else f"{texto_baixados}  |  {texto_posicao}"
    )

    assistidos = sum(
        1 for ep in eps if ep.is_watched or str(ep.status).upper() == "ASSISTIDO"
    )
    progresso_ratio = min(1.0, float(assistidos) / float(total)) if total > 0 else 0.0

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
        assistidos_count=assistidos,
        progresso_assistidos_ratio=progresso_ratio,
        tem_espaco_disco=tem_espaco,
    )


def formatar_chips_perfil_watchlist(
    anime: TrackedAnimeDTO,
    total_filtrados: int,
    incluir_espaco: bool = False,
) -> tuple[tuple[str, str], ...]:
    """Gera lista enxuta de chips (texto, variante_qss) omitindo valores padrao."""
    p = anime.profile
    chips: list[tuple[str, str]] = []

    modo_up = str(p.modo_download or "PADRAO").upper()
    if modo_up == "FAIXA":
        fim_txt = str(p.faixa_fim) if p.faixa_fim is not None else "fim"
        chips.append((f"Faixa {p.faixa_inicio}–{fim_txt}", "chip_destaque"))
    else:
        chips.append((_ROTULOS_MODO_CHIP.get(modo_up, modo_up.title()), "chip_destaque"))

    if p.resolution:
        chips.append((p.resolution, "chip"))
    if p.codec and p.codec.strip().lower() != "qualquer":
        chips.append((p.codec, "chip"))
    if int(p.start_from_episode) > 1:
        chips.append((f"A partir do Ep. {p.start_from_episode}", "chip"))
    if total_filtrados > 0:
        chips.append((f"{total_filtrados} ep.", "chip"))
    if incluir_espaco and int(anime.disk_usage_bytes) > 0:
        chips.append((formatar_tamanho_bytes(anime.disk_usage_bytes), "chip"))
    return tuple(chips)


def formatar_tooltip_perfil(anime: TrackedAnimeDTO) -> str:
    """Consolida detalhes secundarios do perfil (grupos, legenda e aliases) em tooltip."""
    p = anime.profile
    grupos = ", ".join(p.preferred_groups) if p.preferred_groups else "Automático (todos)"
    linhas = [
        f"Grupos preferidos: {grupos}",
        f"Legenda alvo: {p.target_subtitle_lang}",
        f"Recaps (.5): {p.recap_policy}",
    ]
    if p.custom_aliases:
        linhas.append(f"Títulos alternativos: {', '.join(p.custom_aliases)}")
    return "\n".join(linhas)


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
