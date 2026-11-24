"""Gestor de metadados tecnicos e acoes de recuperacao do Modo Desenvolvedor no CardEpisodio."""
from __future__ import annotations

import tkinter as tk
from typing import Any, Callable, Optional

from ...contratos_ui import EpisodeViewDTO
from ...presentation.episode_card_presenter import EpisodeCardVM, apresentar_card_episodio
from .tema import CORES
from .widgets_leves import BotaoLeve, LabelLeve


class GestorAcoesDevEpisodio:
    """Isola metadados tecnicos e botao de reset de erro exibidos apenas no Modo Desenvolvedor."""

    def __init__(
        self,
        card: Any,
        acoes_frame: tk.Frame,
        btn_pasta: BotaoLeve,
        estilo_sec: dict[str, Any],
        on_reset_error: Optional[Callable[[str], None]] = None,
    ) -> None:
        self._btn_pasta = btn_pasta
        self._on_reset_error = on_reset_error
        self._dto: Optional[EpisodeViewDTO] = None

        bg_ep = str(CORES["bg_sidebar"])
        self.lbl_dev_meta = LabelLeve(
            card,
            text="",
            font=("Consolas", 9),
            fg_color=bg_ep,
            text_color=str(CORES["texto_escuro"]),
            anchor="w",
        )
        self.btn_reset_erro = BotaoLeve(
            acoes_frame,
            text="Resetar Erro",
            padx=8,
            pady=3,
            command=self._acionar_reset,
            **estilo_sec,
        )

    def _acionar_reset(self) -> None:
        if self._dto is not None and self._on_reset_error is not None:
            self._on_reset_error(self._dto.episode_id)

    def atualizar(
        self,
        dto: EpisodeViewDTO,
        dev_ativo: bool,
        before_acoes: Any,
        vm: Optional[EpisodeCardVM] = None,
    ) -> None:
        """Exibe ou oculta linha de metadados tecnicos e botao Resetar Erro conforme estado dev."""
        self._dto = dto
        modelo = vm or apresentar_card_episodio(dto, CORES, modo_dev=dev_ativo)
        if modelo.dev_meta_texto is not None:
            self.lbl_dev_meta.configure(text=modelo.dev_meta_texto)
            if self.lbl_dev_meta.winfo_manager() != "pack":
                self.lbl_dev_meta.pack(fill="x", padx=10, pady=(0, 3), before=before_acoes)
        elif self.lbl_dev_meta.winfo_manager() == "pack":
            self.lbl_dev_meta.pack_forget()

        if modelo.mostrar_reset_erro:
            self.btn_reset_erro.configure(
                state="normal" if modelo.reset_erro_habilitado else "disabled"
            )
            if self.btn_reset_erro.winfo_manager() != "pack":
                self.btn_reset_erro.pack(side="right", padx=(0, 6), before=self._btn_pasta)
        elif self.btn_reset_erro.winfo_manager() == "pack":
            self.btn_reset_erro.pack_forget()

    def aplicar_tema(self, cores: dict[str, str | int], estilo_sec: dict[str, Any]) -> None:
        """Propaga cores do tema ativo para os componentes dev do card."""
        self.lbl_dev_meta.configure(
            fg_color=str(cores["bg_sidebar"]),
            text_color=str(cores["texto_escuro"]),
        )
        self.btn_reset_erro.configure(**estilo_sec)
