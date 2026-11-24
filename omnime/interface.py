"""Shim de retrocompatibilidade para a janela principal em omnime.ui.ctk.app."""
from __future__ import annotations

from .presentation.geometria import calcular_geometria_janela_principal
from .ui.ctk.app import (
    _INTERVALO_FILA_ATIVO_MS,
    _INTERVALO_FILA_CONTINUACAO_MS,
    _INTERVALO_FILA_OCIOSO_MS,
    _MAX_CALLBACKS_POR_TICK,
    _ORCAMENTO_TICK_SEGUNDOS,
    _TICKS_VAZIOS_PARA_OCIOSO,
    InterfaceGrafica,
)

__all__ = [
    "InterfaceGrafica",
    "_INTERVALO_FILA_ATIVO_MS",
    "_INTERVALO_FILA_CONTINUACAO_MS",
    "_INTERVALO_FILA_OCIOSO_MS",
    "_MAX_CALLBACKS_POR_TICK",
    "_ORCAMENTO_TICK_SEGUNDOS",
    "_TICKS_VAZIOS_PARA_OCIOSO",
    "calcular_geometria_janela_principal",
]
