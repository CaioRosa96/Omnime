"""Porta abstrata para cache local de sinopses traduzidas."""
from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class SynopsisCachePort(Protocol):
    """Contrato para persistencia e consulta de traducoes de sinopses."""

    def definir_capas_dir(self, capas_dir: str) -> None: ...

    def obter(self, anilist_id: int, texto_original: str) -> str | None: ...

    def salvar(self, anilist_id: int, texto_original: str, texto_pt: str) -> None: ...

    def limpar_disco(self) -> int: ...
