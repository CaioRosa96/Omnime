"""Modal de aviso sobre verificacao de espaco e migracao da pasta da Biblioteca."""
from __future__ import annotations

import customtkinter as ctk

from ...contratos_ui import LibraryMigrationResultDTO
from ...domain.formatadores import formatar_tamanho_bytes
from .base_modal import BaseModalToplevel
from .fabrica_componentes import criar_botao, criar_frame_card, criar_label_secao
from .tema import CORES


class ModalAvisoMigracao(BaseModalToplevel):
    """Tela de aviso exibida ao alterar a pasta da Biblioteca (sucesso ou falta de espaco)."""

    def __init__(self, master, result: LibraryMigrationResultDTO) -> None:
        super().__init__(
            master,
            titulo="Migracao da Biblioteca",
            largura=560,
            altura=390,
            redimensionavel=False,
        )
        self._result = result
        self._construir_widgets()

    def _construir_widgets(self) -> None:
        fonte = str(CORES["fonte_ui"])

        container = criar_frame_card(self, fg_color=str(CORES["bg_sidebar"]))
        container.pack(fill="both", expand=True, padx=14, pady=14)

        if not self._result.has_enough_space:
            titulo = "Espaco Insuficiente no Novo Local"
            cor_titulo = str(CORES["destaque_vermelho"])
            estilo_botao = "perigo"
        elif self._result.success:
            titulo = "Biblioteca Atualizada e Arquivos Movidos"
            cor_titulo = str(CORES["destaque_verde"])
            estilo_botao = "primario"
        else:
            titulo = "Migracao Concluida com Avisos"
            cor_titulo = str(CORES["destaque_ambar"])
            estilo_botao = "primario"

        self.lbl_titulo = criar_label_secao(container, titulo, tamanho=14, cor_texto=cor_titulo)
        self.lbl_titulo.pack(fill="x", padx=14, pady=(12, 6))

        self.lbl_mensagem = ctk.CTkLabel(
            container,
            text=self._result.message,
            font=(fonte, 11),
            text_color=str(CORES["texto_principal"]),
            anchor="w",
            justify="left",
            wraplength=500,
        )
        self.lbl_mensagem.pack(fill="x", padx=14, pady=(0, 8))

        painel_detalhes = criar_frame_card(container)
        painel_detalhes.pack(fill="x", padx=14, pady=(0, 8))

        detalhes = (
            f"Pasta anterior: {self._result.old_library_dir}\n"
            f"Nova pasta: {self._result.new_library_dir}\n"
            f"Downloads temporarios: {self._result.temp_downloads_dir}\n"
            f"Arquivos movidos: {self._result.moved_files_count} | "
            f"Organizacao por pasta de anime mantida"
        )
        ctk.CTkLabel(
            painel_detalhes,
            text=detalhes,
            font=(fonte, 10),
            text_color=str(CORES["texto_secundario"]),
            anchor="w",
            justify="left",
            wraplength=490,
        ).pack(fill="x", padx=10, pady=8)

        texto_espaco = (
            f"Espaco necessario: {formatar_tamanho_bytes(self._result.required_bytes)} | "
            f"Espaco disponivel no destino: {formatar_tamanho_bytes(self._result.available_bytes)}"
        )
        self.lbl_espaco = ctk.CTkLabel(
            container,
            text=texto_espaco,
            font=(fonte, 10, "bold"),
            text_color=str(CORES["texto_principal"]),
            anchor="w",
        )
        self.lbl_espaco.pack(fill="x", padx=14, pady=(0, 6))

        if self._result.errors:
            resumo_erros = "\n".join(self._result.errors[:3])
            ctk.CTkLabel(
                container,
                text=f"Ocorrencias:\n{resumo_erros}",
                font=(fonte, 10),
                text_color=str(CORES["destaque_vermelho"]),
                anchor="w",
                justify="left",
                wraplength=500,
            ).pack(fill="x", padx=14, pady=(0, 6))

        rodape = ctk.CTkFrame(container, fg_color="transparent")
        rodape.pack(fill="x", side="bottom", padx=14, pady=(4, 12))

        self.btn_fechar = criar_botao(
            rodape,
            "Entendi",
            self.destroy,
            estilo=estilo_botao,
            largura=110,
            altura=30,
        )
        self.btn_fechar.pack(side="right")
