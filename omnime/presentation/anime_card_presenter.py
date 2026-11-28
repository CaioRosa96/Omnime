"""Presenter puro (Zero-GUI) de cards de anime da Grade Semanal."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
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
    sinopse_completa: str = ""
    sinopse_truncada: bool = False
    sinopse_traduzida: bool = False
    estudio_texto: str = ""
    horario_texto: str = ""
    exibe_hoje: bool = False
    badge_acompanhando: Optional[str] = None


def apresentar_card_anime(
    dto: AnimeSeasonCardDTO,
    paleta: Optional[Mapping[str, str | int]] = None,
    modo_dev: bool = False,
    dia_atual_idx: Optional[int] = None,
) -> AnimeCardVM:
    """Projeta AnimeSeasonCardDTO e paleta ativa em AnimeCardVM deterministico."""
    cores = paleta if paleta is not None else TEMAS["escuro"]
    estudio = dto.studio or "Estúdio indefinido"
    dia_hoje = datetime.now().weekday() if dia_atual_idx is None else int(dia_atual_idx)
    if 0 <= dto.weekday_index < 7:
        dia = DIAS_SEMANA_ABREV[dto.weekday_index]
        exibe_hoje = dto.weekday_index == dia_hoje
        horario_texto = f"Hoje • {dto.airing_time_local}" if exibe_hoje else f"{dia} • {dto.airing_time_local}"
        meta = f"{estudio}  |  Exibição: {dia} {dto.airing_time_local}"
    else:
        exibe_hoje = False
        horario_texto = "Encerrado"
        meta = f"{estudio}  |  Exibição: Encerrado"

    texto_pt = (dto.synopsis_pt or "").strip()
    texto_orig = (dto.synopsis_short or "").strip()
    texto_base = texto_pt or texto_orig
    sinopse_completa = texto_base or "Sem sinopse disponível."
    truncada = len(texto_base) > 105
    sinopse_resumida = (texto_base[:102].rstrip() + "...") if truncada else sinopse_completa

    if dto.is_delayed:
        badge_txt, (badge_bg, badge_fg) = "Atrasado", obter_cores_badge("ERRO", cores)
    elif dto.next_episode_number is not None:
        total = f" / {dto.total_episodes}" if dto.total_episodes else ""
        badge_txt = f"Próx.: Ep. {dto.next_episode_number:02d}{total}"
        badge_bg, badge_fg = obter_cores_badge("AGUARDANDO", cores)
    else:
        badge_txt, (badge_bg, badge_fg) = "Temporada encerrada", obter_cores_badge("ASSISTIDO", cores)

    return AnimeCardVM(
        anilist_id=dto.anilist_id,
        titulo=dto.canonical_title,
        meta_texto=meta,
        sinopse_texto=sinopse_resumida,
        badge_texto=badge_txt,
        badge_bg=badge_bg,
        badge_txt=badge_fg,
        acao_texto="Editar Perfil" if dto.is_tracked else "Acompanhar",
        is_tracked=bool(dto.is_tracked),
        dev_id_texto=f"AniList ID: {dto.anilist_id}" if modo_dev else None,
        sinopse_completa=sinopse_completa,
        sinopse_truncada=truncada,
        sinopse_traduzida=bool(texto_pt),
        estudio_texto=estudio,
        horario_texto=horario_texto,
        exibe_hoje=exibe_hoje,
        badge_acompanhando="Acompanhando" if dto.is_tracked else None,
    )
