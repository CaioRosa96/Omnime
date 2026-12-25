namespace Ace.Presentation;

/// <summary>Regras puras de filtragem, ordenação e seleção inicial da Grade Semanal.</summary>
public static class SeasonGridState
{
    public const int DiaTodosIndex = 7;
    public const int TamanhoPaginaPadrao = 24;

    public static IReadOnlyList<string> OpcoesDiaSemana { get; } =
        ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom", "Todos"];

    public static IReadOnlyList<(string Chave, string Rotulo)> OpcoesOrdenacao { get; } =
    [
        ("popularidade", "Popularidade"),
        ("horario", "Horário"),
        ("alfabetica", "Alfabética"),
    ];

    public static int EscolherDiaInicial(
        IReadOnlyList<AnimeSeasonCardDto> animes,
        int weekdayHoje,
        string? season = null,
        int? year = null)
    {
        if (!string.IsNullOrWhiteSpace(season) && year.HasValue && !ProfileOptions.TemporadaEhAtual(season, year))
        {
            return DiaTodosIndex;
        }
        var diaValido = Math.Clamp(weekdayHoje, 0, 6);
        if (animes.Count == 0)
        {
            return diaValido;
        }
        return animes.Any(a => a.WeekdayIndex == diaValido) ? diaValido : DiaTodosIndex;
    }

    public static IReadOnlyList<AnimeSeasonCardDto> FiltrarEOrdenar(
        IReadOnlyList<AnimeSeasonCardDto> animes,
        int diaIndex,
        string? busca,
        bool ocultarNaWatchlist,
        string? ordenacao)
    {
        var termo = (busca ?? string.Empty).Trim();
        IEnumerable<AnimeSeasonCardDto> filtrados = animes;

        if (string.IsNullOrEmpty(termo) && diaIndex >= 0 && diaIndex < DiaTodosIndex)
        {
            filtrados = filtrados.Where(a => a.WeekdayIndex == diaIndex);
        }

        if (ocultarNaWatchlist)
        {
            filtrados = filtrados.Where(a => !a.IsTracked);
        }

        if (!string.IsNullOrEmpty(termo))
        {
            filtrados = filtrados.Where(a =>
                a.Title.Contains(termo, StringComparison.OrdinalIgnoreCase)
                || (!string.IsNullOrWhiteSpace(a.SubtitleRomaji) && a.SubtitleRomaji.Contains(termo, StringComparison.OrdinalIgnoreCase))
                || (!string.IsNullOrWhiteSpace(a.Studio) && a.Studio.Contains(termo, StringComparison.OrdinalIgnoreCase)));
        }

        var ord = (ordenacao ?? "popularidade").Trim().ToLowerInvariant();
        filtrados = ord switch
        {
            "alfabetica" => filtrados.OrderBy(a => a.Title, StringComparer.OrdinalIgnoreCase),
            "horario" => filtrados
                .OrderBy(a => a.WeekdayIndex < 0 ? 99 : a.WeekdayIndex)
                .ThenBy(a => a.NextAiringTimestamp ?? long.MaxValue)
                .ThenBy(a => a.AiringTimeLocal, StringComparer.Ordinal),
            _ => filtrados
                .OrderByDescending(a => a.Popularity)
                .ThenBy(a => a.Title, StringComparer.OrdinalIgnoreCase),
        };

        return filtrados.ToArray();
    }

    public static IReadOnlyList<AnimeSeasonCardDto> Paginar(
        IReadOnlyList<AnimeSeasonCardDto> filtrados,
        int limiteVisivel)
    {
        var limite = Math.Max(TamanhoPaginaPadrao, limiteVisivel);
        return filtrados.Count <= limite ? filtrados : filtrados.Take(limite).ToArray();
    }

    public static string FormatarContagem(int filtrados, int total)
    {
        if (total == 0)
        {
            return "Nenhum anime carregado";
        }
        if (filtrados == total)
        {
            return $"{total} animes na temporada";
        }
        return $"Exibindo {filtrados} de {total} animes";
    }
}
