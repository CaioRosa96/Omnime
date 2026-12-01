"""Porta abstrata para traducao de sinopses de catalogo."""
from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class SynopsisTranslatorPort(Protocol):
    """Contrato para adaptadores de traducao de texto de sinopses."""

    def traduzir_texto(self, texto: str, idioma_destino: str = "pt") -> str | None: ...

    def esta_disponivel(self) -> bool: ...

    def fechar(self) -> None: ...
