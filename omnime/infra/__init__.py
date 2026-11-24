"""Camada de infraestrutura concreta (paths, configuracao, instaladores e SO) do Omnime."""
from __future__ import annotations

from .baixador_releases import BaixadorReleasesGithub, ErroDownloadPermanente
from .config_store import ConfiguracaoSistema, EnvJsonConfigStore, ler_arquivo_env
from .instalador_dependencias import InstaladorDependencias
from .mpchc_ini import ler_linhas_ini_mpchc
from .paths import (
    garantir_tcl_tk_windows,
    obter_caminho_preferencias,
    obter_capas_dir_padrao,
    obter_db_path_padrao,
    obter_diretorio_execucao,
    obter_diretorio_projeto,
    obter_library_dir_padrao,
    obter_log_dir_padrao,
)
from .season_cache_store import SeasonCacheStore
from .system_launcher import SystemLauncher

__all__ = [
    "BaixadorReleasesGithub",
    "ConfiguracaoSistema",
    "EnvJsonConfigStore",
    "ErroDownloadPermanente",
    "InstaladorDependencias",
    "SeasonCacheStore",
    "SystemLauncher",
    "garantir_tcl_tk_windows",
    "ler_arquivo_env",
    "ler_linhas_ini_mpchc",
    "obter_caminho_preferencias",
    "obter_capas_dir_padrao",
    "obter_db_path_padrao",
    "obter_diretorio_execucao",
    "obter_diretorio_projeto",
    "obter_library_dir_padrao",
    "obter_log_dir_padrao",
]
