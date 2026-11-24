"""Shim de retrocompatibilidade para formatadores de episodio agora em omnime.presentation."""
from __future__ import annotations

from ..presentation.episode_card_presenter import (
    ESTADOS_UI_AGUARDANDO,
    ESTADOS_UI_ASSISTIDO,
    ESTADOS_UI_EM_ANDAMENTO,
    ESTADOS_UI_PIPELINE_ATIVO,
    ESTADOS_UI_PROCESSAMENTO,
    formatar_metadados_dev_episodio,
    formatar_numero_episodio,
    formatar_tempo_ms,
    obter_rotulo_botao_reproducao,
)

__all__ = [
    "ESTADOS_UI_AGUARDANDO",
    "ESTADOS_UI_ASSISTIDO",
    "ESTADOS_UI_EM_ANDAMENTO",
    "ESTADOS_UI_PIPELINE_ATIVO",
    "ESTADOS_UI_PROCESSAMENTO",
    "formatar_metadados_dev_episodio",
    "formatar_numero_episodio",
    "formatar_tempo_ms",
    "obter_rotulo_botao_reproducao",
]
