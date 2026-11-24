"""Porta abstrata para armazenamento local e processamento de imagens de capa."""
from __future__ import annotations

from typing import Optional, Protocol, runtime_checkable


@runtime_checkable
class CoverCachePort(Protocol):
    """Contrato para cache em disco e gravacao atomica de capas de obras."""

    @property
    def capas_dir(self) -> str: ...

    def obter_caminho_capa(self, anilist_id: int) -> Optional[str]: ...

    def armazenar_capa(self, anilist_id: int, conteudo_bytes: bytes) -> Optional[str]: ...
