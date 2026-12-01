"""Verificador SemVer de atualizacoes do Omnime e do TradutorDeLegendas no GitHub."""
from __future__ import annotations

import json
import os
import re
from collections.abc import Mapping
from typing import Any

import requests

from ..detector_ferramentas import ORIGEM_AUSENTE, ORIGEM_PORTATIL, DetectorFerramentas
from ..ports.updater_port import ResultadoVerificacaoAtualizacao
from ..versao import InfoVersao
from .baixador_releases import (
    BaixadorReleasesGithub,
    ErroDownloadPermanente,
    calcular_sha256_arquivo,
    validar_url_github_https,
)

NOME_MANIFESTO_TRADUTOR = ".versao.json"
_RE_SEMVER = re.compile(r"v?(\d+)\.(\d+)\.(\d+)")


def parsear_semver(versao: str) -> tuple[int, int, int]:
    """Extrai tupla (major, minor, patch) de tags como 'v1.7.0' ou '1.7.0'."""
    match = _RE_SEMVER.search(str(versao or "").strip())
    if not match:
        return (0, 0, 0)
    return (int(match.group(1)), int(match.group(2)), int(match.group(3)))


def formatar_semver_limpo(versao: str) -> str:
    """Normaliza string SemVer sem prefixo 'v'."""
    match = _RE_SEMVER.search(str(versao or "").strip())
    if not match:
        return str(versao or "").strip().lstrip("vV")
    return f"{int(match.group(1))}.{int(match.group(2))}.{int(match.group(3))}"


def versao_mais_recente(remota: str, atual: str) -> bool:
    """Retorna True somente quando a versao remota e estritamente superior a atual."""
    tupla_rem = parsear_semver(remota)
    tupla_atu = parsear_semver(atual)
    if tupla_rem == (0, 0, 0):
        return False
    return tupla_rem > tupla_atu


def ler_manifesto_tradutor(pasta_tradutor: str) -> dict[str, str]:
    """Le .versao.json da pasta portatil do tradutor sem falhar se ausente/corrompido."""
    caminho = os.path.join(pasta_tradutor, NOME_MANIFESTO_TRADUTOR)
    if not os.path.isfile(caminho):
        return {}
    try:
        with open(caminho, encoding="utf-8") as arq:
            dados = json.load(arq)
    except (OSError, ValueError):
        return {}
    if not isinstance(dados, dict):
        return {}
    return {str(k): str(v) for k, v in dados.items() if isinstance(v, (str, int, float))}


def gravar_manifesto_tradutor(
    pasta_tradutor: str, tag: str, nome_asset: str, sha256: str
) -> None:
    """Grava atomicamente .versao.json com metadados da versao instalada em bin/."""
    os.makedirs(pasta_tradutor, exist_ok=True)
    destino = os.path.join(pasta_tradutor, NOME_MANIFESTO_TRADUTOR)
    temp = f"{destino}.tmp"
    payload = {
        "tag": formatar_semver_limpo(tag) or str(tag or "").strip(),
        "asset": str(nome_asset or "").strip(),
        "sha256": str(sha256 or "").strip().lower(),
    }
    with open(temp, "w", encoding="utf-8") as arq:
        json.dump(payload, arq, indent=2, ensure_ascii=False)
    os.replace(temp, destino)


def _selecionar_asset_omnime(dados_release: Mapping[str, Any]) -> tuple[str, str]:
    assets = dados_release.get("assets", []) if isinstance(dados_release, Mapping) else []
    filtros = (
        lambda n: "omnime" in n.lower() and "win64" in n.lower() and n.lower().endswith(".zip"),
        lambda n: "omnime" in n.lower() and n.lower().endswith(".zip"),
        lambda n: n.lower().endswith(".zip"),
    )
    for filtro in filtros:
        for asset in assets:
            nome = str(asset.get("name", ""))
            url = str(asset.get("browser_download_url", ""))
            if filtro(nome) and url:
                return nome, url
    return "", ""


def _selecionar_asset_tradutor(dados_release: Mapping[str, Any]) -> tuple[str, str]:
    assets = dados_release.get("assets", []) if isinstance(dados_release, Mapping) else []
    filtros = (
        lambda n: n.lower() == "tradutorlegendas.exe",
        lambda n: n.lower() == "tradutorlegendas_classico.exe",
        lambda n: n.lower().endswith(".exe"),
        lambda n: n.lower().endswith(".zip"),
    )
    for filtro in filtros:
        for asset in assets:
            nome = str(asset.get("name", ""))
            url = str(asset.get("browser_download_url", ""))
            if filtro(nome) and url:
                return nome, url
    return "", ""


def _resumir_erro_http(exc: Exception) -> tuple[str, str]:
    msg = str(exc)
    if "HTTP 404" in msg:
        return "sem_release", "Nenhuma release publica disponivel."
    if "HTTP 403" in msg or "HTTP 429" in msg:
        return "rate_limit", "Limite de consultas da API do GitHub atingido."
    return "erro_rede", msg or "Falha de comunicacao com o GitHub."


class VerificadorAtualizacaoGithub:
    """Consulta GitHub Releases para Omnime e TradutorDeLegendas com tratamento seguro."""

    def __init__(
        self,
        baixador: BaixadorReleasesGithub | None = None,
        url_api_omnime: str = InfoVersao.URL_API_RELEASES,
        url_releases_omnime: str = InfoVersao.URL_RELEASES,
        url_api_tradutor: str = InfoVersao.URL_API_TRADUTOR_RELEASES,
        url_repo_tradutor: str = InfoVersao.URL_TRADUTOR_REPO,
    ) -> None:
        self._baixador = baixador or BaixadorReleasesGithub(timeout_segundos=10)
        self._url_api_omnime = url_api_omnime
        self._url_releases_omnime = url_releases_omnime
        self._url_api_tradutor = url_api_tradutor
        self._url_repo_tradutor = url_repo_tradutor

    def verificar_omnime(
        self,
        versao_atual: str,
        executando_compilado: bool,
        pode_escrever_app: bool = True,
    ) -> ResultadoVerificacaoAtualizacao:
        """Verifica se existe release estavel mais recente para o Omnime."""
        modo = "frozen" if executando_compilado else "source"
        try:
            dados = self._baixador.obter_release_detalhada(self._url_api_omnime)
        except (ErroDownloadPermanente, requests.RequestException, ValueError) as exc:
            cod, msg = _resumir_erro_http(exc)
            return ResultadoVerificacaoAtualizacao(
                alvo="omnime",
                versao_atual=versao_atual,
                url_release=self._url_releases_omnime,
                erro=msg,
                codigo_erro=cod,
                modo_execucao=modo,
            )

        if bool(dados.get("draft")) or bool(dados.get("prerelease")):
            return ResultadoVerificacaoAtualizacao(
                alvo="omnime",
                versao_atual=versao_atual,
                url_release=self._url_releases_omnime,
                modo_execucao=modo,
            )

        versao_remota = formatar_semver_limpo(str(dados.get("tag_name", "")))
        url_rel = str(dados.get("html_url") or self._url_releases_omnime).strip()
        notas = str(dados.get("body") or "").strip()[:400]
        disponivel = versao_mais_recente(versao_remota, versao_atual)

        if not disponivel:
            return ResultadoVerificacaoAtualizacao(
                alvo="omnime",
                versao_atual=versao_atual,
                versao_disponivel=versao_remota or versao_atual,
                disponivel=False,
                url_release=url_rel,
                notas_resumo=notas,
                modo_execucao=modo,
            )

        nome_asset, url_download = _selecionar_asset_omnime(dados)
        sha256 = self._baixador.extrair_sha256_de_release(dados, nome_asset) if nome_asset else ""
        url_valida = False
        if url_download:
            try:
                validar_url_github_https(url_download)
                url_valida = True
            except ErroDownloadPermanente:
                url_valida = False

        codigo_erro = ""
        if executando_compilado and not pode_escrever_app:
            codigo_erro = "sem_permissao"

        pode_auto = bool(
            executando_compilado and pode_escrever_app and url_valida and sha256
        )
        return ResultadoVerificacaoAtualizacao(
            alvo="omnime",
            versao_atual=versao_atual,
            versao_disponivel=versao_remota,
            disponivel=True,
            pode_auto_atualizar=pode_auto,
            url_release=url_rel,
            url_download=url_download,
            nome_asset=nome_asset,
            sha256_esperado=sha256,
            notas_resumo=notas,
            codigo_erro=codigo_erro,
            modo_execucao=modo,
        )

    def verificar_tradutor(
        self, detector: DetectorFerramentas
    ) -> ResultadoVerificacaoAtualizacao:
        """Verifica atualizacao do TradutorDeLegendas instalado de forma portatil em bin/."""
        det = detector.detectar_tradutor()
        pasta_portatil = detector.pasta_portatil(detector.PASTA_TRADUTOR)
        manifesto = ler_manifesto_tradutor(pasta_portatil)
        versao_local = formatar_semver_limpo(manifesto.get("tag", ""))

        if det.origem == ORIGEM_AUSENTE:
            modo = "ausente"
        elif det.origem != ORIGEM_PORTATIL or not det.caminho.lower().endswith(".exe"):
            modo = "nao_portatil"
        else:
            modo = "portatil"

        try:
            dados = self._baixador.obter_release_detalhada(self._url_api_tradutor)
        except (ErroDownloadPermanente, requests.RequestException, ValueError) as exc:
            cod, msg = _resumir_erro_http(exc)
            return ResultadoVerificacaoAtualizacao(
                alvo="tradutor",
                versao_atual=versao_local,
                url_release=f"{self._url_repo_tradutor}/releases",
                erro=msg,
                codigo_erro=cod,
                modo_execucao=modo,
            )

        versao_remota = formatar_semver_limpo(str(dados.get("tag_name", "")))
        url_rel = str(dados.get("html_url") or f"{self._url_repo_tradutor}/releases").strip()
        nome_asset, url_download = _selecionar_asset_tradutor(dados)
        sha_remoto = self._baixador.extrair_sha256_de_release(dados, nome_asset) if nome_asset else ""

        disponivel = False
        if modo == "portatil":
            if versao_local and versao_remota:
                disponivel = versao_mais_recente(versao_remota, versao_local)
            elif sha_remoto and os.path.isfile(det.caminho):
                sha_local = calcular_sha256_arquivo(det.caminho)
                disponivel = sha_local.lower() != sha_remoto.lower()
            elif manifesto.get("sha256") and sha_remoto:
                disponivel = manifesto["sha256"].lower() != sha_remoto.lower()

        return ResultadoVerificacaoAtualizacao(
            alvo="tradutor",
            versao_atual=versao_local,
            versao_disponivel=versao_remota,
            disponivel=disponivel,
            pode_auto_atualizar=bool(modo == "portatil" and disponivel and url_download),
            url_release=url_rel,
            url_download=url_download,
            nome_asset=nome_asset,
            sha256_esperado=sha_remoto,
            notas_resumo=str(dados.get("body") or "").strip()[:300],
            modo_execucao=modo,
        )
