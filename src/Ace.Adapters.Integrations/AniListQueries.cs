using System.Text.RegularExpressions;

namespace Ace.Adapters.Integrations;

/// <summary>Queries GraphQL e funções puras de normalização de payloads do AniList.</summary>
public static class AniListQueries
{
    private static readonly Regex ReTagsHtml = new(@"<[^>]+>", RegexOptions.Compiled);
    private static readonly Regex ReEspacos = new(@"\s+", RegexOptions.Compiled);

    public const string QueryTemporada = """
        query ($season: MediaSeason, $year: Int, $page: Int = 1) {
          Page(page: $page, perPage: 50) {
            pageInfo { hasNextPage }
            media(season: $season, seasonYear: $year, type: ANIME, format_in: [TV, TV_SHORT, ONA], sort: [POPULARITY_DESC]) {
              id idMal episodes popularity status synonyms description(asHtml: false)
              title { romaji english native } coverImage { large medium }
              studios(isMain: true) { nodes { name } }
              nextAiringEpisode { episode airingAt }
              airingSchedule(notYetAired: false, page: 1, perPage: 50) { nodes { episode airingAt } }
            }
          }
        }
        """;

    public const string QueryBusca = """
        query ($search: String, $page: Int = 1) {
          Page(page: $page, perPage: 20) {
            pageInfo { hasNextPage }
            media(search: $search, type: ANIME, sort: [SEARCH_MATCH, POPULARITY_DESC]) {
              id idMal episodes popularity status synonyms description(asHtml: false)
              title { romaji english native } coverImage { large medium }
              studios(isMain: true) { nodes { name } }
              nextAiringEpisode { episode airingAt }
              airingSchedule(notYetAired: false, page: 1, perPage: 50) { nodes { episode airingAt } }
            }
          }
        }
        """;

    public const string QueryDetalhes =
        "query ($id: Int) { Media(id: $id, type: ANIME) { id idMal format synonyms title { romaji english native } } }";

    public const string QueryPersonagens =
        "query ($id: Int) { Media(id: $id, type: ANIME) { characters(page: 1, perPage: 50, sort: [ROLE, RELEVANCE, ID]) { nodes { name { first last full } } } } }";

    public const string QueryCalendarioObra = """
        query ($id: Int) {
          Media(id: $id, type: ANIME) {
            id episodes status
            nextAiringEpisode { episode airingAt }
            airingSchedule(notYetAired: false, page: 1, perPage: 50) { nodes { episode airingAt } }
          }
        }
        """;

    public static string TituloCanonico(string? romaji, string? english, string? native, int anilistId)
    {
        if (!string.IsNullOrWhiteSpace(romaji)) return romaji;
        if (!string.IsNullOrWhiteSpace(english)) return english;
        if (!string.IsNullOrWhiteSpace(native)) return native;
        return $"AniList {anilistId}";
    }

    public static string LimparHtml(string? texto)
    {
        if (string.IsNullOrWhiteSpace(texto))
        {
            return string.Empty;
        }
        var semTags = ReTagsHtml.Replace(texto, " ");
        return ReEspacos.Replace(semTags, " ").Trim();
    }

    public static IReadOnlyList<string> ExtrairAliases(
        string? romaji,
        string? english,
        string? native,
        IEnumerable<string?>? synonyms)
    {
        var vistos = new HashSet<string>(StringComparer.Ordinal);
        var resultado = new List<string>();
        IEnumerable<string?> candidatos = [romaji, english, native, .. (synonyms ?? [])];
        foreach (var item in candidatos)
        {
            var limpo = (item ?? string.Empty).Trim();
            if (!string.IsNullOrEmpty(limpo) && vistos.Add(limpo))
            {
                resultado.Add(limpo);
            }
        }
        return resultado;
    }
}
