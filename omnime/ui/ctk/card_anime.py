"""Card individual de anime exibido na Grade Semanal da temporada."""
from __future__ import annotations

import os
from typing import Any, Callable, Optional
import customtkinter as ctk

from ...contratos_ui import AnimeSeasonCardDTO
from ...presentation.anime_card_presenter import apresentar_card_anime
from ..carregador_capas import CarregadorCapas, obter_carregador_capas
from .sincronizador_thread import SincronizadorUIThread
from .tema import CORES

_LARGURA_CAPA = 110
_ALTURA_CAPA = 155


class CardAnimeTemporada(ctk.CTkFrame):
    """Cartao horizontal compacto representando um anime da temporada."""

    def __init__(
        self,
        master,
        dto: AnimeSeasonCardDTO,
        on_track_click: Optional[Callable[[AnimeSeasonCardDTO], None]] = None,
        agendar_ui: Optional[Callable[[Callable[[], None]], None]] = None,
        carregador_capas: Optional[CarregadorCapas] = None,
        modo_desenvolvedor: bool = False,
    ) -> None:
        super().__init__(
            master,
            fg_color=str(CORES["bg_card"]),
            border_color=str(CORES["borda_card"]),
            border_width=int(CORES["borda_largura"]),
            corner_radius=int(CORES["raio_card"]),
        )
        self._dto = dto
        self._on_track_click = on_track_click
        self._agendar_ui = agendar_ui
        self._carregador = carregador_capas or obter_carregador_capas()
        self._modo_dev = bool(modo_desenvolvedor)
        self._imagem_capa: Optional[ctk.CTkImage] = None
        self._caminho_capa_atual: Optional[str] = None
        self._caminho_solicitado: Optional[str] = None
        self._versao_capa = 0
        self._construir_widgets()
        self.atualizar_dto(dto)

    def _construir_widgets(self) -> None:
        fonte = str(CORES["fonte_ui"])
        raio = int(CORES["raio_card"])

        self.lbl_capa = ctk.CTkLabel(
            self,
            text="[Sem Capa]",
            width=_LARGURA_CAPA,
            height=_ALTURA_CAPA,
            corner_radius=raio,
            fg_color=str(CORES["bg_sidebar"]),
            text_color=str(CORES["texto_escuro"]),
            font=(fonte, 10),
        )
        self.lbl_capa.pack(side="left", padx=(10, 10), pady=10)

        col = ctk.CTkFrame(self, fg_color="transparent")
        col.pack(side="left", fill="both", expand=True, padx=(0, 10), pady=10)

        self.lbl_titulo = ctk.CTkLabel(
            col,
            text="",
            font=(fonte, 13, "bold"),
            text_color=str(CORES["texto_principal"]),
            anchor="w",
            justify="left",
            wraplength=220,
        )
        self.lbl_titulo.pack(fill="x", anchor="w")

        self.lbl_meta = ctk.CTkLabel(
            col,
            text="",
            font=(fonte, 10),
            text_color=str(CORES["texto_secundario"]),
            anchor="w",
        )
        self.lbl_meta.pack(fill="x", pady=(2, 4))

        self.lbl_dev_id = ctk.CTkLabel(
            col,
            text="",
            font=("Consolas", 9),
            text_color=str(CORES["texto_escuro"]),
            anchor="w",
        )

        self.lbl_badge_ep = ctk.CTkLabel(
            col,
            text="",
            font=("Consolas", 10, "bold"),
            corner_radius=raio,
            height=20,
            padx=8,
        )
        self.lbl_badge_ep.pack(anchor="w", pady=(0, 6))

        self.lbl_sinopse = ctk.CTkLabel(
            col,
            text="",
            font=(fonte, 10),
            text_color=str(CORES["texto_escuro"]),
            anchor="nw",
            justify="left",
            wraplength=220,
        )
        self.lbl_sinopse.pack(fill="both", expand=True, pady=(0, 6))

        self.btn_acao = ctk.CTkButton(
            col,
            text="Acompanhar",
            height=28,
            corner_radius=raio,
            font=(fonte, 11, "bold"),
            command=self._ao_clicar_acao,
        )
        self.btn_acao.pack(fill="x", side="bottom")

    def _ao_clicar_acao(self) -> None:
        if self._on_track_click is not None:
            self._on_track_click(self._dto)

    def _calcular_tamanho_fisico(self) -> tuple[int, int]:
        escala = 1.0
        obter_escala = getattr(self, "_get_widget_scaling", None)
        if callable(obter_escala):
            try:
                escala = min(2.5, max(1.0, float(obter_escala())))
            except Exception:
                escala = 1.0
        return (max(1, round(_LARGURA_CAPA * escala)), max(1, round(_ALTURA_CAPA * escala)))

    def preparar_para_pool(self) -> None:
        """Limpa estado visual e invalida decodificacoes pendentes antes de reciclar o card."""
        self._versao_capa += 1
        self._caminho_solicitado = None
        self._caminho_capa_atual = None
        self._imagem_capa = None
        self.lbl_capa.configure(image=None, text="[Sem Capa]")

    def _atualizar_badge_e_botao(
        self, dto: AnimeSeasonCardDTO, cores: dict[str, str | int] | None = None
    ) -> None:
        paleta = cores if cores is not None else CORES
        vm = apresentar_card_anime(dto, paleta, self._modo_dev)
        self.lbl_badge_ep.configure(
            text=vm.badge_texto,
            fg_color=vm.badge_bg,
            text_color=vm.badge_txt,
            corner_radius=int(paleta["raio_card"]),
        )
        if vm.is_tracked:
            self.btn_acao.configure(
                text=vm.acao_texto,
                fg_color=str(paleta["bg_card_hover"]),
                hover_color=str(paleta["destaque_azul"]),
                text_color=str(paleta["texto_principal"]),
            )
        else:
            self.btn_acao.configure(
                text=vm.acao_texto,
                fg_color=str(paleta["destaque_azul"]),
                hover_color=str(paleta["destaque_azul_hover"]),
                text_color=str(paleta["btn_destaque_txt"]),
            )

    def atualizar_dto(self, dto: AnimeSeasonCardDTO) -> None:
        """Atualiza todos os dados visuais do card a partir do DTO recebido."""
        self._dto = dto
        vm = apresentar_card_anime(dto, CORES, self._modo_dev)
        self.lbl_titulo.configure(text=vm.titulo)
        self.lbl_meta.configure(text=vm.meta_texto)
        self.lbl_sinopse.configure(text=vm.sinopse_texto)
        self._atualizar_badge_e_botao(dto)
        self._sincronizar_dev_id(vm.dev_id_texto)

        caminho = dto.cover_local_path or ""
        if caminho != (self._caminho_solicitado or ""):
            self.atualizar_capa(caminho)

    def _sincronizar_dev_id(self, texto_dev: Optional[str] = None) -> None:
        if self._modo_dev:
            texto = texto_dev if texto_dev is not None else f"AniList ID: {self._dto.anilist_id}"
            self.lbl_dev_id.configure(text=texto)
            if self.lbl_dev_id.winfo_manager() != "pack":
                self.lbl_dev_id.pack(fill="x", pady=(0, 3), before=self.lbl_badge_ep)
        elif self.lbl_dev_id.winfo_manager() == "pack":
            self.lbl_dev_id.pack_forget()

    def definir_modo_desenvolvedor(self, ativo: bool) -> None:
        """Exibe ou oculta a etiqueta de AniList ID no card."""
        novo = bool(ativo)
        if novo == self._modo_dev:
            return
        self._modo_dev = novo
        self._sincronizar_dev_id()

    def atualizar_capa(self, image_path: str) -> None:
        """Carrega imagem local via cache LRU ou decodificacao PIL em background."""
        if image_path and image_path == self._caminho_capa_atual and self._imagem_capa is not None:
            return
        self._versao_capa += 1
        versao_esperada = self._versao_capa
        self._caminho_solicitado = image_path or None

        if not image_path or not os.path.isfile(image_path):
            self._imagem_capa = None
            self._caminho_capa_atual = None
            self.lbl_capa.configure(image=None, text="[Sem Capa]")
            return

        tamanho_fisico = self._calcular_tamanho_fisico()
        imagem_cache = self._carregador.obter_ctk_cache(image_path, tamanho_fisico)
        if imagem_cache is not None:
            self._imagem_capa = imagem_cache
            self._caminho_capa_atual = image_path
            self.lbl_capa.configure(image=imagem_cache, text="")
            return

        self._imagem_capa = None
        self._caminho_capa_atual = None
        self.lbl_capa.configure(image=None, text="[Sem Capa]")

        def _aplicar_na_main(caminho_ret: str, img_pil: Optional[Any]) -> None:
            if not self.winfo_exists() or self._versao_capa != versao_esperada:
                return
            if img_pil is None:
                self._imagem_capa = None
                self._caminho_capa_atual = None
                self.lbl_capa.configure(image=None, text="[Capa Invalida]")
                return
            img_ctk = self._carregador.obter_ctk_cache(caminho_ret, tamanho_fisico)
            if img_ctk is None:
                img_ctk = ctk.CTkImage(
                    light_image=img_pil,
                    dark_image=None,
                    size=(_LARGURA_CAPA, _ALTURA_CAPA),
                )
                self._carregador.armazenar_ctk_cache(caminho_ret, tamanho_fisico, img_ctk)
            self._imagem_capa = img_ctk
            self._caminho_capa_atual = caminho_ret
            self.lbl_capa.configure(image=img_ctk, text="")

        def _ao_decodificar(caminho_ret: str, img_pil: Optional[Any]) -> None:
            if self._agendar_ui is not None:
                self._agendar_ui(lambda: _aplicar_na_main(caminho_ret, img_pil))
            else:
                SincronizadorUIThread.agendar_na_ui(self, _aplicar_na_main, caminho_ret, img_pil)

        self._carregador.solicitar_decodificacao(image_path, tamanho_fisico, _ao_decodificar)

    def aplicar_tema(self, cores: dict[str, str | int]) -> None:
        """Atualiza cores e tipografia do card sem recarregar imagens em cache."""
        fonte, raio, borda = str(cores["fonte_ui"]), int(cores["raio_card"]), int(cores["borda_largura"])
        self.configure(fg_color=str(cores["bg_card"]), border_color=str(cores["borda_card"]), border_width=borda, corner_radius=raio)
        self.lbl_capa.configure(fg_color=str(cores["bg_sidebar"]), text_color=str(cores["texto_escuro"]), corner_radius=raio)
        self.lbl_titulo.configure(font=(fonte, 13, "bold"), text_color=str(cores["texto_principal"]))
        self.lbl_meta.configure(font=(fonte, 10), text_color=str(cores["texto_secundario"]))
        self.lbl_dev_id.configure(text_color=str(cores["texto_escuro"]))
        self.lbl_sinopse.configure(font=(fonte, 10), text_color=str(cores["texto_escuro"]))
        self.btn_acao.configure(corner_radius=raio, font=(fonte, 11, "bold"))
        self._atualizar_badge_e_botao(self._dto, cores)
