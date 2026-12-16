using Ace.Domain;

namespace Ace.Presentation;

/// <summary>Cálculos puros de resumo de espaço em disco e ordenação da Watchlist (Zero-GUI).</summary>
public static class WatchlistSummaryCalculator
{
    public static IReadOnlyList<(string Chave, string Rotulo)> OpcoesOrdenacaoWatchlist { get; } =
    [
        ("padrao", "Padrão"),
        ("recente", "Mais recente"),
        ("alfabetica", "A-Z"),
        ("espaco", "Maior espaço"),
    ];

    public static WatchlistStorageSummaryDto CalcularResumoGlobal(IReadOnlyList<TrackedAnimeDto> animes)
    {
        var baixados = 0;
        long totalBytes = 0;
        long assistidosBytes = 0;

        foreach (var anime in animes)
        {
            totalBytes += Math.Max(0, anime.DiskUsageBytes);
            assistidosBytes += Math.Max(0, anime.WatchedDiskBytes);
            foreach (var ep in anime.Episodes)
            {
                if (!string.IsNullOrWhiteSpace(ep.ProcessedFilePath)
                    || ep.Status is EpisodeUiStatus.Pronto or EpisodeUiStatus.EmAndamento)
                {
                    baixados++;
                }
            }
        }

        var texto = animes.Count == 0
            ? "Nenhuma obra acompanhada"
            : $"{animes.Count} obra(s) • {baixados} ep(s) na Biblioteca • {Formatadores.FormatarTamanhoBytes(totalBytes)} ocupados";

        if (assistidosBytes > 0)
        {
            texto += $" ({Formatadores.FormatarTamanhoBytes(assistidosBytes)} liberáveis de assistidos)";
        }

        return new WatchlistStorageSummaryDto(
            animes.Count,
            baixados,
            totalBytes,
            assistidosBytes,
            texto);
    }

    public static IReadOnlyList<TrackedAnimeDto> OrdenarAnimes(
        IReadOnlyList<TrackedAnimeDto> animes,
        string? ordenacao)
    {
        var ord = (ordenacao ?? "padrao").Trim().ToLowerInvariant();
        return ord switch
        {
            "recente" => animes
                .OrderByDescending(ObterPrioridadeAtividade)
                .ThenByDescending(ObterMaisRecenteUtc, StringComparer.Ordinal)
                .ThenBy(a => a.CanonicalTitle, StringComparer.OrdinalIgnoreCase)
                .ToArray(),
            "alfabetica" => animes.OrderBy(a => a.CanonicalTitle, StringComparer.OrdinalIgnoreCase).ToArray(),
            "espaco" => animes
                .OrderByDescending(a => a.DiskUsageBytes)
                .ThenBy(a => a.CanonicalTitle, StringComparer.OrdinalIgnoreCase)
                .ToArray(),
            _ => animes,
        };
    }

    private static int ObterPrioridadeAtividade(TrackedAnimeDto anime)
    {
        if (anime.Episodes.Any(e => e.Status is EpisodeUiStatus.Baixando or EpisodeUiStatus.Traduzindo or EpisodeUiStatus.Buscando)) { return 3; }
        if (anime.Episodes.Any(e => e.Status is EpisodeUiStatus.Pronto or EpisodeUiStatus.EmAndamento)) { return 2; }
        return anime.Episodes.Any(e => !e.IsWatched) ? 1 : 0;
    }

    private static string ObterMaisRecenteUtc(TrackedAnimeDto anime) =>
        anime.Episodes
            .Select(e => e.AiringAtUtc ?? string.Empty)
            .Where(s => !string.IsNullOrWhiteSpace(s))
            .OrderByDescending(s => s, StringComparer.Ordinal)
            .FirstOrDefault() ?? string.Empty;
}
