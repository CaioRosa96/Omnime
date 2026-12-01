"""Porta abstrata para armazenamento local do catalogo sazonal."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Protocol, runtime_checkable

from ..domain.models import SeasonCatalogEntry


@runtime_checkable
class SeasonCachePort(Protocol):
    """Contrato para cache em memoria e disco de entradas do catalogo por temporada."""

    def definir_capas_dir(self, capas_dir: str) -> None: ...

    def obter(self, anilist_id: int) -> SeasonCatalogEntry | None: ...

    def registrar(self, itens: Sequence[SeasonCatalogEntry | Mapping[str, Any]]) -> None: ...

    def salvar(
        self,
        itens: Sequence[SeasonCatalogEntry],
        season: str | None = None,
        year: int | None = None,
    ) -> None: ...

    def carregar(
        self,
        ids_seguidos: set[int],
        season: str | None = None,
        year: int | None = None,
    ) -> list[SeasonCatalogEntry]: ...

    def limpar_disco(self) -> dict[str, int]: ...
