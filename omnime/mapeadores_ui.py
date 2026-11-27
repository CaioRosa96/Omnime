"""Shim de retrocompatibilidade para mapeadores agora em omnime.presentation.mappers."""
from __future__ import annotations

from .presentation.mappers import (
    converter_episodio_para_dto,
    converter_item_temporada_para_dto,
    converter_perfil_dominio_para_dto,
    converter_perfil_dto_para_dominio,
    converter_release_dominio_para_dto,
    converter_release_dto_para_dominio,
    formatar_horario_exibicao_local,
    mapear_diagnostico_para_dto,
    mapear_obra_para_dto,
    mapear_resultado_limpeza_assistidos_para_dto,
    mapear_resultado_migracao_para_dto,
    mapear_resultado_otimizacao_para_dto,
    mapear_resultado_reconciliacao_para_dto,
    montar_watchlist_dtos,
)

__all__ = [
    "converter_episodio_para_dto",
    "converter_item_temporada_para_dto",
    "converter_perfil_dominio_para_dto",
    "converter_perfil_dto_para_dominio",
    "converter_release_dominio_para_dto",
    "converter_release_dto_para_dominio",
    "formatar_horario_exibicao_local",
    "mapear_diagnostico_para_dto",
    "mapear_obra_para_dto",
    "mapear_resultado_limpeza_assistidos_para_dto",
    "mapear_resultado_migracao_para_dto",
    "mapear_resultado_otimizacao_para_dto",
    "mapear_resultado_reconciliacao_para_dto",
    "montar_watchlist_dtos",
]
