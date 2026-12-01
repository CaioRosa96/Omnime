"""Porta abstrata para player local e rastreamento de reproducao (MPC-HC)."""
from __future__ import annotations

from typing import Protocol, runtime_checkable

from ..domain.models import PlayerSessionStatus


@runtime_checkable
class PlayerPort(Protocol):
    """Contrato formal para disparo de video e controle de progresso assistido."""

    def esta_disponivel(self) -> bool: ...

    def reproduzir(self, file_path: str, start_ms: int = 0) -> bool: ...

    def obter_status_reproducao(self) -> PlayerSessionStatus: ...

    def parar(self) -> None: ...
