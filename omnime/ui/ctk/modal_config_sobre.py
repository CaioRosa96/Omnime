"""Aba de apresentacao institucional e creditos do modal de configuracoes."""
from __future__ import annotations

from typing import Any, Callable, Optional
import customtkinter as ctk

from ... import __version__
from ...versao import InfoVersao
from .fabrica_componentes import criar_botao, criar_frame_card
from .tema import CORES

URL_REPOSITORIO_GITHUB = InfoVersao.URL_REPOSITORIO


def montar_aba_sobre(aba: Any, on_open_url: Optional[Callable[[str], None]] = None) -> None:
    """Apresentacao institucional, versao, arquitetura sidecar e links uteis."""
    card_sobre = criar_frame_card(aba)
    card_sobre.pack(fill="both", expand=True, padx=14, pady=10)

    fonte = str(CORES["fonte_ui"])
    ctk.CTkLabel(card_sobre, text="OMNIME", font=(fonte, 20, "bold"), text_color=str(CORES["texto_principal"])).pack(pady=(16, 2))
    ctk.CTkLabel(card_sobre, text="Gerenciador Autonomo de Animes", font=(fonte, 12, "bold"), text_color=str(CORES["destaque_azul"])).pack(pady=(0, 6))
    ctk.CTkLabel(card_sobre, text=f"Versao {__version__} (Desktop Utilitario Sobrio)", font=("Consolas", 11), text_color=str(CORES["texto_secundario"])).pack(pady=(0, 10))

    ctk.CTkLabel(
        card_sobre,
        text=(
            "Orquestrador de animes de temporada com integracao ao AniList,\n"
            "indexacao RSS de torrents, traducao de legendas via TradutorLegendas26\n"
            "e reproducao assistida desacoplada com MPC-HC."
        ),
        font=(fonte, 11),
        text_color=str(CORES["texto_secundario"]),
        justify="center",
    ).pack(padx=20, pady=8)

    linha_botoes = ctk.CTkFrame(card_sobre, fg_color="transparent")
    linha_botoes.pack(pady=12)

    def _abrir_repo() -> None:
        if on_open_url is not None:
            on_open_url(URL_REPOSITORIO_GITHUB)

    criar_botao(
        linha_botoes,
        "Repositorio GitHub",
        _abrir_repo,
        estilo="secundario",
        largura=160,
        altura=28,
    ).pack(side="left", padx=6)

    ctk.CTkLabel(
        card_sobre,
        text="Arquitetura Hexagonal com Sidecar de Ferramentas Externas (Mera Agregacao GPL v3)",
        font=(fonte, 10),
        text_color=str(CORES["texto_escuro"]),
    ).pack(side="bottom", pady=12)
