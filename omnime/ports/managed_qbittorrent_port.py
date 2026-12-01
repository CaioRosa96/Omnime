"""Porta abstrata para provisionamento e ciclo de vida do qBittorrent isolado."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class ResultadoPreparacaoQB:
    """Resultado imutavel da preparacao de perfil isolado e credenciais da WebUI."""

    url: str
    usuario: str
    senha: str
    porta: int
    ini_path: str
    alterou_credenciais: bool = False


@runtime_checkable
class ManagedQBittorrentPort(Protocol):
    """Contrato para gerenciar instancia isolada do qBittorrent sem acoplar ao SO."""

    def detectar_executavel(self, caminho_customizado: str = "") -> str: ...

    def garantir_perfil_e_credenciais(
        self,
        profile_dir: str,
        url_atual: str,
        usuario_atual: str,
        senha_atual: str,
    ) -> ResultadoPreparacaoQB: ...

    def garantir_em_execucao(
        self,
        exe_path: str,
        profile_dir: str,
        url: str,
        testar_online: Callable[[], bool],
        forcar: bool = False,
    ) -> tuple[bool, str]: ...

    def encerrar_se_gerenciado(self, encerrar_api_cb: Callable[[], bool]) -> bool: ...
