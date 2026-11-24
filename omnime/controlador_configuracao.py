"""Subcontrolador de persistencia de configuracoes, migracao e navegacao no sistema."""
from __future__ import annotations

from dataclasses import replace
import os
from typing import Callable, Optional

from .contratos_ui import (
    TOOL_MPCHC,
    TOOL_TRADUTOR,
    AppConfigDTO,
    InterfaceGraficaPort,
    SystemStatusDTO,
)
from .detector_ferramentas import resolver_python_venv
from .infra.system_launcher import SystemLauncher
from .logger import definir_nivel_log as aplicar_nivel_logger, escolher_diretorio_logs
from .mapeadores_ui import mapear_resultado_migracao_para_dto
from .orquestrador import OrquestradorOmnime
from .ports.config_store_port import ConfigStorePort
from .ports.system_launcher_port import SystemLauncherPort
from .preferencias_portateis import PreferenciasPortateis


class ControladorConfiguracao:
    """Responsavel por salvar/carregar configuracoes, abrir pastas e inspecionar status."""

    def __init__(
        self,
        caminho_env: str,
        orquestrador: OrquestradorOmnime,
        view: InterfaceGraficaPort,
        executar_tarefa: Callable[[Callable[[], None], str], None],
        log_ui: Callable[[str], None],
        config_store: Optional[ConfigStorePort] = None,
        system_launcher: Optional[SystemLauncherPort] = None,
    ) -> None:
        self._caminho_env = caminho_env
        self._orquestrador = orquestrador
        self._view = view
        self._executar_tarefa = executar_tarefa
        self._log_ui = log_ui
        self._config_store: ConfigStorePort = config_store or orquestrador.config_store
        self._launcher: SystemLauncherPort = system_launcher or SystemLauncher()

    def abrir_diretorio_sistema(self, pasta: str, descricao: str) -> None:
        """Abre uma pasta no explorador padrao do sistema operacional."""
        if self._launcher.abrir_pasta(pasta):
            self._log_ui(f"[INFO] {descricao} aberta: {pasta}")
        else:
            self._log_ui(f"[AVISO] {descricao} ainda nao existe: {pasta}")

    def open_episode_folder(self, episode_id: str) -> None:
        """Abre o diretorio do arquivo processado (ou biblioteca) no explorador do sistema."""
        ep = self._orquestrador.obter_episodio(episode_id)
        alvo = (ep.processed_file_path or ep.raw_file_path) if ep else None
        pasta = os.path.dirname(alvo) if alvo else self._orquestrador.library_dir
        self.abrir_diretorio_sistema(pasta, "Pasta")

    def open_logs_folder(self) -> None:
        """Abre a pasta de logs de auditoria no explorador do sistema."""
        self.abrir_diretorio_sistema(
            escolher_diretorio_logs(self._config_store.obter_log_dir()),
            "Pasta de logs",
        )

    def abrir_pasta_banco(self) -> None:
        """Abre a pasta onde o banco SQLite esta armazenado."""
        self.abrir_diretorio_sistema(os.path.dirname(self._config_store.obter_db_path()), "Pasta do banco")

    def abrir_pasta_cache(self) -> None:
        """Abre a pasta de cache de capas e temporada."""
        self.abrir_diretorio_sistema(self._config_store.obter_capas_dir(), "Pasta de cache")

    def definir_nivel_log(self, nivel: str) -> None:
        """Altera o nivel de logging em tempo real entre INFO e DEBUG."""
        aplicado = aplicar_nivel_logger(nivel)
        self._log_ui(f"[DEV] Nivel de log: {aplicado}")

    def salvar_tema(self, tema: str) -> None:
        """Persiste o tema visual escolhido fora da camada de UI."""
        PreferenciasPortateis.salvar_tema(tema)

    def registrar_caminho_ferramenta(
        self, tipo: str, caminho: str, python_path: Optional[str] = None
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
            )
        )

    def save_settings(self, config: AppConfigDTO) -> None:
        """Persiste configuracoes sem expor credenciais, migra biblioteca e recarrega adaptadores."""
        pasta_anterior = os.path.abspath(self._orquestrador.library_dir)
        nova_pasta = os.path.abspath(config.library_dir.strip()) if config.library_dir.strip() else pasta_anterior
        mudou_pasta = (
            os.path.normcase(pasta_anterior) != os.path.normcase(nova_pasta)
            or self._orquestrador.possui_arquivos_para_migrar(pasta_anterior, nova_pasta)
        )

        self._config_store.salvar(self._caminho_env, replace(config, library_dir=pasta_anterior))
        dev_ativo = bool(getattr(config, "dev_mode", False))
        self._view.set_dev_mode(dev_ativo)
        if not dev_ativo:
            aplicar_nivel_logger("INFO")
        cfg = self._orquestrador.recarregar_adaptadores_da_config()

        if mudou_pasta:
            def _migrar() -> None:
                self._view.update_progress(0, 1, "Verificando espaco e movendo arquivos da Biblioteca...")
                resultado = self._orquestrador.migrar_biblioteca(nova_pasta)
                if not resultado.has_enough_space or not resultado.success:
                    self._config_store.salvar(self._caminho_env, replace(config, library_dir=pasta_anterior))
                    self._log_ui(f"[AVISO] {resultado.message}")
                    self._view.update_progress(1, 1, "Migracao da Biblioteca interrompida")
                else:
                    self._config_store.salvar(self._caminho_env, replace(config, library_dir=nova_pasta))
                    self._view.update_progress(1, 1, "Biblioteca migrada com sucesso")
                self._view.show_library_migration_notice(mapear_resultado_migracao_para_dto(resultado))
                self.refresh_system_status()

            self._executar_tarefa(_migrar, "migrar biblioteca")
            return

        self._orquestrador.definir_library_dir(nova_pasta)
        self._log_ui(f"[INFO] Configuracoes salvas (Biblioteca: {cfg.library_dir}, qBittorrent: {cfg.qb_url}).")
        self._executar_tarefa(self.refresh_system_status, "revalidar integracoes")
