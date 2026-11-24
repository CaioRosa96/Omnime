"""Modal de confirmacao de conclusao de episodio com opcao de exclusao de video."""
from __future__ import annotations

from typing import Callable, Optional
import customtkinter as ctk

from .base_modal import BaseModalToplevel
from .fabrica_componentes import criar_botao, criar_frame_card, criar_label_secao
from .tema import CORES


class ModalConfirmacaoConclusao(BaseModalToplevel):
    """Janela de confirmacao para concluir episodio e liberar espaco em disco."""

    def __init__(
        self,
        master,
        titulo_episodio: str,
        possui_arquivo_video: bool = False,
        sempre_excluir_padrao: bool = False,
        on_confirm: Optional[Callable[[bool, bool], None]] = None,
    ) -> None:
        super().__init__(
            master,
            titulo="Confirmar Conclusao",
            largura=480,
            altura=290,
            redimensionavel=False,
        )
        self._titulo_episodio = titulo_episodio
        self._possui_arquivo_video = possui_arquivo_video
        self._sempre_excluir_padrao = sempre_excluir_padrao
        self._on_confirm = on_confirm

        self._construir_widgets()

    def _construir_widgets(self) -> None:
        fonte = str(CORES["fonte_ui"])

        container = criar_frame_card(self, fg_color=str(CORES["bg_sidebar"]))
        container.pack(fill="both", expand=True, padx=14, pady=14)

        criar_label_secao(container, "Confirmar Conclusao de Episodio", tamanho=14).pack(
            fill="x", padx=14, pady=(12, 4)
        )

        ctk.CTkLabel(
            container,
            text=f"Deseja marcar como concluido:\n{self._titulo_episodio}?",
            font=(fonte, 11),
            text_color=str(CORES["texto_secundario"]),
            anchor="w",
            justify="left",
            wraplength=420,
        ).pack(fill="x", padx=14, pady=(0, 10))

        self.chk_excluir_atual = ctk.CTkCheckBox(
            container,
            text="Excluir o arquivo de video deste episodio (liberar espaco)",
            font=(fonte, 11),
            text_color=str(CORES["texto_principal"]),
            fg_color=str(CORES["destaque_azul"]),
            hover_color=str(CORES["destaque_azul_hover"]),
            border_color=str(CORES["borda_card"]),
            corner_radius=4,
        )
        if self._possui_arquivo_video:
            self.chk_excluir_atual.select()
        else:
            self.chk_excluir_atual.deselect()
            self.chk_excluir_atual.configure(state="disabled", text="Nenhum arquivo local encontrado para excluir")
        self.chk_excluir_atual.pack(fill="x", padx=14, pady=(2, 6))

        self.chk_sempre_excluir = ctk.CTkCheckBox(
            container,
            text="Sempre excluir o episodio ao concluir (lembrar escolha)",
            font=(fonte, 11),
            text_color=str(CORES["texto_principal"]),
            fg_color=str(CORES["destaque_azul"]),
            hover_color=str(CORES["destaque_azul_hover"]),
            border_color=str(CORES["borda_card"]),
            corner_radius=4,
        )
        if self._sempre_excluir_padrao:
            self.chk_sempre_excluir.select()
        else:
            self.chk_sempre_excluir.deselect()
        self.chk_sempre_excluir.pack(fill="x", padx=14, pady=(2, 2))

        ctk.CTkLabel(
            container,
            text="Esta opcao pode ser desfeita ou configurada a qualquer momento no menu Config.",
            font=(fonte, 9),
            text_color=str(CORES["texto_escuro"]),
            anchor="w",
        ).pack(fill="x", padx=14, pady=(0, 8))

        rodape = ctk.CTkFrame(container, fg_color="transparent")
        rodape.pack(fill="x", side="bottom", padx=14, pady=(4, 12))

        criar_botao(
            rodape,
            "Cancelar",
            self.destroy,
            estilo="secundario",
            largura=90,
            altura=30,
        ).pack(side="right", padx=(6, 0))

        criar_botao(
            rodape,
            "Confirmar Conclusao",
            self._confirmar,
            estilo="sucesso",
            largura=150,
            altura=30,
        ).pack(side="right")

    def _confirmar(self) -> None:
        excluir = bool(self.chk_excluir_atual.get()) if self._possui_arquivo_video else False
        sempre = bool(self.chk_sempre_excluir.get())
        if self._on_confirm is not None:
            self._on_confirm(excluir, sempre)
        self.destroy()
