"""Definicoes de DDL, mapeamento de tuplas e esquema SQL para o SQLite do Omnime."""
from __future__ import annotations

import json
import sqlite3

from ..domain.enums import EpisodeStatus
from ..domain.models import SearchProfile, TrackedEpisode, TrackedMedia

SCHEMA_VERSION = 1

SCHEMA_SQL = """
    CREATE TABLE IF NOT EXISTS tracked_media (
        anilist_id INTEGER PRIMARY KEY,
        canonical_title TEXT NOT NULL,
        title_romaji TEXT,
        title_english TEXT,
        title_native TEXT,
        total_episodes INTEGER,
        studio TEXT,
        cover_url TEXT,
        cover_local_path TEXT,
        profile_json TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS media_aliases (
        anilist_id INTEGER NOT NULL,
        alias TEXT NOT NULL,
        PRIMARY KEY (anilist_id, alias),
        FOREIGN KEY (anilist_id) REFERENCES tracked_media(anilist_id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS tracked_episodes (
        episode_id TEXT PRIMARY KEY,
        anilist_id INTEGER NOT NULL,
        episode_number REAL NOT NULL,
        airing_at_utc TEXT NOT NULL,
        status TEXT NOT NULL,
        torrent_hash TEXT,
        raw_file_path TEXT,
        processed_file_path TEXT,
        retry_count INTEGER DEFAULT 0,
        playback_position_ms INTEGER DEFAULT 0,
        duration_ms INTEGER DEFAULT 0,
        is_watched INTEGER DEFAULT 0,
        last_watched_at_utc TEXT,
        error_message TEXT,
        fonte_legenda TEXT DEFAULT 'PENDENTE',
        em_substituicao INTEGER DEFAULT 0,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (anilist_id) REFERENCES tracked_media(anilist_id) ON DELETE CASCADE
    );

    CREATE INDEX IF NOT EXISTS idx_episodes_status ON tracked_episodes(status);
    CREATE INDEX IF NOT EXISTS idx_episodes_media ON tracked_episodes(anilist_id);
"""


def mapear_obra(cursor: sqlite3.Cursor, row: tuple) -> TrackedMedia:
    """Converte tupla crua da tabela tracked_media em entidade TrackedMedia."""
    col_names = [d[0] for d in cursor.description]
    d = dict(zip(col_names, row, strict=True))
    return TrackedMedia(
        anilist_id=int(d["anilist_id"]),
        canonical_title=str(d["canonical_title"]),
        profile=SearchProfile.from_dict(json.loads(d["profile_json"])),
        title_romaji=d.get("title_romaji"),
        title_english=d.get("title_english"),
        title_native=d.get("title_native"),
        total_episodes=int(d["total_episodes"]) if d.get("total_episodes") is not None else None,
        studio=d.get("studio"),
        cover_url=d.get("cover_url"),
        cover_local_path=d.get("cover_local_path"),
    )


def mapear_episodio(cursor: sqlite3.Cursor, row: tuple) -> TrackedEpisode:
    """Converte tupla crua da tabela tracked_episodes em entidade TrackedEpisode."""
    col_names = [d[0] for d in cursor.description]
    d = dict(zip(col_names, row, strict=True))
    return TrackedEpisode(
        episode_id=d["episode_id"],
        anilist_id=d["anilist_id"],
        episode_number=float(d["episode_number"]),
        airing_at_utc=d["airing_at_utc"],
        status=EpisodeStatus(d["status"]),
        torrent_hash=d["torrent_hash"],
        raw_file_path=d["raw_file_path"],
        processed_file_path=d["processed_file_path"],
        retry_count=int(d["retry_count"]),
        playback_position_ms=int(d["playback_position_ms"]),
        duration_ms=int(d["duration_ms"]),
        is_watched=bool(d["is_watched"]),
        last_watched_at_utc=d["last_watched_at_utc"],
        error_message=d["error_message"],
        fonte_legenda=d.get("fonte_legenda") or "PENDENTE",
        em_substituicao=bool(d.get("em_substituicao", 0)),
    )
