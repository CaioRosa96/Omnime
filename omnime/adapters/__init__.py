"""Subpacote de adaptadores de infraestrutura e servicos externos do Omnime."""
from __future__ import annotations

from .anilist_adapter import AniListAdapter
from .mpchc_adapter import MpcHcAdapter
from .nyaa_rss_adapter import NyaaRssAdapter
from .qbittorrent_adapter import QBittorrentAdapter
from .tradutor_cli_adapter import TradutorLegendasCliAdapter

__all__ = [
    "AniListAdapter",
    "NyaaRssAdapter",
    "QBittorrentAdapter",
    "TradutorLegendasCliAdapter",
    "MpcHcAdapter",
]
