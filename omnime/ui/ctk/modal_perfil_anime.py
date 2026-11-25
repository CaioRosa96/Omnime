"""Modal para configuracao de perfil de busca e preferencias de legenda por anime."""
from __future__ import annotations

from typing import Any, Callable, Optional
import customtkinter as ctk

from ...contratos_ui import SearchProfileDTO
from ...presentation.profile_options import (
    CODECS_PERFIL,
    IDIOMAS_LEGENDA,
    OPCOES_EPISODIO_INICIAL,
    POLITICAS_RECAP,
    RESOLUCOES_PERFIL,
    construir_perfil_edicao,
    resolver_preferir_batch_dto,
)
from .base_modal import BaseModalToplevel
from .fabrica_componentes import (
    criar_botao,
    criar_campo_texto,
    criar_combobox,
    criar_dropdown,
    criar_frame_card,
    criar_label_secao,
)
from .tema import CORES


class ModalPerfilAnime(BaseModalToplevel):
    """Janela modal para definir filtros de torrent, legenda e aliases de um anime."""

    def __init__(
        self,
        master,
        anilist_id: int,
        canonical_title: str,
        initial_profile: Optional[SearchProfileDTO] = None,
        on_save: Optional[Callable[[int, SearchProfileDTO], None]] = None,
    ) -> None:
        super().__init__(
            master,
            titulo=f"Perfil de Busca - {canonical_title}",
            largura=480,
            altura=595,
            redimensionavel=False,
        )
        self._anilist_id = anilist_id
        self._on_save = on_save
        self._perfil_inicial = initial_profile or SearchProfileDTO()

        self._construir_widgets(canonical_title)

    def _construir_widgets(self, canonical_title: str) -> None:
        fonte = str(CORES["fonte_ui"])

        container = criar_frame_card(self, fg_color=str(CORES["bg_sidebar"]))
        container.pack(fill="both", expand=True, padx=14, pady=14)

        criar_label_secao(container, canonical_title, tamanho=14).pack(
            fill="x", padx=14, pady=(12, 8)
        )

        self.entry_groups = criar_campo_texto(
            container,
            "Fansubs preferidos (prioridade c/ fallback, virgula):",
            valor_inicial=", ".join(self._perfil_inicial.preferred_groups),
        )
        self.opt_resolution = self._criar_linha_dropdown(
            container, "Resolucao alvo:", list(RESOLUCOES_PERFIL), self._perfil_inicial.resolution
        )
        self.opt_codec = self._criar_linha_dropdown(
            container,
            "Codec preferido (c/ fallback):",
            list(CODECS_PERFIL),
            self._perfil_inicial.codec,
        )
        self.opt_lang = self._criar_linha_dropdown(
            container, "Idioma da legenda:", list(IDIOMAS_LEGENDA), self._perfil_inicial.target_subtitle_lang
        )
        self.opt_recap = self._criar_linha_dropdown(
            container, "Politica de recaps (.5):", list(POLITICAS_RECAP), self._perfil_inicial.recap_policy
        )
        self.combo_start_ep = self._criar_linha_combo(
            container,
            "Baixar a partir do ep. (anteriores = assistidos):",
            list(OPCOES_EPISODIO_INICIAL),
            str(self._perfil_inicial.start_from_episode),
        )
        self.entry_aliases = criar_campo_texto(
            container,
            "Aliases customizados (separados por virgula):",
            valor_inicial=", ".join(self._perfil_inicial.custom_aliases),
        )

        self._var_preferir_batch = ctk.BooleanVar(
            value=resolver_preferir_batch_dto(self._perfil_inicial)
        )
        self.sw_preferir_batch = ctk.CTkSwitch(
            container,
            text="Preferir pacote de temporada (Batch)",
            variable=self._var_preferir_batch,
            font=(fonte, 11),
            text_color=str(CORES["texto_principal"]),
            progress_color=str(CORES["destaque_azul"]),
        )
        self.sw_preferir_batch.pack(fill="x", padx=14, pady=(8, 4))

        self._var_whisper = ctk.BooleanVar(value=self._perfil_inicial.enable_whisper)
        self.chk_whisper = ctk.CTkCheckBox(
            container,
            text="Ativar Whisperfile se o video vier sem legenda",
            variable=self._var_whisper,
            font=(fonte, 11),
            text_color=str(CORES["texto_principal"]),
            fg_color=str(CORES["destaque_azul"]),
            hover_color=str(CORES["destaque_azul_hover"]),
        )
        self.chk_whisper.pack(fill="x", padx=14, pady=(4, 12))

        rodape = ctk.CTkFrame(container, fg_color="transparent")
        rodape.pack(fill="x", side="bottom", padx=14, pady=(4, 14))

        criar_botao(
            rodape,
            "Cancelar",
            self.destroy,
            estilo="secundario",
            largura=100,
            altura=30,
        ).pack(side="right", padx=(6, 0))

        criar_botao(
            rodape,
            "Salvar Perfil",
            self._salvar,
            estilo="sucesso",
            largura=120,
            altura=30,
        ).pack(side="right")

    def _criar_linha_dropdown(
        self, pai: Any, rotulo: str, opcoes: list[str], atual: str
    ) -> ctk.CTkOptionMenu:
        linha = ctk.CTkFrame(pai, fg_color="transparent")
        linha.pack(fill="x", padx=14, pady=4)
        criar_label_secao(
            linha, rotulo, tamanho=11, peso="normal", cor_texto=str(CORES["texto_secundario"])
        ).pack(side="left")
        menu = criar_dropdown(linha, opcoes, valor_padrao=atual, largura=180, altura=26)
        menu.pack(side="right")
        return menu

    def _criar_linha_combo(
        self, pai: Any, rotulo: str, opcoes: list[str], atual: str
    ) -> ctk.CTkComboBox:
        linha = ctk.CTkFrame(pai, fg_color="transparent")
        linha.pack(fill="x", padx=14, pady=4)
        criar_label_secao(
            linha, rotulo, tamanho=11, peso="normal", cor_texto=str(CORES["texto_secundario"])
        ).pack(side="left")
        combo = criar_combobox(linha, opcoes, valor_padrao=atual, largura=110, altura=26)
        combo.pack(side="right")
        return combo

    def obter_perfil_construido(self) -> SearchProfileDTO:
        """Constroi o SearchProfileDTO imutavel a partir dos campos preenchidos."""
        return construir_perfil_edicao(
            base=self._perfil_inicial,
            grupos_texto=self.entry_groups.get(),
            resolucao=self.opt_resolution.get(),
            codec=self.opt_codec.get(),
            idioma_legenda=self.opt_lang.get(),
            politica_recap=self.opt_recap.get(),
            whisper_ativo=bool(self._var_whisper.get()),
            aliases_texto=self.entry_aliases.get(),
            episodio_inicial_texto=self.combo_start_ep.get(),
            preferir_batch=bool(self._var_preferir_batch.get()),
        )

    def _salvar(self) -> None:
        perfil = self.obter_perfil_construido()
        if self._on_save is not None:
            self._on_save(self._anilist_id, perfil)
        self.destroy()
