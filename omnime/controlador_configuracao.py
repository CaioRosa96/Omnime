"""Subcontrolador de persistencia de configuracoes, migracao e navegacao no sistema."""
from __future__ import annotations

import os
from collections.abc import Callable, Sequence
from dataclasses import replace

from .detector_ferramentas import ORIGEM_SISTEMA, DetectorFerramentas, resolver_python_venv
from .logger import definir_nivel_log as aplicar_nivel_logger
from .orquestrador import OrquestradorOmnime
from .ports.config_store_port import ConfigStorePort
from .ports.system_launcher_port import SystemLauncherPort
from .ports.tool_installer_port import ToolInstallerPort
from .presentation.contracts import (
    TOOL_MPCHC,
    TOOL_QBITTORRENT,
    TOOL_TRADUTOR,
    AppConfigDTO,
    DiskStorageSummaryDTO,
    InterfaceGraficaPort,
    LibraryMigrationResultDTO,
    LibraryOptimizationResultDTO,
    OrphanCleanupResultDTO,
    SystemStatusDTO,
)
from .presentation.mappers import (
    mapear_diagnostico_armazenamento_para_dto,
    mapear_resultado_limpeza_sobras_para_dto,
    mapear_resultado_migracao_para_dto,
    mapear_resultado_otimizacao_para_dto,
)
from .services.caminhos_pipeline import (
    esta_em_pasta_temp_downloads,
    obter_pasta_temp_downloads,
    sanitizar_nome_pasta,
)


class ControladorConfiguracao:
    """Responsavel por salvar/carregar configuracoes, abrir pastas e inspecionar status."""

    def __init__(
        self,
        caminho_env: str,
        orquestrador: OrquestradorOmnime,
        view: InterfaceGraficaPort,
        executar_tarefa: Callable[[Callable[[], None], str], None],
        log_ui: Callable[[str], None],
        config_store: ConfigStorePort | None = None,
        system_launcher: SystemLauncherPort | None = None,
        ao_ativar_traducao_sinopses: Callable[[], None] | None = None,
        detector: DetectorFerramentas | None = None,
        instalador: ToolInstallerPort | None = None,
    ) -> None:
        self._caminho_env = caminho_env
        self._orquestrador = orquestrador
        self._view = view
        self._executar_tarefa = executar_tarefa
        self._log_ui = log_ui
        self._config_store: ConfigStorePort = config_store or orquestrador.config_store
        if system_launcher is None:
            raise ValueError("system_launcher e obrigatorio para ControladorConfiguracao.")
        if instalador is None:
            raise ValueError("instalador e obrigatorio para ControladorConfiguracao.")
        self._launcher: SystemLauncherPort = system_launcher
        self._ao_ativar_traducao_sinopses = ao_ativar_traducao_sinopses
        self._detector = detector or DetectorFerramentas(self._config_store.obter_diretorio_execucao())
        self._instalador: ToolInstallerPort = instalador

    def abrir_diretorio_sistema(self, pasta: str, descricao: str) -> None:
        """Abre uma pasta no explorador padrao do sistema operacional."""
        if self._launcher.abrir_pasta(pasta):
            self._log_ui(f"[INFO] {descricao} aberta: {pasta}")
        else:
            self._log_ui(f"[AVISO] {descricao} ainda nao existe: {pasta}")

    def open_episode_folder(self, episode_id: str) -> None:
        """Abre a pasta do episodio na Biblioteca sem nunca abrir _temp_downloads."""
        ep = self._orquestrador.obter_episodio(episode_id)
        lib_dir = self._orquestrador.library_dir
        temp_dir = self._orquestrador.temp_downloads_dir
        pasta_alvo: str | None = None
        if (
            ep is not None
            and ep.processed_file_path
            and not esta_em_pasta_temp_downloads(ep.processed_file_path, lib_dir, temp_dir)
        ):
            cand_proc = os.path.dirname(ep.processed_file_path)
            if os.path.isdir(cand_proc):
                pasta_alvo = cand_proc
        if pasta_alvo is None and ep is not None:
            obra = self._orquestrador.obter_obra(ep.anilist_id)
            if obra is not None:
                pasta_obra = os.path.join(lib_dir, sanitizar_nome_pasta(obra.canonical_title))
                if os.path.isdir(pasta_obra):
                    pasta_alvo = pasta_obra
        self.abrir_diretorio_sistema(pasta_alvo or lib_dir, "Pasta")

    def abrir_pasta_obra(self, anilist_id: int) -> None:
        """Abre a pasta da obra dentro da Biblioteca sem nunca apontar para _temp_downloads."""
        lib_dir = self._orquestrador.library_dir
        obra = self._orquestrador.obter_obra(anilist_id)
        pasta_alvo: str | None = None
        if obra is not None and lib_dir:
            cand = os.path.join(lib_dir, sanitizar_nome_pasta(obra.canonical_title))
            if os.path.isdir(cand):
                pasta_alvo = cand
        self.abrir_diretorio_sistema(pasta_alvo or lib_dir, "Pasta da obra")

    def salvar_tema(self, tema: str) -> None:
        """Persiste o tema visual escolhido fora da camada de UI."""
        self._config_store.salvar_tema(tema)

    def testar_conexao_qbittorrent(
        self,
        url: str,
        usuario: str,
        senha: str,
        ao_concluir: Callable[[bool, str], None] | None = None,
    ) -> None:
        """Testa conectividade WebUI do qBittorrent em background sem salvar ou logar senha."""
        def _tarefa() -> None:
            ok, msg = self._orquestrador.testar_conexao_qbittorrent(url, usuario, senha)
            self._log_ui(
                f"[INFO] Teste de conexao qBittorrent ({str(url or '').strip() or '--'}): "
                f"{'OK' if ok else 'FALHA'}"
            )
            if callable(ao_concluir):
                self._view.dispatch(lambda: ao_concluir(ok, msg))

        self._executar_tarefa(_tarefa, "testar conexao qbittorrent")

    def preparar_qbittorrent_gerenciado(
        self,
        ao_concluir: Callable[[bool, str], None] | None = None,
        forcar_inicio: bool = True,
    ) -> None:
        """Provisiona perfil isolado e inicia o qBittorrent gerenciado em background."""
        def _tarefa() -> None:
            diag = self._orquestrador.garantir_qbittorrent_pronto(
                forcar_inicio=forcar_inicio,
                caminho_env=self._caminho_env,
            )
            self._log_ui(
                f"[INFO] qBittorrent gerenciado ({diag.codigo.value}): "
                f"{'ONLINE' if diag.ok else 'PENDENTE'}"
            )
            self.refresh_system_status()
            if callable(ao_concluir):
                self._view.dispatch(lambda: ao_concluir(diag.ok, diag.mensagem))

        self._executar_tarefa(_tarefa, "preparar qbittorrent gerenciado")

    def dispensar_onboarding(self) -> None:
        """Persiste que o usuario ocultou manualmente a faixa de primeiro uso."""
        def _tarefa() -> None:
            atual = self.get_current_settings()
            if not atual.onboarding_dispensado:
                self._config_store.salvar(
                    self._caminho_env, replace(atual, onboarding_dispensado=True)
                )
            self.refresh_system_status()

        self._executar_tarefa(_tarefa, "ocultar onboarding")

    def preparar_todos_servicos(
        self,
        ao_progredir: Callable[[float, str], None] | None = None,
        ao_concluir: Callable[[bool, str], None] | None = None,
    ) -> None:
        """Detecta, baixa e configura Tradutor, MPC-HC e qBittorrent em 1 clique."""
        def _progresso(frac: float, msg: str) -> None:
            if callable(ao_progredir):
                cb_prog = ao_progredir
                self._view.dispatch(lambda: cb_prog(frac, msg))

        def _tarefa() -> None:
            erros: list[str] = []
            self._preparar_tradutor(_progresso, erros)
            self._preparar_mkvtoolnix(_progresso, erros)
            self._preparar_mpchc(_progresso, erros)
            self._preparar_qbittorrent(_progresso, erros)
            tudo_ok, msg_final = self._finalizar_preparacao_servicos(_progresso, erros)
            if callable(ao_concluir):
                cb_fim = ao_concluir
                self._view.dispatch(lambda: cb_fim(tudo_ok, msg_final))

        self._executar_tarefa(_tarefa, "preparar todos os servicos")

    def _preparar_tradutor(
        self, progresso: Callable[[float, str], None], erros: list[str]
    ) -> None:
        progresso(0.1, "Verificando Tradutor de Legendas...")
        if self._orquestrador.post_processor.esta_disponivel():
            return
        det_tdl = self._detector.detectar_tradutor()
        caminho_tdl = det_tdl.caminho if det_tdl.encontrado else ""
        py_tdl = det_tdl.python_path if det_tdl.encontrado else None
        if not caminho_tdl:
            try:
                caminho_tdl = self._instalador.baixar_tradutor(
                    ao_progredir=lambda f, m: progresso(0.1 + 0.25 * f, m)
                )
                py_tdl = resolver_python_venv(caminho_tdl) if caminho_tdl.lower().endswith(".py") else None
            except Exception as exc:
                erros.append(f"Tradutor: {exc}")
        if caminho_tdl:
            self.registrar_caminho_ferramenta(TOOL_TRADUTOR, caminho_tdl, python_path=py_tdl)

    def _preparar_mkvtoolnix(
        self, progresso: Callable[[float, str], None], erros: list[str]
    ) -> None:
        progresso(0.32, "Verificando empacotador MKVToolNix...")
        if self._detector.detectar_mkvtoolnix().encontrado:
            return
        pacote = getattr(self._instalador, "WINGET_ID_MKVTOOLNIX", "MoritzBunkus.MKVToolNix")
        progresso(0.35, "Instalando MKVToolNix via Winget (confirme UAC se solicitado)...")
        if self._instalador.instalar_via_winget(pacote) and self._detector.detectar_mkvtoolnix().encontrado:
            return
        erros.append("MKVToolNix: não encontrado. Instale o MKVToolNix e tente novamente.")

    def _preparar_mpchc(
        self, progresso: Callable[[float, str], None], erros: list[str]
    ) -> None:
        progresso(0.4, "Verificando Player MPC-HC...")
        if self._orquestrador.player.esta_disponivel():
            return
        det_mpc = self._detector.detectar_mpchc()
        caminho_mpc = det_mpc.caminho if det_mpc.encontrado else ""
        if caminho_mpc and det_mpc.origem == ORIGEM_SISTEMA:
            self._instalador.configurar_webserver_mpchc_sistema()
        if not caminho_mpc:
            try:
                caminho_mpc = self._instalador.baixar_mpchc_portatil(
                    ao_progredir=lambda f, m: progresso(0.4 + 0.25 * f, m)
                )
            except Exception as exc:
                erros.append(f"MPC-HC: {exc}")
        if caminho_mpc:
            self.registrar_caminho_ferramenta(TOOL_MPCHC, caminho_mpc)

    def _preparar_qbittorrent(
        self, progresso: Callable[[float, str], None], erros: list[str]
    ) -> None:
        progresso(0.7, "Preparando qBittorrent...")
        cfg = self._config_store.carregar()
        if getattr(cfg, "qb_modo", "gerenciado") != "gerenciado":
            return
        det_qb = self._detector.detectar_qbittorrent()
        caminho_qb = cfg.qb_exe_path or (det_qb.caminho if det_qb.encontrado else "")
        if not caminho_qb:
            progresso(0.78, "Instalando qBittorrent via Winget (confirme UAC se solicitado)...")
            if self._instalador.instalar_via_winget(self._instalador.WINGET_ID_QBITTORRENT):
                det_qb2 = self._detector.detectar_qbittorrent()
                caminho_qb = det_qb2.caminho if det_qb2.encontrado else ""
        if caminho_qb:
            self.registrar_caminho_ferramenta(TOOL_QBITTORRENT, caminho_qb)
        progresso(0.88, "Iniciando perfil isolado do qBittorrent...")
        diag_qb = self._orquestrador.garantir_qbittorrent_pronto(
            forcar_inicio=True, caminho_env=self._caminho_env
        )
        if not diag_qb.ok:
            erros.append(f"qBittorrent: {diag_qb.mensagem}")

    def _finalizar_preparacao_servicos(
        self, progresso: Callable[[float, str], None], erros: list[str]
    ) -> tuple[bool, str]:
        progresso(1.0, "Finalizando verificação...")
        st = self._orquestrador.obter_status_sistema()
        self.refresh_system_status()
        tudo_ok = bool(
            st.get("qbittorrent_online")
            and st.get("mpchc_disponivel")
            and st.get("tradutor_disponivel")
            and st.get("mkvtoolnix_disponivel", True)
        )
        if tudo_ok:
            msg_final = "Tudo pronto! Downloads, player, tradutor e MKVToolNix estão configurados."
        elif erros:
            msg_final = "Configuração parcial: " + " | ".join(erros)
        else:
            msg_final = "Alguns serviços ainda exigem atenção em Config -> Integrações."
        self._log_ui(f"[INFO] Preparação automática concluída (ok={tudo_ok}).")
        return tudo_ok, msg_final

    def garantir_qbittorrent_boot(self) -> None:
        """Tenta iniciar silenciosamente o qBittorrent no boot caso modo gerenciado e instalado."""
        prefs_path = os.path.join(self._config_store.obter_diretorio_projeto(), "preferencias.json")
        if not os.path.isfile(self._caminho_env) and not os.path.isfile(prefs_path):
            return
        cfg = self._config_store.carregar()
        if cfg.qb_modo != "gerenciado" or not cfg.qb_exe_path:
            return
        self._orquestrador.garantir_qbittorrent_pronto(
            forcar_inicio=False,
            caminho_env=self._caminho_env,
        )

    def registrar_caminho_ferramenta(
        self, tipo: str, caminho: str, python_path: str | None = None
    ) -> None:
        """Persiste apenas o caminho da ferramenta detectada/baixada sem migrar biblioteca."""
        caminho_limpo = caminho.strip()
        if not caminho_limpo:
            return
        cfg_atual = self.get_current_settings()
        if tipo == TOOL_MPCHC:
            nova = replace(cfg_atual, mpchc_exe_path=caminho_limpo)
        elif tipo == TOOL_TRADUTOR:
            eh_py = caminho_limpo.lower().endswith(".py")
            py_resolvido = (python_path or resolver_python_venv(caminho_limpo)) if eh_py else None
            nova = replace(
                cfg_atual,
                tradutor_exe_path=caminho_limpo,
                tradutor_python_path=py_resolvido,
            )
        elif tipo == TOOL_QBITTORRENT:
            nova = replace(cfg_atual, qb_exe_path=caminho_limpo)
        else:
            self._log_ui(f"[AVISO] Tipo de ferramenta desconhecido ignorado: {tipo}")
            return
        self._config_store.salvar(self._caminho_env, nova)
        self._orquestrador.recarregar_adaptadores_da_config()
        self._executar_tarefa(self.refresh_system_status, "revalidar integracoes")

    def abrir_url_externa(self, url: str) -> None:
        """Abre URL HTTP/HTTPS confiavel no navegador padrao do sistema."""
        url_limpa = str(url or "").strip()
        if self._launcher.abrir_url(url_limpa):
            self._log_ui(f"[INFO] Abrindo pagina externa: {url_limpa}")
        else:
            self._log_ui("[AVISO] URL externa ignorada por nao utilizar HTTP/HTTPS.")

    def get_current_settings(self) -> AppConfigDTO:
        """Retorna as configuracoes ativas para preenchimento do modal."""
        c = self._config_store.carregar()
        return AppConfigDTO(
            c.library_dir,
            c.tradutor_exe_path,
            c.mpchc_exe_path,
            c.qb_url,
            c.qb_username,
            c.qb_password,
            auto_delete_watched_video=c.auto_delete_watched_video,
            tradutor_python_path=c.tradutor_python_path,
            dev_mode=c.dev_mode,
            temp_downloads_dir=c.temp_downloads_dir,
            auto_translate_synopses=c.auto_translate_synopses,
            shortcuts=c.shortcuts,
            qb_modo=getattr(c, "qb_modo", "gerenciado"),
            qb_exe_path=getattr(c, "qb_exe_path", ""),
            qb_profile_dir=getattr(c, "qb_profile_dir", ""),
            qb_encerrar_ao_sair=bool(getattr(c, "qb_encerrar_ao_sair", True)),
            onboarding_dispensado=bool(getattr(c, "onboarding_dispensado", False)),
            verificar_atualizacoes_auto=bool(getattr(c, "verificar_atualizacoes_auto", True)),
            versao_atualizacao_ignorada=str(getattr(c, "versao_atualizacao_ignorada", "") or ""),
        )

    def refresh_system_status(self) -> None:
        """Atualiza na interface o estado de disponibilidade das integracoes externas."""
        st = self._orquestrador.obter_status_sistema()
        self._view.update_system_status(
            SystemStatusDTO(
                bool(st.get("qbittorrent_online")),
                bool(st.get("tradutor_disponivel")),
                bool(st.get("mpchc_disponivel")),
                bool(st.get("scheduler_ativo")),
                st.get("active_player_episode_id"),
                qbittorrent_status_codigo=str(st.get("qbittorrent_status_codigo", "") or ""),
                qbittorrent_status_detalhe=str(st.get("qbittorrent_status_detalhe", "") or ""),
                qbittorrent_modo=str(st.get("qbittorrent_modo", "gerenciado") or "gerenciado"),
                mkvtoolnix_disponivel=bool(st.get("mkvtoolnix_disponivel", True)),
            )
        )

    def save_settings(self, config: AppConfigDTO) -> None:
        """Persiste configuracoes sem expor credenciais, migra biblioteca/temp e recarrega adaptadores."""
        traduzia_antes = bool(self._config_store.carregar().auto_translate_synopses)
        pasta_anterior = os.path.abspath(self._orquestrador.library_dir)
        nova_pasta = os.path.abspath(config.library_dir.strip()) if config.library_dir.strip() else pasta_anterior
        temp_anterior_cfg = self._orquestrador.temp_downloads_dir
        novo_temp_cfg = str(getattr(config, "temp_downloads_dir", "") or "").strip()
        temp_ant_efetivo = os.path.abspath(
            obter_pasta_temp_downloads(pasta_anterior, temp_downloads_dir=temp_anterior_cfg)
        )
        temp_novo_efetivo = os.path.abspath(
            obter_pasta_temp_downloads(nova_pasta, temp_downloads_dir=novo_temp_cfg)
        )
        mudou_pasta = (
            os.path.normcase(pasta_anterior) != os.path.normcase(nova_pasta)
            or os.path.normcase(temp_ant_efetivo) != os.path.normcase(temp_novo_efetivo)
            or self._orquestrador.possui_arquivos_para_migrar(
                pasta_anterior,
                nova_pasta,
                antigo_temp_dir=temp_anterior_cfg,
                novo_temp_dir=novo_temp_cfg,
            )
        )

        self._config_store.salvar(
            self._caminho_env,
            replace(config, library_dir=pasta_anterior, temp_downloads_dir=temp_anterior_cfg),
        )
        self._view.apply_shortcuts(config.shortcuts)
        dev_ativo = bool(getattr(config, "dev_mode", False))
        self._view.set_dev_mode(dev_ativo)
        if not dev_ativo:
            aplicar_nivel_logger("INFO")
        cfg = self._orquestrador.recarregar_adaptadores_da_config()
        if (
            not traduzia_antes
            and bool(getattr(config, "auto_translate_synopses", True))
            and self._ao_ativar_traducao_sinopses is not None
        ):
            self._ao_ativar_traducao_sinopses()

        if mudou_pasta:
            def _migrar() -> None:
                self._view.update_progress(0, 1, "Verificando espaco e movendo arquivos da Biblioteca...")
                resultado = self._orquestrador.migrar_biblioteca(
                    nova_pasta, novo_temp_downloads_dir=novo_temp_cfg
                )
                if not resultado.has_enough_space or not resultado.success:
                    self._config_store.salvar(
                        self._caminho_env,
                        replace(config, library_dir=pasta_anterior, temp_downloads_dir=temp_anterior_cfg),
                    )
                    self._log_ui(f"[AVISO] {resultado.message}")
                    self._view.update_progress(1, 1, "Migracao da Biblioteca interrompida")
                else:
                    self._config_store.salvar(
                        self._caminho_env,
                        replace(config, library_dir=nova_pasta, temp_downloads_dir=novo_temp_cfg),
                    )
                    self._view.update_progress(1, 1, "Biblioteca migrada com sucesso")
                self._view.show_library_migration_notice(mapear_resultado_migracao_para_dto(resultado))
                self.refresh_system_status()

            self._executar_tarefa(_migrar, "migrar biblioteca")
            return

        if os.path.normcase(temp_anterior_cfg) != os.path.normcase(novo_temp_cfg):
            self._config_store.salvar(
                self._caminho_env,
                replace(config, library_dir=nova_pasta, temp_downloads_dir=novo_temp_cfg),
            )
        self._orquestrador.definir_temp_downloads_dir(novo_temp_cfg)
        self._orquestrador.definir_library_dir(nova_pasta)
        self._log_ui(f"[INFO] Configuracoes salvas (Biblioteca: {cfg.library_dir}, qBittorrent: {cfg.qb_url}).")
        if getattr(cfg, "qb_modo", "gerenciado") == "gerenciado" and getattr(cfg, "qb_exe_path", ""):
            def _assegurar_qb() -> None:
                self._orquestrador.garantir_qbittorrent_pronto(
                    forcar_inicio=False,
                    caminho_env=self._caminho_env,
                )

            self._executar_tarefa(_assegurar_qb, "assegurar qbittorrent gerenciado")
        self._executar_tarefa(self.refresh_system_status, "revalidar integracoes")

    def otimizar_hardlinks_biblioteca(
        self, ao_concluir: Callable[[LibraryOptimizationResultDTO], None] | None = None
    ) -> None:
        """Executa deduplicacao de hardlinks NTFS em background e entrega o resultado na UI."""
        def _tarefa() -> None:
            self._log_ui("[INFO] Verificando copias identicas para deduplicacao por hardlink NTFS...")
            dto = mapear_resultado_otimizacao_para_dto(self._orquestrador.otimizar_hardlinks_biblioteca())
            self._log_ui(f"[INFO] {dto.mensagem}")
            if callable(ao_concluir):
                self._view.dispatch(lambda: ao_concluir(dto))

        self._executar_tarefa(_tarefa, "otimizar hardlinks da biblioteca")

    def migrar_temp_downloads_legado(
        self, ao_concluir: Callable[[LibraryMigrationResultDTO], None] | None = None
    ) -> None:
        """Move _temp_downloads legado de dentro da Biblioteca em background e notifica a UI."""
        def _tarefa() -> None:
            self._log_ui("[INFO] Verificando _temp_downloads legado dentro da Biblioteca...")
            dto = mapear_resultado_migracao_para_dto(self._orquestrador.migrar_temp_downloads_legado())
            self._log_ui(f"[INFO] {dto.message}")
            if callable(ao_concluir):
                self._view.dispatch(lambda: ao_concluir(dto))

        self._executar_tarefa(_tarefa, "mover temp legado da biblioteca")

    def inspecionar_armazenamento_disco(
        self, ao_concluir: Callable[[DiskStorageSummaryDTO], None] | None = None
    ) -> None:
        """Inspeciona uso real em disco e sobras em background e entrega o resumo na UI."""
        def _tarefa() -> None:
            dto = mapear_diagnostico_armazenamento_para_dto(
                self._orquestrador.biblioteca_mgr.inspecionar_armazenamento_disco()
            )
            if callable(ao_concluir):
                self._view.dispatch(lambda: ao_concluir(dto))

        self._executar_tarefa(_tarefa, "inspecionar armazenamento em disco")

    def limpar_sobras_armazenamento(
        self,
        incluir_sobras_temp: bool = True,
        incluir_orfaos_biblioteca: bool = False,
        ao_concluir: Callable[[OrphanCleanupResultDTO], None] | None = None,
    ) -> None:
        """Limpa sobras selecionadas em background e notifica a UI sem popups bloqueantes."""
        def _tarefa() -> None:
            dto = mapear_resultado_limpeza_sobras_para_dto(
                self._orquestrador.biblioteca_mgr.limpar_sobras_disco(
                    incluir_sobras_temp=incluir_sobras_temp,
                    incluir_orfaos_biblioteca=incluir_orfaos_biblioteca,
                )
            )
            self._log_ui(f"[INFO] {dto.mensagem}")
            if callable(ao_concluir):
                self._view.dispatch(lambda: ao_concluir(dto))

        self._executar_tarefa(_tarefa, "limpar sobras de armazenamento")

    def obter_animes_recolhidos(self) -> set[int]:
        """Recupera os IDs de obras recolhidas na Watchlist via ConfigStorePort."""
        return self._config_store.obter_animes_recolhidos()

    def salvar_animes_recolhidos(self, ids: Sequence[int]) -> None:
        """Persiste os IDs de obras recolhidas na Watchlist via ConfigStorePort."""
        self._config_store.salvar_animes_recolhidos(ids)
