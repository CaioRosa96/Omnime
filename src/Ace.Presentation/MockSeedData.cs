using Ace.Domain;

namespace Ace.Presentation;

/// <summary>Massa determinística de demonstração para o modo --mock cobrindo os 8 estados de UI.</summary>
internal static class MockSeedData
{
    internal static List<AnimeSeasonCardDto> CriarGradeInicial() =>
    [
        new(21519, "Sousou no Frieren (Temporada 2)", "Madhouse", 24,
            "The journey to the northern plateau continues with new spells and quiet memories.", null, null, 7, "23:00", 4, true, false, 98000),
        new(154587, "Solo Leveling: Arise from the Shadow", "A-1 Pictures", 13,
            "Jinwoo faces S-rank dungeons alongside the Shadow Army.", null, null, 9, "18:30", 5, true, false, 120000),
        new(166240, "Kusuriya no Hitorigoto", "OLM", 24,
            "Maomao unravels new medical and political mysteries in the inner court.", null, null, 14, "21:15", 5, false, false, 89000),
        new(172463, "Dandadan", "Science SARU", 12,
            "Okarun and Momo confront occult spirits and aliens at high speed.", null, null, 5, "20:00", 3, false, false, 110000),
        new(177106, "Medalist", "ENGI", 13,
            "Inori and Tsukasa train toward the national figure skating championship.", null, null, 4, "14:00", 6, false, true, 64000),
        new(182587, "Sakamoto Days", "TMS Entertainment", 22,
            "A legendary former hitman protects his corner store and family.", null, null, 6, "11:30", 5, true, false, 92000),
    ];

    internal static List<AnimeSeasonCardDto> CriarCatalogoBuscaGlobalExtra() =>
    [
        new(16498, "Shingeki no Kyojin", "WIT Studio", 25,
            "Humanity fights for survival behind giant walls against the Titans.", null, null, null, "--:--", 7, false, false, 250000),
        new(9253, "Steins;Gate", "White Fox", 24,
            "A group of friends modifies a microwave capable of sending messages to the past.", null, null, null, "--:--", 7, false, false, 230000),
        new(21507, "Mob Psycho 100", "Bones", 12,
            "A psychic middle-schooler tries to live an ordinary life while suppressing his power.", null, null, null, "--:--", 7, false, false, 210000),
    ];

    internal static List<TrackedAnimeDto> CriarWatchlistInicial() =>
    [
        new(
            21519,
            "Sousou no Frieren (Temporada 2)",
            new SearchProfile { Resolution = "1080p", Codec = "HEVC" },
            null,
            [
                new("ep-21519-1", 21519, "Sousou no Frieren (Temporada 2)", 1, EpisodeUiStatus.Assistido, 1.0, 1400000, 1440000, true, "03/10 23:00", "ORIGINAL_PT", ProcessedFilePath: "Biblioteca/Frieren/01.mkv"),
                new("ep-21519-2", 21519, "Sousou no Frieren (Temporada 2)", 2, EpisodeUiStatus.EmAndamento, 0.48, 691200, 1440000, false, "10/10 23:00", "ORIGINAL_PT", ProcessedFilePath: "Biblioteca/Frieren/02.mkv"),
                new("ep-21519-3", 21519, "Sousou no Frieren (Temporada 2)", 3, EpisodeUiStatus.Pronto, 0.0, 0, 1440000, false, "17/10 23:00", "TDL", ProcessedFilePath: "Biblioteca/Frieren/03.mkv"),
                new("ep-21519-4", 21519, "Sousou no Frieren (Temporada 2)", 4, EpisodeUiStatus.Aguardando, 0.0, 0, 0, false, "24/10 23:00", "PENDENTE", AiringAtUtc: "2099-10-24T23:00:00Z", LiberadoParaBusca: false),
            ],
            1, 4, "Padrão", DiskUsageBytes: 1_450_000_000, WatchedDiskBytes: 480_000_000),
        new(
            154587,
            "Solo Leveling: Arise from the Shadow",
            new SearchProfile { Resolution = "1080p", ModoDownload = ModoDownload.OnDemand, OnDemandJanela = 2 },
            null,
            [
                new("ep-154587-8", 154587, "Solo Leveling: Arise from the Shadow", 8, EpisodeUiStatus.Traduzindo, 0.0, 0, 0, false, "18/10 18:30", "TDL_TRADUZIDA"),
                new("ep-154587-9", 154587, "Solo Leveling: Arise from the Shadow", 9, EpisodeUiStatus.Baixando, 0.0, 0, 0, false, "25/10 18:30", "INDEFINIDA", DownloadProgressPercent: 64, TorrentHash: "abc123def4567890"),
            ],
            0, 2, "On-Demand (+2)", DiskUsageBytes: 0, WatchedDiskBytes: 0),
        new(
            182587,
            "Sakamoto Days",
            new SearchProfile { Resolution = "1080p" },
            null,
            [
                new("ep-182587-5", 182587, "Sakamoto Days", 5, EpisodeUiStatus.Buscando, 0.0, 0, 0, false, "18/10 11:30", "INDEFINIDA"),
                new("ep-182587-6", 182587, "Sakamoto Days", 6, EpisodeUiStatus.Erro, 0.0, 0, 0, false, "25/10 11:30", "INDEFINIDA", ErrorMessage: "Nenhum release 1080p encontrado na janela atual.", RetryCount: 2),
            ],
            0, 2, "Padrão", DiskUsageBytes: 0, WatchedDiskBytes: 0),
    ];
}
