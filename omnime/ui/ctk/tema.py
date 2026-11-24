"""Adaptador de temas visuais para CustomTkinter sem persistencia direta em disco."""
from __future__ import annotations

from typing import Mapping, Optional
import customtkinter as ctk

from ...infra.paths import garantir_tcl_tk_windows
from ...presentation.theme_tokens import (
    TEMAS,
    obter_cores_badge as _obter_cores_badge_puro,
    resolver_chave_tema,
)


_tema_ativo: str = "escuro"
CORES: dict[str, str | int] = dict(TEMAS[_tema_ativo])


def obter_tema_ativo() -> str:
    """Retorna o identificador do tema atualmente ativo."""
    return _tema_ativo


def definir_tema(nome_tema: str) -> dict[str, str | int]:
    """Atualiza a paleta global CORES in-place e sincroniza o modo CustomTkinter."""
    global _tema_ativo
    chave = resolver_chave_tema(nome_tema)
    _tema_ativo = chave
    CORES.clear()
    CORES.update(TEMAS[chave])
    try:
        ctk.set_appearance_mode(str(CORES["ctk_mode"]))
    except Exception:
        pass
    return CORES


def inicializar_tema(tema_inicial: Optional[str] = None) -> None:
    """Inicializa o ambiente Tk/CTk com o tema informado (ou 'escuro' como padrao)."""
    garantir_tcl_tk_windows()
    definir_tema(resolver_chave_tema(tema_inicial))


def obter_cores_badge(
    status: str, cores: Optional[Mapping[str, str | int]] = None
) -> tuple[str, str]:
    """Retorna o par (cor_fundo, cor_texto) para o status usando a paleta ativa."""
    return _obter_cores_badge_puro(status, cores if cores is not None else CORES)
