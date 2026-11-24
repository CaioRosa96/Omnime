"""Janela modal para listagem e selecao explicita de temas visuais no Omnime."""
from __future__ import annotations

from typing import Callable, Optional
import customtkinter as ctk

from ...presentation.theme_tokens import TEMAS, TEMAS_SUPORTADOS
from .base_modal import BaseModalToplevel
from .fabrica_componentes import criar_botao, criar_frame_card, criar_label_secao
from .tema import CORES, obter_tema_ativo


class ModalTemas(BaseModalToplevel):
    """Dialogo exibindo os temas disponiveis com destaque para o tema ativo."""

    def __init__(
        self,
        master,
        on_select_theme: Optional[Callable[[str], object]] = None,
    ) -> None:
        super().__init__(
            master,
            titulo="Omnime - Escolher Tema",
            largura=460,
            altura=350,
            min_largura=420,
            min_altura=320,
            redimensionavel=False,
            capturar_foco=False,
        )
        self.after(50, self.focus)

        self._on_select_theme = on_select_theme
        self._botoes_tema: dict[str, ctk.CTkButton] = {}
        self._construir_interface()

    def _construir_interface(self) -> None:
        fonte = str(CORES["fonte_ui"])
        ativo_atual = obter_tema_ativo()

        criar_label_secao(self, "Selecionar Tema Visual", tamanho=14, anchor="center").pack(pady=(14, 2))
        ctk.CTkLabel(
            self,
            text="Escolha uma paleta abaixo para aplicar imediatamente na interface.",
            font=(fonte, 11),
            text_color=str(CORES["texto_secundario"]),
        ).pack(pady=(0, 10))

        container = criar_frame_card(self, fg_color=str(CORES["bg_sidebar"]))
        container.pack(fill="both", expand=True, padx=14, pady=(0, 14))

        for info in TEMAS_SUPORTADOS:
            chave, nome_exibicao, descricao = info.chave, info.nome, info.descricao
            if chave not in TEMAS:
                continue
            ativo = chave == ativo_atual
            card = criar_frame_card(
                container,
                fg_color=str(CORES["bg_card_hover"] if ativo else CORES["bg_card"]),
                cor_borda=str(CORES["destaque_azul"] if ativo else CORES["borda_card"]),
                height=56,
            )
            card.pack(fill="x", padx=10, pady=5)
            card.pack_propagate(False)

            col_txt = ctk.CTkFrame(card, fg_color="transparent")
            col_txt.pack(side="left", fill="both", expand=True, padx=10, pady=6)
            titulo = f"{nome_exibicao} [ATIVO]" if ativo else nome_exibicao
            ctk.CTkLabel(
                col_txt,
                text=titulo,
                font=(fonte, 12, "bold" if ativo else "normal"),
                text_color=str(CORES["texto_principal"]),
                anchor="w",
            ).pack(fill="x")
            ctk.CTkLabel(
                col_txt,
                text=descricao,
                font=(fonte, 10),
                text_color=str(CORES["texto_secundario"]),
                anchor="w",
            ).pack(fill="x")

            btn = criar_botao(
                card,
                "Ativo" if ativo else "Aplicar",
                self._criar_handler_tema(chave),
                estilo="sucesso" if ativo else "primario",
                largura=78,
                altura=28,
            )
            btn.pack(side="right", padx=10)
            self._botoes_tema[chave] = btn

    def _criar_handler_tema(self, chave: str) -> Callable[[], None]:
        def _acionar() -> None:
            self._selecionar_tema(chave)

        return _acionar

    def _selecionar_tema(self, chave: str) -> None:
        if self._on_select_theme is not None:
            self._on_select_theme(chave)
        self.destroy()
