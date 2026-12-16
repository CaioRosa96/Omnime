using System.Globalization;
using System.Text;
using System.Text.Json;
using Ace.Domain;
using Ace.Ports;

namespace Ace.Adapters.Integrations;

/// <summary>Cliente GraphQL do AniList com retry exponencial e cache local de capas.</summary>
public sealed class AniListGraphQlAdapter : IMetadataPort, IDisposable
{
    private readonly HttpClient _httpClient;
    private readonly bool _ownsHttpClient;
    private readonly string _apiUrl;
    private readonly ICoverCachePort _coverCache;
    private readonly int _maxRetries;
    private readonly Func<TimeSpan, CancellationToken, Task>? _delayAsync;

    public AniListGraphQlAdapter(
        ICoverCachePort coverCache,
        string apiUrl = "https://graphql.anilist.co",
        HttpClient? httpClient = null,
        TimeSpan? timeout = null,
        int maxRetries = 3,
        Func<TimeSpan, CancellationToken, Task>? delayAsync = null)
    {
        _coverCache = coverCache ?? throw new ArgumentNullException(nameof(coverCache));
        _apiUrl = string.IsNullOrWhiteSpace(apiUrl) ? "https://graphql.anilist.co" : apiUrl.Trim();
        _ownsHttpClient = httpClient is null;
        _httpClient = httpClient ?? new HttpClient { Timeout = timeout ?? TimeSpan.FromSeconds(12) };
        _maxRetries = Math.Max(1, maxRetries);
        _delayAsync = delayAsync;
    }

    public async Task<IReadOnlyList<SeasonCatalogEntry>> BuscarTemporadaAsync(
        string? season = null,
        int? year = null,
        CancellationToken ct = default)
    {
        var (estacaoDef, anoDef) = Formatadores.ObterEstacaoEAnoAtuais(uppercase: true);
        var estacao = (string.IsNullOrWhiteSpace(season) ? estacaoDef : season).Trim().ToUpperInvariant();
        var ano = year ?? anoDef;
        var pagina = 1;
        var todosItens = new List<SeasonCatalogEntry>();

        while (pagina <= 10)
        {
            var vars = pagina > 1
                ? new Dictionary<string, object?> { ["season"] = estacao, ["year"] = ano, ["page"] = pagina }
                : new Dictionary<string, object?> { ["season"] = estacao, ["year"] = ano };

            using var doc = await ExecutarGraphQlAsync(AniListQueries.QueryTemporada, vars, ct).ConfigureAwait(false);
            if (doc is null || !doc.RootElement.TryGetProperty("Page", out var pageEl))
            {
                break;
            }

            if (!pageEl.TryGetProperty("media", out var mediaEl) || mediaEl.ValueKind != JsonValueKind.Array)
            {
                break;
            }

            var qtdPagina = 0;
            foreach (var item in mediaEl.EnumerateArray())
            {
                if (item.ValueKind == JsonValueKind.Object)
                {
                    todosItens.Add(ConverterItemTemporada(item));
                    qtdPagina++;
                }
            }

            var hasNext = pageEl.TryGetProperty("pageInfo", out var infoEl)
                && infoEl.TryGetProperty("hasNextPage", out var nextEl)
                && nextEl.ValueKind == JsonValueKind.True;

            if (!hasNext || qtdPagina == 0)
            {
                break;
            }
            pagina++;
        }

        return todosItens;
    }

    public async Task<IReadOnlyList<SeasonCatalogEntry>> BuscarAnimesPorTextoAsync(
        string query,
        int page = 1,
        CancellationToken ct = default)
    {
        var termo = (query ?? string.Empty).Trim();
        if (string.IsNullOrEmpty(termo))
        {
            return [];
        }

        var vars = new Dictionary<string, object?>
        {
            ["search"] = termo,
            ["page"] = Math.Max(1, page),
        };
        using var doc = await ExecutarGraphQlAsync(AniListQueries.QueryBusca, vars, ct).ConfigureAwait(false);
        if (doc is null
            || !doc.RootElement.TryGetProperty("Page", out var pageEl)
            || !pageEl.TryGetProperty("media", out var mediaEl)
            || mediaEl.ValueKind != JsonValueKind.Array)
        {
            return [];
        }

        var resultado = new List<SeasonCatalogEntry>();
        foreach (var item in mediaEl.EnumerateArray())
        {
            if (item.ValueKind == JsonValueKind.Object)
            {
                resultado.Add(ConverterItemTemporada(item));
            }
        }
        return resultado;
    }

    public async Task<MediaIdentity?> ObterDetalhesObraAsync(string externalId, CancellationToken ct = default)
    {
        if (!int.TryParse(externalId, NumberStyles.Integer, CultureInfo.InvariantCulture, out var aid))
        {
            return null;
        }

        var vars = new Dictionary<string, object?> { ["id"] = aid };
        using var doc = await ExecutarGraphQlAsync(AniListQueries.QueryDetalhes, vars, ct).ConfigureAwait(false);
        if (doc is null
            || !doc.RootElement.TryGetProperty("Media", out var media)
            || media.ValueKind != JsonValueKind.Object)
        {
            return null;
        }

        var (romaji, english, native) = ExtrairTitulos(media);
        var extIds = new Dictionary<string, string>(StringComparer.Ordinal)
        {
            ["anilist"] = aid.ToString(CultureInfo.InvariantCulture),
        };
        var malId = GetNullableInt(media, "idMal");
        if (malId.HasValue)
        {
            extIds["mal"] = malId.Value.ToString(CultureInfo.InvariantCulture);
        }

        var format = GetNullableString(media, "format");
        var mediaType = string.Equals(format, "MOVIE", StringComparison.OrdinalIgnoreCase)
            ? MediaType.AnimeMovie
            : MediaType.AnimeTv;

        var synonyms = ExtrairListaStrings(media, "synonyms");
        return new MediaIdentity(
            mediaId: $"anilist:{aid}",
            canonicalTitle: AniListQueries.TituloCanonico(romaji, english, native, aid),
            mediaType: mediaType,
            externalIds: extIds,
            aliases: AniListQueries.ExtrairAliases(romaji, english, native, synonyms));
    }

    public async Task<CalendarioObraAniList?> ObterCalendarioObraAsync(
        string externalId,
        CancellationToken ct = default)
    {
        if (!int.TryParse(externalId, NumberStyles.Integer, CultureInfo.InvariantCulture, out var aid))
        {
            return null;
        }

        var vars = new Dictionary<string, object?> { ["id"] = aid };
        using var doc = await ExecutarGraphQlAsync(AniListQueries.QueryCalendarioObra, vars, ct).ConfigureAwait(false);
        if (doc is null
            || !doc.RootElement.TryGetProperty("Media", out var media)
            || media.ValueKind != JsonValueKind.Object)
        {
            return null;
        }

        var mapa = new Dictionary<int, DateTimeOffset>();
        if (media.TryGetProperty("airingSchedule", out var sched)
            && sched.TryGetProperty("nodes", out var nodes)
            && nodes.ValueKind == JsonValueKind.Array)
        {
            foreach (var node in nodes.EnumerateArray())
            {
                var ep = GetNullableInt(node, "episode");
                var ts = GetNullableLong(node, "airingAt");
                if (ep.HasValue && ts.HasValue)
                {
                    mapa[ep.Value] = DateTimeOffset.FromUnixTimeSeconds(ts.Value);
                }
            }
        }

        int? nextEp = null;
        DateTimeOffset? nextAt = null;
        if (media.TryGetProperty("nextAiringEpisode", out var prox) && prox.ValueKind == JsonValueKind.Object)
        {
            var ep = GetNullableInt(prox, "episode");
            var ts = GetNullableLong(prox, "airingAt");
            nextEp = ep;
            if (ts.HasValue)
            {
                nextAt = DateTimeOffset.FromUnixTimeSeconds(ts.Value);
                if (ep.HasValue && !mapa.ContainsKey(ep.Value))
                {
                    mapa[ep.Value] = nextAt.Value;
                }
            }
        }

        return new CalendarioObraAniList(
            Episodes: GetNullableInt(media, "episodes"),
            Status: GetNullableString(media, "status"),
            NextEpisodeNumber: nextEp,
            NextAiringAtUtc: nextAt,
            AiringSchedule: mapa);
    }

    public async Task<IReadOnlyList<string>> BuscarPersonagensAsync(string externalId, CancellationToken ct = default)
    {
        if (!int.TryParse(externalId, NumberStyles.Integer, CultureInfo.InvariantCulture, out var aid))
        {
            return [];
        }

        var vars = new Dictionary<string, object?> { ["id"] = aid };
        using var doc = await ExecutarGraphQlAsync(AniListQueries.QueryPersonagens, vars, ct).ConfigureAwait(false);
        if (doc is null
            || !doc.RootElement.TryGetProperty("Media", out var media)
            || !media.TryGetProperty("characters", out var chars)
            || !chars.TryGetProperty("nodes", out var nodes)
            || nodes.ValueKind != JsonValueKind.Array)
        {
            return [];
        }

        var nomes = new HashSet<string>(StringComparer.Ordinal);
        foreach (var node in nodes.EnumerateArray())
        {
            if (!node.TryGetProperty("name", out var nameObj) || nameObj.ValueKind != JsonValueKind.Object)
            {
                continue;
            }
            foreach (var campo in new[] { "full", "first", "last" })
            {
                var val = GetNullableString(nameObj, campo);
                if (!string.IsNullOrWhiteSpace(val))
                {
                    nomes.Add(val.Trim());
                }
            }
        }
        return nomes.OrderByDescending(n => n.Length).ToArray();
    }

    public async Task<string?> BaixarCapaAsync(int anilistId, string? coverUrl, CancellationToken ct = default)
    {
        if (string.IsNullOrWhiteSpace(coverUrl))
        {
            return null;
        }
        var existente = _coverCache.ObterCaminhoCapa(anilistId);
        if (!string.IsNullOrEmpty(existente))
        {
            return existente;
        }

        using var resp = await HttpRetryHelper.SendWithRetryAsync(
            _httpClient,
            () => new HttpRequestMessage(HttpMethod.Get, coverUrl),
            maxRetries: 2,
            delayAsync: _delayAsync,
            ct: ct).ConfigureAwait(false);
        if (resp is null)
        {
            return null;
        }

        var bytes = await resp.Content.ReadAsByteArrayAsync(ct).ConfigureAwait(false);
        return _coverCache.ArmazenarCapa(anilistId, bytes);
    }

    public void Fechar() => Dispose();

    public void Dispose()
    {
        if (_ownsHttpClient)
        {
            _httpClient.Dispose();
        }
    }

    private async Task<JsonDocument?> ExecutarGraphQlAsync(
        string query,
        Dictionary<string, object?> variables,
        CancellationToken ct)
    {
        var jsonPayload = JsonSerializer.Serialize(new { query, variables });
        using var resp = await HttpRetryHelper.SendWithRetryAsync(
            _httpClient,
            () => new HttpRequestMessage(HttpMethod.Post, _apiUrl)
            {
                Content = new StringContent(jsonPayload, Encoding.UTF8, "application/json"),
            },
            _maxRetries,
            _delayAsync,
            ct).ConfigureAwait(false);

        if (resp is null)
        {
            return null;
        }

        var body = await resp.Content.ReadAsStringAsync(ct).ConfigureAwait(false);
        try
        {
            using var fullDoc = JsonDocument.Parse(body);
            if (!fullDoc.RootElement.TryGetProperty("data", out var dataEl) || dataEl.ValueKind != JsonValueKind.Object)
            {
                return null;
            }
            return JsonDocument.Parse(dataEl.GetRawText());
        }
        catch (JsonException)
        {
            return null;
        }
    }

    private SeasonCatalogEntry ConverterItemTemporada(JsonElement media)
    {
        var anilistId = media.GetProperty("id").GetInt32();
        var (romaji, english, native) = ExtrairTitulos(media);
        var canonical = AniListQueries.TituloCanonico(romaji, english, native, anilistId);
        var caminhoLocal = _coverCache.ObterCaminhoCapa(anilistId);

        string? studio = null;
        if (media.TryGetProperty("studios", out var stObj)
            && stObj.TryGetProperty("nodes", out var stNodes)
            && stNodes.ValueKind == JsonValueKind.Array)
        {
            foreach (var st in stNodes.EnumerateArray())
            {
                studio = GetNullableString(st, "name");
                if (!string.IsNullOrEmpty(studio)) break;
            }
        }

        string? coverUrl = null;
        if (media.TryGetProperty("coverImage", out var coverObj) && coverObj.ValueKind == JsonValueKind.Object)
        {
            coverUrl = GetNullableString(coverObj, "large") ?? GetNullableString(coverObj, "medium");
        }

        int? nextEp = null;
        long? proxTs = null;
        if (media.TryGetProperty("nextAiringEpisode", out var proxEl) && proxEl.ValueKind == JsonValueKind.Object)
        {
            nextEp = GetNullableInt(proxEl, "episode");
            proxTs = GetNullableLong(proxEl, "airingAt");
        }

        var slots = new List<AiringScheduleSlot>();
        if (media.TryGetProperty("airingSchedule", out var schedEl)
            && schedEl.TryGetProperty("nodes", out var schedNodes)
            && schedNodes.ValueKind == JsonValueKind.Array)
        {
            foreach (var node in schedNodes.EnumerateArray())
            {
                var ep = GetNullableInt(node, "episode");
                var ts = GetNullableLong(node, "airingAt");
                slots.Add(new AiringScheduleSlot(
                    ep,
                    ts,
                    ts.HasValue ? DateTimeOffset.FromUnixTimeSeconds(ts.Value).ToString("O") : null));
            }
        }

        var airingTs = proxTs ?? slots.LastOrDefault(s => s.AiringAt.HasValue)?.AiringAt;
        var weekdayIdx = -1;
        var horaLocal = "--:--";
        string? nextUtc = null;
        if (airingTs.HasValue)
        {
            var dtUtc = DateTimeOffset.FromUnixTimeSeconds(airingTs.Value);
            var dtLocal = dtUtc.ToLocalTime();
            weekdayIdx = ((int)dtLocal.DayOfWeek + 6) % 7;
            horaLocal = dtLocal.ToString("HH:mm", CultureInfo.InvariantCulture);
            if (proxTs.HasValue)
            {
                nextUtc = dtUtc.ToString("O");
            }
        }

        var synonyms = ExtrairListaStrings(media, "synonyms");
        return new SeasonCatalogEntry(
            anilistId: anilistId,
            canonicalTitle: canonical,
            malId: GetNullableInt(media, "idMal"),
            subtitleRomaji: !string.IsNullOrWhiteSpace(romaji) ? english : null,
            englishTitle: english,
            aliases: AniListQueries.ExtrairAliases(romaji, english, native, synonyms),
            studio: studio,
            episodes: GetNullableInt(media, "episodes"),
            status: GetNullableString(media, "status"),
            synopsisShort: AniListQueries.LimparHtml(GetNullableString(media, "description")),
            coverUrl: coverUrl,
            coverLocalPath: caminhoLocal,
            nextEpisodeNumber: nextEp,
            nextAiringAtUtc: nextUtc,
            weekdayIndex: weekdayIdx,
            airingTimeLocal: horaLocal,
            airingSchedule: slots,
            popularity: GetNullableInt(media, "popularity") ?? 0);
    }

    private static (string? Romaji, string? English, string? Native) ExtrairTitulos(JsonElement media)
    {
        if (!media.TryGetProperty("title", out var titleEl) || titleEl.ValueKind != JsonValueKind.Object)
        {
            return (null, null, null);
        }
        return (
            GetNullableString(titleEl, "romaji"),
            GetNullableString(titleEl, "english"),
            GetNullableString(titleEl, "native"));
    }

    private static List<string?> ExtrairListaStrings(JsonElement obj, string prop)
    {
        var lista = new List<string?>();
        if (obj.TryGetProperty(prop, out var arr) && arr.ValueKind == JsonValueKind.Array)
        {
            foreach (var item in arr.EnumerateArray())
            {
                if (item.ValueKind == JsonValueKind.String)
                {
                    lista.Add(item.GetString());
                }
            }
        }
        return lista;
    }

    private static string? GetNullableString(JsonElement el, string prop) =>
        el.TryGetProperty(prop, out var v) && v.ValueKind == JsonValueKind.String ? v.GetString() : null;

    private static int? GetNullableInt(JsonElement el, string prop) =>
        el.TryGetProperty(prop, out var v) && v.ValueKind == JsonValueKind.Number && v.TryGetInt32(out var i) ? i : null;

    private static long? GetNullableLong(JsonElement el, string prop) =>
        el.TryGetProperty(prop, out var v) && v.ValueKind == JsonValueKind.Number && v.TryGetInt64(out var l) ? l : null;
}
