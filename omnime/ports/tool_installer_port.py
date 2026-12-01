"""Porta abstrata para instalacao e download de utilitarios sidecar externos."""
from __future__ import annotations

from collections.abc import Callable
from typing import Protocol, runtime_checkable


@runtime_checkable
class ToolInstallerPort(Protocol):
    """Contrato formal para provisionamento de executaveis externos na pasta bin/."""

    WINGET_ID_MPCHC: str
    WINGET_ID_QBITTORRENT: str
    WINGET_ID_MKVTOOLNIX: str

    def baixar_tradutor(
        self,
        ao_progredir: Callable[[float, str], None] | None = None,
        cancelado: Callable[[], bool] | None = None,
    ) -> str: ...

    def baixar_mpchc_portatil(
        self,
        ao_progredir: Callable[[float, str], None] | None = None,
        cancelado: Callable[[], bool] | None = None,
    ) -> str: ...

    def instalar_via_winget(self, pacote_id: str) -> bool: ...

    def configurar_webserver_mpchc_sistema(self) -> bool: ...
