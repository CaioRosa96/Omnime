"""Widgets Tk nativos leves compativeis com a API e escala DPI do CustomTkinter."""
from __future__ import annotations

import tkinter as tk
from typing import Any, Callable, Optional
import customtkinter as ctk

from .tema import CORES


def _obter_escala_widget(master: Any) -> float:
    try:
        escala = float(ctk.ScalingTracker.get_widget_scaling(master))
        return escala if escala > 0 else 1.0
    except Exception:
        return 1.0


def escalar_fonte_ctk(master: Any, fonte: Any) -> Any:
    """Converte fonte (familia, tamanho_pt[, estilo]) para pixels negativos equivalentes ao CTk."""
    if isinstance(fonte, (tuple, list)) and len(fonte) >= 2 and isinstance(fonte[1], (int, float)):
        escala = _obter_escala_widget(master)
        px = -max(1, round(abs(float(fonte[1])) * escala))
        return (fonte[0], px, *fonte[2:])
    return fonte


def _resolver_cor_fundo(master: Any, fg_color: Optional[str]) -> str:
    if fg_color and fg_color != "transparent":
        return str(fg_color)
    if master is not None:
        try:
            bg = master.cget("bg")
            if bg:
                return str(bg)
        except Exception:
            pass
    return str(CORES["bg_sidebar"])


class LabelLeve(tk.Label):
    """Label Tk nativo com compatibilidade para kwargs CustomTkinter e short-circuit de configure."""

    def __init__(self, master: Any, **kwargs: Any) -> None:
        self._master_ref = master
        self._cache_cfg: dict[str, Any] = {}
        self._fg_color_ctk: str = "transparent"
        self._text_color_ctk: str = str(CORES["texto_principal"])
        tk_kwargs = self._mapear_kwargs(kwargs, inicial=True)
        super().__init__(master, bd=0, highlightthickness=0, **tk_kwargs)

    def _mapear_kwargs(self, kwargs: dict[str, Any], inicial: bool = False) -> dict[str, Any]:
        kwargs = dict(kwargs)
        kwargs.pop("corner_radius", None)
        kwargs.pop("height", None)
        kwargs.pop("width", None)
        resultado: dict[str, Any] = {}

        if "fg_color" in kwargs or inicial:
            fg_raw = kwargs.pop("fg_color", None)
            self._fg_color_ctk = str(fg_raw) if fg_raw is not None else "transparent"
            cor_bg = _resolver_cor_fundo(self._master_ref, fg_raw)
            if self._cache_cfg.get("bg") != cor_bg:
                self._cache_cfg["bg"] = cor_bg
                resultado["bg"] = cor_bg

        if "text_color" in kwargs or inicial:
            tc_raw = kwargs.pop("text_color", str(CORES["texto_principal"]))
            self._text_color_ctk = str(tc_raw)
            if self._cache_cfg.get("fg") != self._text_color_ctk:
                self._cache_cfg["fg"] = self._text_color_ctk
                resultado["fg"] = self._text_color_ctk

        if "font" in kwargs:
            fonte_orig = kwargs.pop("font")
            if self._cache_cfg.get("_fonte_orig") != fonte_orig:
                self._cache_cfg["_fonte_orig"] = fonte_orig
                resultado["font"] = escalar_fonte_ctk(self._master_ref, fonte_orig)

        for chave, valor in kwargs.items():
            if self._cache_cfg.get(chave) != valor:
                self._cache_cfg[chave] = valor
                resultado[chave] = valor
        return resultado

    def configure(self, cnf: Any = None, **kwargs: Any) -> Any:
        if cnf is not None or not kwargs:
            return super().configure(cnf, **kwargs) if cnf is not None else super().configure()
        tk_kwargs = self._mapear_kwargs(kwargs, inicial=False)
        if tk_kwargs:
            return super().configure(**tk_kwargs)
        return None

    def cget(self, key: str) -> Any:
        if key == "fg_color":
            return self._fg_color_ctk
        if key == "text_color":
            return self._text_color_ctk
        return super().cget(key)


class BotaoLeve(tk.Button):
    """Botao Tk nativo plano com hover, borda configuravel, DPI CTk e cache de configuracao."""

    def __init__(self, master: Any, **kwargs: Any) -> None:
        self._master_ref = master
        self._cache_cfg: dict[str, Any] = {}
        self._fg_color: str = str(CORES["bg_card"])
        self._hover_color: str = str(CORES["bg_card_hover"])
        self._text_color: str = str(CORES["texto_principal"])
        self._border_color: str = str(CORES["borda_card"])
        self._border_width: int = 0
        self._estado_atual: str = "normal"
        self._hover_ativo: bool = False
        self._command_atual: Optional[Callable[[], Any]] = None

        kwargs.setdefault("padx", 10)
        kwargs.setdefault("pady", 3)
        tk_kwargs = self._mapear_kwargs(kwargs, inicial=True)
        super().__init__(master, relief="flat", bd=0, takefocus=0, **tk_kwargs)
        self.bind("<Enter>", self._ao_entrar, add="+")
        self.bind("<Leave>", self._ao_sair, add="+")

    def _ao_entrar(self, _event: Any = None) -> None:
        self._hover_ativo = True
        if self._estado_atual != "disabled" and self._hover_color != self._fg_color:
            super().configure(bg=self._hover_color)

    def _ao_sair(self, _event: Any = None) -> None:
        self._hover_ativo = False
        if self._estado_atual != "disabled":
            super().configure(bg=self._fg_color)

    def _mapear_kwargs(self, kwargs: dict[str, Any], inicial: bool = False) -> dict[str, Any]:
        kwargs = dict(kwargs)
        for ignorar in ("corner_radius", "width", "height"):
            kwargs.pop(ignorar, None)
        resultado: dict[str, Any] = {}

        if "fg_color" in kwargs:
            self._fg_color = str(kwargs.pop("fg_color"))
        if "hover_color" in kwargs:
            self._hover_color = str(kwargs.pop("hover_color"))
        if "text_color" in kwargs:
            self._text_color = str(kwargs.pop("text_color"))
        if "border_color" in kwargs:
            self._border_color = str(kwargs.pop("border_color"))
        if "border_width" in kwargs:
            self._border_width = max(0, int(kwargs.pop("border_width") or 0))
        if "state" in kwargs:
            self._estado_atual = str(kwargs.pop("state"))

        if "font" in kwargs:
            fonte_orig = kwargs.pop("font")
            if self._cache_cfg.get("_fonte_orig") != fonte_orig:
                self._cache_cfg["_fonte_orig"] = fonte_orig
                resultado["font"] = escalar_fonte_ctk(self._master_ref, fonte_orig)

        if "command" in kwargs:
            cmd = kwargs.pop("command")
            if inicial or cmd is not self._command_atual:
                self._command_atual = cmd
                resultado["command"] = cmd

        desabilitado = self._estado_atual == "disabled"
        bg_alvo = self._hover_color if (self._hover_ativo and not desabilitado) else self._fg_color
        ativos = {
            "bg": bg_alvo,
            "fg": self._text_color,
            "disabledforeground": self._text_color,
            "activebackground": self._fg_color if desabilitado else self._hover_color,
            "activeforeground": self._text_color,
            "highlightthickness": self._border_width,
            "highlightbackground": self._border_color,
            "highlightcolor": self._border_color,
            "state": self._estado_atual,
            "cursor": "" if desabilitado else "hand2",
        }
        ativos.update(kwargs)
        for chave, valor in ativos.items():
            if inicial or self._cache_cfg.get(chave) != valor:
                self._cache_cfg[chave] = valor
                resultado[chave] = valor
        return resultado

    def configure(self, cnf: Any = None, **kwargs: Any) -> Any:
        if cnf is not None or not kwargs:
            return super().configure(cnf, **kwargs) if cnf is not None else super().configure()
        tk_kwargs = self._mapear_kwargs(kwargs, inicial=False)
        if tk_kwargs:
            return super().configure(**tk_kwargs)
        return None

    def cget(self, key: str) -> Any:
        if key == "fg_color":
            return self._fg_color
        if key == "hover_color":
            return self._hover_color
        if key == "text_color":
            return self._text_color
        if key == "border_color":
            return self._border_color
        if key == "border_width":
            return self._border_width
        return super().cget(key)


class BarraProgressoLeve(tk.Canvas):
    """Barra de progresso leve baseada em tk.Canvas unico com retangulo redimensionavel."""

    def __init__(
        self,
        master: Any,
        fg_color: Optional[str] = None,
        progress_color: Optional[str] = None,
        height: int = 6,
        **_ignorados: Any,
    ) -> None:
        escala = _obter_escala_widget(master)
        self._altura_px = max(2, round(height * escala))
        self._fg_color = str(fg_color or CORES["progressbar_bg"])
        self._progress_color = str(progress_color or CORES["destaque_azul"])
        self._valor = 0.0
        self._largura_desenhada = -1
        super().__init__(master, height=self._altura_px, bd=0, highlightthickness=0, bg=self._fg_color)
        self._rect_id = self.create_rectangle(0, 0, 0, self._altura_px, fill=self._progress_color, width=0)
        self.bind("<Configure>", self._ao_redimensionar, add="+")

    def _ao_redimensionar(self, event: Any) -> None:
        self._atualizar_retangulo(int(getattr(event, "width", 0)))

    def _atualizar_retangulo(self, largura: Optional[int] = None) -> None:
        w = int(self.winfo_width() if largura is None else largura)
        if w <= 1:
            return
        self._largura_desenhada = w
        self.coords(self._rect_id, 0, 0, round(w * self._valor), self._altura_px)

    def set(self, valor: float) -> None:
        """Define o progresso (0.0 a 1.0) evitando redesenho quando o valor nao muda."""
        alvo = min(1.0, max(0.0, float(valor)))
        if abs(alvo - self._valor) < 1e-4 and self._largura_desenhada > 1:
            return
        self._valor = alvo
        self._atualizar_retangulo()

    def configure(self, cnf: Any = None, **kwargs: Any) -> Any:
        if cnf is not None or not kwargs:
            return super().configure(cnf, **kwargs) if cnf is not None else super().configure()
        kwargs = dict(kwargs)
        kwargs.pop("corner_radius", None)
        if "fg_color" in kwargs:
            cor_bg = str(kwargs.pop("fg_color"))
            if cor_bg != self._fg_color:
                self._fg_color = cor_bg
                super().configure(bg=cor_bg)
        if "progress_color" in kwargs:
            cor_prog = str(kwargs.pop("progress_color"))
            if cor_prog != self._progress_color:
                self._progress_color = cor_prog
                self.itemconfigure(self._rect_id, fill=cor_prog)
        if kwargs:
            return super().configure(**kwargs)
        return None
