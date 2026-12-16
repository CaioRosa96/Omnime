using Ace.Domain;

namespace Ace.Presentation;

/// <summary>Helpers puros (Zero-GUI) de chips compactos e resumos da Watchlist.</summary>
public static class WatchlistResumoPresenter
{
    public static string FormatarChipsPerfil(SearchProfile profile, string modoDownloadLabel)
    {
        var partes = new List<string>();
        if (!string.IsNullOrWhiteSpace(profile.Resolution)
            && !string.Equals(profile.Resolution, "Qualquer", StringComparison.OrdinalIgnoreCase))
        {
            partes.Add(profile.Resolution);
        }
        if (!string.IsNullOrWhiteSpace(profile.Codec)
            && !string.Equals(profile.Codec, "Qualquer", StringComparison.OrdinalIgnoreCase))
        {
            partes.Add(profile.Codec);
        }
        if (!string.IsNullOrWhiteSpace(modoDownloadLabel))
        {
            partes.Add(modoDownloadLabel);
        }
        if (profile.PreferirBatch is true)
        {
            partes.Add("Batch preferencial");
        }
        else if (profile.PreferirBatch is false)
        {
            partes.Add("Ep. individual");
        }
        return partes.Count > 0 ? string.Join(" • ", partes) : "Automático";
    }

    public static string FormatarResumoBloco(TrackedAnimeDto anime)
    {
        var baixados = anime.Episodes.Count(e =>
            !string.IsNullOrWhiteSpace(e.ProcessedFilePath)
            || e.Status is EpisodeUiStatus.Pronto or EpisodeUiStatus.EmAndamento);
        var ativos = anime.Episodes.Count(e =>
            e.Status is EpisodeUiStatus.Buscando or EpisodeUiStatus.Baixando or EpisodeUiStatus.Traduzindo);

        var partes = new List<string>
        {
            $"Assistidos: {anime.WatchedCount}/{anime.TotalEpisodesTracked}",
            $"Prontos: {baixados}",
        };
        if (ativos > 0)
        {
            partes.Add($"Em fila: {ativos}");
        }
        partes.Add(anime.DiskUsageBytes > 0
            ? $"Disco: {Formatadores.FormatarTamanhoBytes(anime.DiskUsageBytes)}"
            : "Disco: 0 B");
        return string.Join(" • ", partes);
    }

    public static bool TodosRecolhidos(IReadOnlyList<TrackedAnimeDto> animes)
        => animes.Count > 0 && animes.All(a => a.IsCollapsed);

    public static string TextoBotaoRecolherTodos(IReadOnlyList<TrackedAnimeDto> animes)
        => TodosRecolhidos(animes) ? "Expandir todos" : "Recolher todos";
}
