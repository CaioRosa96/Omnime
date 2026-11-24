"""Presenter puro (Zero-GUI) de cards de anime da Grade Semanal."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Optional

from ..domain.formatadores import DIAS_SEMANA_ABREV
from .contracts import AnimeSeasonCardDTO
from .theme_tokens import TEMAS, obter_cores_badge


@dataclass(frozen=True, slots=True)
class AnimeCardVM:
    """ViewModel imutavel para renderizacao de CardAnimeTemporada."""

    anilist_id: int
    titulo: str
    meta_texto: str
    sinopse_texto: str
    badge_texto: str
    badge_bg: str
    badge_txt: str
    acao_texto: str
    is_tracked: bool
    dev_id_texto: Optional[str]


def apresentar_card_anime(
    dto: AnimeSeasonCardDTO,
    paleta: Optional[Mapping[str, str | int]] = None,
    modo_dev: bool = False,
) -> AnimeCardVM:
    """Projeta AnimeSeasonCardDTO e paleta ativa em AnimeCardVM deterministico."""
    cores = paleta if paleta is not None else TEMAS["escuro"]
    dia = DIAS_SEMANA_ABREV[dto.weekday_index] if 0 <= dto.weekday_index < 7 else "--"
    estudio = dto.studio or "Estudio indefinido"
    meta = f"{estudio}  |  Exibicao: {dia} {dto.airing_time_local}"

    sinopse = (dto.synopsis_short or "").strip()
    if len(sinopse) > 105:
        sinopse = sinopse[:102].rstrip() + "..."
    sinopse_texto = sinopse or "Sem sinopse disponivel."

    if dto.is_delayed:
        badge_txt, (badge_bg, badge_fg) = "Atrasado", obter_cores_badge("ERRO", cores)
    elif dto.next_episode_number is not None:
        total = f" / {dto.total_episodes}" if dto.total_episodes else ""
        badge_txt = f"Prox.: Ep. {dto.next_episode_number:02d}{total}"
        badge_bg, badge_fg = obter_cores_badge("AGUARDANDO", cores)
    else:
        badge_txt, (badge_bg, badge_fg) = "Temporada encerrada", obter_cores_badge("ASSISTIDO", cores)

    return AnimeCardVM(
        anilist_id=dto.anilist_id,
        titulo=dto.canonical_title,
        meta_texto=meta,
        sinopse_texto=sinopse_texto,
        badge_texto=badge_txt,
        badge_bg=badge_bg,
        badge_txt=badge_fg,
        acao_texto="Editar Perfil" if dto.is_tracked else "Acompanhar",
        is_tracked=bool(dto.is_tracked),
        dev_id_texto=f"AniList ID: {dto.anilist_id}" if modo_dev else None,
    )
