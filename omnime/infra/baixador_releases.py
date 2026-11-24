"""Servico de resolucao de releases do GitHub e download atomico seguro com protecao ZipSlip."""
from __future__ import annotations

import os
import zipfile
from pathlib import Path
from typing import Any, Callable, Optional, Sequence

import requests


class ErroDownloadPermanente(RuntimeError):
    """Erro irrecuperavel de download (4xx, erro de seguranca ou asset inexistente)."""


class BaixadorReleasesGithub:
    """Resolve assets no GitHub Releases e executa downloads com gravacao atomica."""

    TIMEOUT_PADRAO = 15
    CHUNK_SIZE = 64 * 1024

    def __init__(self, sessao: Any = None, timeout_segundos: int = TIMEOUT_PADRAO) -> None:
        self._sessao = sessao or requests.Session()
        self._timeout = timeout_segundos

    def resolver_asset(
        self, url_api: str, filtros: Sequence[Callable[[str], bool]]
    ) -> tuple[str, str]:
        """Consulta o endpoint da release e retorna (nome_asset, url_download) pelo primeiro filtro atendido."""
        headers = {"Accept": "application/vnd.github+json", "User-Agent": "Omnime-Desktop"}
        resposta = self._sessao.get(url_api, headers=headers, timeout=self._timeout)
        if resposta.status_code >= 400:
            raise ErroDownloadPermanente(f"HTTP {resposta.status_code}")

        dados = resposta.json() if callable(getattr(resposta, "json", None)) else {}
        assets = dados.get("assets", []) if isinstance(dados, dict) else []

        for filtro in filtros:
            for asset in assets:
                nome = str(asset.get("name", ""))
                url_download = str(asset.get("browser_download_url", ""))
                if filtro(nome) and url_download:
                    return nome, url_download

        raise ErroDownloadPermanente("Nenhum asset compativel localizado na release do GitHub.")

    def baixar(
        self,
        url: str,
        destino: str,
        ao_progredir: Optional[Callable[[float, str], None]] = None,
        cancelado: Optional[Callable[[], bool]] = None,
    ) -> str:
        """Executa download streaming com gravacao atomica via arquivo temporario .part."""
        caminho_final = os.path.abspath(destino)
        os.makedirs(os.path.dirname(caminho_final), exist_ok=True)
        caminho_part = f"{caminho_final}.part"

        if ao_progredir:
            ao_progredir(0.0, "Iniciando conexao...")

        with self._sessao.get(url, stream=True, timeout=self._timeout) as resposta:
            if getattr(resposta, "status_code", 200) >= 400:
                raise ErroDownloadPermanente(f"HTTP {resposta.status_code}")

            total = int(resposta.headers.get("content-length", 0))
            baixado = 0

            with open(caminho_part, "wb") as arq:
                for pedaco in resposta.iter_content(chunk_size=self.CHUNK_SIZE):
                    if cancelado and cancelado():
                        raise InterruptedError("Download cancelado pelo usuario.")
                    if pedaco:
                        arq.write(pedaco)
                        baixado += len(pedaco)
                        if ao_progredir and total > 0:
                            ao_progredir(min(0.99, baixado / total), f"Baixando ({baixado // 1024} KB)...")

        if os.path.isfile(caminho_final):
            os.remove(caminho_final)
        os.replace(caminho_part, caminho_final)

        if ao_progredir:
            ao_progredir(1.0, "Download concluido com sucesso.")

        return caminho_final

    @classmethod
    def extrair_zip_seguro(cls, caminho_zip: str, pasta_destino: str) -> None:
        """Extrai um arquivo ZIP com validacao estrita contra ataques de ZipSlip."""
        destino_resolvido = Path(pasta_destino).resolve()
        destino_resolvido.mkdir(parents=True, exist_ok=True)

        with zipfile.ZipFile(caminho_zip, "r") as zf:
            for membro in zf.infolist():
                alvo = (destino_resolvido / membro.filename).resolve()
                if destino_resolvido not in alvo.parents and alvo != destino_resolvido:
                    raise ErroDownloadPermanente(
                        f"Entrada zip maliciosa detectada (ZipSlip): {membro.filename}"
                    )
            zf.extractall(destino_resolvido)
