using Ace.Domain;
using Microsoft.Data.Sqlite;

namespace Ace.Adapters.Persistence;

/// <summary>Definições de DDL, versão de esquema e mapeadores SQLite do ACE.</summary>
public static class SqliteSchema
{
    public const int SchemaVersion = 1;

    public const string SchemaSql = """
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
        """;

    public static TrackedMedia MapearObra(SqliteDataReader reader) => new(
        AnilistId: reader.GetInt32(reader.GetOrdinal("anilist_id")),
        CanonicalTitle: reader.GetString(reader.GetOrdinal("canonical_title")),
        Profile: SearchProfile.FromJson(reader.GetString(reader.GetOrdinal("profile_json"))),
        TitleRomaji: GetNullableString(reader, "title_romaji"),
        TitleEnglish: GetNullableString(reader, "title_english"),
        TitleNative: GetNullableString(reader, "title_native"),
        TotalEpisodes: GetNullableInt(reader, "total_episodes"),
        Studio: GetNullableString(reader, "studio"),
        CoverUrl: GetNullableString(reader, "cover_url"),
        CoverLocalPath: GetNullableString(reader, "cover_local_path"));

    public static TrackedEpisode MapearEpisodio(SqliteDataReader reader) => new(
        EpisodeId: reader.GetString(reader.GetOrdinal("episode_id")),
        AnilistId: reader.GetInt32(reader.GetOrdinal("anilist_id")),
        EpisodeNumber: reader.GetDouble(reader.GetOrdinal("episode_number")),
        AiringAtUtc: reader.GetString(reader.GetOrdinal("airing_at_utc")),
        Status: EnumWireExtensions.ParseEpisodeStatus(reader.GetString(reader.GetOrdinal("status"))),
        TorrentHash: GetNullableString(reader, "torrent_hash"),
        RawFilePath: GetNullableString(reader, "raw_file_path"),
        ProcessedFilePath: GetNullableString(reader, "processed_file_path"),
        RetryCount: reader.GetInt32(reader.GetOrdinal("retry_count")),
        PlaybackPositionMs: reader.GetInt64(reader.GetOrdinal("playback_position_ms")),
        DurationMs: reader.GetInt64(reader.GetOrdinal("duration_ms")),
        IsWatched: reader.GetInt64(reader.GetOrdinal("is_watched")) != 0,
        LastWatchedAtUtc: GetNullableString(reader, "last_watched_at_utc"),
        ErrorMessage: GetNullableString(reader, "error_message"),
        FonteLegenda: GetNullableString(reader, "fonte_legenda") ?? "PENDENTE",
        EmSubstituicao: GetNullableLong(reader, "em_substituicao").GetValueOrDefault() != 0);

    private static string? GetNullableString(SqliteDataReader reader, string col)
    {
        var ord = reader.GetOrdinal(col);
        return reader.IsDBNull(ord) ? null : reader.GetString(ord);
    }

    private static int? GetNullableInt(SqliteDataReader reader, string col)
    {
        var ord = reader.GetOrdinal(col);
        return reader.IsDBNull(ord) ? null : reader.GetInt32(ord);
    }

    private static long? GetNullableLong(SqliteDataReader reader, string col)
    {
        var ord = reader.GetOrdinal(col);
        return reader.IsDBNull(ord) ? null : reader.GetInt64(ord);
    }
}
