"""Servico de resolucao de releases do GitHub, download atomico e validacao SHA-256/ZipSlip."""
from __future__ import annotations

import hashlib
import hmac
import os
import zipfile
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import requests

HOSTS_GITHUB_PERMITIDOS = frozenset({
    "github.com",
    "api.github.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
})


class ErroDownloadPermanente(RuntimeError):
    """Erro irrecuperavel de download (4xx, erro de seguranca ou asset inexistente)."""


def validar_url_github_https(url: str) -> None:
    """Exige protocolo HTTPS e dominio oficial do GitHub para evitar redirecionamentos inseguros."""
    bruta = str(url or "").strip()
    parsed = urlparse(bruta)
    host = (parsed.hostname or "").lower()
    if parsed.scheme.lower() != "https" or host not in HOSTS_GITHUB_PERMITIDOS:
        raise ErroDownloadPermanente(f"URL de atualizacao/download nao confiavel bloqueada: {bruta}")


def calcular_sha256_arquivo(caminho: str, chunk_size: int = 65536) -> str:
    """Calcula digest hexadecimal SHA-256 em streaming para evitar alto uso de memoria."""
    digest = hashlib.sha256()
    with open(caminho, "rb") as arq:
        while pedaco := arq.read(chunk_size):
            digest.update(pedaco)
    return digest.hexdigest().lower()


def verificar_sha256(caminho: str, sha256_esperado: str) -> bool:
    """Compara o SHA-256 real do arquivo contra o hash esperado em tempo constante."""
    esperado = str(sha256_esperado or "").strip().lower()
    if esperado.startswith("sha256:"):
        esperado = esperado.split(":", 1)[1].strip()
    if len(esperado) != 64 or not all(c in "0123456789abcdef" for c in esperado):
        return False
    atual = calcular_sha256_arquivo(caminho)
    return hmac.compare_digest(atual, esperado)


def parsear_sha256sums(conteudo: str) -> dict[str, str]:
    """Interpreta arquivos SHA256SUMS.txt (<hash>  <arquivo> ou <hash> *<arquivo>)."""
    mapa: dict[str, str] = {}
    for linha in str(conteudo or "").splitlines():
        limpa = linha.strip()
        if not limpa or limpa.startswith("#"):
            continue
        partes = limpa.split(None, 1)
        if len(partes) != 2:
            continue
        digest, nome = partes[0].strip().lower(), partes[1].strip()
        if nome.startswith("*"):
            nome = nome[1:].strip()
        nome_base = os.path.basename(nome)
        if len(digest) == 64 and all(c in "0123456789abcdef" for c in digest) and nome_base:
            mapa[nome_base.lower()] = digest
    return mapa


class BaixadorReleasesGithub:
    """Resolve assets no GitHub Releases e executa downloads com gravacao atomica."""

    TIMEOUT_PADRAO = 15
    CHUNK_SIZE = 64 * 1024

    def __init__(self, sessao: Any = None, timeout_segundos: int = TIMEOUT_PADRAO) -> None:
        self._sessao = sessao or requests.Session()
        self._timeout = timeout_segundos

    def obter_release_detalhada(self, url_api: str) -> dict[str, Any]:
        """Consulta metadata JSON completa de uma release do GitHub."""
        validar_url_github_https(url_api)
        headers = {"Accept": "application/vnd.github+json", "User-Agent": "Omnime-Desktop"}
        resposta = self._sessao.get(url_api, headers=headers, timeout=self._timeout)
        status = int(getattr(resposta, "status_code", 200))
        if status >= 400:
            raise ErroDownloadPermanente(f"HTTP {status}")
        dados = resposta.json() if callable(getattr(resposta, "json", None)) else {}
        return dict(dados) if isinstance(dados, dict) else {}

    def baixar_texto(self, url: str) -> str:
        """Baixa arquivo textual pequeno (ex.: SHA256SUMS.txt) exclusivamente via HTTPS GitHub."""
        validar_url_github_https(url)
        headers = {"User-Agent": "Omnime-Desktop"}
        resposta = self._sessao.get(url, headers=headers, timeout=self._timeout)
        status = int(getattr(resposta, "status_code", 200))
        if status >= 400:
            raise ErroDownloadPermanente(f"HTTP {status}")
        texto = getattr(resposta, "text", None)
        if isinstance(texto, str):
            return texto
        conteudo = getattr(resposta, "content", b"")
        return bytes(conteudo).decode("utf-8", errors="replace")

    def extrair_sha256_de_release(
        self, dados_release: Mapping[str, Any], nome_asset: str
    ) -> str:
        """Resolve SHA-256 esperado via SHA256SUMS.txt ou campo asset.digest da GitHub API."""
        assets = dados_release.get("assets", []) if isinstance(dados_release, Mapping) else []
        alvo_lower = os.path.basename(str(nome_asset or "")).lower()
        for asset in assets:
            nome = str(asset.get("name", "")).strip().lower()
            url_sums = str(asset.get("browser_download_url", "")).strip()
            if nome in ("sha256sums.txt", "sha256sums") and url_sums:
                try:
                    mapa = parsear_sha256sums(self.baixar_texto(url_sums))
                    if alvo_lower in mapa:
                        return mapa[alvo_lower]
                except Exception:
                    break
        for asset in assets:
            nome = str(asset.get("name", "")).strip().lower()
            if nome != alvo_lower:
                continue
            digest = str(asset.get("digest", "") or "").strip().lower()
            if digest.startswith("sha256:"):
                digest = digest.split(":", 1)[1].strip()
            if len(digest) == 64 and all(c in "0123456789abcdef" for c in digest):
                return digest
        return ""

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
        ao_progredir: Callable[[float, str], None] | None = None,
        cancelado: Callable[[], bool] | None = None,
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
