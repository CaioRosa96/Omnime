"""Value Object imutavel para diagnostico granular de conexao do downloader."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .enums import StatusConexaoDownloader


@dataclass(frozen=True, slots=True)
class DiagnosticoConexaoDownloader:
    """Resultado detalhado de conectividade e autenticacao do cliente de download."""

    ok: bool
    codigo: StatusConexaoDownloader
    mensagem: str
    versao_app: Optional[str] = None
    url_testada: str = ""
