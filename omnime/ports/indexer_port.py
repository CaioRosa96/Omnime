"""Porta abstrata para provedores de busca e indexacao de torrents/releases."""
from __future__ import annotations

from typing import Protocol, runtime_checkable

from ..domain.models import ReleaseCandidate


@runtime_checkable
class IndexerPort(Protocol):
    """Contrato formal para busca de releases via RSS ou API (Nyaa / Prowlarr)."""

    def obter_ultimos_lancamentos(self, limit: int = 75) -> list[ReleaseCandidate]: ...

    def buscar_por_termo(self, termo: str, limit: int = 50) -> list[ReleaseCandidate]: ...
