"""Fabrica plugavel de backends visuais do Omnime com carregamento lazy."""
from __future__ import annotations

from typing import Optional

from ..presentation.contracts import InterfaceGraficaPort

BACKENDS_UI_SUPORTADOS: tuple[str, ...] = ("ctk", "pyside6")


def criar_interface(
    backend: str = "pyside6",
    tema_inicial: Optional[str] = None,
) -> InterfaceGraficaPort:
    """Instancia o backend grafico solicitado sem acoplamento estatico a toolkits."""
    chave = str(backend or "pyside6").strip().lower()
    if chave == "ctk":
        from .ctk.app import InterfaceGrafica

        return InterfaceGrafica(tema_inicial=tema_inicial)
    if chave == "pyside6":
        from .pyside6.app import InterfaceGraficaQt

        return InterfaceGraficaQt(tema_inicial=tema_inicial)
    raise ValueError(
        f"Backend UI desconhecido: {backend!r}. Opcoes suportadas: {', '.join(BACKENDS_UI_SUPORTADOS)}."
    )
