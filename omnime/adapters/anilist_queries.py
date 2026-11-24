"""Queries GraphQL e funcoes puras de normalizacao de payloads do AniList."""
from __future__ import annotations

import re
from typing import Any, Optional

QUERY_TEMPORADA = """query ($season: MediaSeason, $year: Int, $page: Int = 1) {
  Page(page: $page, perPage: 50) {
    pageInfo { hasNextPage }
    media(season: $season, seasonYear: $year, type: ANIME, format_in: [TV, TV_SHORT, ONA], sort: [POPULARITY_DESC]) {
      id idMal episodes status synonyms description(asHtml: false)
      title { romaji english native } coverImage { large medium }
      studios(isMain: true) { nodes { name } }
      nextAiringEpisode { episode airingAt }
      airingSchedule(notYetAired: false, page: 1, perPage: 50) { nodes { episode airingAt } }
    }
  }
}"""

QUERY_BUSCA = """query ($search: String, $page: Int = 1) {
  Page(page: $page, perPage: 20) {
    pageInfo { hasNextPage }
    media(search: $search, type: ANIME, sort: [SEARCH_MATCH, POPULARITY_DESC]) {
      id idMal episodes status synonyms description(asHtml: false)
      title { romaji english native } coverImage { large medium }
      studios(isMain: true) { nodes { name } }
      nextAiringEpisode { episode airingAt }
      airingSchedule(notYetAired: false, page: 1, perPage: 50) { nodes { episode airingAt } }
    }
  }
}"""

QUERY_DETALHES = (
    "query ($id: Int) { Media(id: $id, type: ANIME) "
    "{ id idMal format synonyms title { romaji english native } } }"
)

QUERY_PERSONAGENS = (
    "query ($id: Int) { Media(id: $id, type: ANIME) "
    "{ characters(page: 1, perPage: 50, sort: [ROLE, RELEVANCE, ID]) { nodes { name { first last full } } } } }"
)

QUERY_CALENDARIO_OBRA = """query ($id: Int) {
  Media(id: $id, type: ANIME) {
    id episodes status
    nextAiringEpisode { episode airingAt }
    airingSchedule(notYetAired: false, page: 1, perPage: 50) { nodes { episode airingAt } }
  }
}"""


def titulo_canonico(title_dict: dict[str, Any], aid: int) -> str:
    """Seleciona o melhor titulo canonico disponivel para a obra."""
    return title_dict.get("romaji") or title_dict.get("english") or title_dict.get("native") or f"AniList {aid}"


def limpar_html(texto: Optional[str]) -> str:
    """Remove marcacoes HTML da sinopse preservando espacos simples."""
    if not texto:
        return ""
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", texto)).strip()


def extrair_aliases(title_dict: dict[str, Any], synonyms: list[str] | None) -> tuple[str, ...]:
    """Extrai e deduplica titulos alternativos e sinonimos oficiais da obra."""
    vistos: set[str] = set()
    resultado: list[str] = []
    for item in [title_dict.get("romaji"), title_dict.get("english"), title_dict.get("native"), *(synonyms or [])]:
        if isinstance(item, str):
            limpo = item.strip()
            if limpo and limpo not in vistos:
                vistos.add(limpo)
                resultado.append(limpo)
    return tuple(resultado)
