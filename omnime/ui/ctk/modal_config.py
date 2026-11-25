"""Modal de configuracoes globais em abas modulares consumindo a fabrica de componentes."""
from __future__ import annotations

from typing import Any, Callable, Optional
import customtkinter as ctk

from ...contratos_ui import AppConfigDTO
from .base_modal import BaseModalToplevel
from .fabrica_componentes import (
    criar_botao,
    criar_campo_caminho,
    criar_campo_texto,
    criar_frame_card,
    criar_label_secao,
    criar_switch,
)
from .modal_config_armazenamento import PainelArmazenamentoConfig
from .modal_config_sidecar import GestorAcoesSidecar
from .modal_config_sobre import montar_aba_sobre
from .tema import CORES


class ModalConfiguracoes(BaseModalToplevel):
    """Janela modal em abas para configuracoes gerais, integracoes e sobre o Omnime."""

    def __init__(
        self,
        master: Any,
        initial_config: AppConfigDTO,
        on_save: Optional[Callable[[AppConfigDTO], None]] = None,
        controller: Optional[Any] = None,
    ) -> None:
        super().__init__(
            master,
            titulo="Configuracoes do Omnime",
            largura=620,
            altura=600,
            min_largura=580,
            min_altura=520,
            redimensionavel=True,
        )
        self._initial_config = initial_config
        self._on_save = on_save
        self._controller = controller

        self._construir_interface()
        self._gestor_sidecar = GestorAcoesSidecar(
            janela_mestre=self,
            entry_mpchc=self.entry_mpchc,
            entry_tradutor=self.entry_tradutor,
            barra_progresso=self.barra_progresso,
            lbl_status=self.lbl_status_ferramentas,
            controller=self._controller,
        )

    def _construir_interface(self) -> None:
        """Monta o rodape fixo inferior e o container em abas (Geral, Integracoes, Sobre)."""
        self._construir_rodape()
        self.tabview = ctk.CTkTabview(
            self,
            command=self._ao_trocar_aba,
            fg_color=str(CORES["bg_sidebar"]),
            border_color=str(CORES["borda_card"]),
            border_width=int(CORES["borda_largura"]),
            corner_radius=int(CORES["raio_card"]),
            segmented_button_fg_color=str(CORES["bg_card"]),
            segmented_button_selected_color=str(CORES["destaque_azul"]),
            segmented_button_selected_hover_color=str(CORES["destaque_azul_hover"]),
            segmented_button_unselected_color=str(CORES["bg_card"]),
            segmented_button_unselected_hover_color=str(CORES["bg_card_hover"]),
            text_color=str(CORES["btn_destaque_txt"]),
        )
        self.tabview.pack(fill="both", expand=True, padx=14, pady=(12, 6))

        aba_geral = self.tabview.add("Geral")
        aba_sidecar = self.tabview.add("Integrações")
        aba_sobre = self.tabview.add("Sobre")

        self._montar_aba_geral(aba_geral)
        self._montar_aba_sidecar(aba_sidecar)
        self._montar_aba_sobre(aba_sobre)
        self._ao_trocar_aba()

    def _montar_aba_geral(self, aba: Any) -> None:
        """Configuracoes de diretorio final da biblioteca, conclusao e modo desenvolvedor."""
        scroll = ctk.CTkScrollableFrame(aba, fg_color="transparent", corner_radius=0)
        scroll.pack(fill="both", expand=True)

        self._painel_armazenamento = PainelArmazenamentoConfig(
            scroll,
            self,
            self._initial_config,
            controller=self._controller,
        )
        self.entry_library = self._painel_armazenamento.entry_library
        self.entry_temp_downloads = self._painel_armazenamento.entry_temp_downloads
        self.btn_deduplicar_hardlinks = self._painel_armazenamento.btn_deduplicar_hardlinks
        self.btn_mover_temp_legado = self._painel_armazenamento.btn_mover_temp_legado
        self.lbl_status_biblioteca = self._painel_armazenamento.lbl_status_biblioteca

        criar_label_secao(scroll, "Regras de Reproducao e Conclusao", tamanho=12).pack(fill="x", padx=14, pady=(10, 4))
        card_rep = criar_frame_card(scroll)
        card_rep.pack(fill="x", padx=14, pady=4)
        self.chk_auto_delete = criar_switch(
            card_rep, texto="Sempre excluir arquivo de video ao concluir episodio"
        )
        if self._initial_config.auto_delete_watched_video:
            self.chk_auto_delete.select()
        else:
            self.chk_auto_delete.deselect()
        self.chk_auto_delete.pack(fill="x", padx=14, pady=(10, 10))

        criar_label_secao(scroll, "Avançado e Diagnóstico", tamanho=12).pack(fill="x", padx=14, pady=(10, 4))
        card_dev = criar_frame_card(scroll)
        card_dev.pack(fill="x", padx=14, pady=(4, 10))
        self.chk_dev_mode = criar_switch(
            card_dev, texto="Ativar Modo Desenvolvedor (logs, diagnostico e metadados tecnicos)"
        )
        if self._initial_config.dev_mode:
            self.chk_dev_mode.select()
        else:
            self.chk_dev_mode.deselect()
        self.chk_dev_mode.pack(fill="x", padx=14, pady=(10, 10))

    def _montar_aba_sidecar(self, aba: Any) -> None:
        """Configuracoes dos servicos externos desacoplados em area rolavel."""
        scroll = ctk.CTkScrollableFrame(aba, fg_color="transparent", corner_radius=0)
        scroll.pack(fill="both", expand=True)

        criar_label_secao(scroll, "Reprodutor Externo (MPC-HC)", tamanho=12).pack(fill="x", padx=14, pady=(6, 2))
        card_mpc = criar_frame_card(scroll)
        card_mpc.pack(fill="x", padx=14, pady=4)
        self.entry_mpchc = criar_campo_caminho(
            card_mpc, "Executavel Player MPC-HC:", self._initial_config.mpchc_exe_path, pasta=False, parent_dialog=self
        )
        linha_mpc = ctk.CTkFrame(card_mpc, fg_color="transparent")
        linha_mpc.pack(fill="x", padx=14, pady=(4, 8))
        criar_botao(
            linha_mpc, "Auto-Detectar", self._ao_clicar_auto_detectar_mpc, estilo="secundario", largura=110, altura=26
        ).pack(side="left", padx=(0, 6))
        criar_botao(
            linha_mpc, "Obter MPC-HC...", self._abrir_dialogo_obter_mpc, estilo="primario", largura=130, altura=26
        ).pack(side="left")

        criar_label_secao(scroll, "Traducao e Processamento (TradutorLegendas26)", tamanho=12).pack(fill="x", padx=14, pady=(6, 2))
        card_tdl = criar_frame_card(scroll)
        card_tdl.pack(fill="x", padx=14, pady=4)
        self.entry_tradutor = criar_campo_caminho(
            card_tdl, "Executavel TradutorLegendas26:", self._initial_config.tradutor_exe_path, pasta=False, parent_dialog=self
        )
        linha_tdl = ctk.CTkFrame(card_tdl, fg_color="transparent")
        linha_tdl.pack(fill="x", padx=14, pady=(4, 6))
        criar_botao(
            linha_tdl, "Auto-Detectar", self._ao_clicar_auto_detectar_tradutor, estilo="secundario", largura=110, altura=26
        ).pack(side="left", padx=(0, 6))
        criar_botao(
            linha_tdl, "Baixar Mais Recente (TDL)", self._baixar_tradutor, estilo="primario", largura=170, altura=26
        ).pack(side="left")

        self.barra_progresso = ctk.CTkProgressBar(card_tdl, orientation="horizontal")
        self.barra_progresso.pack(fill="x", padx=14, pady=(4, 2))
        self.barra_progresso.set(0)

        self.lbl_status_ferramentas = ctk.CTkLabel(
            card_tdl, text="", font=(str(CORES["fonte_ui"]), 10), text_color=str(CORES["texto_secundario"]), anchor="w"
        )
        self.lbl_status_ferramentas.pack(fill="x", padx=14, pady=(0, 6))

        criar_label_secao(scroll, "Cliente de Download (qBittorrent WebUI)", tamanho=12).pack(fill="x", padx=14, pady=(6, 2))
        card_qb = criar_frame_card(scroll)
        card_qb.pack(fill="x", padx=14, pady=(4, 10))
        self.entry_qb_url = criar_campo_texto(card_qb, "qBittorrent WebUI URL:", self._initial_config.qb_url)
        self.entry_qb_user = criar_campo_texto(card_qb, "Usuario qBittorrent:", self._initial_config.qb_username)
        self.entry_qb_pass = criar_campo_texto(card_qb, "Senha qBittorrent:", self._initial_config.qb_password, oculto=True)

    def _montar_aba_sobre(self, aba: Any) -> None:
        """Apresentacao institucional, versao, arquitetura sidecar e links uteis."""
        cb_url = getattr(self._controller, "abrir_url_externa", None) if self._controller is not None else None
        montar_aba_sobre(aba, on_open_url=cb_url)

    def _construir_rodape(self) -> None:
        """Reserva o rodape no fundo do modal com as acoes principais."""
        self.rodape = ctk.CTkFrame(self, fg_color="transparent")
        self.rodape.pack(fill="x", side="bottom", padx=14, pady=(4, 12))

        self.btn_cancelar = criar_botao(
            self.rodape,
            "Cancelar",
            self.destroy,
            estilo="secundario",
            largura=100,
            altura=30,
        )
        self.btn_cancelar.pack(side="right", padx=(6, 0))

        self.btn_salvar = criar_botao(
            self.rodape,
            "Salvar Configuracoes",
            self._salvar,
            estilo="primario",
            largura=160,
            altura=30,
        )
        self.btn_salvar.pack(side="right")

    def _ao_trocar_aba(self, *_args: Any) -> None:
        """Oculta 'Salvar Configuracoes' na aba Sobre e alterna o rotulo de fechamento."""
        aba_ativa = self.tabview.get()
        self.btn_cancelar.pack_forget()
        self.btn_salvar.pack_forget()
        if aba_ativa == "Sobre":
            self.btn_cancelar.configure(text="Fechar")
            self.btn_cancelar.pack(side="right")
        else:
            self.btn_cancelar.configure(text="Cancelar")
            self.btn_cancelar.pack(side="right", padx=(6, 0))
            self.btn_salvar.pack(side="right")

    def _ao_clicar_auto_detectar_mpc(self) -> None:
        self._gestor_sidecar.auto_detectar_mpc()

    def _ao_clicar_auto_detectar_tradutor(self) -> None:
        self._gestor_sidecar.auto_detectar_tradutor()

    def _abrir_dialogo_obter_mpc(self) -> None:
        self._gestor_sidecar.abrir_dialogo_obter_mpc()

    def _obter_mpc(self, modo: str) -> None:
        self._gestor_sidecar.obter_mpc(modo)

    def _baixar_tradutor(self) -> None:
        self._gestor_sidecar.baixar_tradutor()

    def obter_config_construida(self) -> AppConfigDTO:
        """Constroi o AppConfigDTO imutavel a partir dos campos preenchidos no modal."""
        tradutor_exe_atual = self.entry_tradutor.get().strip()
        tradutor_exe_inicial = (self._initial_config.tradutor_exe_path or "").strip()
        tradutor_python = (
            None
            if tradutor_exe_atual != tradutor_exe_inicial
            else self._initial_config.tradutor_python_path
        )
        return AppConfigDTO(
            library_dir=self.entry_library.get().strip(),
            tradutor_exe_path=tradutor_exe_atual,
            mpchc_exe_path=self.entry_mpchc.get().strip(),
            qb_url=self.entry_qb_url.get().strip(),
            qb_username=self.entry_qb_user.get().strip(),
            qb_password=self.entry_qb_pass.get(),
            auto_delete_watched_video=bool(self.chk_auto_delete.get()),
            tradutor_python_path=tradutor_python,
            dev_mode=bool(self.chk_dev_mode.get()),
            temp_downloads_dir=self.entry_temp_downloads.get().strip(),
        )

    def _salvar(self) -> None:
        config = self.obter_config_construida()
        if self._on_save is not None:
            self._on_save(config)
        self.destroy()
