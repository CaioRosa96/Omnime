"""Repositorio SQLite thread-safe em modo WAL para persistencia do Omnime."""
from __future__ import annotations

import json
import os
import sqlite3
import threading
from contextlib import closing
from typing import Any, Optional, Sequence
from ..domain.enums import EpisodeStatus
from ..domain.formatadores import atingiu_limiar_assistido
from ..domain.models import SearchProfile, TrackedEpisode, TrackedMedia
from ..infra.paths import obter_db_path_padrao
from .sqlite_schema import SCHEMA_SQL, SCHEMA_VERSION, mapear_episodio, mapear_obra


class RepositorioSqlite:
    """Persistencia local de animes acompanhados, aliases e historico de episodios."""

    TIMEOUT_SEGUNDOS = 30.0

    def __init__(self, db_path: Optional[str] = None):
        self._lock = threading.RLock()
        self.db_path = db_path or obter_db_path_padrao()
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=self.TIMEOUT_SEGUNDOS, check_same_thread=False)
        conn.execute("PRAGMA busy_timeout=30000;")
        conn.execute("PRAGMA foreign_keys=ON;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        return conn

    def _init_db(self) -> None:
        """Inicializa o esquema SQLite em modo WAL executando migracoes via PRAGMA user_version."""
        os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
        with self._lock, closing(self._get_connection()) as conn, conn:
            conn.execute("PRAGMA journal_mode=WAL;")
            versao_atual = int(conn.execute("PRAGMA user_version;").fetchone()[0])
            if versao_atual < 1:
                conn.executescript(SCHEMA_SQL)
                colunas = [r[1] for r in conn.execute("PRAGMA table_info(tracked_episodes);").fetchall()]
                if colunas:
                    if "fonte_legenda" not in colunas:
                        conn.execute(
                            "ALTER TABLE tracked_episodes ADD COLUMN fonte_legenda TEXT DEFAULT 'PENDENTE';"
                        )
                    if "em_substituicao" not in colunas:
                        conn.execute(
                            "ALTER TABLE tracked_episodes ADD COLUMN em_substituicao INTEGER DEFAULT 0;"
                        )
                conn.execute(f"PRAGMA user_version = {int(SCHEMA_VERSION)};")

    def salvar_obra(
        self,
        anilist_id: int,
        canonical_title: str,
        profile: SearchProfile,
        title_romaji: Optional[str] = None,
        title_english: Optional[str] = None,
        title_native: Optional[str] = None,
        total_episodes: Optional[int] = None,
        studio: Optional[str] = None,
        cover_url: Optional[str] = None,
        cover_local_path: Optional[str] = None,
    ) -> None:
        profile_json = json.dumps(profile.to_dict(), ensure_ascii=False)

        with self._lock, closing(self._get_connection()) as conn, conn:
            conn.execute("""
                INSERT INTO tracked_media (
                    anilist_id, canonical_title, title_romaji, title_english, title_native,
                    total_episodes, studio, cover_url, cover_local_path, profile_json, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(anilist_id) DO UPDATE SET
                    canonical_title=excluded.canonical_title, title_romaji=excluded.title_romaji,
                    title_english=excluded.title_english, title_native=excluded.title_native,
                    total_episodes=excluded.total_episodes, studio=excluded.studio,
                    cover_url=excluded.cover_url,
                    cover_local_path=coalesce(excluded.cover_local_path, tracked_media.cover_local_path),
                    profile_json=excluded.profile_json, updated_at=CURRENT_TIMESTAMP;
            """, (
                anilist_id, canonical_title, title_romaji, title_english, title_native,
                total_episodes, studio, cover_url, cover_local_path, profile_json
            ))

        if profile.custom_aliases:
            self.adicionar_aliases(anilist_id, profile.custom_aliases)

    def remover_obra(self, anilist_id: int) -> bool:
        with self._lock, closing(self._get_connection()) as conn, conn:
            cursor = conn.execute("DELETE FROM tracked_media WHERE anilist_id=?", (anilist_id,))
            return cursor.rowcount > 0

    def obter_obra(self, anilist_id: int) -> Optional[TrackedMedia]:
        with closing(self._get_connection()) as conn:
            cursor = conn.execute("SELECT * FROM tracked_media WHERE anilist_id=?", (anilist_id,))
            row = cursor.fetchone()
            return mapear_obra(cursor, row) if row else None

    def listar_obras(self) -> list[TrackedMedia]:
        with closing(self._get_connection()) as conn:
            cursor = conn.execute("SELECT * FROM tracked_media ORDER BY canonical_title ASC")
            return [mapear_obra(cursor, r) for r in cursor.fetchall()]

    def adicionar_aliases(self, anilist_id: int, aliases: Sequence[str]) -> None:
        dados = [(anilist_id, a.strip()) for a in aliases if a and a.strip()]
        if not dados:
            return
        with self._lock, closing(self._get_connection()) as conn, conn:
            conn.executemany("""
                INSERT OR IGNORE INTO media_aliases (anilist_id, alias) VALUES (?, ?)
            """, dados)

    def obter_aliases(self, anilist_id: int) -> list[str]:
        with closing(self._get_connection()) as conn:
            cursor = conn.execute("SELECT alias FROM media_aliases WHERE anilist_id=?", (anilist_id,))
            return [r[0] for r in cursor.fetchall()]

    def salvar_episodio(self, ep: TrackedEpisode) -> None:
        with self._lock, closing(self._get_connection()) as conn, conn:
            conn.execute("""
                INSERT INTO tracked_episodes (
                    episode_id, anilist_id, episode_number, airing_at_utc, status,
                    torrent_hash, raw_file_path, processed_file_path, retry_count,
                    playback_position_ms, duration_ms, is_watched, last_watched_at_utc,
                    error_message, fonte_legenda, em_substituicao, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(episode_id) DO UPDATE SET
                    airing_at_utc=excluded.airing_at_utc, status=excluded.status,
                    torrent_hash=coalesce(excluded.torrent_hash, tracked_episodes.torrent_hash),
                    raw_file_path=coalesce(excluded.raw_file_path, tracked_episodes.raw_file_path),
                    processed_file_path=coalesce(excluded.processed_file_path, tracked_episodes.processed_file_path),
                    retry_count=excluded.retry_count, playback_position_ms=excluded.playback_position_ms,
                    duration_ms=excluded.duration_ms, is_watched=excluded.is_watched,
                    last_watched_at_utc=excluded.last_watched_at_utc, error_message=excluded.error_message,
                    fonte_legenda=excluded.fonte_legenda, em_substituicao=excluded.em_substituicao,
                    updated_at=CURRENT_TIMESTAMP;
            """, (
                ep.episode_id, ep.anilist_id, ep.episode_number, ep.airing_at_utc, ep.status.value,
                ep.torrent_hash, ep.raw_file_path, ep.processed_file_path, ep.retry_count,
                ep.playback_position_ms, ep.duration_ms, 1 if ep.is_watched else 0,
                ep.last_watched_at_utc, ep.error_message, ep.fonte_legenda, 1 if ep.em_substituicao else 0
            ))

    def obter_episodio(self, episode_id: str) -> Optional[TrackedEpisode]:
        with closing(self._get_connection()) as conn:
            cursor = conn.execute("SELECT * FROM tracked_episodes WHERE episode_id=?", (episode_id,))
            row = cursor.fetchone()
            return mapear_episodio(cursor, row) if row else None

    def obter_episodio_por_numero(self, anilist_id: int, episode_number: float) -> Optional[TrackedEpisode]:
        with closing(self._get_connection()) as conn:
            cursor = conn.execute("""
                SELECT * FROM tracked_episodes WHERE anilist_id=? AND abs(episode_number - ?) < 0.001
            """, (anilist_id, episode_number))
            row = cursor.fetchone()
            return mapear_episodio(cursor, row) if row else None

    def listar_episodios(
        self,
        anilist_id: Optional[int] = None,
        status: Optional[EpisodeStatus] = None,
    ) -> list[TrackedEpisode]:
        query = "SELECT * FROM tracked_episodes WHERE 1=1"
        params: list[Any] = []
        if anilist_id is not None:
            query += " AND anilist_id=?"
            params.append(anilist_id)
        if status is not None:
            query += " AND status=?"
            params.append(status.value)
        query += " ORDER BY episode_number ASC"

        with closing(self._get_connection()) as conn:
            cursor = conn.execute(query, params)
            return [mapear_episodio(cursor, r) for r in cursor.fetchall()]

    def listar_episodios_agrupados(self) -> dict[int, list[TrackedEpisode]]:
        """Retorna todos os episodios agrupados por anilist_id em consulta SQL unica."""
        agrupados: dict[int, list[TrackedEpisode]] = {}
        with closing(self._get_connection()) as conn:
            cursor = conn.execute(
                "SELECT * FROM tracked_episodes ORDER BY anilist_id ASC, episode_number ASC"
            )
            for row in cursor.fetchall():
                ep = mapear_episodio(cursor, row)
                agrupados.setdefault(ep.anilist_id, []).append(ep)
        return agrupados

    def atualizar_reproducao(
        self,
        episode_id: str,
        position_ms: int,
        duration_ms: int,
        is_watched: Optional[bool] = None,
    ) -> bool:
        """Atualiza posicao e status assistido de forma atomica sem read-modify-write."""
        if is_watched is not None:
            is_watched_val = 1 if is_watched else 0
        elif atingiu_limiar_assistido(position_ms, duration_ms):
            is_watched_val = 1
        else:
            is_watched_val = None

        with self._lock, closing(self._get_connection()) as conn, conn:
            cursor = conn.execute("""
                UPDATE tracked_episodes
                SET playback_position_ms = ?,
                    duration_ms = ?,
                    is_watched = coalesce(?, is_watched),
                    status = CASE WHEN ? = 1 THEN 'ASSISTIDO' ELSE status END,
                    last_watched_at_utc = CASE WHEN ? = 1 THEN CURRENT_TIMESTAMP ELSE last_watched_at_utc END,
                    updated_at = CURRENT_TIMESTAMP
                WHERE episode_id = ?;
            """, (position_ms, duration_ms, is_watched_val, is_watched_val, is_watched_val, episode_id))
            return cursor.rowcount > 0

    def limpar_arquivo_processado(self, episode_id: str, limpar_raw: bool = False) -> bool:
        """Remove referencias do arquivo processado (e opcionalmente bruto/hash) apos exclusao."""
        sql = (
            "UPDATE tracked_episodes SET processed_file_path=NULL, raw_file_path=NULL, "
            "torrent_hash=NULL, updated_at=CURRENT_TIMESTAMP WHERE episode_id=?"
            if limpar_raw
            else "UPDATE tracked_episodes SET processed_file_path=NULL, updated_at=CURRENT_TIMESTAMP WHERE episode_id=?"
        )
        with self._lock, closing(self._get_connection()) as conn, conn:
            cursor = conn.execute(sql, (episode_id,))
            return cursor.rowcount > 0

    def checkpoint_wal(self) -> None:
        """Executa truncate no arquivo de log WAL do SQLite."""
        with self._lock, closing(self._get_connection()) as conn:
            try:
                conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
            except Exception:
                pass

    def encerrar(self) -> None:
        """Finaliza recursos do repositorio executando checkpoint do WAL."""
        self.checkpoint_wal()
