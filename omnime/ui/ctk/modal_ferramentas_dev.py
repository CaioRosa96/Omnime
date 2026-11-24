"""Modal de ferramentas, atalhos, limpeza de cache e diagnostico para desenvolvedores."""
from __future__ import annotations

from typing import Any, Callable, Mapping, Optional, Union
import customtkinter as ctk

from ...contratos_ui import CacheCleanupResultDTO, DiagnosticoSistemaDTO
from .base_modal import BaseModalToplevel
from .fabrica_componentes import criar_botao, criar_frame_card, criar_label_secao
from ...presentation.diagnostic_formatter import formatar_relatorio_diagnostico
from .tema import CORES


class ModalFerramentasDev(BaseModalToplevel):
    """Janela auxiliar com atalhos de sistema, limpeza de cache e diagnostico tecnico."""

    def __init__(
        self,
        master: Any,
        controller: Any,
        on_clear_visual_cache: Optional[Callable[[], None]] = None,
        get_visual_cache_stats: Optional[Callable[[], Mapping[str, int]]] = None,
    ) -> None:
        super().__init__(
            master,
            titulo="Ferramentas de Desenvolvedor",
            largura=640,
            altura=560,
            min_largura=560,
            min_altura=480,
            redimensionavel=True,
        )
        self._controller = controller
        self._on_clear_visual_cache = on_clear_visual_cache
        self._get_visual_cache_stats = get_visual_cache_stats
        self._confirmando_limpeza = False
        self._ultimo_relatorio = ""
        self._construir_interface()
        self.atualizar_diagnostico()

    def _construir_interface(self) -> None:
        fonte = str(CORES["fonte_ui"])

        criar_label_secao(self, "Atalhos Rapidos e Cache", tamanho=12).pack(
            fill="x", padx=14, pady=(12, 4)
        )
        card_atalhos = criar_frame_card(self)
        card_atalhos.pack(fill="x", padx=14, pady=(0, 8))

        linha_pastas = ctk.CTkFrame(card_atalhos, fg_color="transparent")
        linha_pastas.pack(fill="x", padx=12, pady=(10, 6))
        criar_botao(
            linha_pastas, "Abrir Pasta do Banco", self._abrir_pasta_banco, estilo="secundario", largura=155, altura=28
        ).pack(side="left", padx=(0, 6))
        criar_botao(
            linha_pastas, "Abrir Pasta de Cache", self._abrir_pasta_cache, estilo="secundario", largura=155, altura=28
        ).pack(side="left", padx=(0, 6))
        criar_botao(
            linha_pastas, "Abrir Pasta de Logs", self._abrir_pasta_logs, estilo="secundario", largura=150, altura=28
        ).pack(side="left")

        linha_cache = ctk.CTkFrame(card_atalhos, fg_color="transparent")
        linha_cache.pack(fill="x", padx=12, pady=(4, 6))
        self.btn_limpar_cache = criar_botao(
            linha_cache,
            "Limpar Cache de Temporada e Capas",
            self._ao_clicar_limpar_cache,
            estilo="secundario",
            largura=240,
            altura=28,
        )
        self.btn_limpar_cache.pack(side="left", padx=(0, 6))
        self.btn_cancelar_limpeza = criar_botao(
            linha_cache,
            "Cancelar",
            self._cancelar_confirmacao_limpeza,
            estilo="secundario",
            largura=90,
            altura=28,
        )

        self.lbl_feedback = ctk.CTkLabel(
            card_atalhos,
            text="",
            font=(fonte, 10),
            text_color=str(CORES["texto_secundario"]),
            anchor="w",
        )
        self.lbl_feedback.pack(fill="x", padx=12, pady=(0, 8))

        cab_diag = ctk.CTkFrame(self, fg_color="transparent")
        cab_diag.pack(fill="x", padx=14, pady=(4, 4))
        criar_label_secao(cab_diag, "Diagnostico do Sistema", tamanho=12).pack(side="left")
        criar_botao(
            cab_diag, "Copiar Relatorio", self._copiar_relatorio, estilo="secundario", largura=126, altura=26
        ).pack(side="right", padx=(6, 0))
        self.btn_atualizar_diag = criar_botao(
            cab_diag, "Atualizar Diagnostico", self.atualizar_diagnostico, estilo="primario", largura=154, altura=26
        )
        self.btn_atualizar_diag.pack(side="right")

        card_diag = criar_frame_card(self)
        card_diag.pack(fill="both", expand=True, padx=14, pady=(0, 8))
        self.txt_diagnostico = ctk.CTkTextbox(
            card_diag,
            fg_color=str(CORES["bg_console"]),
            text_color=str(CORES["texto_principal"]),
            corner_radius=int(CORES["raio_card"]),
            font=("Consolas", 10),
            state="disabled",
        )
        self.txt_diagnostico.pack(fill="both", expand=True, padx=8, pady=8)

        rodape = ctk.CTkFrame(self, fg_color="transparent")
        rodape.pack(fill="x", side="bottom", padx=14, pady=(0, 12))
        criar_botao(rodape, "Fechar", self.destroy, estilo="secundario", largura=100, altura=28).pack(side="right")

    def _abrir_pasta_banco(self) -> None:
        if self._controller is not None:
            self._controller.abrir_pasta_banco()

    def _abrir_pasta_cache(self) -> None:
        if self._controller is not None:
            self._controller.abrir_pasta_cache()

    def _abrir_pasta_logs(self) -> None:
        if self._controller is not None:
            self._controller.open_logs_folder()

    def _restaurar_botao_limpeza(self) -> None:
        self._confirmando_limpeza = False
        if self.btn_cancelar_limpeza.winfo_manager() == "pack":
            self.btn_cancelar_limpeza.pack_forget()
        self.btn_limpar_cache.configure(
            text="Limpar Cache de Temporada e Capas",
            fg_color=str(CORES["bg_card"]),
            hover_color=str(CORES["bg_card_hover"]),
            text_color=str(CORES["texto_principal"]),
            state="normal",
        )

    def _cancelar_confirmacao_limpeza(self) -> None:
        self._restaurar_botao_limpeza()
        self.lbl_feedback.configure(text="Limpeza de cache cancelada.")

    def _ao_clicar_limpar_cache(self) -> None:
        if not self._confirmando_limpeza:
            self._confirmando_limpeza = True
            self.btn_limpar_cache.configure(
                text="Confirmar Limpeza?",
                fg_color=str(CORES["destaque_vermelho"]),
                hover_color=str(CORES["destaque_vermelho_hover"]),
                text_color=str(CORES["btn_destaque_txt"]),
            )
            if self.btn_cancelar_limpeza.winfo_manager() != "pack":
                self.btn_cancelar_limpeza.pack(side="left")
            self.lbl_feedback.configure(
                text="Clique em 'Confirmar Limpeza?' para apagar temporada_cache.json e capas em disco."
            )
            return

        self._restaurar_botao_limpeza()
        self.btn_limpar_cache.configure(state="disabled")
        self.lbl_feedback.configure(text="Limpando cache em disco e memoria...")
        if self._on_clear_visual_cache is not None:
            self._on_clear_visual_cache()

        def _ao_concluir(resumo: Union[CacheCleanupResultDTO, Mapping[str, int]]) -> None:
            if not self.winfo_exists():
                return
            if self._on_clear_visual_cache is not None:
                self._on_clear_visual_cache()
            self.btn_limpar_cache.configure(state="normal")
            if isinstance(resumo, CacheCleanupResultDTO):
                capas = int(resumo.capas_removidas)
                temp = "removido" if resumo.cache_temporada_removido else "ausente"
            else:
                capas = int((resumo or {}).get("capas_removidas", 0))
                temp = "removido" if (resumo or {}).get("cache_temporada_removido") else "ausente"
            self.lbl_feedback.configure(
                text=f"Cache limpo ({capas} capa(s) removida(s), cache temporada {temp}). Ressincronizando..."
            )
            self.atualizar_diagnostico()

        if self._controller is not None:
            self._controller.limpar_cache_temporada_e_capas(_ao_concluir)

    def _escrever_texto_diagnostico(self, texto: str) -> None:
        self._ultimo_relatorio = texto
        self.txt_diagnostico.configure(state="normal")
        self.txt_diagnostico.delete("1.0", "end")
        self.txt_diagnostico.insert("1.0", texto)
        self.txt_diagnostico.configure(state="disabled")

    def atualizar_diagnostico(self) -> None:
        """Solicita diagnostico atualizado ao controlador sem bloquear a thread da UI."""
        self._escrever_texto_diagnostico("Coletando diagnostico do sistema...")

        def _ao_concluir(dados: Union[DiagnosticoSistemaDTO, Mapping[str, Any]]) -> None:
            if not self.winfo_exists():
                return
            stats = self._get_visual_cache_stats() if self._get_visual_cache_stats is not None else None
            relatorio = formatar_relatorio_diagnostico(dados or {}, stats_cache=stats)
            self._escrever_texto_diagnostico(relatorio)

        if self._controller is not None:
            self._controller.obter_diagnostico_sistema(_ao_concluir)

    def _copiar_relatorio(self) -> None:
        if not self._ultimo_relatorio:
            return
        try:
            self.clipboard_clear()
            self.clipboard_append(self._ultimo_relatorio)
            self.lbl_feedback.configure(text="Relatorio de diagnostico copiado para a area de transferencia.")
        except Exception:
            self.lbl_feedback.configure(text="Nao foi possivel copiar para a area de transferencia.")
