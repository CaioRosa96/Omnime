"""Subcomponente visual de armazenamento, pasta temporaria e otimizacao da Biblioteca."""
from __future__ import annotations

from typing import Any, Optional
import customtkinter as ctk

from ...contratos_ui import AppConfigDTO
from .fabrica_componentes import (
    criar_botao,
    criar_campo_caminho,
    criar_frame_card,
    criar_label_secao,
)
from .tema import CORES


class PainelArmazenamentoConfig:
    """Monta e coordena campos de Biblioteca, pasta temporaria/seed e botoes de otimizacao."""

    def __init__(
        self,
        parent: Any,
        modal_pai: Any,
        initial_config: AppConfigDTO,
        controller: Optional[Any] = None,
    ) -> None:
        self._modal = modal_pai
        self._controller = controller
        fonte = str(CORES["fonte_ui"])

        criar_label_secao(parent, "Armazenamento e Biblioteca", tamanho=12).pack(
            fill="x", padx=14, pady=(10, 4)
        )
        card_lib = criar_frame_card(parent)
        card_lib.pack(fill="x", padx=14, pady=4)

        self.entry_library = criar_campo_caminho(
            card_lib,
            "Pasta da Biblioteca Final:",
            initial_config.library_dir,
            pasta=True,
            parent_dialog=modal_pai,
        )
        self.entry_temp_downloads = criar_campo_caminho(
            card_lib,
            "Pasta Temporaria / Seed (vazio = pasta irma):",
            initial_config.temp_downloads_dir,
            pasta=True,
            parent_dialog=modal_pai,
        )

        linha_acoes = ctk.CTkFrame(card_lib, fg_color="transparent")
        linha_acoes.pack(fill="x", padx=14, pady=(4, 4))

        self.btn_deduplicar_hardlinks = criar_botao(
            linha_acoes,
            "Deduplicar Hardlinks",
            self._ao_deduplicar_hardlinks,
            estilo="secundario",
            largura=160,
            altura=26,
        )
        self.btn_deduplicar_hardlinks.pack(side="left", padx=(0, 8))

        self.btn_mover_temp_legado = criar_botao(
            linha_acoes,
            "Mover Temp Legado",
            self._ao_mover_temp_legado,
            estilo="secundario",
            largura=160,
            altura=26,
        )
        self.btn_mover_temp_legado.pack(side="left")

        self.lbl_status_biblioteca = ctk.CTkLabel(
            card_lib,
            text="",
            font=(fonte, 10),
            text_color=str(CORES["texto_secundario"]),
            anchor="w",
            justify="left",
            wraplength=510,
        )
        self.lbl_status_biblioteca.pack(fill="x", padx=14, pady=(2, 8))

    def _definir_ocupado(self, ocupado: bool, mensagem: str) -> None:
        if not self._modal.winfo_exists():
            return
        estado = "disabled" if ocupado else "normal"
        self.btn_deduplicar_hardlinks.configure(state=estado)
        self.btn_mover_temp_legado.configure(state=estado)
        self.lbl_status_biblioteca.configure(text=mensagem)

    def _ao_deduplicar_hardlinks(self) -> None:
        ctrl = self._controller
        if ctrl is None or not hasattr(ctrl, "otimizar_hardlinks_biblioteca"):
            return
        self._definir_ocupado(True, "Verificando arquivos para deduplicacao por hardlink...")

        def _fim(dto: Any) -> None:
            self._definir_ocupado(False, getattr(dto, "mensagem", "Otimizacao concluida."))

        ctrl.otimizar_hardlinks_biblioteca(ao_concluir=_fim)

    def _ao_mover_temp_legado(self) -> None:
        ctrl = self._controller
        if ctrl is None or not hasattr(ctrl, "migrar_temp_downloads_legado"):
            return
        self._definir_ocupado(True, "Verificando pasta _temp_downloads legada...")

        def _fim(dto: Any) -> None:
            self._definir_ocupado(False, getattr(dto, "message", "Verificacao concluida."))

        ctrl.migrar_temp_downloads_legado(ao_concluir=_fim)
