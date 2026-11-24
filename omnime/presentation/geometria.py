"""Calculos puros (Zero-GUI) de geometria inicial responsiva da janela principal."""
from __future__ import annotations


def calcular_geometria_janela_principal(
    largura_tela: int, altura_tela: int, escala: float = 1.0
) -> tuple[int, int, int, int, int, int]:
    """Calcula largura, altura, origem (x, y) e minsize em unidades logicas cabendo na tela."""
    escala_segura = max(0.5, float(escala or 1.0))
    lw = max(640.0, float(largura_tela) / escala_segura)
    lh = max(480.0, float(altura_tela) / escala_segura)
    h = int(min(700, max(540, lh - 110)))
    w = int(min(1180, max(900, lw - 48)))
    x = max(0, int((lw - w) // 2))
    y = max(0, int((lh - 110 - h) // 2))
    min_w = min(900, w)
    min_h = min(540, h)
    return w, h, x, y, min_w, min_h
