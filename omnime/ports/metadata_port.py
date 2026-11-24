"""Porta abstrata para provedores de metadados de midia e calendarios."""
from __future__ import annotations

from typing import Any, Optional, Protocol, runtime_checkable
from ..domain.models import MediaIdentity, SeasonCatalogEntry


@runtime_checkable
class MetadataPort(Protocol):
    """Contrato formal para consulta e enriquecimento de metadados (AniList / AnimeSchedule / TMDB)."""

    def buscar_temporada(
        self,
        season: Optional[str] = None,
        year: Optional[int] = None,
    ) -> list[SeasonCatalogEntry]: ...

    def buscar_animes_por_texto(
        self,
        query: str,
        page: int = 1,
    ) -> list[SeasonCatalogEntry]: ...

    def obter_detalhes_obra(self, external_id: int | str) -> Optional[MediaIdentity]: ...

    def obter_calendario_obra(self, external_id: int | str) -> Optional[dict[str, Any]]: ...

    def buscar_personagens(self, external_id: int | str) -> list[str]: ...

    def baixar_capa(self, anilist_id: int, cover_url: Optional[str]) -> Optional[str]: ...

    def fechar(self) -> None: ...
