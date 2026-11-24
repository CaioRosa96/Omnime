"""Barra superior da interface do Omnime com temporada, filtro e acoes globais."""
from __future__ import annotations

from typing import Callable, Optional
import customtkinter as ctk

from ... import __version__
from ...presentation.profile_options import (
    gerar_opcoes_temporada,
    obter_temporada_atual,
    parsear_temporada_selecionada,
)
from .fabrica_componentes import criar_botao, criar_dropdown
from .tema import CORES

_DEBOUNCE_BUSCA_MS = 200


class HeaderView(ctk.CTkFrame):
    """Cabecalho principal com identidade visual, seletor de temporada, busca e comandos."""

    def __init__(
        self,
        master,
        on_sync_season: Optional[Callable[[str, int], None]] = None,
        on_search_change: Optional[Callable[[str], None]] = None,
        on_open_theme: Optional[Callable[[], None]] = None,
        on_open_settings: Optional[Callable[[], None]] = None,
        on_global_search: Optional[Callable[[str], None]] = None,
    ) -> None:
        super().__init__(
            master,
            fg_color=str(CORES["bg_sidebar"]),
            border_color=str(CORES["borda_card"]),
            border_width=int(CORES["borda_largura"]),
            height=54,
            corner_radius=0,
        )
        self.pack_propagate(False)
        self._on_sync_season = on_sync_season
        self._on_search_change = on_search_change
        self._on_open_theme = on_open_theme
        self._on_open_settings = on_open_settings
        self._on_global_search = on_global_search
        self._debounce_busca_id: Optional[str] = None
        self._ultimo_termo_emitido = ""
        self._construir_widgets()

    def _construir_widgets(self) -> None:
        fonte, raio, borda = str(CORES["fonte_ui"]), int(CORES["raio_card"]), int(CORES["borda_largura"])

        self.lbl_logo = ctk.CTkLabel(
            self, text="OMNIME", font=(fonte, 20, "bold"), text_color=str(CORES["texto_principal"])
        )
        self.lbl_logo.pack(side="left", padx=(14, 6), pady=8)

        self.lbl_sep = ctk.CTkLabel(self, text="|", font=(fonte, 14), text_color=str(CORES["texto_escuro"]))
        self.lbl_sep.pack(side="left", padx=2)

        self.lbl_sub = ctk.CTkLabel(
            self, text="Gerenciador de Temporada", font=(fonte, 12), text_color=str(CORES["texto_secundario"])
        )
        self.lbl_sub.pack(side="left", padx=(4, 8))

        self.badge_versao = ctk.CTkLabel(
            self,
            text=f"v{__version__}",
            font=("Consolas", 10),
            fg_color=str(CORES["bg_card"]),
            text_color=str(CORES["texto_secundario"]),
            corner_radius=raio,
            width=48,
            height=20,
        )
        self.badge_versao.pack(side="left", padx=4)

        self.lbl_status = ctk.CTkLabel(
            self, text="Pronto", font=("Consolas", 10), text_color=str(CORES["texto_secundario"])
        )
        self.lbl_status.pack(side="left", padx=(10, 6))

        self.btn_config = criar_botao(
            self, "Config", self._disparar_settings, estilo="secundario", largura=76, altura=28
        )
        self.btn_config.pack(side="right", padx=(4, 12), pady=10)
        self.btn_tema = criar_botao(
            self, "Tema", self._disparar_tema, estilo="secundario", largura=72, altura=28
        )
        self.btn_tema.pack(side="right", padx=3, pady=10)

        self.btn_sync = criar_botao(
            self, "Sincronizar", self._disparar_sync, estilo="primario", largura=96, altura=28
        )
        self.btn_sync.pack(side="right", padx=4, pady=10)

        self.entry_busca = ctk.CTkEntry(
            self,
            width=190,
            height=28,
            corner_radius=raio,
            border_width=borda,
            border_color=str(CORES["borda_card"]),
            fg_color=str(CORES["combo_bg"]),
            text_color=str(CORES["texto_principal"]),
            placeholder_text="Filtrar por titulo...",
            font=(fonte, 11),
        )
        self.entry_busca.pack(side="right", padx=6, pady=10)
        self.entry_busca.bind("<KeyRelease>", self._ao_digitar_busca)
        self.entry_busca.bind("<Return>", self._ao_pressionar_enter_busca)

        estacao_atual, ano_atual = obter_temporada_atual()
        opcoes_temporada = gerar_opcoes_temporada(ano_atual)
        self.opt_temporada = criar_dropdown(
            self,
            opcoes_temporada,
            comando=lambda _: self._disparar_sync(),
            valor_padrao=f"{estacao_atual} {ano_atual}",
            largura=130,
            altura=28,
        )
        self.opt_temporada.pack(side="right", padx=4, pady=10)

    def _ao_digitar_busca(self, _event=None) -> None:
        if self._debounce_busca_id is not None:
            try:
                self.after_cancel(self._debounce_busca_id)
            except Exception:
                pass
            self._debounce_busca_id = None
        if self._on_search_change is not None:
            self._debounce_busca_id = self.after(_DEBOUNCE_BUSCA_MS, self._emitir_busca_debounced)

    def _emitir_busca_debounced(self) -> None:
        self._debounce_busca_id = None
        if not self.winfo_exists():
            return
        termo = self.obter_termo_busca()
        if termo == self._ultimo_termo_emitido:
            return
        self._ultimo_termo_emitido = termo
        if self._on_search_change is not None:
            self._on_search_change(termo)

    def _ao_pressionar_enter_busca(self, _event=None) -> None:
        if self._debounce_busca_id is not None:
            try:
                self.after_cancel(self._debounce_busca_id)
            except Exception:
                pass
            self._debounce_busca_id = None
        termo = self.obter_termo_busca()
        if termo and self._on_global_search is not None:
            self._on_global_search(termo)

    def _disparar_sync(self) -> None:
        if self._on_sync_season is not None:
            season, year = self.obter_temporada_selecionada()
            self._on_sync_season(season, year)

    def _disparar_tema(self) -> None:
        if self._on_open_theme is not None:
            self._on_open_theme()

    def _disparar_settings(self) -> None:
        if self._on_open_settings is not None:
            self._on_open_settings()

    def obter_temporada_selecionada(self) -> tuple[str, int]:
        """Retorna o par (estacao_uppercase, ano) atualmente selecionado."""
        return parsear_temporada_selecionada(self.opt_temporada.get())

    def obter_termo_busca(self) -> str:
        """Retorna o texto atual do campo de busca normalizado."""
        return self.entry_busca.get().strip()

    def set_status(self, texto: str, cor: str | None = None) -> None:
        """Atualiza o indicador textual de status no cabecalho."""
        self.lbl_status.configure(text=texto, text_color=cor or str(CORES["texto_secundario"]))

    def aplicar_tema(self, cores: dict[str, str | int]) -> None:
        """Atualiza cores e fontes dos widgets do cabecalho conforme o tema ativo."""
        fonte, raio, borda = str(cores["fonte_ui"]), int(cores["raio_card"]), int(cores["borda_largura"])
        self.configure(fg_color=str(cores["bg_sidebar"]), border_color=str(cores["borda_card"]), border_width=borda)
        self.lbl_logo.configure(font=(fonte, 20, "bold"), text_color=str(cores["texto_principal"]))
        self.lbl_sep.configure(font=(fonte, 14), text_color=str(cores["texto_escuro"]))
        self.lbl_sub.configure(font=(fonte, 12), text_color=str(cores["texto_secundario"]))
        self.badge_versao.configure(
            fg_color=str(cores["bg_card"]), text_color=str(cores["texto_secundario"]), corner_radius=raio
        )
        self.lbl_status.configure(text_color=str(cores["texto_secundario"]))
        self.entry_busca.configure(
            corner_radius=raio, border_width=borda, border_color=str(cores["borda_card"]),
            fg_color=str(cores["combo_bg"]), text_color=str(cores["texto_principal"]), font=(fonte, 11),
        )
        self.opt_temporada.configure(
            corner_radius=raio, fg_color=str(cores["combo_bg"]), button_color=str(cores["combo_btn"]),
            button_hover_color=str(cores["bg_card_hover"]), text_color=str(cores["texto_principal"]), font=(fonte, 11),
        )
        self.btn_sync.configure(
            corner_radius=raio, font=(fonte, 11, "bold"), fg_color=str(cores["destaque_azul"]),
            hover_color=str(cores["destaque_azul_hover"]), text_color=str(cores["btn_destaque_txt"]),
        )
        for btn in (self.btn_tema, self.btn_config):
            btn.configure(
                corner_radius=raio, fg_color=str(cores["bg_card"]), hover_color=str(cores["bg_card_hover"]),
                border_color=str(cores["borda_card"]), border_width=borda, text_color=str(cores["texto_principal"]), font=(fonte, 11),
            )
