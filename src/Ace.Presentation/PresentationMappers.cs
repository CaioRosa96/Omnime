using Ace.Domain;

namespace Ace.Presentation;

/// <summary>Mapeamentos puros entre modelos de domínio e DTOs de apresentação.</summary>
public static class PresentationMappers
{
    private static readonly string[] DiasSemanaCurtos = ["Dom", "Seg", "Ter", "Qua", "Qui", "Sex", "Sáb"];

    public static EpisodeUiStatus ConverterStatusDominioParaUi(EpisodeStatus status) => status switch
    {
        EpisodeStatus.AguardandoExibicao => EpisodeUiStatus.Aguardando,
        EpisodeStatus.NaJanelaDeBusca => EpisodeUiStatus.Buscando,
        EpisodeStatus.Baixando => EpisodeUiStatus.Baixando,
        EpisodeStatus.TraduzindoLegenda => EpisodeUiStatus.Traduzindo,
        EpisodeStatus.ProntoParaAssistir => EpisodeUiStatus.Pronto,
        EpisodeStatus.EmAndamento => EpisodeUiStatus.EmAndamento,
        EpisodeStatus.Assistido => EpisodeUiStatus.Assistido,
        EpisodeStatus.AtrasadoOuErro => EpisodeUiStatus.Erro,
        _ => EpisodeUiStatus.Aguardando,
    };

    public static EpisodeViewDto ConverterEpisodioParaDto(
        TrackedEpisode ep,
        int animeId,
        string animeTitle,
        TorrentStatus? torrentStatus = null,
        bool devMode = false,
        bool emBatch = false,
        long fileSizeBytes = 0)
    {
        var uiStatus = ConverterStatusDominioParaUi(ep.Status);
        var playbackRatio = Formatadores.CalcularPlaybackRatio(ep.PlaybackPositionMs, ep.DurationMs);
        long dlPercent = torrentStatus is not null
            ? (long)Math.Clamp(Math.Round(torrentStatus.Progress * 100.0), 0, 100)
            : (uiStatus == EpisodeUiStatus.Baixando ? 0 : 100);
        var liberado = Formatadores.EpisodioLiberadoParaBusca(ep.AiringAtUtc);

        return new EpisodeViewDto(
            EpisodeId: ep.EpisodeId,
            AnimeId: animeId,
            AnimeTitle: animeTitle,
            EpisodeNumber: ep.EpisodeNumber,
            Status: uiStatus,
            ProgressRatio: playbackRatio,
            PlaybackPositionMs: ep.PlaybackPositionMs,
            DurationMs: ep.DurationMs,
            IsWatched: ep.IsWatched,
            AiringAtDisplay: FormatarDataCurta(ep.AiringAtUtc),
            FonteLegenda: ep.FonteLegenda,
            ErrorMessage: ep.ErrorMessage,
            ProcessedFilePath: ep.ProcessedFilePath,
            EmSubstituicao: ep.EmSubstituicao,
            DownloadProgressPercent: dlPercent,
            TorrentHash: ep.TorrentHash,
            RetryCount: ep.RetryCount,
            AiringAtUtc: ep.AiringAtUtc,
            LiberadoParaBusca: liberado,
            ShowDevMetadata: devMode,
            EmBatch: emBatch,
            RawFilePath: ep.RawFilePath,
            FileSizeBytes: fileSizeBytes);
    }

    public static TrackedAnimeDto ConverterTrackedAnimeParaDto(
        TrackedMedia media,
        IReadOnlyList<TrackedEpisode> episodios,
        IReadOnlyDictionary<string, TorrentStatus>? progressos = null,
        long diskBytes = 0,
        long watchedBytes = 0,
        bool isCollapsed = false,
        bool devMode = false)
    {
        var hashesBatch = episodios
            .Where(e => !string.IsNullOrWhiteSpace(e.TorrentHash))
            .GroupBy(e => e.TorrentHash!.Trim(), StringComparer.OrdinalIgnoreCase)
            .Where(g => g.Count() >= 2)
            .Select(g => g.Key)
            .ToHashSet(StringComparer.OrdinalIgnoreCase);

        var ordenados = episodios
            .OrderBy(e => e.EpisodeNumber)
            .Select(e =>
            {
                TorrentStatus? tStatus = null;
                if (progressos is not null && !string.IsNullOrWhiteSpace(e.TorrentHash))
                {
                    progressos.TryGetValue(e.TorrentHash.Trim(), out tStatus);
                }
                var emBatch = !string.IsNullOrWhiteSpace(e.TorrentHash) && hashesBatch.Contains(e.TorrentHash.Trim());
                return ConverterEpisodioParaDto(e, media.AnilistId, media.CanonicalTitle, tStatus, devMode, emBatch);
            })
            .ToArray();

        var assistidos = ordenados.Count(e => e.IsWatched);
        var modoLabel = media.Profile.ModoDownload switch
        {
            ModoDownload.OnDemand => $"On-Demand (+{media.Profile.OnDemandJanela})",
            ModoDownload.Faixa => $"Faixa ({media.Profile.FaixaInicio}-{media.Profile.FaixaFim?.ToString() ?? "fim"})",
            _ => "Padrão",
        };

        return new TrackedAnimeDto(
            AnilistId: media.AnilistId,
            CanonicalTitle: media.CanonicalTitle,
            Profile: media.Profile,
            CoverLocalPath: media.CoverLocalPath,
            Episodes: ordenados,
            WatchedCount: assistidos,
            TotalEpisodesTracked: ordenados.Length,
            ModoDownloadLabel: modoLabel,
            CoverUrl: media.CoverUrl,
            DiskUsageBytes: Math.Max(0, diskBytes),
            WatchedDiskBytes: Math.Max(0, watchedBytes),
            IsCollapsed: isCollapsed,
            ShowDevMetadata: devMode);
    }

    public static AnimeSeasonCardDto ConverterSeasonEntryParaDto(
        SeasonCatalogEntry entry,
        string? sinopseTraduzida = null,
        bool devMode = false)
    {
        long? nextTs = null;
        if (!string.IsNullOrWhiteSpace(entry.NextAiringAtUtc) &&
            DateTimeOffset.TryParse(entry.NextAiringAtUtc, out var parsed))
        {
            nextTs = parsed.ToUnixTimeSeconds();
        }

        return new AnimeSeasonCardDto(
            AnilistId: entry.AnilistId,
            Title: entry.CanonicalTitle,
            Studio: entry.Studio,
            TotalEpisodes: entry.Episodes,
            SynopsisShort: entry.SynopsisShort,
            CoverUrl: entry.CoverUrl,
            CoverLocalPath: entry.CoverLocalPath,
            NextEpisodeNumber: entry.NextEpisodeNumber,
            AiringTimeLocal: string.IsNullOrWhiteSpace(entry.AiringTimeLocal) ? "--:--" : entry.AiringTimeLocal,
            WeekdayIndex: entry.WeekdayIndex < 0 ? -1 : Math.Clamp(entry.WeekdayIndex, 0, 7),
            IsTracked: entry.IsTracked,
            IsDelayed: entry.IsDelayed,
            Popularity: entry.Popularity,
            NextAiringTimestamp: nextTs,
            TranslatedSynopsis: sinopseTraduzida,
            ShowDevMetadata: devMode,
            SubtitleRomaji: entry.SubtitleRomaji);
    }

    public static SidebarCountersDto CalcularContadoresSidebar(
        int totalGrade,
        IReadOnlyList<TrackedAnimeDto> animes)
    {
        var emAndamento = 0;
        var downloads = 0;
        foreach (var anime in animes)
        {
            foreach (var ep in anime.Episodes)
            {
                if (ep.Status is EpisodeUiStatus.Pronto or EpisodeUiStatus.EmAndamento
                    || (ep.PlaybackPositionMs > 0 && !ep.IsWatched))
                {
                    emAndamento++;
                }
                else if (ep.Status is EpisodeUiStatus.Buscando or EpisodeUiStatus.Baixando or EpisodeUiStatus.Traduzindo)
                {
                    downloads++;
                }
            }
        }

        return new SidebarCountersDto(totalGrade, animes.Count, emAndamento, downloads);
    }

    private static string FormatarDataCurta(string? isoUtc)
    {
        if (string.IsNullOrWhiteSpace(isoUtc) || !DateTimeOffset.TryParse(isoUtc, out var dt))
        {
            return "Data indefinida";
        }
        var local = dt.ToLocalTime();
        var dia = DiasSemanaCurtos[(int)local.DayOfWeek];
        return $"{dia} {local:dd/MM HH:mm}";
    }
}
