"""Gestor de interface para busca, confirmacao e substituicao de versao PT no card de episodio."""
from __future__ import annotations

from tkinter import messagebox
from typing import Any, Mapping, Optional
import customtkinter as ctk

from ...contratos_ui import EpisodeViewDTO
from ...presentation.episode_card_presenter import EpisodeCardVM, apresentar_card_episodio
from .tema import CORES


class GestorSubstituicaoPt:
    """Controla o botao superior esquerdo e a badge de origem da legenda no card do episodio."""

    def __init__(
        self,
        janela: Any,
        btn_pt: ctk.CTkButton,
        lbl_fonte: ctk.CTkLabel,
        controller: Optional[Any] = None,
    ) -> None:
        self._janela = janela
        self._btn_pt = btn_pt
        self._lbl_fonte = lbl_fonte
        self._controller = controller
        self._dto: Optional[EpisodeViewDTO] = None
        self._estado: str = "NEUTRO"
        self._texto_vermelho: str = "Nao Encontrado"

    def definir_controller(self, controller: Any) -> None:
        self._controller = controller

    @property
    def estado_busca(self) -> str:
        """Retorna o estado visual corrente da busca de legenda PT."""
        return self._estado

    @property
    def texto_vermelho(self) -> str:
        """Retorna o rotulo de falha configurado para o badge de legenda PT."""
        return self._texto_vermelho

    def atualizar(
        self,
        dto: EpisodeViewDTO,
        cores: Optional[Mapping[str, str | int]] = None,
        vm: Optional[EpisodeCardVM] = None,
    ) -> None:
        """Atualiza a visibilidade da badge e os estados visuais do botao PT a partir do VM."""
        self._dto = dto
        paleta = cores if cores is not None else CORES
        modelo = vm or apresentar_card_episodio(
            dto,
            paleta=paleta,
            estado_busca_pt=self._estado,
            texto_vermelho_pt=self._texto_vermelho,
        )
        self._aplicar_badge_fonte(modelo)
        self._aplicar_botao_pt(modelo, paleta)

    def _aplicar_badge_fonte(self, vm: EpisodeCardVM) -> None:
        if vm.mostrar_badge_pt:
            self._lbl_fonte.configure(
                text=vm.badge_pt_texto,
                fg_color=vm.badge_pt_bg,
                text_color=vm.badge_pt_txt,
            )
            self._lbl_fonte.pack(side="right", padx=(0, 6))
        else:
            self._lbl_fonte.pack_forget()

    def _atualizar_botao_pt(self, dto: EpisodeViewDTO) -> None:
        vm = apresentar_card_episodio(
            dto,
            paleta=CORES,
            estado_busca_pt=self._estado,
            texto_vermelho_pt=self._texto_vermelho,
        )
        self._aplicar_botao_pt(vm, CORES)

    def _aplicar_botao_pt(
        self, vm: EpisodeCardVM, paleta: Mapping[str, str | int]
    ) -> None:
        if not vm.mostrar_btn_pt:
            self._btn_pt.pack_forget()
            return

        self._btn_pt.pack(side="left", padx=(0, 8), before=self._janela.lbl_titulo)
        txt_cor = str(paleta["btn_destaque_txt"])
        estilos = {
            "ambar": (str(paleta["destaque_ambar"]), str(paleta["destaque_ambar"])),
            "danger": (str(paleta["destaque_vermelho"]), str(paleta["destaque_vermelho_hover"])),
            "primario": (str(paleta["destaque_azul"]), str(paleta["destaque_azul_hover"])),
        }
        fg_cor, hover_cor = estilos.get(
            vm.btn_pt_estilo,
            (str(paleta["destaque_azul"]), str(paleta["destaque_azul_hover"])),
        )
        acoes = {
            "cancelar_substituicao": self._ao_clicar_cancelar,
            "restaurar_neutro": self._restaurar_neutro,
            "buscar_pt": self._ao_clicar_buscar,
        }
        kwargs: dict[str, Any] = {
            "text": vm.btn_pt_texto,
            "fg_color": fg_cor,
            "hover_color": hover_cor,
            "text_color": txt_cor,
            "state": "normal" if vm.btn_pt_habilitado else "disabled",
        }
        cmd = acoes.get(vm.btn_pt_acao)
        if cmd is not None:
            kwargs["command"] = cmd
        self._btn_pt.configure(**kwargs)

    def _ao_clicar_buscar(self) -> None:
        ctrl = self._controller
        dto_inicial = self._dto
        if ctrl is None or dto_inicial is None:
            return
        self._estado = "BUSCANDO"
        self._atualizar_botao_pt(dto_inicial)

        def _concluido(candidato: Any, erro: Optional[str]) -> None:
            dto_atual = self._dto
            if dto_atual is None:
                return
            if candidato is not None:
                confirmou = messagebox.askyesno(
                    "Release com Legenda PT Encontrado",
                    f"Foi localizado um release em Português:\n\n{getattr(candidato, 'raw_title', str(candidato))}\n\n"
                    "Deseja baixar e substituir o episódio atual?",
                    parent=self._janela,
                )
                if confirmou:
                    self._estado = "NEUTRO"
                    ctrl.confirmar_substituicao_pt(dto_atual.episode_id, candidato)
                else:
                    ctrl.cancelar_substituicao_pt(dto_atual.episode_id)
                    self._marcar_vermelho("Cancelado")
            else:
                self._marcar_vermelho("Nao Achou")
                messagebox.showinfo(
                    "Busca de Legenda em Português",
                    erro or "Nenhum release com legenda em português foi encontrado.",
                    parent=self._janela,
                )
                self._restaurar_neutro()

        ctrl.buscar_versao_pt(dto_inicial.episode_id, _concluido)

    def _ao_clicar_cancelar(self) -> None:
        if not self._controller or not self._dto:
            return
        self._controller.cancelar_substituicao_pt(self._dto.episode_id)
        self._marcar_vermelho("Cancelado")

    def _marcar_vermelho(self, texto: str) -> None:
        self._estado = "VERMELHO"
        self._texto_vermelho = texto
        if self._dto:
            self._atualizar_botao_pt(self._dto)

    def _restaurar_neutro(self) -> None:
        self._estado = "NEUTRO"
        if self._dto:
            self._atualizar_botao_pt(self._dto)
