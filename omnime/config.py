"""Fachada retrocompativel de configuracoes delegando para EnvJsonConfigStore (omnime.infra)."""
from __future__ import annotations

import os
from typing import Any, Optional

from .detector_ferramentas import DetectorFerramentas, resolver_python_venv
from .infra.config_store import ConfiguracaoSistema, EnvJsonConfigStore, ler_arquivo_env
from .infra.paths import obter_diretorio_execucao
from .preferencias_portateis import PreferenciasPortateis


def _carregar_env(diretorio_base: str) -> None:
    """Carrega o arquivo .env se existir na raiz do projeto sem sobrescrever variaveis ja definidas."""
    for chave, valor in ler_arquivo_env(diretorio_base).items():
        if chave not in os.environ:
            os.environ[chave] = valor


class GerenciadorConfig:
    """Fachada retrocompativel de caminhos, variaveis de ambiente e deteccao de executaveis."""

    DIRETORIO_EXECUCAO = obter_diretorio_execucao()
    DIRETORIO_PROJETO = DIRETORIO_EXECUCAO
    _inicializado: bool = False

    @classmethod
    def _criar_store(cls) -> EnvJsonConfigStore:
        return EnvJsonConfigStore(
            diretorio_execucao=cls.DIRETORIO_EXECUCAO,
            diretorio_projeto=cls.DIRETORIO_PROJETO,
        )

    @classmethod
    def resetar_inicializacao(cls) -> None:
        """Reseta a flag de inicializacao para forcar nova leitura do ambiente."""
        cls._inicializado = False

    @classmethod
    def inicializar(cls, forcar: bool = False) -> None:
        """Carrega preferencias.json (prioritario) e depois o .env, sem sobrescrever o ambiente."""
        import sys

        if cls._inicializado and not forcar:
            return
        PreferenciasPortateis.aplicar_no_ambiente(
            PreferenciasPortateis.caminho_no_diretorio(cls.DIRETORIO_PROJETO)
        )
        _carregar_env(cls.DIRETORIO_PROJETO)
        if getattr(sys, "frozen", False):
            pai_dev = os.path.dirname(os.path.dirname(cls.DIRETORIO_EXECUCAO))
            PreferenciasPortateis.aplicar_no_ambiente(PreferenciasPortateis.caminho_no_diretorio(pai_dev))
            _carregar_env(pai_dev)
        cls._inicializado = True

    @classmethod
    def get_library_dir(cls) -> str:
        cls.inicializar()
        return cls._criar_store().carregar().library_dir

    @classmethod
    def get_db_path(cls) -> str:
        cls.inicializar()
        return cls._criar_store().obter_db_path()

    @classmethod
    def get_capas_dir(cls) -> str:
        cls.inicializar()
        return cls._criar_store().obter_capas_dir()

    @classmethod
    def get_log_dir(cls) -> str:
        cls.inicializar()
        return cls._criar_store().obter_log_dir()

    @classmethod
    def criar_detector(cls) -> DetectorFerramentas:
        """Cria o detector heuristico ancorado no diretorio do executavel (pasta bin/ Sidecar)."""
        return DetectorFerramentas(cls.DIRETORIO_EXECUCAO)

    @classmethod
    def get_tradutor_paths(cls) -> tuple[str, Optional[str]]:
        """Retorna (executavel_ou_script, python_venv_opcional): preferencia salva, bin/ local e sistema."""
        cls.inicializar()
        cfg = cls._criar_store().carregar()
        return cfg.tradutor_exe_path, cfg.tradutor_python_path

    @classmethod
    def get_mpchc_path(cls) -> str:
        """Localiza o MPC-HC priorizando preferencia salva, pasta local bin/ e instalacao do sistema."""
        cls.inicializar()
        return cls._criar_store().carregar().mpchc_exe_path

    @classmethod
    def get_qbittorrent_config(cls) -> dict[str, str]:
        cls.inicializar()
        cfg = cls._criar_store().carregar()
        return {
            "url": cfg.qb_url,
            "username": cfg.qb_username,
            "password": cfg.qb_password,
            "category": cfg.qb_category,
        }

    @classmethod
    def get_auto_delete_watched_video(cls) -> bool:
        cls.inicializar()
        return cls._criar_store().carregar().auto_delete_watched_video

    @classmethod
    def get_dev_mode(cls) -> bool:
        cls.inicializar()
        return cls._criar_store().carregar().dev_mode

    @classmethod
    def carregar_configuracao_completa(cls) -> ConfiguracaoSistema:
        cls.inicializar()
        return cls._criar_store().carregar()


def salvar_config_em_env(caminho_env: str, config: Any) -> None:
    """Atualiza o snapshot persistido (.env + preferencias.json) e sincroniza fachada legada."""
    atualizacoes = EnvJsonConfigStore._serializar_atualizacoes(config)
    for chave, valor in atualizacoes.items():
        os.environ[chave] = valor
    GerenciadorConfig._criar_store().salvar(caminho_env, config)
    GerenciadorConfig.resetar_inicializacao()


__all__ = [
    "ConfiguracaoSistema",
    "DetectorFerramentas",
    "GerenciadorConfig",
    "resolver_python_venv",
    "salvar_config_em_env",
]
