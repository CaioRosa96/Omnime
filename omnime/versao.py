"""Metadados centralizados de versao e identificacao oficial do Omnime (Fonte Unica da Verdade)."""
from __future__ import annotations

from typing import Final


class InfoVersao:
    """Contrato estatico com versao, nome oficial e URLs consumidas pela UI, logger e diagnostico."""

    NUMERO: Final[str] = "1.8.0"
    NOME_APP: Final[str] = "Omnime"
    DESCRICAO_TITULO: Final[str] = "Gerenciador Automático de Animes"
    URL_REPOSITORIO: Final[str] = "https://github.com/CaioRosa96/Omnime"
    URL_RELEASES: Final[str] = "https://github.com/CaioRosa96/Omnime/releases"
    URL_API_RELEASES: Final[str] = "https://api.github.com/repos/CaioRosa96/Omnime/releases/latest"
    URL_MPCHC_RELEASES: Final[str] = "https://github.com/clsid2/mpc-hc/releases"
    URL_TRADUTOR_REPO: Final[str] = "https://github.com/CaioRosa96/TradutorDeLegendas"
    URL_API_TRADUTOR_RELEASES: Final[str] = (
        "https://api.github.com/repos/CaioRosa96/TradutorDeLegendas/releases/latest"
    )
    URL_QBITTORRENT_DOWNLOAD: Final[str] = "https://www.qbittorrent.org/download"

    @classmethod
    def tag(cls) -> str:
        """Retorna a tag de versao com prefixo 'v' (ex.: 'v1.1.1')."""
        return f"v{cls.NUMERO}"

    @classmethod
    def titulo_janela(cls) -> str:
        """Retorna o titulo padronizado da janela principal incluindo a versao ativa."""
        return f"{cls.NOME_APP} - {cls.DESCRICAO_TITULO} {cls.tag()}"

    @classmethod
    def rotulo_sobre(cls) -> str:
        """Retorna o cabecalho de versao exibido na aba Sobre."""
        return f"{cls.NOME_APP} {cls.tag()}"
