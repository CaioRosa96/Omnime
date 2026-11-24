"""Adaptador de indexacao de torrents via feed RSS do Nyaa."""
from __future__ import annotations

import os
import re
import time
from typing import Optional
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
import xml.etree.ElementTree as ET

import requests

from ..domain.models import ReleaseCandidate
from ..domain.release_parser import ReleaseParser
from ..logger import app_logger
from ..ports.indexer_port import IndexerPort

_RE_TAMANHO = re.compile(r"([\d.]+)\s*(TiB|GiB|MiB|KiB|TB|GB|MB|KB|B)", re.IGNORECASE)
_FATORES_TAMANHO = {
    "b": 1,
    "kib": 1024,
    "mib": 1024 ** 2,
    "gib": 1024 ** 3,
    "tib": 1024 ** 4,
    "kb": 1000,
    "mb": 1000 ** 2,
    "gb": 1000 ** 3,
    "tb": 1000 ** 4,
}
_TRACKERS_PADRAO = (
    "http://nyaa.tracker.wf:7777/announce",
    "udp://open.stealth.si:80/announce",
    "udp://tracker.opentrackr.org:1337/announce",
    "udp://exodus.desync.com:6969/announce",
)


def converter_tamanho_nyaa_para_bytes(tamanho_str: str) -> int:
    """Converte strings de tamanho do RSS (ex.: '1.4 GiB') para bytes inteiros."""
    if not tamanho_str:
        return 0
    match = _RE_TAMANHO.search(tamanho_str.strip())
    if not match:
        return 0
    valor = float(match.group(1))
    unidade = match.group(2).lower()
    return int(round(valor * _FATORES_TAMANHO.get(unidade, 1)))


def construir_magnet_nyaa(info_hash: str, titulo: str) -> str:
    """Monta uma URI magnet padrao a partir do infoHash e titulo do release."""
    hash_limpo = info_hash.strip().lower()
    if not hash_limpo:
        return ""
    params = [("dn", titulo), *[("tr", tr) for tr in _TRACKERS_PADRAO]]
    return f"magnet:?xt=urn:btih:{hash_limpo}&{urlencode(params)}"


def _texto_filho(elemento: ET.Element, nome_local: str) -> str:
    alvo = nome_local.lower()
    for filho in elemento:
        tag_limpa = filho.tag.split("}")[-1].lower()
        if tag_limpa == alvo and filho.text:
            return filho.text.strip()
    return ""


class NyaaRssAdapter(IndexerPort):
    """Consulta lancamentos e termos especificos no RSS do Nyaa com ReleaseParser."""

    def __init__(
        self,
        rss_url: Optional[str] = None,
        timeout: float = 12.0,
        max_retries: int = 3,
    ) -> None:
        self._rss_url = rss_url or os.environ.get("NYAA_RSS_URL", "https://nyaa.si/?page=rss&c=1_2&f=0")
        self._timeout = timeout
        self._max_retries = max(1, max_retries)

    def _baixar_xml(self, url: str) -> Optional[str]:
        for tentativa in range(self._max_retries):
            try:
                resp = requests.get(url, timeout=self._timeout)
                if resp.status_code in (400, 401, 403, 404):
                    return None
                if resp.status_code == 429 or resp.status_code >= 500:
                    raise requests.HTTPError(f"HTTP {resp.status_code}", response=resp)
                resp.raise_for_status()
                return resp.text
            except requests.RequestException as exc:
                if tentativa + 1 >= self._max_retries:
                    app_logger.warning("[NYAA] Falha ao consultar feed RSS: %s", exc, exc_info=True)
                    return None
                time.sleep(0.5 * (2 ** tentativa))
        return None

    def _parsear_feed(self, xml_texto: Optional[str], limit: int) -> list[ReleaseCandidate]:
        if not xml_texto or limit <= 0:
            return []
        try:
            raiz = ET.fromstring(xml_texto)
        except ET.ParseError as exc:
            app_logger.warning("[NYAA] Falha ao parsear XML do feed RSS: %s", exc, exc_info=True)
            return []

        candidatos: list[ReleaseCandidate] = []
        for item in raiz.findall(".//item"):
            titulo = _texto_filho(item, "title")
            link = _texto_filho(item, "link")
            pub_date = _texto_filho(item, "pubDate")
            info_hash = _texto_filho(item, "infoHash").lower()
            size_str = _texto_filho(item, "size")
            if not titulo:
                continue

            magnet = link if link.startswith("magnet:") else construir_magnet_nyaa(info_hash, titulo)
            if not magnet and link:
                magnet = link

            cand = ReleaseParser.parse_release(
                raw_title=titulo,
                magnet_url=magnet,
                torrent_hash=info_hash,
                pub_date_utc=pub_date,
                size_bytes=converter_tamanho_nyaa_para_bytes(size_str),
            )
            if cand is not None:
                candidatos.append(cand)
                if len(candidatos) >= limit:
                    break
        return candidatos

    def obter_ultimos_lancamentos(self, limit: int = 75) -> list[ReleaseCandidate]:
        """Busca os lancamentos mais recentes no feed RSS principal do Nyaa."""
        xml_texto = self._baixar_xml(self._rss_url)
        return self._parsear_feed(xml_texto, limit)

    def buscar_por_termo(self, termo: str, limit: int = 50) -> list[ReleaseCandidate]:
        """Executa uma busca filtrada por texto no feed RSS do Nyaa."""
        partes = urlsplit(self._rss_url)
        query_items = [(k, v) for k, v in parse_qsl(partes.query, keep_blank_values=True) if k != "q"]
        if termo.strip():
            query_items.append(("q", termo.strip()))
        url_busca = urlunsplit((partes.scheme, partes.netloc, partes.path, urlencode(query_items), partes.fragment))
        xml_texto = self._baixar_xml(url_busca)
        return self._parsear_feed(xml_texto, limit)
