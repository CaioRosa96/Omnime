"""Barra lateral de navegacao e monitoramento de integracoes externas."""
from __future__ import annotations

from typing import Callable, Optional
import customtkinter as ctk

from ...contratos_ui import SystemStatusDTO
from ...presentation.sidebar_counters import (
    ABAS_NAVEGACAO,
    SERVICOS_UI,
    apresentar_status_sidebar,
    formatar_rotulo_aba_sidebar,
)
from .fabrica_componentes import criar_botao, criar_frame_card, criar_label_secao
from .tema import CORES

_ABAS_NAVEGACAO = ABAS_NAVEGACAO
_SERVICOS_UI = SERVICOS_UI


class SidebarView(ctk.CTkFrame):
    """Painel esquerdo fixo com abas principais, contadores e status de servicos."""

    def __init__(
        self,
        master,
        on_select_tab: Optional[Callable[[str], None]] = None,
        on_toggle_scheduler: Optional[Callable[[bool], None]] = None,
    ) -> None:
        super().__init__(
            master,
            width=232,
            fg_color=str(CORES["bg_sidebar"]),
            border_color=str(CORES["borda_card"]),
            border_width=int(CORES["borda_largura"]),
            corner_radius=0,
        )
        self.pack_propagate(False)
        self._on_select_tab = on_select_tab
        self._on_toggle_scheduler = on_toggle_scheduler
        self._aba_ativa = "grade"
        self._scheduler_ativo = True
        self._ultimo_status: Optional[SystemStatusDTO] = None
        self._contadores = {"grade": 0, "watchlist": 0, "em_andamento": 0, "downloads": 0}
        self._botoes_aba: dict[str, ctk.CTkButton] = {}
        self._labels_rotulo = dict(_ABAS_NAVEGACAO)
        self._labels_status: dict[str, ctk.CTkLabel] = {}
        self._labels_svc_nome: list[ctk.CTkLabel] = []
        self._construir_widgets()

    def _construir_widgets(self) -> None:
        fonte, raio = str(CORES["fonte_ui"]), int(CORES["raio_card"])

        self.lbl_nav = criar_label_secao(
            self, "NAVEGACAO", tamanho=10, cor_texto=str(CORES["texto_escuro"])
        )
        self.lbl_nav.pack(fill="x", padx=14, pady=(14, 6))

        for chave, rotulo in _ABAS_NAVEGACAO:
            btn = ctk.CTkButton(
                self, text=rotulo, height=34, anchor="w", corner_radius=raio,
                font=(fonte, 12), command=lambda c=chave: self._clicar_aba(c),
            )
            btn.pack(fill="x", padx=12, pady=3)
            self._botoes_aba[chave] = btn

        self._atualizar_estilo_abas(CORES)

        self.frame_integracoes = criar_frame_card(self, fg_color=str(CORES["bg_card"]))
        self.frame_integracoes.pack(side="bottom", fill="x", padx=12, pady=12)

        self.lbl_titulo_int = criar_label_secao(
            self.frame_integracoes, "Status das Integracoes", tamanho=11
        )
        self.lbl_titulo_int.pack(fill="x", padx=10, pady=(10, 6))

        for chave_svc, nome_svc in _SERVICOS_UI:
            linha = ctk.CTkFrame(self.frame_integracoes, fg_color="transparent")
            linha.pack(fill="x", padx=10, pady=2)
            lbl_nome = ctk.CTkLabel(linha, text=nome_svc, font=(fonte, 10), text_color=str(CORES["texto_secundario"]))
            lbl_nome.pack(side="left")
            self._labels_svc_nome.append(lbl_nome)
            lbl_val = ctk.CTkLabel(linha, text="[--]", font=("Consolas", 10, "bold"), text_color=str(CORES["texto_escuro"]))
            lbl_val.pack(side="right")
            self._labels_status[chave_svc] = lbl_val

        self.btn_toggle_scheduler = criar_botao(
            self.frame_integracoes,
            "Pausar Scheduler",
            self._alternar_scheduler,
            estilo="secundario",
            altura=26,
        )
        self.btn_toggle_scheduler.pack(fill="x", padx=10, pady=(8, 10))

    def _clicar_aba(self, aba: str) -> None:
        if aba == self._aba_ativa:
            return
        self.selecionar_aba(aba)
        if self._on_select_tab is not None:
            self._on_select_tab(aba)

    def _alternar_scheduler(self) -> None:
        if self._on_toggle_scheduler is not None:
            self._on_toggle_scheduler(not self._scheduler_ativo)

    def selecionar_aba(self, aba: str) -> None:
        """Destaca visualmente a aba selecionada na navegacao lateral."""
        if aba in self._botoes_aba and aba != self._aba_ativa:
            anterior = self._aba_ativa
            self._aba_ativa = aba
            self._atualizar_estilo_abas(CORES, chaves=(anterior, aba))

    def atualizar_contadores(
        self, total_grade: int, total_watchlist: int, total_downloads: int = 0, total_em_andamento: int = 0
    ) -> None:
        """Atualiza os contadores exibidos nos botoes da navegacao."""
        self._contadores = {
            "grade": total_grade, "watchlist": total_watchlist,
            "em_andamento": total_em_andamento, "downloads": total_downloads,
        }
        for chave, btn in self._botoes_aba.items():
            qtd = self._contadores[chave]
            rotulo = self._labels_rotulo[chave]
            btn.configure(text=formatar_rotulo_aba_sidebar(rotulo, qtd))

    def atualizar_status_sistema(self, status: SystemStatusDTO) -> None:
        """Atualiza os indicadores visuais das integracoes externas e do scheduler."""
        self._ultimo_status = status
        vm = apresentar_status_sidebar(status, CORES)
        self._scheduler_ativo = vm.scheduler_ativo
        for chave, (texto, cor) in vm.badges.items():
            self._labels_status[chave].configure(text=texto, text_color=cor)
        self.btn_toggle_scheduler.configure(text=vm.botao_scheduler_texto)

    def _atualizar_estilo_abas(
        self, cores: dict[str, str | int], chaves: Optional[tuple[str, ...]] = None
    ) -> None:
        fonte, raio = str(cores["fonte_ui"]), int(cores["raio_card"])
        alvos = chaves if chaves is not None else tuple(self._botoes_aba.keys())
        for chave in alvos:
            btn = self._botoes_aba.get(chave)
            if btn is None:
                continue
            ativo = chave == self._aba_ativa
            btn.configure(
                corner_radius=raio, font=(fonte, 12, "bold" if ativo else "normal"),
                fg_color=str(cores["destaque_azul"] if ativo else cores["bg_card"]),
                hover_color=str(cores["destaque_azul_hover"] if ativo else cores["bg_card_hover"]),
                text_color=str(cores["btn_destaque_txt"] if ativo else cores["texto_principal"]),
            )

    def aplicar_tema(self, cores: dict[str, str | int]) -> None:
        """Propaga o tema ativo para toda a barra lateral."""
        fonte, raio, borda = str(cores["fonte_ui"]), int(cores["raio_card"]), int(cores["borda_largura"])
        self.configure(fg_color=str(cores["bg_sidebar"]), border_color=str(cores["borda_card"]), border_width=borda)
        self.lbl_nav.configure(font=(fonte, 10, "bold"), text_color=str(cores["texto_escuro"]))
        self._atualizar_estilo_abas(cores)
        self.frame_integracoes.configure(
            fg_color=str(cores["bg_card"]), border_color=str(cores["borda_card"]),
            border_width=borda, corner_radius=raio,
        )
        self.lbl_titulo_int.configure(font=(fonte, 11, "bold"), text_color=str(cores["texto_principal"]))
        for lbl in self._labels_svc_nome:
            lbl.configure(font=(fonte, 10), text_color=str(cores["texto_secundario"]))
        self.btn_toggle_scheduler.configure(
            corner_radius=raio, font=(fonte, 11), fg_color=str(cores["bg_card_hover"]),
            hover_color=str(cores["destaque_azul"]), text_color=str(cores["texto_principal"]),
        )
        if self._ultimo_status is not None:
            self.atualizar_status_sistema(self._ultimo_status)
        else:
            for lbl in self._labels_status.values():
                lbl.configure(text_color=str(cores["texto_escuro"]))
