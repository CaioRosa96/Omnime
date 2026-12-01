"""Porta abstrata para o pos-processamento de legendas (TradutorLegendas26)."""
from __future__ import annotations

from typing import Protocol, runtime_checkable

from ..domain.models import PostProcessRequest, PostProcessResult


@runtime_checkable
class PostProcessorPort(Protocol):
    """Contrato formal para inspecao e traducao de legendas sob demanda."""

    def esta_disponivel(self) -> bool: ...

    def processar_episodio(self, req: PostProcessRequest) -> PostProcessResult: ...
