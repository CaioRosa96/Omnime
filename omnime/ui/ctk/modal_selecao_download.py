"""Modal de selecao do modo de download: On Demand (janela deslizante), Faixa ou Todos."""
from __future__ import annotations

from typing import Any, Callable, Optional
import customtkinter as ctk

from ...contratos_ui import SearchProfileDTO
from ...presentation.profile_options import (
    CODECS_SELECAO_DOWNLOAD,
    RESOLUCOES_SELECAO_DOWNLOAD,
    construir_perfil_selecao_download,
    preferir_batch_padrao_por_modo,
    resolver_preferir_batch_dto,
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
            altura=565,
            min_largura=500,
            min_altura=520,
            redimensionavel=False,
        )
        self._canonical_title = canonical_title
        self._total_episodes = total_episodes
        self._initial_profile = initial_profile or SearchProfileDTO(modo_download="ON_DEMAND")
        self._on_confirm = on_confirm
        modo_inicial = self._initial_profile.modo_download or "ON_DEMAND"
        self._modo_var = ctk.StringVar(value=modo_inicial)
        self._batch_editado_manualmente = self._initial_profile.preferir_batch is not None
        valor_batch_ini = (
            resolver_preferir_batch_dto(self._initial_profile)
            if self._batch_editado_manualmente
            else preferir_batch_padrao_por_modo(modo_inicial)
        )
        self._preferir_batch_var = ctk.BooleanVar(value=valor_batch_ini)

        self._construir_interface()

    def _ao_mudar_modo(self) -> None:
        if not self._batch_editado_manualmente:
            self._preferir_batch_var.set(preferir_batch_padrao_por_modo(self._modo_var.get()))

    def _ao_alternar_switch_batch(self) -> None:
        self._batch_editado_manualmente = True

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

        card_modos = criar_frame_card(self)
        card_modos.pack(fill="x", padx=16, pady=8)

        rb_ondemand = ctk.CTkRadioButton(
            card_modos, text="Modo On Demand (Recomendado)", variable=self._modo_var, value="ON_DEMAND",
            command=self._ao_mudar_modo,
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

        rb_faixa = ctk.CTkRadioButton(
            card_modos, text="Baixar por Faixa / Intervalo", variable=self._modo_var, value="FAIXA",
            command=self._ao_mudar_modo,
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

        rb_todos = ctk.CTkRadioButton(
            card_modos, text="Temporada Completa / Todos os Episodios", variable=self._modo_var, value="PADRAO",
            command=self._ao_mudar_modo,
            font=(fonte, 12, "bold"), text_color=str(CORES["texto_principal"]),
            fg_color=str(CORES["destaque_azul"]),
        )
        rb_todos.pack(fill="x", padx=12, pady=(6, 2), anchor="w")
        ctk.CTkLabel(
            card_modos, text="Enfileira todos os episodios de uma so vez.",
            font=(fonte, 10), text_color=str(CORES["texto_secundario"]), anchor="w",
        ).pack(fill="x", padx=(32, 12), pady=(0, 10))

        criar_label_secao(self, "Qualidade e Formato", tamanho=11).pack(fill="x", padx=16, pady=(6, 2))
        card_qual = criar_frame_card(self)
        card_qual.pack(fill="x", padx=16, pady=4)
        linha_q = ctk.CTkFrame(card_qual, fg_color="transparent")
        linha_q.pack(fill="x", padx=12, pady=(10, 6))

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

        self.sw_preferir_batch = ctk.CTkSwitch(
            card_qual,
            text="Preferir pacote de temporada (Batch)",
            variable=self._preferir_batch_var,
            command=self._ao_alternar_switch_batch,
            font=(fonte, 11),
            text_color=str(CORES["texto_principal"]),
            progress_color=str(CORES["destaque_azul"]),
        )
        self.sw_preferir_batch.pack(fill="x", padx=12, pady=(2, 10))

        rodape = ctk.CTkFrame(self, fg_color="transparent")
        rodape.pack(fill="x", side="bottom", padx=16, pady=12)
        criar_botao(rodape, "Cancelar", self.destroy, estilo="secundario", largura=90, altura=30).pack(side="right", padx=(6, 0))
        criar_botao(rodape, "Confirmar e Acompanhar", self._confirmar, estilo="primario", largura=180, altura=30).pack(side="right")

    def obter_perfil_construido(self) -> SearchProfileDTO:
        """Constroi o SearchProfileDTO imutavel com as opcoes escolhidas."""
        return construir_perfil_selecao_download(
            base=self._initial_profile,
            modo=self._modo_var.get(),
            faixa_inicio_texto=self.entry_faixa_ini.get(),
            faixa_fim_texto=self.entry_faixa_fim.get(),
            resolucao=self.opt_res.get(),
            codec=self.opt_codec.get(),
            preferir_batch=bool(self._preferir_batch_var.get()),
        )

    def _confirmar(self) -> None:
        novo_profile = self.obter_perfil_construido()
        if self._on_confirm:
            self._on_confirm(novo_profile)
        self.destroy()
