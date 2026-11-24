"""Resolucao pura de diretorios e caminhos padrao sem dependencia de config ou logger."""
from __future__ import annotations

import os
import sys
from typing import Mapping, Optional

NOME_ARQUIVO_PREFERENCIAS = "preferencias.json"


def obter_diretorio_execucao() -> str:
    """Retorna o diretorio raiz de execucao (executavel frozen ou raiz do repositorio)."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def obter_diretorio_projeto() -> str:
    """Alias explicito para o diretorio base de dados e configuracoes locais."""
    return obter_diretorio_execucao()


def obter_caminho_preferencias(diretorio: Optional[str] = None) -> str:
    """Retorna o caminho completo de preferencias.json no diretorio indicado ou de execucao."""
    base = diretorio or obter_diretorio_execucao()
    return os.path.join(base, NOME_ARQUIVO_PREFERENCIAS)


def obter_library_dir_padrao(
    diretorio_base: Optional[str] = None,
    env: Optional[Mapping[str, str]] = None,
) -> str:
    """Resolve o diretorio da Biblioteca a partir de variaveis informadas ou pasta padrao."""
    raiz = diretorio_base or obter_diretorio_projeto()
    mapa = env if env is not None else os.environ
    padrao = os.path.join(raiz, "Biblioteca")
    return os.path.abspath(mapa.get("OMNIME_LIBRARY_DIR") or padrao)


def obter_db_path_padrao(
    diretorio_base: Optional[str] = None,
    env: Optional[Mapping[str, str]] = None,
) -> str:
    """Resolve o caminho do banco SQLite WAL."""
    raiz = diretorio_base or obter_diretorio_projeto()
    mapa = env if env is not None else os.environ
    db_env = mapa.get("OMNIME_DB_PATH") or "omnime.db"
    if os.path.isabs(db_env):
        return db_env
    return os.path.abspath(os.path.join(raiz, db_env))


def obter_capas_dir_padrao(diretorio_base: Optional[str] = None) -> str:
    """Retorna o caminho da pasta local de cache de capas e temporada."""
    raiz = diretorio_base or obter_diretorio_projeto()
    return os.path.join(raiz, "cache_capas")


def obter_log_dir_padrao(
    diretorio_base: Optional[str] = None,
    env: Optional[Mapping[str, str]] = None,
) -> str:
    """Resolve o diretorio preferencial para gravacao de arquivos de log."""
    raiz = diretorio_base or obter_diretorio_projeto()
    mapa = env if env is not None else os.environ
    env_dir = mapa.get("OMNIME_LOG_DIR")
    if env_dir:
        return os.path.abspath(env_dir)
    return os.path.abspath(os.path.join(raiz, "logs"))


def garantir_tcl_tk_windows() -> None:
    """Garante que as variaveis TCL_LIBRARY e TK_LIBRARY apontem para os bundles do Python no Windows."""
    if sys.platform == "win32":
        tcl_path = os.path.join(sys.base_prefix, "tcl", "tcl8.6")
        tk_path = os.path.join(sys.base_prefix, "tcl", "tk8.6")
        if os.path.isdir(tcl_path) and "TCL_LIBRARY" not in os.environ:
            os.environ["TCL_LIBRARY"] = tcl_path
        if os.path.isdir(tk_path) and "TK_LIBRARY" not in os.environ:
            os.environ["TK_LIBRARY"] = tk_path
