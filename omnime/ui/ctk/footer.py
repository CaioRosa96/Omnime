"""Barra inferior com status, barra de progresso, ciclo manual e gaveta de logs."""
from __future__ import annotations

from typing import Callable, Optional
import customtkinter as ctk

from .fabrica_componentes import criar_botao, criar_frame_card
from .tema import CORES

_MAX_LINHAS_CONSOLE = 400


class FooterView(ctk.CTkFrame):
    """Rodape sanfonado com progresso do scheduler e console monoespacado de logs."""

    def __init__(
        self,
        master,
        on_trigger_scheduler: Optional[Callable[[], None]] = None,
        on_open_logs_folder: Optional[Callable[[], None]] = None,
        on_open_dev_tools: Optional[Callable[[], None]] = None,
        on_change_log_level: Optional[Callable[[str], None]] = None,
        dev_mode: bool = False,
    ) -> None:
        super().__init__(
            master,
            fg_color=str(CORES["bg_sidebar"]),
            border_color=str(CORES["borda_card"]),
            border_width=int(CORES["borda_largura"]),
            corner_radius=0,
        )
        self._on_trigger_scheduler = on_trigger_scheduler
        self._on_open_logs_folder = on_open_logs_folder
        self._on_open_dev_tools = on_open_dev_tools
        self._on_change_log_level = on_change_log_level
        self._dev_mode = bool(dev_mode)
        self._logs_visiveis = False
        self._linhas_console = 0
        self._construir_widgets()

    def _construir_widgets(self) -> None:
        fonte = str(CORES["fonte_ui"])
        raio = int(CORES["raio_card"])

        self.progressbar = ctk.CTkProgressBar(
            self,
            fg_color=str(CORES["progressbar_bg"]),
            progress_color=str(CORES["destaque_azul"]),
            corner_radius=0,
            height=6,
        )
        self.progressbar.set(0)
        self.progressbar.pack(fill="x", padx=10, pady=(6, 4))

        linha = ctk.CTkFrame(self, fg_color="transparent")
        linha.pack(fill="x", padx=10, pady=(0, 6))

        self._grupo_dev = ctk.CTkFrame(linha, fg_color="transparent")
        self.btn_logs = criar_botao(
            self._grupo_dev, "Console de Logs", self.toggle_logs, estilo="secundario", largura=126, altura=26
        )
        self.btn_pasta_logs = criar_botao(
            self._grupo_dev, "Pasta de Logs", self._abrir_pasta_logs, estilo="secundario", largura=112, altura=26
        )
        self.btn_ferramentas_dev = criar_botao(
            self._grupo_dev, "Ferramentas Dev", self._abrir_ferramentas_dev, estilo="secundario", largura=126, altura=26
        )

        self.lbl_status = ctk.CTkLabel(
            linha,
            text="Aguardando proximo ciclo do scheduler.",
            font=(fonte, 11),
            text_color=str(CORES["texto_secundario"]),
            anchor="w",
        )
        self.lbl_status.pack(side="left", fill="x", expand=True)

        self.btn_verificar = criar_botao(
            linha,
            "Verificar Agora",
            self._disparar_verificacao,
            estilo="sucesso",
            largura=118,
            altura=26,
        )
        self.btn_verificar.pack(side="right", padx=(8, 0))

        self.lbl_porcentagem = ctk.CTkLabel(
            linha,
            text="0%",
            font=("Consolas", 11, "bold"),
            text_color=str(CORES["texto_principal"]),
        )
        self.lbl_porcentagem.pack(side="right", padx=(8, 4))

        self.frame_gaveta = criar_frame_card(self, fg_color=str(CORES["bg_janela"]), height=160)
        self._barra_gaveta = ctk.CTkFrame(self.frame_gaveta, fg_color="transparent")
        self._barra_gaveta.pack(fill="x", padx=6, pady=(6, 2))
        self.lbl_nivel_log = ctk.CTkLabel(
            self._barra_gaveta, text="Nivel de Log:", font=(fonte, 10), text_color=str(CORES["texto_secundario"])
        )
        self.lbl_nivel_log.pack(side="left", padx=(2, 6))
        self.seg_nivel_log = ctk.CTkSegmentedButton(
            self._barra_gaveta,
            values=["INFO", "DEBUG"],
            command=self._ao_alterar_nivel_log,
            width=112,
            height=22,
            corner_radius=raio,
            font=(fonte, 10, "bold"),
            fg_color=str(CORES["bg_sidebar"]),
            selected_color=str(CORES["destaque_azul"]),
            selected_hover_color=str(CORES["destaque_azul_hover"]),
            unselected_color=str(CORES["bg_card"]),
            unselected_hover_color=str(CORES["bg_card_hover"]),
            text_color=str(CORES["texto_principal"]),
        )
        self.seg_nivel_log.set("INFO")
        self.seg_nivel_log.pack(side="left")
        self.btn_limpar_console = criar_botao(
            self._barra_gaveta, "Limpar Console", self.limpar_console, estilo="secundario", largura=112, altura=22
        )
        self.btn_limpar_console.configure(font=(fonte, 10))
        self.btn_limpar_console.pack(side="right")

        self.txt_console = ctk.CTkTextbox(
            self.frame_gaveta,
            fg_color=str(CORES["bg_console"]),
            text_color=str(CORES["texto_principal"]),
            corner_radius=raio,
            font=("Consolas", 10),
            state="disabled",
            height=115,
        )
        self.txt_console.pack(fill="both", expand=True, padx=4, pady=(0, 4))
        self.definir_modo_desenvolvedor(self._dev_mode)

    def _disparar_verificacao(self) -> None:
        if self._on_trigger_scheduler is not None:
            self._on_trigger_scheduler()

    def _abrir_pasta_logs(self) -> None:
        if self._on_open_logs_folder is not None:
            self._on_open_logs_folder()

    def _abrir_ferramentas_dev(self) -> None:
        if self._on_open_dev_tools is not None:
            self._on_open_dev_tools()

    def _ao_alterar_nivel_log(self, nivel: str) -> None:
        if self._on_change_log_level is not None:
            self._on_change_log_level(nivel)

    def definir_modo_desenvolvedor(self, ativo: bool) -> None:
        """Exibe ou oculta os botoes de console, pasta de logs e ferramentas de desenvolvedor."""
        self._dev_mode = bool(ativo)
        if self._dev_mode:
            self.btn_logs.pack(side="left", padx=(0, 6))
            self.btn_pasta_logs.pack(side="left", padx=(0, 6))
            self.btn_ferramentas_dev.pack(side="left")
            if self._grupo_dev.winfo_manager() != "pack":
                self._grupo_dev.pack(side="left", padx=(0, 10), before=self.lbl_status)
        else:
            for widget in (self.btn_logs, self.btn_pasta_logs, self.btn_ferramentas_dev, self._grupo_dev):
                if widget.winfo_manager() == "pack":
                    widget.pack_forget()
            if self._logs_visiveis:
                self.toggle_logs()
            if self.seg_nivel_log.get() != "INFO":
                self.seg_nivel_log.set("INFO")

    def limpar_console(self) -> None:
        """Limpa todas as linhas exibidas no console do rodape."""
        self.txt_console.configure(state="normal")
        self.txt_console.delete("1.0", "end")
        self.txt_console.configure(state="disabled")
        self._linhas_console = 0

    def toggle_logs(self) -> None:
        """Alterna a exibicao da gaveta retratil de logs no rodape."""
        self._logs_visiveis = not self._logs_visiveis
        if self._logs_visiveis:
            self.frame_gaveta.pack(fill="x", padx=10, pady=(0, 8))
            self.btn_logs.configure(text="Ocultar Logs")
        else:
            self.frame_gaveta.pack_forget()
            self.btn_logs.configure(text="Console de Logs")

    def escrever_log(self, msg: str) -> None:
        """Anexa uma linha de log ao console limitando o historico maximo exibido."""
        novas_linhas = msg.count("\n") + 1
        self.txt_console.configure(state="normal")
        self.txt_console.insert("end", f"{msg}\n")
        self._linhas_console += novas_linhas
        if self._linhas_console > _MAX_LINHAS_CONSOLE:
            excesso = self._linhas_console - _MAX_LINHAS_CONSOLE
            self.txt_console.delete("1.0", f"{excesso + 1}.0")
            self._linhas_console = _MAX_LINHAS_CONSOLE
        self.txt_console.see("end")
        self.txt_console.configure(state="disabled")

    def set_status(self, msg: str) -> None:
        """Atualiza o texto descritivo da barra de status."""
        self.lbl_status.configure(text=msg)

    def set_progresso(self, atual: int, total: int, msg_status: Optional[str] = None) -> None:
        """Atualiza a barra de progresso, porcentagem e opcionalmente a mensagem."""
        razao = 0.0 if total <= 0 else min(1.0, max(0.0, atual / total))
        self.progressbar.set(razao)
        self.lbl_porcentagem.configure(text=f"{int(round(razao * 100))}%")
        if msg_status is not None:
            self.set_status(msg_status)

    def aplicar_tema(self, cores: dict[str, str | int]) -> None:
        """Propaga o tema ativo para todos os elementos do rodape."""
        fonte = str(cores["fonte_ui"])
        raio = int(cores["raio_card"])
        borda = int(cores["borda_largura"])
        self.configure(
            fg_color=str(cores["bg_sidebar"]),
            border_color=str(cores["borda_card"]),
            border_width=borda,
        )
        self.progressbar.configure(
            fg_color=str(cores["progressbar_bg"]),
            progress_color=str(cores["destaque_azul"]),
        )
        for btn in (self.btn_logs, self.btn_pasta_logs, self.btn_ferramentas_dev):
            btn.configure(
                corner_radius=raio,
                fg_color=str(cores["bg_card"]),
                hover_color=str(cores["bg_card_hover"]),
                border_color=str(cores["borda_card"]),
                border_width=borda,
                text_color=str(cores["texto_principal"]),
                font=(fonte, 11),
            )
        self.btn_limpar_console.configure(
            corner_radius=raio,
            fg_color=str(cores["bg_card"]),
            hover_color=str(cores["bg_card_hover"]),
            border_color=str(cores["borda_card"]),
            border_width=borda,
            text_color=str(cores["texto_principal"]),
            font=(fonte, 10),
        )
        self.lbl_nivel_log.configure(font=(fonte, 10), text_color=str(cores["texto_secundario"]))
        self.seg_nivel_log.configure(
            corner_radius=raio,
            font=(fonte, 10, "bold"),
            fg_color=str(cores["bg_sidebar"]),
            selected_color=str(cores["destaque_azul"]),
            selected_hover_color=str(cores["destaque_azul_hover"]),
            unselected_color=str(cores["bg_card"]),
            unselected_hover_color=str(cores["bg_card_hover"]),
            text_color=str(cores["texto_principal"]),
        )
        self.lbl_status.configure(font=(fonte, 11), text_color=str(cores["texto_secundario"]))
        self.lbl_porcentagem.configure(text_color=str(cores["texto_principal"]))
        self.btn_verificar.configure(
            corner_radius=raio,
            fg_color=str(cores["destaque_verde"]),
            hover_color=str(cores["destaque_verde_hover"]),
            text_color=str(cores["btn_destaque_txt"]),
            font=(fonte, 11, "bold"),
        )
        self.frame_gaveta.configure(
            fg_color=str(cores["bg_janela"]),
            border_color=str(cores["borda_card"]),
            border_width=borda,
            corner_radius=raio,
        )
        self.txt_console.configure(
            fg_color=str(cores["bg_console"]),
            text_color=str(cores["texto_principal"]),
            corner_radius=raio,
        )
