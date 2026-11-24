"""Campos de formulario estilizados para entrada de texto e selecao de caminhos."""
from __future__ import annotations

from tkinter import filedialog
from typing import Any, Callable, Optional
import customtkinter as ctk

from .tema import CORES


def criar_campo_texto(
    parent: Any,
    rotulo: str,
    valor_inicial: str = "",
    oculto: bool = False,
    altura: int = 28,
    auto_pack: bool = True,
    **kwargs: Any,
) -> ctk.CTkEntry:
    """Cria rotulo descritivo e campo de entrada CTkEntry estilizado."""
    fonte = str(CORES["fonte_ui"])
    lbl = ctk.CTkLabel(
        parent,
        text=rotulo,
        font=(fonte, 11),
        text_color=str(CORES["texto_secundario"]),
        anchor="w",
    )
    if auto_pack:
        lbl.pack(fill="x", padx=14, pady=(4, 2))

    params: dict[str, Any] = {
        "height": altura,
        "corner_radius": int(CORES["raio_card"]),
        "fg_color": str(CORES["combo_bg"]),
        "border_color": str(CORES["borda_card"]),
        "text_color": str(CORES["texto_principal"]),
        "show": "*" if oculto else "",
        "font": (fonte, 11),
    }
    params.update(kwargs)
    entry = ctk.CTkEntry(parent, **params)
    if valor_inicial:
        entry.insert(0, valor_inicial)
    if auto_pack:
        entry.pack(fill="x", padx=14, pady=(0, 2))
    return entry


def criar_campo_caminho(
    parent: Any,
    rotulo: str,
    valor_inicial: str = "",
    pasta: bool = False,
    parent_dialog: Any = None,
    auto_pack: bool = True,
    botao_texto: str = "Procurar...",
    botao_largura: int = 88,
    botao_altura: int = 28,
    botao_factory: Optional[Callable[..., Any]] = None,
    **kwargs: Any,
) -> ctk.CTkEntry:
    """Cria campo de caminho de arquivo ou pasta acompanhado de botao Procurar."""
    fonte = str(CORES["fonte_ui"])
    lbl = ctk.CTkLabel(
        parent,
        text=rotulo,
        font=(fonte, 11),
        text_color=str(CORES["texto_secundario"]),
        anchor="w",
    )
    if auto_pack:
        lbl.pack(fill="x", padx=14, pady=(4, 2))

    linha = ctk.CTkFrame(parent, fg_color="transparent")
    if auto_pack:
        linha.pack(fill="x", padx=14, pady=(0, 2))

    params: dict[str, Any] = {
        "height": 28,
        "corner_radius": int(CORES["raio_card"]),
        "fg_color": str(CORES["combo_bg"]),
        "border_color": str(CORES["borda_card"]),
        "text_color": str(CORES["texto_principal"]),
        "font": (fonte, 11),
    }
    params.update(kwargs)
    entry = ctk.CTkEntry(linha, **params)
    if valor_inicial:
        entry.insert(0, valor_inicial)
    entry.pack(side="left", fill="x", expand=True, padx=(0, 6))

    def _ao_procurar() -> None:
        janela = parent_dialog or parent
        caminho = (
            filedialog.askdirectory(parent=janela)
            if pasta
            else filedialog.askopenfilename(parent=janela)
        )
        if caminho:
            entry.delete(0, "end")
            entry.insert(0, caminho)

    if botao_factory is not None:
        btn = botao_factory(
            linha,
            texto=botao_texto,
            comando=_ao_procurar,
            estilo="secundario",
            largura=botao_largura,
            altura=botao_altura,
        )
    else:
        btn = ctk.CTkButton(
            linha,
            text=botao_texto,
            command=_ao_procurar,
            width=botao_largura,
            height=botao_altura,
            corner_radius=int(CORES["raio_card"]),
            fg_color=str(CORES["bg_card"]),
            hover_color=str(CORES["bg_card_hover"]),
            text_color=str(CORES["texto_principal"]),
        )
    btn.pack(side="right")

    return entry
