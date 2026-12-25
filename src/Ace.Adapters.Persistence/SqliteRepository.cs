using Ace.Domain;
using Ace.Ports;
using Microsoft.Data.Sqlite;

namespace Ace.Adapters.Persistence;

/// <summary>Persistência local SQLite em modo WAL thread-safe para obras, aliases e episódios.</summary>
public sealed class SqliteRepository : IRepositoryPort, IDisposable
{
    private readonly Lock _writeLock = new();
    private readonly string _connectionString;

    public string DbPath { get; }

    public SqliteRepository(string? dbPath = null)
    {
        DbPath = dbPath ?? AcePaths.ObterDbPathPadrao();
        var builder = new SqliteConnectionStringBuilder
        {
            DataSource = DbPath,
            Mode = SqliteOpenMode.ReadWriteCreate,
            DefaultTimeout = 30,
            Pooling = true,
        };
        _connectionString = builder.ConnectionString;
        InitDb();
    }

    private SqliteConnection OpenConnection()
    {
        var conn = new SqliteConnection(_connectionString);
        conn.Open();
        ExecutarPragma(conn, "PRAGMA busy_timeout=30000;");
        ExecutarPragma(conn, "PRAGMA foreign_keys=ON;");
        ExecutarPragma(conn, "PRAGMA synchronous=NORMAL;");
        return conn;
    }

    private void InitDb()
    {
        var dir = Path.GetDirectoryName(Path.GetFullPath(DbPath));
        if (!string.IsNullOrEmpty(dir))
        {
            Directory.CreateDirectory(dir);
        }

        lock (_writeLock)
        {
            using var conn = OpenConnection();
            ExecutarPragma(conn, "PRAGMA journal_mode=WAL;");
            var versaoAtual = ObterUserVersion(conn);
            if (versaoAtual < SqliteSchema.SchemaVersion)
            {
                using var tx = conn.BeginTransaction();
                using (var cmd = conn.CreateCommand())
                {
                    cmd.Transaction = tx;
                    cmd.CommandText = SqliteSchema.SchemaSql;
                    cmd.ExecuteNonQuery();
                }

                GarantirColunasLegadas(conn, tx);

                using (var cmdVer = conn.CreateCommand())
                {
                    cmdVer.Transaction = tx;
                    cmdVer.CommandText = $"PRAGMA user_version = {SqliteSchema.SchemaVersion};";
                    cmdVer.ExecuteNonQuery();
                }
                tx.Commit();
            }
        }
    }

    private static void GarantirColunasLegadas(SqliteConnection conn, SqliteTransaction tx)
    {
        var colunas = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        using (var cmdInfo = conn.CreateCommand())
        {
            cmdInfo.Transaction = tx;
            cmdInfo.CommandText = "PRAGMA table_info(tracked_episodes);";
            using var reader = cmdInfo.ExecuteReader();
            while (reader.Read())
            {
                colunas.Add(reader.GetString(1));
            }
        }

        if (colunas.Count == 0)
        {
            return;
        }

        if (!colunas.Contains("fonte_legenda"))
        {
            using var cmd = conn.CreateCommand();
            cmd.Transaction = tx;
            cmd.CommandText = "ALTER TABLE tracked_episodes ADD COLUMN fonte_legenda TEXT DEFAULT 'PENDENTE';";
            cmd.ExecuteNonQuery();
        }
        if (!colunas.Contains("em_substituicao"))
        {
            using var cmd = conn.CreateCommand();
            cmd.Transaction = tx;
            cmd.CommandText = "ALTER TABLE tracked_episodes ADD COLUMN em_substituicao INTEGER DEFAULT 0;";
            cmd.ExecuteNonQuery();
        }
    }

    public int ObterVersaoSchema()
    {
        using var conn = OpenConnection();
        return ObterUserVersion(conn);
    }

    public string ObterJournalMode()
    {
        using var conn = OpenConnection();
        using var cmd = conn.CreateCommand();
        cmd.CommandText = "PRAGMA journal_mode;";
        return Convert.ToString(cmd.ExecuteScalar()) ?? string.Empty;
    }

    public void SalvarObra(
        int anilistId,
        string canonicalTitle,
        SearchProfile profile,
        string? titleRomaji = null,
        string? titleEnglish = null,
        string? titleNative = null,
        int? totalEpisodes = null,
        string? studio = null,
        string? coverUrl = null,
        string? coverLocalPath = null)
    {
        var profileJson = profile.ToJson();
        lock (_writeLock)
        {
            using var conn = OpenConnection();
            using var tx = conn.BeginTransaction();
            using var cmd = conn.CreateCommand();
            cmd.Transaction = tx;
            cmd.CommandText = """
                INSERT INTO tracked_media (
                    anilist_id, canonical_title, title_romaji, title_english, title_native,
                    total_episodes, studio, cover_url, cover_local_path, profile_json, updated_at
                ) VALUES (@id, @title, @romaji, @english, @native, @total, @studio, @coverUrl, @coverPath, @profile, CURRENT_TIMESTAMP)
                ON CONFLICT(anilist_id) DO UPDATE SET
                    canonical_title=excluded.canonical_title,
                    title_romaji=excluded.title_romaji,
                    title_english=excluded.title_english,
                    title_native=excluded.title_native,
                    total_episodes=excluded.total_episodes,
                    studio=excluded.studio,
                    cover_url=excluded.cover_url,
                    cover_local_path=coalesce(excluded.cover_local_path, tracked_media.cover_local_path),
                    profile_json=excluded.profile_json,
                    updated_at=CURRENT_TIMESTAMP;
                """;
            cmd.Parameters.AddWithValue("@id", anilistId);
            cmd.Parameters.AddWithValue("@title", canonicalTitle);
            cmd.Parameters.AddWithValue("@romaji", (object?)titleRomaji ?? DBNull.Value);
            cmd.Parameters.AddWithValue("@english", (object?)titleEnglish ?? DBNull.Value);
            cmd.Parameters.AddWithValue("@native", (object?)titleNative ?? DBNull.Value);
            cmd.Parameters.AddWithValue("@total", (object?)totalEpisodes ?? DBNull.Value);
            cmd.Parameters.AddWithValue("@studio", (object?)studio ?? DBNull.Value);
            cmd.Parameters.AddWithValue("@coverUrl", (object?)coverUrl ?? DBNull.Value);
            cmd.Parameters.AddWithValue("@coverPath", (object?)coverLocalPath ?? DBNull.Value);
            cmd.Parameters.AddWithValue("@profile", profileJson);
            cmd.ExecuteNonQuery();
            tx.Commit();
        }

        if (profile.CustomAliases.Count > 0)
        {
            AdicionarAliases(anilistId, profile.CustomAliases);
        }
    }

    public bool RemoverObra(int anilistId)
    {
        lock (_writeLock)
        {
            using var conn = OpenConnection();
            using var tx = conn.BeginTransaction();
            using var cmd = conn.CreateCommand();
            cmd.Transaction = tx;
            cmd.CommandText = "DELETE FROM tracked_media WHERE anilist_id = @id;";
            cmd.Parameters.AddWithValue("@id", anilistId);
            var rows = cmd.ExecuteNonQuery();
            tx.Commit();
            return rows > 0;
        }
    }

    public TrackedMedia? ObterObra(int anilistId)
    {
        using var conn = OpenConnection();
        using var cmd = conn.CreateCommand();
        cmd.CommandText = "SELECT * FROM tracked_media WHERE anilist_id = @id;";
        cmd.Parameters.AddWithValue("@id", anilistId);
        using var reader = cmd.ExecuteReader();
        return reader.Read() ? SqliteSchema.MapearObra(reader) : null;
    }

    public IReadOnlyList<TrackedMedia> ListarObras()
    {
        var lista = new List<TrackedMedia>();
        using var conn = OpenConnection();
        using var cmd = conn.CreateCommand();
        cmd.CommandText = "SELECT * FROM tracked_media ORDER BY canonical_title ASC;";
        using var reader = cmd.ExecuteReader();
        while (reader.Read())
        {
            lista.Add(SqliteSchema.MapearObra(reader));
        }
        return lista;
    }

    public void AdicionarAliases(int anilistId, IEnumerable<string> aliases)
    {
        var limpos = aliases
            .Where(a => !string.IsNullOrWhiteSpace(a))
            .Select(a => a.Trim())
            .Distinct(StringComparer.Ordinal)
            .ToList();
        if (limpos.Count == 0)
        {
            return;
        }

        lock (_writeLock)
        {
            using var conn = OpenConnection();
            using var tx = conn.BeginTransaction();
            using var cmd = conn.CreateCommand();
            cmd.Transaction = tx;
            cmd.CommandText = "INSERT OR IGNORE INTO media_aliases (anilist_id, alias) VALUES (@id, @alias);";
            var pId = cmd.Parameters.Add("@id", SqliteType.Integer);
            var pAlias = cmd.Parameters.Add("@alias", SqliteType.Text);
            pId.Value = anilistId;
            foreach (var alias in limpos)
            {
                pAlias.Value = alias;
                cmd.ExecuteNonQuery();
            }
            tx.Commit();
        }
    }

    public IReadOnlyList<string> ObterAliases(int anilistId)
    {
        var lista = new List<string>();
        using var conn = OpenConnection();
        using var cmd = conn.CreateCommand();
        cmd.CommandText = "SELECT alias FROM media_aliases WHERE anilist_id = @id;";
        cmd.Parameters.AddWithValue("@id", anilistId);
        using var reader = cmd.ExecuteReader();
        while (reader.Read())
        {
            lista.Add(reader.GetString(0));
        }
        return lista;
    }

    public void SalvarEpisodio(TrackedEpisode ep)
    {
        lock (_writeLock)
        {
            using var conn = OpenConnection();
            using var tx = conn.BeginTransaction();
            using var cmd = conn.CreateCommand();
            cmd.Transaction = tx;
            cmd.CommandText = """
                INSERT INTO tracked_episodes (
                    episode_id, anilist_id, episode_number, airing_at_utc, status,
                    torrent_hash, raw_file_path, processed_file_path, retry_count,
                    playback_position_ms, duration_ms, is_watched, last_watched_at_utc,
                    error_message, fonte_legenda, em_substituicao, updated_at
                ) VALUES (
                    @epId, @anilistId, @epNum, @airing, @status,
                    @hash, @rawPath, @procPath, @retry,
                    @pos, @dur, @watched, @lastWatched,
                    @err, @fonte, @emSub, CURRENT_TIMESTAMP
                )
                ON CONFLICT(episode_id) DO UPDATE SET
                    airing_at_utc=excluded.airing_at_utc,
                    status=excluded.status,
                    torrent_hash=coalesce(excluded.torrent_hash, tracked_episodes.torrent_hash),
                    raw_file_path=coalesce(excluded.raw_file_path, tracked_episodes.raw_file_path),
                    processed_file_path=coalesce(excluded.processed_file_path, tracked_episodes.processed_file_path),
                    retry_count=excluded.retry_count,
                    playback_position_ms=excluded.playback_position_ms,
                    duration_ms=excluded.duration_ms,
                    is_watched=excluded.is_watched,
                    last_watched_at_utc=excluded.last_watched_at_utc,
                    error_message=excluded.error_message,
                    fonte_legenda=excluded.fonte_legenda,
                    em_substituicao=excluded.em_substituicao,
                    updated_at=CURRENT_TIMESTAMP;
                """;
            cmd.Parameters.AddWithValue("@epId", ep.EpisodeId);
            cmd.Parameters.AddWithValue("@anilistId", ep.AnilistId);
            cmd.Parameters.AddWithValue("@epNum", ep.EpisodeNumber);
            cmd.Parameters.AddWithValue("@airing", ep.AiringAtUtc);
            cmd.Parameters.AddWithValue("@status", ep.Status.ToWire());
            cmd.Parameters.AddWithValue("@hash", (object?)ep.TorrentHash ?? DBNull.Value);
            cmd.Parameters.AddWithValue("@rawPath", (object?)ep.RawFilePath ?? DBNull.Value);
            cmd.Parameters.AddWithValue("@procPath", (object?)ep.ProcessedFilePath ?? DBNull.Value);
            cmd.Parameters.AddWithValue("@retry", ep.RetryCount);
            cmd.Parameters.AddWithValue("@pos", ep.PlaybackPositionMs);
            cmd.Parameters.AddWithValue("@dur", ep.DurationMs);
            cmd.Parameters.AddWithValue("@watched", ep.IsWatched ? 1 : 0);
            cmd.Parameters.AddWithValue("@lastWatched", (object?)ep.LastWatchedAtUtc ?? DBNull.Value);
            cmd.Parameters.AddWithValue("@err", (object?)ep.ErrorMessage ?? DBNull.Value);
            cmd.Parameters.AddWithValue("@fonte", ep.FonteLegenda);
            cmd.Parameters.AddWithValue("@emSub", ep.EmSubstituicao ? 1 : 0);
            cmd.ExecuteNonQuery();
            tx.Commit();
        }
    }

    public TrackedEpisode? ObterEpisodio(string episodeId)
    {
        using var conn = OpenConnection();
        using var cmd = conn.CreateCommand();
        cmd.CommandText = "SELECT * FROM tracked_episodes WHERE episode_id = @id;";
        cmd.Parameters.AddWithValue("@id", episodeId);
        using var reader = cmd.ExecuteReader();
        return reader.Read() ? SqliteSchema.MapearEpisodio(reader) : null;
    }

    public TrackedEpisode? ObterEpisodioPorNumero(int anilistId, double episodeNumber)
    {
        using var conn = OpenConnection();
        using var cmd = conn.CreateCommand();
        cmd.CommandText = """
            SELECT * FROM tracked_episodes
            WHERE anilist_id = @aid AND abs(episode_number - @num) < 0.001;
            """;
        cmd.Parameters.AddWithValue("@aid", anilistId);
        cmd.Parameters.AddWithValue("@num", episodeNumber);
        using var reader = cmd.ExecuteReader();
        return reader.Read() ? SqliteSchema.MapearEpisodio(reader) : null;
    }

    public IReadOnlyList<TrackedEpisode> ListarEpisodios(int? anilistId = null, EpisodeStatus? status = null)
    {
        var lista = new List<TrackedEpisode>();
        using var conn = OpenConnection();
        using var cmd = conn.CreateCommand();
        var sql = "SELECT * FROM tracked_episodes WHERE 1=1";
        if (anilistId.HasValue)
        {
            sql += " AND anilist_id = @aid";
            cmd.Parameters.AddWithValue("@aid", anilistId.Value);
        }
        if (status.HasValue)
        {
            sql += " AND status = @status";
            cmd.Parameters.AddWithValue("@status", status.Value.ToWire());
        }
        sql += " ORDER BY episode_number ASC;";
        cmd.CommandText = sql;

        using var reader = cmd.ExecuteReader();
        while (reader.Read())
        {
            lista.Add(SqliteSchema.MapearEpisodio(reader));
        }
        return lista;
    }

    public IReadOnlyDictionary<int, IReadOnlyList<TrackedEpisode>> ListarEpisodiosAgrupados()
    {
        var agrupados = new Dictionary<int, List<TrackedEpisode>>();
        using var conn = OpenConnection();
        using var cmd = conn.CreateCommand();
        cmd.CommandText = "SELECT * FROM tracked_episodes ORDER BY anilist_id ASC, episode_number ASC;";
        using var reader = cmd.ExecuteReader();
        while (reader.Read())
        {
            var ep = SqliteSchema.MapearEpisodio(reader);
            if (!agrupados.TryGetValue(ep.AnilistId, out var lista))
            {
                lista = [];
                agrupados[ep.AnilistId] = lista;
            }
            lista.Add(ep);
        }
        return agrupados.ToDictionary(kv => kv.Key, kv => (IReadOnlyList<TrackedEpisode>)kv.Value);
    }

    public bool AtualizarReproducao(string episodeId, long positionMs, long durationMs, bool? isWatched = null)
    {
        int? isWatchedVal = isWatched.HasValue
            ? (isWatched.Value ? 1 : 0)
            : (Formatadores.AtingiuLimiarAssistido(positionMs, durationMs) ? 1 : null);

        lock (_writeLock)
        {
            using var conn = OpenConnection();
            using var tx = conn.BeginTransaction();
            using var cmd = conn.CreateCommand();
            cmd.Transaction = tx;
            cmd.CommandText = """
                UPDATE tracked_episodes
                SET playback_position_ms = @pos,
                    duration_ms = @dur,
                    is_watched = coalesce(@watched, is_watched),
                    status = CASE WHEN @watched = 1 THEN 'ASSISTIDO' ELSE status END,
                    last_watched_at_utc = CASE WHEN @watched = 1 THEN CURRENT_TIMESTAMP ELSE last_watched_at_utc END,
                    updated_at = CURRENT_TIMESTAMP
                WHERE episode_id = @id;
                """;
            cmd.Parameters.AddWithValue("@pos", positionMs);
            cmd.Parameters.AddWithValue("@dur", durationMs);
            cmd.Parameters.AddWithValue("@watched", (object?)isWatchedVal ?? DBNull.Value);
            cmd.Parameters.AddWithValue("@id", episodeId);
            var rows = cmd.ExecuteNonQuery();
            tx.Commit();
            return rows > 0;
        }
    }

    public bool LimparArquivoProcessado(string episodeId, bool limparRaw = false)
    {
        lock (_writeLock)
        {
            using var conn = OpenConnection();
            using var tx = conn.BeginTransaction();
            using var cmd = conn.CreateCommand();
            cmd.Transaction = tx;
            cmd.CommandText = limparRaw
                ? "UPDATE tracked_episodes SET processed_file_path=NULL, raw_file_path=NULL, torrent_hash=NULL, updated_at=CURRENT_TIMESTAMP WHERE episode_id=@id;"
                : "UPDATE tracked_episodes SET processed_file_path=NULL, updated_at=CURRENT_TIMESTAMP WHERE episode_id=@id;";
            cmd.Parameters.AddWithValue("@id", episodeId);
            var rows = cmd.ExecuteNonQuery();
            tx.Commit();
            return rows > 0;
        }
    }

    public void CheckpointWal()
    {
        lock (_writeLock)
        {
            try
            {
                using var conn = OpenConnection();
                ExecutarPragma(conn, "PRAGMA wal_checkpoint(TRUNCATE);");
                SqliteConnection.ClearPool(conn);
            }
            catch
            {
                // Ignora falhas transitórias durante checkpoint de encerramento.
            }
        }
    }

    public void Encerrar() => CheckpointWal();

    public void Dispose() => Encerrar();

    private static void ExecutarPragma(SqliteConnection conn, string sql)
    {
        using var cmd = conn.CreateCommand();
        cmd.CommandText = sql;
        cmd.ExecuteNonQuery();
    }

    private static int ObterUserVersion(SqliteConnection conn)
    {
        using var cmd = conn.CreateCommand();
        cmd.CommandText = "PRAGMA user_version;";
        return Convert.ToInt32(cmd.ExecuteScalar());
    }
}
