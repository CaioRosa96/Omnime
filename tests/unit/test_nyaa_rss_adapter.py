"""Testes unitarios isolados do NyaaRssAdapter (IndexerPort)."""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import requests

from omnime.adapters.nyaa_rss_adapter import (
    NyaaRssAdapter,
    construir_magnet_nyaa,
    converter_tamanho_nyaa_para_bytes,
)
from omnime.ports.indexer_port import IndexerPort

_XML_RSS_EXEMPLO = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:nyaa="https://nyaa.si/xmlns/nyaa">
  <channel>
    <title>Nyaa - Home - Torrent File RSS</title>
    <item>
      <title>[SubsPlease] Sousou no Frieren - 14 (1080p) [ABCDEF12].mkv</title>
      <link>https://nyaa.si/download/12345.torrent</link>
      <pubDate>Fri, 15 Nov 2026 15:00:00 -0000</pubDate>
      <nyaa:infoHash>A1B2C3D4E5F60718293A4B5C6D7E8F9011223344</nyaa:infoHash>
      <nyaa:size>1.4 GiB</nyaa:size>
    </item>
    <item>
      <title>[Erai-raws] Sousou no Frieren - 14.5 [720p][HEVC].mkv</title>
      <link>magnet:?xt=urn:btih:1111222233334444555566667777888899990000&amp;dn=Frieren</link>
      <pubDate>Fri, 15 Nov 2026 16:00:00 -0000</pubDate>
      <nyaa:infoHash>1111222233334444555566667777888899990000</nyaa:infoHash>
      <nyaa:size>750 MiB</nyaa:size>
    </item>
    <item>
      <title>Pack Sem Numero de Episodio Valido</title>
      <link>https://nyaa.si/download/999.torrent</link>
      <nyaa:infoHash>9999999999999999999999999999999999999999</nyaa:infoHash>
      <nyaa:size>500 MiB</nyaa:size>
    </item>
  </channel>
</rss>
"""


def test_nyaa_adapter_satisfaz_contrato_indexer_port() -> None:
    assert isinstance(NyaaRssAdapter(), IndexerPort)


def test_conversao_tamanho_e_construcao_magnet() -> None:
    assert converter_tamanho_nyaa_para_bytes("1.5 GiB") == int(round(1.5 * (1024 ** 3)))
    assert converter_tamanho_nyaa_para_bytes("750 MiB") == 750 * (1024 ** 2)
    assert converter_tamanho_nyaa_para_bytes("512 KiB") == 512 * 1024
    assert converter_tamanho_nyaa_para_bytes("1024 B") == 1024
    assert converter_tamanho_nyaa_para_bytes("desconhecido") == 0

    magnet = construir_magnet_nyaa("AABBCC", "[SubsPlease] Anime - 01")
    assert magnet.startswith("magnet:?xt=urn:btih:aabbcc&")
    assert "dn=%5BSubsPlease%5D+Anime+-+01" in magnet
    assert construir_magnet_nyaa("", "Sem Hash") == ""


def test_obter_ultimos_lancamentos_e_limit() -> None:
    adapter = NyaaRssAdapter(rss_url="https://nyaa.si/?page=rss&c=1_2&f=0")
    resp = MagicMock(status_code=200, text=_XML_RSS_EXEMPLO)

    with patch("omnime.adapters.nyaa_rss_adapter.requests.get", return_value=resp):
        todos = adapter.obter_ultimos_lancamentos(limit=10)
        limitado = adapter.obter_ultimos_lancamentos(limit=1)

    assert len(todos) == 2
    assert len(limitado) == 1
    primeiro = todos[0]
    assert primeiro.group == "SubsPlease"
    assert primeiro.episode_number == 14.0
    assert primeiro.resolution == "1080p"
    assert primeiro.torrent_hash == "a1b2c3d4e5f60718293a4b5c6d7e8f9011223344"
    assert primeiro.magnet_url.startswith("magnet:?xt=urn:btih:a1b2c3d4")
    assert primeiro.size_bytes == converter_tamanho_nyaa_para_bytes("1.4 GiB")

    segundo = todos[1]
    assert segundo.is_recap is True
    assert segundo.codec == "x265"
    assert segundo.magnet_url.startswith("magnet:?xt=urn:btih:11112222")


def test_buscar_por_termo_url_e_resiliencia() -> None:
    adapter = NyaaRssAdapter(rss_url="https://nyaa.si/?page=rss&c=1_2&f=0", max_retries=2)
    resp = MagicMock(status_code=200, text=_XML_RSS_EXEMPLO)

    with patch("omnime.adapters.nyaa_rss_adapter.requests.get", return_value=resp) as mock_get:
        res = adapter.buscar_por_termo("Sousou no Frieren", limit=5)

    assert len(res) == 2
    url_chamada = mock_get.call_args.args[0]
    assert "c=1_2" in url_chamada
    assert "q=Sousou+no+Frieren" in url_chamada

    with (
        patch("omnime.adapters.nyaa_rss_adapter.time.sleep"),
        patch("omnime.adapters.nyaa_rss_adapter.requests.get", side_effect=requests.Timeout("timeout")),
    ):
        assert adapter.obter_ultimos_lancamentos() == []

    resp_invalido = MagicMock(status_code=200, text="<rss><quebrado")
    with patch("omnime.adapters.nyaa_rss_adapter.requests.get", return_value=resp_invalido):
        assert adapter.obter_ultimos_lancamentos() == []
