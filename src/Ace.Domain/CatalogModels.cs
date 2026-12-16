using System.Collections.ObjectModel;
using System.Text.Json;
using System.Text.Json.Serialization;

namespace Ace.Domain;

/// <summary>Entrada imutável de arquivo individual pertencente a um torrent.</summary>
public sealed record TorrentFileEntry
{
    public int Index { get; init; }
    public string RelativePath { get; init; }
    public string FullPath { get; init; }
    public long SizeBytes { get; init; }
    public double Progress { get; init; }
    public int Priority { get; init; }

    public TorrentFileEntry(
        int index,
        string relativePath,
        string fullPath,
        long sizeBytes,
        double progress = 0.0,
        int priority = 1)
    {
        Index = index;
        RelativePath = relativePath ?? string.Empty;
        FullPath = fullPath ?? string.Empty;
        SizeBytes = Math.Max(0, sizeBytes);
        Progress = Math.Clamp(progress, 0.0, 1.0);
        Priority = priority;
    }
}

/// <summary>Resultado imutável da reconciliação local de pacotes de temporada (Batches).</summary>
public sealed record ResultadoReconciliacaoBatch(
    int AnilistId,
    int ArquivosMapeados = 0,
    int EpisodiosCorrigidos = 0,
    int EpisodiosAtualizadosPt = 0,
    int EpisodiosVinculados = 0,
    string Mensagem = "");

/// <summary>Resultado imutável da deduplicação NTFS via hardlinks na Biblioteca.</summary>
public sealed record ResultadoOtimizacaoBiblioteca(
    int ArquivosVerificados = 0,
    int HardlinksCriados = 0,
    long BytesEconomizados = 0,
    int JaHardlinks = 0,
    int IgnoradosDiferentes = 0,
    IReadOnlyList<string>? Erros = null,
    string Mensagem = "")
{
    public IReadOnlyList<string> ErrosList => Erros ?? [];
}

/// <summary>Snapshot imutável do estado e progresso de um torrent.</summary>
public sealed record TorrentStatus
{
    public string Hash { get; init; }
    public string Name { get; init; }
    public string State { get; init; }
    public double Progress { get; init; }
    public string SavePath { get; init; }
    public string ContentPath { get; init; }
    public long AmountLeft { get; init; }

    public TorrentStatus(
        string hash,
        string name = "",
        string state = "",
        double progress = 0.0,
        string savePath = "",
        string contentPath = "",
        long amountLeft = 0)
    {
        Hash = (hash ?? string.Empty).Trim().ToLowerInvariant();
        Name = name ?? string.Empty;
        State = state ?? string.Empty;
        Progress = Math.Clamp(progress, 0.0, 1.0);
        SavePath = savePath ?? string.Empty;
        ContentPath = contentPath ?? string.Empty;
        AmountLeft = amountLeft;
    }
}

/// <summary>Entidade de domínio imutável representando uma obra acompanhada na Watchlist.</summary>
public sealed record TrackedMedia(
    int AnilistId,
    string CanonicalTitle,
    SearchProfile Profile,
    string? TitleRomaji = null,
    string? TitleEnglish = null,
    string? TitleNative = null,
    int? TotalEpisodes = null,
    string? Studio = null,
    string? CoverUrl = null,
    string? CoverLocalPath = null);

/// <summary>Slot de exibição de episódio no calendário de uma obra.</summary>
public sealed record AiringScheduleSlot(
    [property: JsonPropertyName("episode")] int? Episode = null,
    [property: JsonPropertyName("airingAt")] long? AiringAt = null,
    [property: JsonPropertyName("airing_at_utc")] string? AiringAtUtc = null);

/// <summary>Entrada imutável de catálogo da temporada ou busca global de obras.</summary>
public sealed record SeasonCatalogEntry
{
    [JsonPropertyName("anilist_id")]
    public int AnilistId { get; init; }

    [JsonPropertyName("mal_id")]
    public int? MalId { get; init; }

    [JsonPropertyName("canonical_title")]
    public string CanonicalTitle { get; init; }

    [JsonPropertyName("subtitle_romaji")]
    public string? SubtitleRomaji { get; init; }

    [JsonPropertyName("english_title")]
    public string? EnglishTitle { get; init; }

    [JsonPropertyName("aliases")]
    public IReadOnlyList<string> Aliases { get; init; }

    [JsonPropertyName("studio")]
    public string? Studio { get; init; }

    [JsonPropertyName("episodes")]
    public int? Episodes { get; init; }

    [JsonPropertyName("status")]
    public string? Status { get; init; }

    [JsonPropertyName("synopsis_short")]
    public string SynopsisShort { get; init; }

    [JsonPropertyName("cover_url")]
    public string? CoverUrl { get; init; }

    [JsonPropertyName("cover_local_path")]
    public string? CoverLocalPath { get; init; }

    [JsonPropertyName("next_episode_number")]
    public int? NextEpisodeNumber { get; init; }

    [JsonPropertyName("next_airing_at_utc")]
    public string? NextAiringAtUtc { get; init; }

    [JsonPropertyName("weekday_index")]
    public int WeekdayIndex { get; init; }

    [JsonPropertyName("airing_time_local")]
    public string AiringTimeLocal { get; init; }

    [JsonPropertyName("airing_schedule")]
    public IReadOnlyList<AiringScheduleSlot> AiringSchedule { get; init; }

    [JsonPropertyName("is_tracked")]
    public bool IsTracked { get; init; }

    [JsonPropertyName("is_delayed")]
    public bool IsDelayed { get; init; }

    [JsonPropertyName("popularity")]
    public int Popularity { get; init; }

    [JsonConstructor]
    public SeasonCatalogEntry(
        int anilistId,
        string canonicalTitle,
        int? malId = null,
        string? subtitleRomaji = null,
        string? englishTitle = null,
        IReadOnlyList<string>? aliases = null,
        string? studio = null,
        int? episodes = null,
        string? status = null,
        string synopsisShort = "",
        string? coverUrl = null,
        string? coverLocalPath = null,
        int? nextEpisodeNumber = null,
        string? nextAiringAtUtc = null,
        int weekdayIndex = 0,
        string airingTimeLocal = "--:--",
        IReadOnlyList<AiringScheduleSlot>? airingSchedule = null,
        bool isTracked = false,
        bool isDelayed = false,
        int popularity = 0)
    {
        AnilistId = anilistId;
        MalId = malId;
        CanonicalTitle = string.IsNullOrEmpty(canonicalTitle) ? $"AniList {anilistId}" : canonicalTitle;
        SubtitleRomaji = subtitleRomaji;
        EnglishTitle = englishTitle;
        Aliases = aliases is null ? [] : [.. aliases];
        Studio = studio;
        Episodes = episodes;
        Status = status;
        SynopsisShort = synopsisShort ?? string.Empty;
        CoverUrl = coverUrl;
        CoverLocalPath = coverLocalPath;
        NextEpisodeNumber = nextEpisodeNumber;
        NextAiringAtUtc = nextAiringAtUtc;
        WeekdayIndex = weekdayIndex;
        AiringTimeLocal = string.IsNullOrEmpty(airingTimeLocal) ? "--:--" : airingTimeLocal;
        AiringSchedule = airingSchedule is null ? [] : [.. airingSchedule];
        IsTracked = isTracked;
        IsDelayed = isDelayed;
        Popularity = popularity;
    }

    /// <summary>Retorna cópia da entrada com flag de acompanhamento atualizada.</summary>
    public SeasonCatalogEntry ComTracked(bool isTracked) => this with { IsTracked = isTracked };
}

/// <summary>Calendário e metadados atualizados de uma obra obtidos fora da grade sazonal.</summary>
public sealed record CalendarioObraAniList(
    int? Episodes,
    string? Status,
    int? NextEpisodeNumber,
    DateTimeOffset? NextAiringAtUtc,
    IReadOnlyDictionary<int, DateTimeOffset> AiringSchedule);

/// <summary>Value Object imutável para diagnóstico granular de conexão do downloader.</summary>
public sealed record DiagnosticoConexaoDownloader(
    bool Ok,
    StatusConexaoDownloader Codigo,
    string Mensagem,
    string? VersaoApp = null,
    string UrlTestada = "");
