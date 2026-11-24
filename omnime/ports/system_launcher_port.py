"""Porta abstrata para abertura de pastas e URLs externas no sistema operacional."""
from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class SystemLauncherPort(Protocol):
    """Contrato para acionar o explorador de arquivos e navegador padrao."""

    def abrir_pasta(self, pasta: str) -> bool: ...

    def abrir_url(self, url: str) -> bool: ...
