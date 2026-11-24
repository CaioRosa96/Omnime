"""Classe base DRY para janelas modais CTkToplevel do Omnime."""
from __future__ import annotations

from typing import Any, Optional
import customtkinter as ctk

from .tema import CORES


class BaseModalToplevel(ctk.CTkToplevel):
    """Padroniza geometria, cor de fundo, transient e grab_set dos modais desktop."""

    def __init__(
        self,
        master: Any,
        titulo: str,
        largura: int,
        altura: int,
        min_largura: Optional[int] = None,
        min_altura: Optional[int] = None,
        redimensionavel: bool = False,
        capturar_foco: bool = True,
    ) -> None:
        super().__init__(master)
        self.title(titulo)
        self.geometry(f"{largura}x{altura}")
        if min_largura is not None and min_altura is not None:
            self.minsize(min_largura, min_altura)
        self.resizable(redimensionavel, redimensionavel)
        self.configure(fg_color=str(CORES["bg_janela"]))
        try:
            self.transient(master)
            if capturar_foco:
                self.grab_set()
        except Exception:
            pass
