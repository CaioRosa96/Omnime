"""Porta abstrata e value objects para verificacao e aplicacao segura de atualizacoes."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class ResultadoVerificacaoAtualizacao:
    """Resultado imutavel da consulta de nova versao no GitHub Releases."""

    alvo: str
    versao_atual: str
    versao_disponivel: str = ""
    disponivel: bool = False
    pode_auto_atualizar: bool = False
    url_release: str = ""
    url_download: str = ""
    nome_asset: str = ""
    sha256_esperado: str = ""
    notas_resumo: str = ""
    erro: str = ""
    codigo_erro: str = ""
    modo_execucao: str = "source"


@dataclass(frozen=True, slots=True)
class PlanoAplicacaoAtualizacao:
    """Staging validado por SHA-256 e pronto para substituicao atomica --onedir."""

    versao_destino: str
    diretorio_app: str
    diretorio_staging: str
    diretorio_extraido: str
    caminho_zip: str
    sha256_validado: str


@runtime_checkable
class UpdaterPort(Protocol):
    """Contrato para verificacao de versoes e aplicacao segura de atualizacoes."""

    def executando_compilado(self) -> bool: ...

    def verificar_atualizacao_omnime(
        self, versao_atual: str
    ) -> ResultadoVerificacaoAtualizacao: ...

    def verificar_atualizacao_tradutor(self) -> ResultadoVerificacaoAtualizacao: ...

    def preparar_atualizacao_omnime(
        self,
        resultado: ResultadoVerificacaoAtualizacao,
        ao_progredir: Callable[[float, str], None] | None = None,
        cancelado: Callable[[], bool] | None = None,
    ) -> PlanoAplicacaoAtualizacao: ...

    def aplicar_atualizacao_omnime(self, plano: PlanoAplicacaoAtualizacao) -> bool: ...

    def atualizar_tradutor(
        self,
        ao_progredir: Callable[[float, str], None] | None = None,
        cancelado: Callable[[], bool] | None = None,
    ) -> str: ...
