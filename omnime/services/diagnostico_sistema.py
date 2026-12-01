"""Servico de coleta de diagnostico tecnico do sistema sem expor credenciais."""
from __future__ import annotations

import os
import platform
from collections.abc import Mapping
from typing import Any

from .. import __version__
from ..logger import escolher_diretorio_logs, obter_nivel_log
from ..ports.config_store_port import ConfigStorePort
from ..ports.repository_port import RepositoryPort

_EXTENSOES_CAPA = (".jpg", ".jpeg", ".png", ".webp")


class DiagnosticoSistemaService:
    """Consolida metricas operacionais, caminhos e estado do banco para suporte tecnico."""

    @staticmethod
    def coletar(
        repo: RepositoryPort,
        status_sistema: Mapping[str, Any],
        library_dir: str | None = None,
        capas_dir_override: str | None = None,
        config_store: ConfigStorePort | None = None,
    ) -> dict[str, Any]:
        """Coleta o snapshot de diagnostico garantindo ausencia de senhas e chaves."""
        if config_store is None:
            raise ValueError("config_store e obrigatorio para coletar diagnostico do sistema.")
        store = config_store
        cfg = store.carregar()
        pasta_capas = (
            capas_dir_override.strip()
            if isinstance(capas_dir_override, str) and capas_dir_override.strip()
            else cfg.capas_dir
        )

        obras = repo.listar_obras()
        episodios = repo.listar_episodios()
        contagem_por_status: dict[str, int] = {}
        for ep in episodios:
            chave = ep.status.value
            contagem_por_status[chave] = contagem_por_status.get(chave, 0) + 1

        capas_arquivos, capas_bytes = 0, 0
        if isinstance(pasta_capas, str) and os.path.isdir(pasta_capas):
            try:
                for entrada in os.scandir(pasta_capas):
                    if entrada.is_file() and entrada.name.lower().endswith(_EXTENSOES_CAPA):
                        capas_arquivos += 1
                        try:
                            capas_bytes += entrada.stat().st_size
                        except OSError:
                            pass
            except OSError:
                pass

        proj_dir = store.obter_diretorio_projeto()
        banco_existe = os.path.isfile(cfg.db_path)
        banco_bytes = 0
        if banco_existe:
            try:
                banco_bytes = os.path.getsize(cfg.db_path)
            except OSError:
                pass

        return {
            "versao_app": __version__,
            "sistema_operacional": platform.platform(),
            "python_versao": platform.python_version(),
            "dev_mode": cfg.dev_mode,
            "nivel_log": obter_nivel_log(),
            "caminhos": {
                "diretorio_projeto": proj_dir,
                "library_dir": library_dir or cfg.library_dir,
                "db_path": cfg.db_path,
                "log_dir": escolher_diretorio_logs(cfg.log_dir),
                "capas_dir": pasta_capas,
                "tradutor_exe_path": cfg.tradutor_exe_path,
                "tradutor_python_path": cfg.tradutor_python_path or "",
                "mpchc_exe_path": cfg.mpchc_exe_path,
                "qb_url": cfg.qb_url,
                "qb_modo": getattr(cfg, "qb_modo", "gerenciado"),
                "qb_exe_path": getattr(cfg, "qb_exe_path", ""),
                "qb_profile_dir": getattr(cfg, "qb_profile_dir", ""),
            },
            "arquivos_config": {
                "env_existe": os.path.isfile(os.path.join(proj_dir, ".env")),
                "preferencias_existe": os.path.isfile(os.path.join(proj_dir, "preferencias.json")),
                "banco_existe": banco_existe,
                "banco_bytes": banco_bytes,
                "cache_temporada_existe": os.path.isfile(os.path.join(pasta_capas, "temporada_cache.json")),
            },
            "integracoes": dict(status_sistema),
            "banco": {
                "total_obras": len(obras),
                "total_episodios": len(episodios),
                "episodios_por_status": contagem_por_status,
            },
            "cache_disco": {
                "capas_arquivos": capas_arquivos,
                "capas_bytes": capas_bytes,
            },
        }


def coletar_diagnostico_sistema(
    repo: RepositoryPort,
    status_sistema: Mapping[str, Any],
    library_dir: str | None = None,
    capas_dir_override: str | None = None,
    config_store: ConfigStorePort | None = None,
) -> dict[str, Any]:
    """Atalho funcional para coletar diagnostico do sistema via DiagnosticoSistemaService."""
    return DiagnosticoSistemaService.coletar(
        repo=repo,
        status_sistema=status_sistema,
        library_dir=library_dir,
        capas_dir_override=capas_dir_override,
        config_store=config_store,
    )
