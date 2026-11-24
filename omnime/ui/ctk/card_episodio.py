"""Card individual de episodio na Watchlist com status e progresso do MPC-HC."""
from __future__ import annotations

import tkinter as tk
from typing import Any, Callable, Optional

from ...contratos_ui import EpisodeViewDTO
from ...domain.formatadores import LIMIAR_ASSISTIDO_RATIO
from ...presentation.episode_card_presenter import (
    ESTADOS_UI_EM_ANDAMENTO,
    EpisodeCardVM,
    apresentar_card_episodio,
)
from .acoes_dev_episodio import GestorAcoesDevEpisodio
from .gestor_substituicao_pt import GestorSubstituicaoPt
from .tema import CORES
from .widgets_leves import BarraProgressoLeve, BotaoLeve, LabelLeve


class CardEpisodio(tk.Frame):
    """Linha detalhada de episodio leve com badge de estado, barra e controles."""

    def __init__(
        self,
        master: Any,
        dto: EpisodeViewDTO,
        on_play: Optional[Callable[[str, bool], None]] = None,
        on_toggle_watched: Optional[Callable[[str, bool], None]] = None,
        on_open_folder: Optional[Callable[[str], None]] = None,
        on_search_now: Optional[Callable[[str], None]] = None,
        on_concluir: Optional[Callable[[EpisodeViewDTO], None]] = None,
        on_retranslate: Optional[Callable[[str], None]] = None,
        controller: Optional[Any] = None,
        modo_desenvolvedor: bool = False,
        on_force_search: Optional[Callable[[str], None]] = None,
        on_reset_error: Optional[Callable[[str], None]] = None,
    ) -> None:
        bg_ep = str(CORES["bg_sidebar"])
        borda_cor = str(CORES["borda_card"])
        borda_larg = int(CORES["borda_largura"])
        super().__init__(
            master,
            bg=bg_ep,
            highlightbackground=borda_cor,
            highlightcolor=borda_cor,
            highlightthickness=borda_larg,
            bd=0,
        )
        self._dto = dto
        self._inicializado = False
        self._on_play = on_play
        self._on_toggle_watched = on_toggle_watched
        self._on_open_folder = on_open_folder
        self._on_search_now = on_search_now
        self._on_concluir = on_concluir
        self._on_retranslate = on_retranslate
        self._on_force_search = on_force_search
        self._on_reset_error = on_reset_error
        self._controller = controller
        self._modo_dev = bool(modo_desenvolvedor)
        self._construir_widgets()
        self.atualizar_dados(dto, forcar=True)

    def definir_controller(self, controller: Any) -> None:
        """Atualiza a referencia ao controlador no card e no gestor de legenda PT."""
        self._controller = controller
        self._gestor_pt.definir_controller(controller)

    def _estilo_secundario(self, cores: dict[str, str | int]) -> dict[str, Any]:
        return {
            "fg_color": str(cores["bg_card"]),
            "hover_color": str(cores["bg_card_hover"]),
            "border_color": str(cores["borda_card"]),
            "border_width": int(cores["borda_largura"]),
            "text_color": str(cores["texto_principal"]),
            "font": (str(cores["fonte_ui"]), 10),
        }

    def _construir_widgets(self) -> None:
        fonte = str(CORES["fonte_ui"])
        bg_ep = str(CORES["bg_sidebar"])
        estilo_sec = self._estilo_secundario(CORES)

        self._topo = tk.Frame(self, bg=bg_ep, bd=0, highlightthickness=0)
        self._topo.pack(fill="x", padx=10, pady=(8, 4))
        self.btn_pt = BotaoLeve(self._topo, text="Buscar PT", font=(fonte, 9, "bold"), padx=6, pady=1)
        self.lbl_titulo = LabelLeve(
            self._topo, text="", font=(fonte, 12, "bold"), fg_color=bg_ep,
            text_color=str(CORES["texto_principal"]), anchor="w",
        )
        self.lbl_titulo.pack(side="left", fill="x", expand=True)
        self.lbl_exibicao = LabelLeve(
            self._topo, text="", font=(fonte, 10), fg_color=bg_ep,
            text_color=str(CORES["texto_secundario"]),
        )
        self.lbl_exibicao.pack(side="left", padx=(6, 10))
        self.lbl_badge = LabelLeve(self._topo, text="", font=("Consolas", 10, "bold"), padx=8, pady=2)
        self.lbl_badge.pack(side="right")
        self.lbl_fonte_legenda = LabelLeve(self._topo, text="", font=("Consolas", 10, "bold"), padx=6, pady=2)
        self._gestor_pt = GestorSubstituicaoPt(self, self.btn_pt, self.lbl_fonte_legenda, self._controller)

        self.frame_progresso = tk.Frame(self, bg=bg_ep, bd=0, highlightthickness=0)
        self.frame_progresso.pack(fill="x", padx=10, pady=(0, 4))
        self.progressbar = BarraProgressoLeve(
            self.frame_progresso,
            fg_color=str(CORES["progressbar_bg"]),
            progress_color=str(CORES["destaque_azul"]),
            height=6,
        )
        self.progressbar.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.lbl_progresso = LabelLeve(
            self.frame_progresso, text="", font=("Consolas", 10), fg_color=bg_ep,
            text_color=str(CORES["texto_secundario"]),
        )
        self.lbl_progresso.pack(side="right")
        self.lbl_erro = LabelLeve(
            self, text="", font=(fonte, 10), fg_color=bg_ep,
            text_color=str(CORES["destaque_vermelho"]), anchor="w",
        )

        self._acoes = tk.Frame(self, bg=bg_ep, bd=0, highlightthickness=0)
        self._acoes.pack(fill="x", padx=10, pady=(2, 8))
        self.btn_primario = BotaoLeve(self._acoes, text="Assistir", font=(fonte, 11, "bold"), padx=12, pady=3)
        self.btn_primario.pack(side="left", padx=(0, 6))
        self.btn_recomecar = BotaoLeve(
            self._acoes, text="Recomecar do 00:00", padx=10, pady=3,
            command=lambda: self._on_play and self._on_play(self._dto.episode_id, True),
            **estilo_sec,
        )
        self.btn_watched = BotaoLeve(
            self._acoes, text="Confirmar Conclusao", padx=10, pady=3,
            command=self._acionar_conclusao,
            **estilo_sec,
        )
        self.btn_watched.pack(side="left", padx=(0, 6))
        self.btn_retraduzir = BotaoLeve(
            self._acoes, text="Retraduzir Legenda", padx=10, pady=3,
            command=lambda: self._on_retranslate and self._on_retranslate(self._dto.episode_id),
            **estilo_sec,
        )
        self.btn_pasta = BotaoLeve(
            self._acoes, text="Pasta", padx=10, pady=3,
            command=lambda: self._on_open_folder and self._on_open_folder(self._dto.episode_id),
            **estilo_sec,
        )
        self.btn_pasta.pack(side="right")
        self._gestor_dev = GestorAcoesDevEpisodio(
            self,
            self._acoes,
            self.btn_pasta,
            estilo_sec=estilo_sec,
            on_reset_error=self._on_reset_error,
        )
        self.lbl_dev_meta = self._gestor_dev.lbl_dev_meta
        self.btn_reset_erro = self._gestor_dev.btn_reset_erro

    def atualizar_dados(
        self, dto: EpisodeViewDTO, forcar: bool = False, cores: dict[str, str | int] | None = None
    ) -> None:
        """Atualiza status, textos, progresso e acoes do episodio in-place via EpisodeCardVM."""
        if self._inicializado and not forcar and dto == self._dto:
            return
        self._dto = dto
        self._inicializado = True
        paleta = cores if cores is not None else CORES
        vm = apresentar_card_episodio(
            dto,
            paleta=paleta,
            modo_dev=self._modo_dev,
            estado_busca_pt=self._gestor_pt.estado_busca,
            texto_vermelho_pt=self._gestor_pt.texto_vermelho,
        )

        self.lbl_titulo.configure(text=vm.titulo_formatado)
        self.lbl_exibicao.configure(text=vm.airing_label)
        self.lbl_badge.configure(text=vm.status_texto, fg_color=vm.badge_bg, text_color=vm.badge_txt)

        self.progressbar.configure(progress_color=vm.progresso_cor)
        self.progressbar.set(vm.progresso_valor)
        self.lbl_progresso.configure(text=vm.progresso_texto)

        self._aplicar_botoes(vm, paleta)
        self._gestor_pt.atualizar(dto, cores=paleta, vm=vm)

        if vm.erro_texto:
            self.lbl_erro.configure(text=vm.erro_texto)
            if self.lbl_erro.winfo_manager() != "pack":
                self.lbl_erro.pack(fill="x", padx=10, pady=(0, 4), before=self._acoes)
        elif self.lbl_erro.winfo_manager() == "pack":
            self.lbl_erro.pack_forget()

        self._gestor_dev.atualizar(dto, self._modo_dev, before_acoes=self._acoes, vm=vm)

    def definir_modo_desenvolvedor(self, ativo: bool) -> None:
        """Ativa ou desativa metadados tecnicos e acoes dev no card."""
        novo = bool(ativo)
        if novo == self._modo_dev:
            return
        self._modo_dev = novo
        self.atualizar_dados(self._dto, forcar=True)

    def _acionar_conclusao(self) -> None:
        if self._dto.is_watched:
            if self._on_toggle_watched:
                self._on_toggle_watched(self._dto.episode_id, False)
        else:
            tem_midia = bool(self._dto.processed_file_path) or str(self._dto.status).upper() in ESTADOS_UI_EM_ANDAMENTO
            if tem_midia and self._on_concluir:
                self._on_concluir(self._dto)
            elif self._on_toggle_watched:
                self._on_toggle_watched(self._dto.episode_id, True)

    def _acionar_play_primario(self) -> None:
        if not self._on_play:
            return
        d = self._dto
        do_inicio = bool(d.is_watched or str(d.status).upper() == "ASSISTIDO" or d.playback_ratio >= LIMIAR_ASSISTIDO_RATIO)
        self._on_play(d.episode_id, do_inicio)

    def _acionar_busca_forcada(self) -> None:
        cb = self._on_force_search or self._on_search_now
        if cb:
            cb(self._dto.episode_id)

    def _acionar_busca_agora(self) -> None:
        if self._on_search_now:
            self._on_search_now(self._dto.episode_id)

    def _aplicar_botoes(self, vm: EpisodeCardVM, paleta: dict[str, str | int]) -> None:
        estilos_primario = {
            "desabilitado": (str(paleta["bg_card"]), str(paleta["bg_card"]), str(paleta["texto_escuro"])),
            "primario": (str(paleta["destaque_azul"]), str(paleta["destaque_azul_hover"]), str(paleta["btn_destaque_txt"])),
            "sucesso": (str(paleta["destaque_verde"]), str(paleta["destaque_verde_hover"]), str(paleta["btn_destaque_txt"])),
            "ambar": (str(paleta["destaque_ambar"]), str(paleta["destaque_ambar"]), str(paleta["btn_destaque_txt"])),
        }
        fg, hov, txt_cor = estilos_primario[vm.primario_estilo]
        acoes_primario: dict[str, Callable[[], None]] = {
            "play": self._acionar_play_primario,
            "busca_forcada": self._acionar_busca_forcada,
            "buscar_agora": self._acionar_busca_agora,
        }
        self.btn_primario.configure(
            text=vm.primario_texto,
            state="normal" if vm.primario_habilitado else "disabled",
            fg_color=fg,
            hover_color=hov,
            text_color=txt_cor,
            command=acoes_primario.get(vm.primario_acao, lambda: None),
        )

        if not vm.controles_habilitados:
            if self.btn_recomecar.winfo_manager() == "pack":
                self.btn_recomecar.pack_forget()
            self.btn_watched.configure(state="disabled")
            if self.btn_retraduzir.winfo_manager() == "pack":
                self.btn_retraduzir.pack_forget()
            self.btn_pasta.configure(state="disabled")
            return

        self.btn_watched.configure(text=vm.watched_texto, state="normal")
        self.btn_pasta.configure(state="normal")

        if vm.mostrar_recomecar:
            cmd_rec: Callable[[], None] = (
                (lambda: self._on_concluir(self._dto) if self._on_concluir else None)
                if vm.recomecar_acao == "concluir"
                else (lambda: self._on_play(self._dto.episode_id, True) if self._on_play else None)
            )
            self.btn_recomecar.configure(text=vm.recomecar_texto, command=cmd_rec)
            if self.btn_recomecar.winfo_manager() != "pack":
                self.btn_recomecar.pack(side="left", padx=(0, 6), before=self.btn_watched)
        elif self.btn_recomecar.winfo_manager() == "pack":
            self.btn_recomecar.pack_forget()

        if vm.mostrar_retraduzir:
            if self.btn_retraduzir.winfo_manager() != "pack":
                self.btn_retraduzir.pack(side="left", padx=(0, 6), after=self.btn_watched)
        elif self.btn_retraduzir.winfo_manager() == "pack":
            self.btn_retraduzir.pack_forget()

    def aplicar_tema(self, cores: dict[str, str | int]) -> None:
        """Propaga cores e tipografia do tema para o card de episodio."""
        fonte = str(cores["fonte_ui"])
        bg_ep = str(cores["bg_sidebar"])
        borda_cor = str(cores["borda_card"])
        borda_larg = int(cores["borda_largura"])
        self.configure(
            bg=bg_ep, highlightbackground=borda_cor,
            highlightcolor=borda_cor, highlightthickness=borda_larg,
        )
        for frame in (self._topo, self.frame_progresso, self._acoes):
            frame.configure(bg=bg_ep)
        self.lbl_titulo.configure(font=(fonte, 12, "bold"), fg_color=bg_ep, text_color=str(cores["texto_principal"]))
        self.lbl_exibicao.configure(font=(fonte, 10), fg_color=bg_ep, text_color=str(cores["texto_secundario"]))
        self.lbl_progresso.configure(fg_color=bg_ep, text_color=str(cores["texto_secundario"]))
        self.lbl_erro.configure(font=(fonte, 10), fg_color=bg_ep, text_color=str(cores["destaque_vermelho"]))
        self.progressbar.configure(fg_color=str(cores["progressbar_bg"]))
        self.btn_pt.configure(font=(fonte, 9, "bold"))
        self.btn_primario.configure(font=(fonte, 11, "bold"))
        estilo_sec = self._estilo_secundario(cores)
        for btn in (self.btn_recomecar, self.btn_watched, self.btn_retraduzir, self.btn_pasta):
            btn.configure(**estilo_sec)
        self._gestor_dev.aplicar_tema(cores, estilo_sec)
        self.atualizar_dados(self._dto, forcar=True, cores=cores)
