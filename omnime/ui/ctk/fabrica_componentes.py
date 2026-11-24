"""Fabrica e builders de componentes visuais padronizados para o Omnime."""
from __future__ import annotations

from typing import Any, Callable, Optional
import customtkinter as ctk

from .campos_formulario import criar_campo_caminho, criar_campo_texto
from .sincronizador_thread import SincronizadorUIThread
from .tema import CORES

_ESTILOS_BOTAO: dict[str, dict[str, Any]] = {
    "primario": {
        "fg_color": "destaque_azul",
        "hover_color": "destaque_azul_hover",
        "text_color": "btn_destaque_txt",
        "bold": True,
    },
    "secundario": {
        "fg_color": "bg_card",
        "hover_color": "bg_card_hover",
        "text_color": "texto_principal",
        "bold": False,
    },
    "perigo": {
        "fg_color": "destaque_vermelho",
        "hover_color": "destaque_vermelho_hover",
        "text_color": "btn_destaque_txt",
        "bold": True,
    },
    "sucesso": {
        "fg_color": "destaque_verde",
        "hover_color": "destaque_verde_hover",
        "text_color": "btn_destaque_txt",
        "bold": True,
    },
}

_ALIAS_ESTILOS: dict[str, str] = {
    "primary": "primario",
    "secondary": "secundario",
    "danger": "perigo",
    "success": "sucesso",
}


def criar_frame_card(
    parent: Any,
    cor_borda: Optional[str] = None,
    fg_color: Optional[str] = None,
    raio: Optional[int] = None,
    largura_borda: Optional[int] = None,
    **kwargs: Any,
) -> ctk.CTkFrame:
    """Cria um CTkFrame estilizado com borda e preenchimento padronizados."""
    params: dict[str, Any] = {
        "fg_color": fg_color if fg_color is not None else str(CORES["bg_card"]),
        "border_color": cor_borda if cor_borda is not None else str(CORES["borda_card"]),
        "border_width": largura_borda if largura_borda is not None else int(CORES["borda_largura"]),
        "corner_radius": raio if raio is not None else int(CORES["raio_card"]),
    }
    params.update(kwargs)
    return ctk.CTkFrame(parent, **params)


def criar_label_secao(
    parent: Any,
    texto: str,
    tamanho: int = 13,
    peso: str = "bold",
    cor_texto: Optional[str] = None,
    anchor: str = "w",
    **kwargs: Any,
) -> ctk.CTkLabel:
    """Cria um CTkLabel para cabecalhos e titulos de secao."""
    fonte = (str(CORES["fonte_ui"]), tamanho, peso)
    cor = cor_texto if cor_texto is not None else str(CORES["texto_principal"])
    params: dict[str, Any] = {
        "text": texto,
        "font": fonte,
        "text_color": cor,
        "anchor": anchor,
    }
    params.update(kwargs)
    return ctk.CTkLabel(parent, **params)


def criar_dropdown(
    parent: Any,
    valores: list[str],
    variavel: Optional[ctk.StringVar] = None,
    comando: Optional[Callable[[str], Any]] = None,
    valor_padrao: Optional[str] = None,
    largura: int = 140,
    altura: int = 28,
    **kwargs: Any,
) -> ctk.CTkOptionMenu:
    """Cria um CTkOptionMenu estilizado com os tokens de cores do tema ativo."""
    fonte = (str(CORES["fonte_ui"]), 11)
    params: dict[str, Any] = {
        "values": valores,
        "variable": variavel,
        "command": comando,
        "width": largura,
        "height": altura,
        "corner_radius": int(CORES["raio_card"]),
        "fg_color": str(CORES["combo_bg"]),
        "button_color": str(CORES["combo_btn"]),
        "text_color": str(CORES["texto_principal"]),
        "font": fonte,
    }
    params.update(kwargs)
    menu = ctk.CTkOptionMenu(parent, **params)
    if valor_padrao is not None and valor_padrao in valores:
        menu.set(valor_padrao)
    elif valores and variavel is None:
        menu.set(valores[0])
    return menu


def criar_combobox(
    parent: Any,
    valores: list[str],
    variavel: Optional[ctk.StringVar] = None,
    comando: Optional[Callable[[str], Any]] = None,
    valor_padrao: Optional[str] = None,
    largura: int = 140,
    altura: int = 28,
    **kwargs: Any,
) -> ctk.CTkComboBox:
    """Cria um CTkComboBox editavel estilizado com os tokens de cores do tema ativo."""
    fonte = (str(CORES["fonte_ui"]), 11)
    params: dict[str, Any] = {
        "values": valores,
        "variable": variavel,
        "command": comando,
        "width": largura,
        "height": altura,
        "corner_radius": int(CORES["raio_card"]),
        "fg_color": str(CORES["combo_bg"]),
        "button_color": str(CORES["combo_btn"]),
        "border_color": str(CORES["borda_card"]),
        "text_color": str(CORES["texto_principal"]),
        "font": fonte,
    }
    params.update(kwargs)
    combo = ctk.CTkComboBox(parent, **params)
    if valor_padrao is not None:
        combo.set(valor_padrao)
    elif valores and variavel is None:
        combo.set(valores[0])
    return combo


def criar_switch(
    parent: Any,
    texto: str,
    variavel: Optional[ctk.Variable] = None,
    comando: Optional[Callable[[], Any]] = None,
    **kwargs: Any,
) -> ctk.CTkSwitch:
    """Cria um CTkSwitch para alternancia booleana com o design do sistema."""
    fonte = (str(CORES["fonte_ui"]), 11)
    params: dict[str, Any] = {
        "text": texto,
        "variable": variavel,
        "command": comando,
        "font": fonte,
        "text_color": str(CORES["texto_principal"]),
        "progress_color": str(CORES["destaque_azul"]),
        "button_color": str(CORES["destaque_azul"]),
        "button_hover_color": str(CORES["destaque_azul_hover"]),
        "fg_color": str(CORES["combo_bg"]),
        "border_color": str(CORES["borda_card"]),
    }
    params.update(kwargs)
    return ctk.CTkSwitch(parent, **params)


def criar_botao(
    parent: Any,
    texto: str,
    comando: Optional[Callable[[], Any]] = None,
    estilo: str = "secundario",
    largura: int = 120,
    altura: int = 28,
    **kwargs: Any,
) -> ctk.CTkButton:
    """Cria um CTkButton com estilo semantico ('primario', 'secundario', 'perigo', 'sucesso')."""
    chave = _ALIAS_ESTILOS.get(estilo.lower(), estilo.lower())
    cfg = _ESTILOS_BOTAO.get(chave, _ESTILOS_BOTAO["secundario"])
    fonte = (str(CORES["fonte_ui"]), 11, "bold" if cfg["bold"] else "normal")

    params: dict[str, Any] = {
        "text": texto,
        "command": comando,
        "width": largura,
        "height": altura,
        "corner_radius": int(CORES["raio_card"]),
        "font": fonte,
        "fg_color": str(CORES[cfg["fg_color"]]),
        "hover_color": str(CORES[cfg["hover_color"]]),
        "text_color": str(CORES[cfg["text_color"]]),
    }
    params.update(kwargs)
    return ctk.CTkButton(parent, **params)


__all__ = [
    "criar_frame_card",
    "criar_label_secao",
    "criar_dropdown",
    "criar_combobox",
    "criar_switch",
    "criar_botao",
    "criar_campo_texto",
    "criar_campo_caminho",
    "SincronizadorUIThread",
]
