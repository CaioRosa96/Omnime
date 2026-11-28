"""Fachada lazy da camada de interface do Omnime (sem importar toolkits no boot)."""
from __future__ import annotations

import importlib
from typing import Any

_EXPORTS_COMPARTILHADOS = {
    "CarregadorCapas": ".carregador_capas",
    "encerrar_carregador_capas": ".carregador_capas",
    "obter_carregador_capas": ".carregador_capas",
    "formatar_numero_episodio": ".formatadores_episodio",
    "formatar_tempo_ms": ".formatadores_episodio",
    "obter_rotulo_botao_reproducao": ".formatadores_episodio",
    "calcular_geometria_janela_principal": ".geometria",
    "formatar_relatorio_diagnostico": ".formatador_diagnostico",
    "criar_interface": ".factory",
    "BACKENDS_UI_SUPORTADOS": ".factory",
    "TEMAS": "..presentation.theme_tokens",
    "obter_cores_badge": "..presentation.theme_tokens",
}

__all__ = sorted(_EXPORTS_COMPARTILHADOS.keys())


def __getattr__(name: str) -> Any:
    if name in _EXPORTS_COMPARTILHADOS:
        mod = importlib.import_module(_EXPORTS_COMPARTILHADOS[name], __name__)
        return getattr(mod, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
