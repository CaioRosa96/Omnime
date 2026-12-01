"""Subcontrolador de diagnostico do sistema, logs, atalhos de disco e limpeza de cache."""
from __future__ import annotations

import os
from collections.abc import Callable

from .logger import definir_nivel_log as aplicar_nivel_logger, escolher_diretorio_logs
from .orquestrador import OrquestradorOmnime
from .ports.config_store_port import ConfigStorePort
from .ports.system_launcher_port import SystemLauncherPort
from .presentation.contracts import (
    CacheCleanupResultDTO,
    DiagnosticoSistemaDTO,
    InterfaceGraficaPort,
)
from .presentation.mappers import mapear_diagnostico_para_dto


class ControladorDiagnostico:
    """Implementa DiagnosticoControllerPort para ferramentas dev, logs e cache."""

    def __init__(
        self,
        orquestrador: OrquestradorOmnime,
        view: InterfaceGraficaPort,
        executar_tarefa: Callable[[Callable[[], None], str], None],
        log_ui: Callable[[str], None],
        config_store: ConfigStorePort,
        system_launcher: SystemLauncherPort,
        sync_season: Callable[[], None],
    ) -> None:
        self._orquestrador = orquestrador
        self._view = view
        self._executar_tarefa = executar_tarefa
        self._log_ui = log_ui
        self._config_store = config_store
        self._launcher = system_launcher
        self._sync_season = sync_season

    def _abrir_pasta(self, pasta: str, descricao: str) -> None:
        if self._launcher.abrir_pasta(pasta):
            self._log_ui(f"[INFO] {descricao} aberta: {pasta}")
        else:
            self._log_ui(f"[AVISO] {descricao} ainda nao existe: {pasta}")

    def open_logs_folder(self) -> None:
        """Abre a pasta de logs de auditoria no explorador do sistema."""
        self._abrir_pasta(
            escolher_diretorio_logs(self._config_store.obter_log_dir()),
            "Pasta de logs",
        )

    def abrir_pasta_banco(self) -> None:
        """Abre a pasta onde o banco SQLite esta armazenado."""
        self._abrir_pasta(os.path.dirname(self._config_store.obter_db_path()), "Pasta do banco")

    def abrir_pasta_cache(self) -> None:
        """Abre a pasta de cache de capas e temporada."""
        self._abrir_pasta(self._config_store.obter_capas_dir(), "Pasta de cache")

    def definir_nivel_log(self, nivel: str) -> None:
        """Altera o nivel de logging em tempo real entre INFO e DEBUG."""
        aplicado = aplicar_nivel_logger(nivel)
        self._log_ui(f"[DEV] Nivel de log: {aplicado}")

    def obter_diagnostico_sistema(
        self, ao_concluir: Callable[[DiagnosticoSistemaDTO], None] | None = None
    ) -> None:
        """Coleta diagnostico do sistema em background e entrega o resultado na UI thread."""
        def _tarefa() -> None:
            dados = self._orquestrador.obter_diagnostico_sistema()
            dto = mapear_diagnostico_para_dto(dados)
            if callable(ao_concluir):
                cb = ao_concluir
                self._view.dispatch(lambda: cb(dto))

        self._executar_tarefa(_tarefa, "obter diagnostico do sistema")

    def limpar_cache_temporada_e_capas(
        self, ao_concluir: Callable[[CacheCleanupResultDTO], None] | None = None
    ) -> None:
        """Limpa cache de temporada e capas em disco, notifica a UI e resincroniza a grade."""
        def _tarefa() -> None:
            resumo = self._orquestrador.limpar_cache_temporada_e_capas()
            resumo_dto = CacheCleanupResultDTO(
                capas_removidas=int(resumo.get("capas_removidas", 0)),
                cache_temporada_removido=int(resumo.get("cache_temporada_removido", 0)),
                sinopses_removidas=int(resumo.get("sinopses_removidas", 0)),
            )
            self._log_ui(
                "[DEV] Cache limpo: "
                f"{resumo_dto.capas_removidas} capa(s), "
                f"temporada={resumo_dto.cache_temporada_removido}, "
                f"sinopses={resumo_dto.sinopses_removidas}."
            )
            if callable(ao_concluir):
                cb = ao_concluir
                self._view.dispatch(lambda: cb(resumo_dto))
            self._sync_season()

        self._executar_tarefa(_tarefa, "limpar cache de temporada e capas")
