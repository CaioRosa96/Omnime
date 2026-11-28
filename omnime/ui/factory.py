"""Fabrica plugavel de backends visuais do Omnime com carregamento lazy."""
from __future__ import annotations

from typing import Optional

from ..presentation.contracts import InterfaceGraficaPort

BACKENDS_UI_SUPORTADOS: tuple[str, ...] = ("pyside6",)


def criar_interface(
    backend: str = "pyside6",
    tema_inicial: Optional[str] = None,
) -> InterfaceGraficaPort:
    """Instancia a interface grafica PySide6 sem acoplamento estatico em CLI/testes."""
    chave = str(backend or "pyside6").strip().lower()
    if chave == "pyside6":
        from .pyside6.app import InterfaceGraficaQt

        return InterfaceGraficaQt(tema_inicial=tema_inicial)
    raise ValueError(
        f"Backend UI desconhecido: {backend!r}. Opcoes suportadas: {', '.join(BACKENDS_UI_SUPORTADOS)}."
    )
