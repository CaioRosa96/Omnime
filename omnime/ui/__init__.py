"""Fachada lazy da camada de interface do Omnime (sem importar toolkits no boot)."""
from __future__ import annotations

import importlib
from typing import Any

_EXPORTS_CTK = {
    "BlocoAnimeWatchlist",
    "CORES",
    "CardAnimeTemporada",
    "CardEpisodio",
    "FooterView",
    "HeaderView",
    "InterfaceGrafica",
    "ModalAvisoMigracao",
    "ModalConfiguracoes",
    "ModalConfirmacaoConclusao",
    "ModalFerramentasDev",
    "ModalPerfilAnime",
    "ModalTemas",
    "PainelGradeSemanalView",
    "PainelWatchlistView",
    "SidebarView",
    "SincronizadorUIThread",
    "TEMAS",
    "criar_botao",
    "criar_campo_caminho",
    "criar_campo_texto",
    "criar_combobox",
    "criar_dropdown",
    "criar_frame_card",
    "criar_label_secao",
    "criar_switch",
    "definir_tema",
    "inicializar_tema",
    "obter_cores_badge",
    "obter_tema_ativo",
}

_EXPORTS_COMPARTILHADOS = {
    "CarregadorCapas": ".carregador_capas",
    "encerrar_carregador_capas": ".carregador_capas",
    "obter_carregador_capas": ".carregador_capas",
    "formatar_numero_episodio": ".formatadores_episodio",
    "formatar_tempo_ms": ".formatadores_episodio",
    "obter_rotulo_botao_reproducao": ".formatadores_episodio",
    "criar_interface": ".factory",
    "BACKENDS_UI_SUPORTADOS": ".factory",
}

__all__ = sorted([*_EXPORTS_CTK, *_EXPORTS_COMPARTILHADOS.keys()])


def __getattr__(name: str) -> Any:
    if name in _EXPORTS_COMPARTILHADOS:
        mod = importlib.import_module(_EXPORTS_COMPARTILHADOS[name], __name__)
        return getattr(mod, name)
    if name in _EXPORTS_CTK:
        mod = importlib.import_module(".ctk", __name__)
        return getattr(mod, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
