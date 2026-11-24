"""Gestao de integracoes e acoes de download e deteccao de executaveis sidecar."""
from __future__ import annotations

from tkinter import messagebox
from typing import Any, Optional
import customtkinter as ctk

from ...contratos_ui import (
    TOOL_MODE_PORTATIL,
    TOOL_MODE_WINGET,
    TOOL_MPCHC,
    TOOL_TRADUTOR,
    ToolActionResultDTO,
)
from .fabrica_componentes import criar_botao, criar_label_secao
from .tema import CORES


class GestorAcoesSidecar:
    """Gerencia fluxos de deteccao heuristica e download assincrono de ferramentas sidecar."""

    def __init__(
        self,
        janela_mestre: ctk.CTkToplevel,
        entry_mpchc: ctk.CTkEntry,
        entry_tradutor: ctk.CTkEntry,
        barra_progresso: ctk.CTkProgressBar,
        lbl_status: ctk.CTkLabel,
        controller: Optional[Any] = None,
    ) -> None:
        self._janela = janela_mestre
        self._entry_mpchc = entry_mpchc
        self._entry_tradutor = entry_tradutor
        self._barra_progresso = barra_progresso
        self._lbl_status = lbl_status
        self._controller = controller

    def _janela_ativa(self) -> bool:
        try:
            return bool(self._janela.winfo_exists())
        except Exception:
            return False

    def _persistir_caminho(self, tipo: str, caminho: str, python_path: Optional[str] = None) -> None:
        """Persiste imediatamente o caminho detectado ou baixado via controlador."""
        if self._controller and hasattr(self._controller, "registrar_caminho_ferramenta"):
            self._controller.registrar_caminho_ferramenta(tipo, caminho, python_path=python_path)

    def auto_detectar_mpc(self) -> None:
        """Executa a auto-deteccao do executavel do MPC-HC."""
        def _concluido(res: ToolActionResultDTO) -> None:
            if not self._janela_ativa():
                return
            if res.sucesso and res.caminho:
                self._entry_mpchc.delete(0, "end")
                self._entry_mpchc.insert(0, res.caminho)
                self._persistir_caminho(TOOL_MPCHC, res.caminho)
                self._lbl_status.configure(text=f"MPC-HC detectado com sucesso: {res.caminho}")
                messagebox.showinfo("Auto-Detecção", f"MPC-HC localizado:\n{res.caminho}", parent=self._janela)
            else:
                self._lbl_status.configure(text="MPC-HC nao localizado no sistema ou bin/.")
                messagebox.showwarning(
                    "Auto-Detecção", "MPC-HC não foi encontrado nos caminhos padrão.", parent=self._janela
                )

        if self._controller and hasattr(self._controller, "detectar_ferramenta"):
            self._controller.detectar_ferramenta(TOOL_MPCHC, _concluido)
        else:
            messagebox.showinfo("Aviso", "Controlador assincrono nao disponivel no momento.", parent=self._janela)

    def auto_detectar_tradutor(self) -> None:
        """Executa a auto-deteccao do TradutorLegendas26."""
        def _concluido(res: ToolActionResultDTO) -> None:
            if not self._janela_ativa():
                return
            if res.sucesso and res.caminho:
                self._entry_tradutor.delete(0, "end")
                self._entry_tradutor.insert(0, res.caminho)
                self._persistir_caminho(TOOL_TRADUTOR, res.caminho, python_path=res.python_path)
                self._lbl_status.configure(text=f"Tradutor localizado: {res.caminho}")
                messagebox.showinfo("Auto-Detecção", f"Tradutor localizado:\n{res.caminho}", parent=self._janela)
            else:
                self._lbl_status.configure(text="Tradutor nao localizado no sistema ou bin/.")
                messagebox.showwarning(
                    "Auto-Detecção", "Tradutor de Legendas não foi encontrado.", parent=self._janela
                )

        if self._controller and hasattr(self._controller, "detectar_ferramenta"):
            self._controller.detectar_ferramenta(TOOL_TRADUTOR, _concluido)
        else:
            messagebox.showinfo("Aviso", "Controlador assincrono nao disponivel no momento.", parent=self._janela)

    def abrir_dialogo_obter_mpc(self) -> None:
        """Exibe popup para escolha entre versao portatil e instalador winget."""
        popup = ctk.CTkToplevel(self._janela)
        popup.title("Obter MPC-HC")
        popup.geometry("400x220")
        popup.resizable(False, False)
        popup.configure(fg_color=str(CORES["bg_janela"]))
        try:
            popup.transient(self._janela)
            popup.grab_set()
        except Exception:
            pass

        criar_label_secao(popup, "Escolha como deseja obter o MPC-HC:", anchor="center").pack(
            pady=(18, 12)
        )

        def _escolheu_portatil() -> None:
            popup.destroy()
            self.obter_mpc(TOOL_MODE_PORTATIL)

        def _escolheu_winget() -> None:
            popup.destroy()
            self.obter_mpc(TOOL_MODE_WINGET)

        criar_botao(
            popup,
            "Versão Portátil (Rápido e Leve em bin/)",
            _escolheu_portatil,
            estilo="primario",
            altura=34,
        ).pack(fill="x", padx=24, pady=6)

        criar_botao(
            popup,
            "Instalador Oficial Completo (via winget)",
            _escolheu_winget,
            estilo="secundario",
            altura=34,
        ).pack(fill="x", padx=24, pady=6)

    def obter_mpc(self, modo: str) -> None:
        """Dispara o download ou instalacao do MPC-HC no modo indicado."""
        def _progresso(f: float, msg: str) -> None:
            if not self._janela_ativa():
                return
            self._barra_progresso.set(f)
            self._lbl_status.configure(text=msg)

        def _concluido(res: ToolActionResultDTO) -> None:
            if not self._janela_ativa():
                return
            self._barra_progresso.set(1.0 if res.sucesso else 0.0)
            self._lbl_status.configure(text=res.mensagem)
            if res.sucesso and res.caminho:
                self._entry_mpchc.delete(0, "end")
                self._entry_mpchc.insert(0, res.caminho)
                self._persistir_caminho(TOOL_MPCHC, res.caminho)
                messagebox.showinfo("Sucesso", f"MPC-HC configurado com sucesso:\n{res.caminho}", parent=self._janela)
            else:
                messagebox.showerror("Erro", f"Falha ao obter MPC-HC:\n{res.mensagem}", parent=self._janela)

        if self._controller and hasattr(self._controller, "obter_ferramenta"):
            self._controller.obter_ferramenta(TOOL_MPCHC, modo, _progresso, _concluido)
        else:
            messagebox.showinfo("Aviso", "Controlador assincrono nao disponivel no momento.", parent=self._janela)

    def baixar_tradutor(self) -> None:
        """Dispara o download do pacote mais recente do TradutorLegendas26."""
        def _progresso(f: float, msg: str) -> None:
            if not self._janela_ativa():
                return
            self._barra_progresso.set(f)
            self._lbl_status.configure(text=msg)

        def _concluido(res: ToolActionResultDTO) -> None:
            if not self._janela_ativa():
                return
            self._barra_progresso.set(1.0 if res.sucesso else 0.0)
            self._lbl_status.configure(text=res.mensagem)
            if res.sucesso and res.caminho:
                self._entry_tradutor.delete(0, "end")
                self._entry_tradutor.insert(0, res.caminho)
                self._persistir_caminho(TOOL_TRADUTOR, res.caminho, python_path=res.python_path)
                messagebox.showinfo(
                    "Sucesso", f"Tradutor de Legendas configurado com sucesso:\n{res.caminho}", parent=self._janela
                )
            else:
                messagebox.showerror("Erro", f"Falha ao baixar o Tradutor:\n{res.mensagem}", parent=self._janela)

        if self._controller and hasattr(self._controller, "obter_ferramenta"):
            self._controller.obter_ferramenta(
                TOOL_TRADUTOR,
                TOOL_MODE_PORTATIL,
                _progresso,
                _concluido,
            )
        else:
            messagebox.showinfo("Aviso", "Controlador assincrono nao disponivel no momento.", parent=self._janela)
