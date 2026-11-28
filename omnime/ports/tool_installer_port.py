"""Porta abstrata para instalacao e download de utilitarios sidecar externos."""
from __future__ import annotations

from typing import Callable, Optional, Protocol, runtime_checkable


@runtime_checkable
class ToolInstallerPort(Protocol):
    """Contrato formal para provisionamento de executaveis externos na pasta bin/."""

    WINGET_ID_MPCHC: str
    WINGET_ID_QBITTORRENT: str

    def baixar_tradutor(
        self,
        ao_progredir: Optional[Callable[[float, str], None]] = None,
        cancelado: Optional[Callable[[], bool]] = None,
    ) -> str: ...

    def baixar_mpchc_portatil(
        self,
        ao_progredir: Optional[Callable[[float, str], None]] = None,
        cancelado: Optional[Callable[[], bool]] = None,
    ) -> str: ...

    def instalar_via_winget(self, pacote_id: str) -> bool: ...
