"""Adaptador de metadados e calendario de animes via AniList GraphQL."""
from __future__ import annotations

from datetime import datetime, timezone
import os
import threading
import time
from typing import Any, Optional

import requests
from requests.adapters import HTTPAdapter

from ..domain.enums import MediaType
from ..domain.formatadores import obter_estacao_e_ano_atuais
from ..domain.models import MediaIdentity, SeasonCatalogEntry
from ..infra.paths import obter_capas_dir_padrao
from ..logger import app_logger
from ..ports.cover_cache_port import CoverCachePort
from ..ports.metadata_port import MetadataPort
from .anilist_queries import (
    QUERY_BUSCA as _QUERY_BUSCA,
    QUERY_CALENDARIO_OBRA as _QUERY_CALENDARIO_OBRA,
    QUERY_DETALHES as _QUERY_DETALHES,
    QUERY_PERSONAGENS as _QUERY_PERSONAGENS,
    QUERY_TEMPORADA as _QUERY_TEMPORADA,
    extrair_aliases as _extrair_aliases,
    limpar_html as _limpar_html,
    titulo_canonico as _titulo_canonico,
)
from .cover_cache_adapter import CoverCacheAdapter


def _inferir_estacao_e_ano() -> tuple[str, int]:
    return obter_estacao_e_ano_atuais(uppercase=True)


class AniListAdapter(MetadataPort):
    """Cliente GraphQL do AniList com retry exponencial e cache local de capas."""

    def __init__(
        self,
        api_url: Optional[str] = None,
        capas_dir: Optional[str] = None,
        cover_cache: Optional[CoverCachePort] = None,
        timeout: float = 12.0,
        max_retries: int = 3,
    ) -> None:
        self._api_url = api_url or os.environ.get("ANILIST_API_URL", "https://graphql.anilist.co")
        self._cover_cache: CoverCachePort = cover_cache or CoverCacheAdapter(
            capas_dir or obter_capas_dir_padrao()
        )
        self._timeout = timeout
        self._max_retries = max(1, max_retries)
        self._thread_local = threading.local()
        self._sessoes_lock = threading.Lock()
        self._sessoes: list[requests.Session] = []

    def _obter_sessao(self) -> requests.Session:
        sessao = getattr(self._thread_local, "session", None)
        if sessao is None:
            sessao = requests.Session()
            adaptador = HTTPAdapter(pool_connections=8, pool_maxsize=8)
            sessao.mount("https://", adaptador)
            sessao.mount("http://", adaptador)
            self._thread_local.session = sessao
            with self._sessoes_lock:
                self._sessoes.append(sessao)
        return sessao

    def fechar(self) -> None:
        """Fecha as sessoes HTTP persistentes criadas pelas threads do adaptador."""
        with self._sessoes_lock:
            sessoes = list(self._sessoes)
            self._sessoes.clear()
        self._thread_local.session = None
        for sessao in sessoes:
            try:
                sessao.close()
            except Exception:
                pass

    def _executar_graphql(self, query: str, variables: dict[str, Any]) -> dict[str, Any]:
        sessao = self._obter_sessao()
        for tentativa in range(self._max_retries):
            try:
                resp = sessao.post(
                    self._api_url,
                    json={"query": query, "variables": variables},
                    timeout=self._timeout,
                )
                if resp.status_code in (400, 401, 403, 404):
                    return {}
                if resp.status_code == 429 or resp.status_code >= 500:
                    raise requests.HTTPError(f"HTTP {resp.status_code}", response=resp)
                resp.raise_for_status()
                payload = resp.json()
                return payload.get("data") or {}
            except requests.RequestException as exc:
                if tentativa + 1 >= self._max_retries:
                    app_logger.warning("[ANILIST] Falha na consulta GraphQL: %s", exc, exc_info=True)
                    return {}
                time.sleep(0.5 * (2 ** tentativa))
        return {}

    def buscar_temporada(
        self,
        season: Optional[str] = None,
        year: Optional[int] = None,
    ) -> list[SeasonCatalogEntry]:
        """Consulta os animes em exibicao da temporada com paginacao e converte horarios."""
        estacao_def, ano_def = _inferir_estacao_e_ano()
        estacao = (season or estacao_def).upper()
        ano = year or ano_def
        pagina = 1
        todos_itens: list[SeasonCatalogEntry] = []

        while True:
            vars_req: dict[str, Any] = {"season": estacao, "year": ano}
            if pagina > 1:
                vars_req["page"] = pagina
            data = self._executar_graphql(_QUERY_TEMPORADA, vars_req)
            page_data = data.get("Page", {})
            itens = page_data.get("media", [])
            for m in itens:
                if isinstance(m, dict):
                    todos_itens.append(self._converter_item_temporada(m))
            has_next = bool(page_data.get("pageInfo", {}).get("hasNextPage", False))
            if not has_next or not itens:
                break
            pagina += 1
            if pagina > 10:
                break
        return todos_itens

    def buscar_animes_por_texto(self, query: str, page: int = 1) -> list[SeasonCatalogEntry]:
        """Busca animes pelo titulo em qualquer epoca (temporada, concluidos, classicos)."""
        termo = (query or "").strip()
        if not termo:
            return []
        data = self._executar_graphql(_QUERY_BUSCA, {"search": termo, "page": max(1, int(page))})
        itens = data.get("Page", {}).get("media", [])
        return [self._converter_item_temporada(m) for m in itens if isinstance(m, dict)]

    def _converter_item_temporada(self, media: dict[str, Any]) -> SeasonCatalogEntry:
        anilist_id = int(media["id"])
        title = media.get("title") or {}
        canonical = _titulo_canonico(title, anilist_id)
        studios = (media.get("studios") or {}).get("nodes") or []
        cover_info = media.get("coverImage") or {}
        caminho_local = self._cover_cache.obter_caminho_capa(anilist_id)
        prox = media.get("nextAiringEpisode") or {}
        airing_ts = prox.get("airingAt")
        nodes_sched = tuple((media.get("airingSchedule") or {}).get("nodes") or ())
        if not isinstance(airing_ts, (int, float)):
            for node in reversed(nodes_sched):
                if isinstance(node, dict) and isinstance(node.get("airingAt"), (int, float)):
                    airing_ts = node["airingAt"]
                    break
        weekday_idx, hora_local, next_utc = -1, "--:--", None
        if isinstance(airing_ts, (int, float)):
            dt_utc = datetime.fromtimestamp(airing_ts, tz=timezone.utc)
            dt_local = dt_utc.astimezone()
            weekday_idx, hora_local = dt_local.weekday(), dt_local.strftime("%H:%M")
            if isinstance(prox.get("airingAt"), (int, float)):
                next_utc = dt_utc.isoformat()

        return SeasonCatalogEntry(
            anilist_id=anilist_id,
            mal_id=media.get("idMal"),
            canonical_title=canonical,
            subtitle_romaji=title.get("english") if title.get("romaji") else None,
            english_title=title.get("english"),
            aliases=_extrair_aliases(title, media.get("synonyms")),
            studio=studios[0].get("name") if studios else None,
            episodes=media.get("episodes"),
            status=media.get("status"),
            synopsis_short=_limpar_html(media.get("description")),
            cover_url=cover_info.get("large") or cover_info.get("medium"),
            cover_local_path=caminho_local,
            next_episode_number=prox.get("episode"),
            next_airing_at_utc=next_utc,
            weekday_index=weekday_idx,
            airing_time_local=hora_local,
            airing_schedule=nodes_sched,
        )

    def obter_detalhes_obra(self, external_id: int | str) -> Optional[MediaIdentity]:
        """Retorna MediaIdentity imutavel de uma obra consultada pelo ID AniList."""
        try:
            aid = int(external_id)
        except (TypeError, ValueError):
            return None
        media = self._executar_graphql(_QUERY_DETALHES, {"id": aid}).get("Media")
        if not isinstance(media, dict):
            return None
        title = media.get("title") or {}
        ext_ids: dict[str, int | str] = {"anilist": aid}
        if media.get("idMal") is not None:
            ext_ids["mal"] = int(media["idMal"])
        mtype = MediaType.ANIME_MOVIE if media.get("format") == "MOVIE" else MediaType.ANIME_TV
        return MediaIdentity(
            media_id=f"anilist:{aid}", canonical_title=_titulo_canonico(title, aid),
            media_type=mtype, external_ids=ext_ids,
            aliases=_extrair_aliases(title, media.get("synonyms")),
        )

    def obter_calendario_obra(self, external_id: int | str) -> Optional[dict[str, Any]]:
        """Consulta total de episodios, status e calendario atualizado de uma obra pelo ID."""
        try:
            aid = int(external_id)
        except (TypeError, ValueError):
            return None
        media = self._executar_graphql(_QUERY_CALENDARIO_OBRA, {"id": aid}).get("Media")
        if not isinstance(media, dict):
            return None
        prox = media.get("nextAiringEpisode") or {}
        airing_ts = prox.get("airingAt")
        next_utc = (
            datetime.fromtimestamp(airing_ts, tz=timezone.utc).isoformat()
            if isinstance(airing_ts, (int, float))
            else None
        )
        return {
            "anilist_id": aid,
            "episodes": media.get("episodes"),
            "status": media.get("status"),
            "next_episode_number": prox.get("episode"),
            "next_airing_at_utc": next_utc,
            "airing_schedule": (media.get("airingSchedule") or {}).get("nodes") or [],
        }

    def buscar_personagens(self, external_id: int | str) -> list[str]:
        """Retorna nomes unicos dos personagens ordenados por tamanho decrescente."""
        try:
            aid = int(external_id)
        except (TypeError, ValueError):
            return []
        data = self._executar_graphql(_QUERY_PERSONAGENS, {"id": aid})
        nodes = ((data.get("Media") or {}).get("characters") or {}).get("nodes") or []
        nomes: set[str] = set()
        for node in nodes:
            name_obj = (node or {}).get("name") or {}
            for campo in ("full", "first", "last"):
                val = name_obj.get(campo)
                if isinstance(val, str) and val.strip():
                    nomes.add(val.strip())
        return sorted(nomes, key=len, reverse=True)

    def baixar_capa(self, anilist_id: int, cover_url: Optional[str]) -> Optional[str]:
        """Baixa a capa remota da obra e delega o armazenamento atomico ao CoverCachePort."""
        if not cover_url:
            return None
        existente = self._cover_cache.obter_caminho_capa(anilist_id)
        if existente:
            return existente
        try:
            resp = self._obter_sessao().get(cover_url, timeout=self._timeout)
            resp.raise_for_status()
            return self._cover_cache.armazenar_capa(anilist_id, resp.content)
        except Exception as exc:
            app_logger.warning("[ANILIST] Falha ao baixar capa %s: %s", cover_url, exc, exc_info=True)
            return None
