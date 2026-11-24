"""Modal de selecao do modo de download: On Demand (janela deslizante), Faixa ou Todos."""
from __future__ import annotations

from typing import Any, Callable, Optional
import customtkinter as ctk

from ...contratos_ui import SearchProfileDTO
from ...presentation.profile_options import (
    CODECS_SELECAO_DOWNLOAD,
    RESOLUCOES_SELECAO_DOWNLOAD,
    construir_perfil_selecao_download,
)
from .base_modal import BaseModalToplevel
from .fabrica_componentes import criar_botao, criar_dropdown, criar_frame_card, criar_label_secao
from .tema import CORES


class ModalSelecaoDownload(BaseModalToplevel):
    """Janela modal para escolha entre Modo On Demand (3 eps), Faixa ou Temporada Completa."""

    def __init__(
        self,
        master: Any,
        canonical_title: str,
        total_episodes: Optional[int] = None,
        initial_profile: Optional[SearchProfileDTO] = None,
        on_confirm: Optional[Callable[[SearchProfileDTO], None]] = None,
    ) -> None:
        super().__init__(
            master,
            titulo="Modo de Download - " + canonical_title[:30],
            largura=540,
            altura=520,
            min_largura=500,
            min_altura=480,
            redimensionavel=False,
        )
        self._canonical_title = canonical_title
        self._total_episodes = total_episodes
        self._initial_profile = initial_profile or SearchProfileDTO()
        self._on_confirm = on_confirm
        self._modo_var = ctk.StringVar(value=self._initial_profile.modo_download or "ON_DEMAND")

        self._construir_interface()

    def _construir_interface(self) -> None:
        fonte = str(CORES["fonte_ui"])

        topo = ctk.CTkFrame(self, fg_color="transparent")
        topo.pack(fill="x", padx=16, pady=(14, 6))
        ctk.CTkLabel(
            topo, text="Configurar Download da Obra", font=(fonte, 15, "bold"),
            text_color=str(CORES["texto_principal"]), anchor="w",
        ).pack(fill="x")
        sub_txt = f"{self._canonical_title} ({self._total_episodes or '?'} eps)"
        ctk.CTkLabel(topo, text=sub_txt, font=(fonte, 11), text_color=str(CORES["texto_secundario"]), anchor="w").pack(fill="x")

        # Card de Opcoes de Modo
        card_modos = criar_frame_card(self)
        card_modos.pack(fill="x", padx=16, pady=8)

        # 1. On Demand
        rb_ondemand = ctk.CTkRadioButton(
            card_modos, text="Modo On Demand (Recomendado)", variable=self._modo_var, value="ON_DEMAND",
            font=(fonte, 12, "bold"), text_color=str(CORES["texto_principal"]),
            fg_color=str(CORES["destaque_azul"]),
        )
        rb_ondemand.pack(fill="x", padx=12, pady=(10, 2), anchor="w")
        desc_ondemand = (
            "Fluxo inteligente com janela fixa de 3 episodios no disco.\n"
            "Baixa o episodio atual e os proximos em segundo plano, liberando espaco."
        )
        ctk.CTkLabel(
            card_modos, text=desc_ondemand, font=(fonte, 10), text_color=str(CORES["texto_secundario"]),
            justify="left", anchor="w",
        ).pack(fill="x", padx=(32, 12), pady=(0, 6))

        # 2. Faixa
        rb_faixa = ctk.CTkRadioButton(
            card_modos, text="Baixar por Faixa / Intervalo", variable=self._modo_var, value="FAIXA",
            font=(fonte, 12, "bold"), text_color=str(CORES["texto_principal"]),
            fg_color=str(CORES["destaque_azul"]),
        )
        rb_faixa.pack(fill="x", padx=12, pady=(6, 2), anchor="w")
        linha_faixa = ctk.CTkFrame(card_modos, fg_color="transparent")
        linha_faixa.pack(fill="x", padx=(32, 12), pady=(0, 6))
        ctk.CTkLabel(linha_faixa, text="Do ep.:", font=(fonte, 10), text_color=str(CORES["texto_secundario"])).pack(side="left", padx=(0, 4))
        self.entry_faixa_ini = ctk.CTkEntry(linha_faixa, width=54, height=24, font=(fonte, 10))
        self.entry_faixa_ini.insert(0, str(self._initial_profile.faixa_inicio or 1))
        self.entry_faixa_ini.pack(side="left", padx=(0, 10))
        ctk.CTkLabel(linha_faixa, text="Ate o ep.:", font=(fonte, 10), text_color=str(CORES["texto_secundario"])).pack(side="left", padx=(0, 4))
        self.entry_faixa_fim = ctk.CTkEntry(linha_faixa, width=54, height=24, font=(fonte, 10))
        val_fim = self._initial_profile.faixa_fim or self._total_episodes or 24
        self.entry_faixa_fim.insert(0, str(val_fim))
        self.entry_faixa_fim.pack(side="left")

        # 3. Todos
        rb_todos = ctk.CTkRadioButton(
            card_modos, text="Temporada Completa / Todos os Episodios", variable=self._modo_var, value="PADRAO",
            font=(fonte, 12, "bold"), text_color=str(CORES["texto_principal"]),
            fg_color=str(CORES["destaque_azul"]),
        )
        rb_todos.pack(fill="x", padx=12, pady=(6, 2), anchor="w")
        ctk.CTkLabel(
            card_modos, text="Enfileira todos os episodios de uma so vez.",
            font=(fonte, 10), text_color=str(CORES["texto_secundario"]), anchor="w",
        ).pack(fill="x", padx=(32, 12), pady=(0, 10))

        # Configuracoes de Midia
        criar_label_secao(self, "Qualidade e Formato", tamanho=11).pack(fill="x", padx=16, pady=(6, 2))
        card_qual = criar_frame_card(self)
        card_qual.pack(fill="x", padx=16, pady=4)
        linha_q = ctk.CTkFrame(card_qual, fg_color="transparent")
        linha_q.pack(fill="x", padx=12, pady=10)

        ctk.CTkLabel(linha_q, text="Resolucao:", font=(fonte, 10), text_color=str(CORES["texto_secundario"])).pack(side="left", padx=(0, 4))
        self.opt_res = criar_dropdown(
            linha_q, list(RESOLUCOES_SELECAO_DOWNLOAD), valor_padrao=self._initial_profile.resolution, largura=90, altura=24
        )
        self.opt_res.pack(side="left", padx=(0, 14))

        ctk.CTkLabel(linha_q, text="Codec:", font=(fonte, 10), text_color=str(CORES["texto_secundario"])).pack(side="left", padx=(0, 4))
        self.opt_codec = criar_dropdown(
            linha_q, list(CODECS_SELECAO_DOWNLOAD), valor_padrao=self._initial_profile.codec, largura=100, altura=24
        )
        self.opt_codec.pack(side="left")

        # Rodape
        rodape = ctk.CTkFrame(self, fg_color="transparent")
        rodape.pack(fill="x", side="bottom", padx=16, pady=12)
        criar_botao(rodape, "Cancelar", self.destroy, estilo="secundario", largura=90, altura=30).pack(side="right", padx=(6, 0))
        criar_botao(rodape, "Confirmar e Acompanhar", self._confirmar, estilo="primario", largura=180, altura=30).pack(side="right")

    def _confirmar(self) -> None:
        novo_profile = construir_perfil_selecao_download(
            base=self._initial_profile,
            modo=self._modo_var.get(),
            faixa_inicio_texto=self.entry_faixa_ini.get(),
            faixa_fim_texto=self.entry_faixa_fim.get(),
            resolucao=self.opt_res.get(),
            codec=self.opt_codec.get(),
        )
        if self._on_confirm:
            self._on_confirm(novo_profile)
        self.destroy()
