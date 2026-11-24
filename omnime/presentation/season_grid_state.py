"""Logica pura de filtragem e paginacao da Grade Semanal (Zero-GUI)."""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from typing import Optional, Sequence

from .contracts import AnimeSeasonCardDTO

OPCOES_DIA_SEMANA: tuple[str, ...] = ("Seg", "Ter", "Qua", "Qui", "Sex", "Sab", "Dom", "Todos")
MAPA_DIA_INDICE: dict[str, int] = {
    "Seg": 0, "Ter": 1, "Qua": 2, "Qui": 3, "Sex": 4, "Sab": 5, "Dom": 6,
}


def dia_atual_padrao(referencia: Optional[datetime] = None) -> str:
    """Retorna o rotulo de dia da semana correspondente a data de referencia."""
    dt = referencia or datetime.now()
    return OPCOES_DIA_SEMANA[dt.weekday()]


def filtrar_animes_grade(
    animes: Sequence[AnimeSeasonCardDTO], dia_label: str, termo_busca: str
) -> list[AnimeSeasonCardDTO]:
    """Filtra os cards da temporada por dia da semana e termo textual."""
    dia_idx = MAPA_DIA_INDICE.get(dia_label)
    termo = termo_busca.strip().lower()
    resultado: list[AnimeSeasonCardDTO] = []
    for item in animes:
        if dia_idx is not None and item.weekday_index != dia_idx:
            continue
        if termo:
            alvo = f"{item.canonical_title} {item.subtitle_romaji or ''}".lower()
            if termo not in alvo:
                continue
        resultado.append(item)
    return resultado


def formatar_contagem_grade(exibidos: int, total: int) -> tuple[str, Optional[str]]:
    """Formata o texto de contagem do cabecalho e o rotulo opcional de paginacao."""
    sufixo = "anime" if total == 1 else "animes"
    if exibidos < total:
        restantes = total - exibidos
        plural = "restante" if restantes == 1 else "restantes"
        return (
            f"Exibindo {exibidos} de {total} {sufixo}",
            f"Carregar mais ({restantes} {plural})",
        )
    return f"{total} {sufixo}", None


def atualizar_capa_em_lista_grade(
    cards: list[AnimeSeasonCardDTO], anilist_id: int, image_path: str
) -> bool:
    """Atualiza o campo cover_local_path in-place na lista de cards correspondente."""
    for idx, item in enumerate(cards):
        if item.anilist_id == anilist_id:
            cards[idx] = replace(item, cover_local_path=image_path)
            return True
    return False
