using System.Net;
using System.Text.Json;
using System.Text.RegularExpressions;
using Ace.Domain;
using Ace.Ports;

namespace Ace.Adapters.Integrations;

/// <summary>
/// AnimeFire via API JSON real (site é SPA Angular; HTML não tem dados).
/// Busca: GET {api}/animes/pesquisar?q=...&amp;audio=dublado; detalhe: GET {api}/anime/{id}
/// (lista episódios) e GET {api}/episode/{id} (streams). O stream dublado é HLS
/// (playlist .m3u8 servida em URL *.jpg do CDN akumast.net), não MP4.
/// </summary>
public sealed class AnimeFireAdapter : IIndexerPort, IDisposable
{
    public const string ApiPadrao = "https://api.animefire.one";

    private readonly HttpClient _httpClient;
    private readonly bool _ownsHttpClient;
    private readonly string _apiUrl;

    public AnimeFireAdapter(
        string apiUrl = ApiPadrao,
        HttpClient? httpClient = null,
        TimeSpan? timeout = null)
    {
        _apiUrl = string.IsNullOrWhiteSpace(apiUrl) ? ApiPadrao : apiUrl.Trim().TrimEnd('/');
        _ownsHttpClient = httpClient is null;
        _httpClient = httpClient ?? new HttpClient { Timeout = timeout ?? TimeSpan.FromSeconds(12) };
    }

    public Task<IReadOnlyList<ReleaseCandidate>> ObterUltimosLancamentosAsync(
        int limit = 75, CancellationToken ct = default) =>
        // /animes/lancamentos só traz catálogo (sem episódio/stream): sem release acionável.
        Task.FromResult<IReadOnlyList<ReleaseCandidate>>([]);

    public Task<IReadOnlyList<ReleaseCandidate>> BuscarPorTermoAsync(
        string termo, int limit = 50, CancellationToken ct = default) =>
        BuscarDubladoAsync(termo, limit, ct);

    public async Task<IReadOnlyList<ReleaseCandidate>> BuscarDubladoAsync(
        string termo, int limit = 50, CancellationToken ct = default, double? episodioNumero = null)
    {
        if (string.IsNullOrWhiteSpace(termo) || limit <= 0)
        {
            return [];
        }

        var busca = await BaixarJsonAsync(
            $"{_apiUrl}/animes/pesquisar?q={Uri.EscapeDataString(termo.Trim())}&audio=dublado", ct)
            .ConfigureAwait(false);
        var animeId = ExtrairPrimeiroAnimeDublado(busca);
        if (animeId is null)
        {
            return [];
        }

        var detalhe = await BaixarJsonAsync($"{_apiUrl}/anime/{animeId}", ct).ConfigureAwait(false);
        var episodios = ExtrairEpisodios(detalhe, episodioNumero);
        if (episodios.Count == 0)
        {
            return [];
        }

        var candidatos = new List<ReleaseCandidate>();
        foreach (var ep in episodios.Take(episodioNumero.HasValue ? int.MaxValue : 1))
        {
            var episodio = await BaixarJsonAsync($"{_apiUrl}/episode/{ep.Id}", ct).ConfigureAwait(false);
            var stream = EscolherStreamDublado(episodio);
            if (stream is null)
            {
                continue;
            }
            var titulo = ExtrairTituloBr(episodio) ?? termo.Trim();
            var raw = $"[AnimeFire] {titulo} - {ep.Numero:0.##} [Dublado] PT-BR {stream!.Value.Qualidade}";
            var cand = ReleaseParser.ParseRelease(raw, magnetUrl: stream.Value.Url, fonte: FonteRelease.AnimeFire);
            if (cand is not null)
            {
                candidatos.Add(cand with { Group = "AnimeFire" });
                if (candidatos.Count >= limit)
                {
                    break;
                }
            }
        }
        return candidatos;
    }

    private static string? ExtrairPrimeiroAnimeDublado(JsonDocument busca)
    {
        if (!busca.RootElement.TryGetProperty("data", out var lista) || lista.ValueKind != JsonValueKind.Array)
        {
            return null;
        }
        foreach (var item in lista.EnumerateArray())
        {
            if (item.TryGetProperty("audio", out var audio)
                && audio.GetString()?.Contains("dublado", StringComparison.OrdinalIgnoreCase) == true
                && item.TryGetProperty("id", out var id) && id.ValueKind == JsonValueKind.String)
            {
                return id.GetString();
            }
        }
        return null;
    }

    private static List<(string Id, double Numero)> ExtrairEpisodios(JsonDocument detalhe, double? episodioNumero)
    {
        var lista = new List<(string, double)>();
        if (!detalhe.RootElement.TryGetProperty("data", out var data)
            || !data.TryGetProperty("episodes", out var episodios)
            || episodios.ValueKind != JsonValueKind.Array)
        {
            return lista;
        }
        foreach (var ep in episodios.EnumerateArray())
        {
            if (!ep.TryGetProperty("id", out var id) || id.ValueKind != JsonValueKind.String
                || !ep.TryGetProperty("number", out var numero) || numero.ValueKind != JsonValueKind.Number)
            {
                continue;
            }
            if (!numero.TryGetDouble(out var n)
                || (episodioNumero.HasValue && n != episodioNumero.Value))
            {
                continue;
            }
            lista.Add((id.GetString()!, n));
        }
        return lista;
    }

    private static (string Url, string Qualidade)? EscolherStreamDublado(JsonDocument episodio)
    {
        if (!episodio.RootElement.TryGetProperty("data", out var data)
            || !data.TryGetProperty("streams", out var streams) || streams.ValueKind != JsonValueKind.Array)
        {
            return null;
        }
        (string Url, string Qualidade)? melhor = null;
        foreach (var stream in streams.EnumerateArray())
        {
            if (!string.Equals(stream.GetProperty("audio").GetString(), "dublado", StringComparison.OrdinalIgnoreCase)
                || stream.TryGetProperty("is_offline", out var offline) && offline.GetBoolean()
                || !stream.TryGetProperty("url", out var url) || url.ValueKind != JsonValueKind.String
                || string.IsNullOrWhiteSpace(url.GetString()))
            {
                continue;
            }
            var qualidade = stream.TryGetProperty("qualities", out var quals) && quals.ValueKind == JsonValueKind.Array
                ? quals.EnumerateArray().Select(q => q.GetString() ?? string.Empty)
                    .OrderByDescending(ExtrairPixels).FirstOrDefault() ?? string.Empty
                : string.Empty;
            if (melhor is null || ExtrairPixels(qualidade) > ExtrairPixels(melhor.Value.Qualidade))
            {
                melhor = (url.GetString()!, qualidade);
            }
        }
        return melhor;
    }

    private static string? ExtrairTituloBr(JsonDocument episodio) =>
        episodio.RootElement.TryGetProperty("data", out var data)
        && data.TryGetProperty("anime", out var anime)
        && anime.TryGetProperty("titles", out var titulos)
        && titulos.TryGetProperty("BR", out var br) ? br.GetString() : null;

    private static int ExtrairPixels(string qualidade) =>
        int.TryParse(new string(qualidade.TakeWhile(char.IsDigit).ToArray()), out var px) ? px : 0;

    /// <summary>Legado: extrai âncoras de HTML (usado apenas por LegendasBrAdapter).</summary>
    public static IReadOnlyList<(string Href, string Texto)> ExtrairLinks(string html)
    {
        var lista = new List<(string, string)>();
        if (string.IsNullOrWhiteSpace(html))
        {
            return lista;
        }
        foreach (Match m in new Regex("<a\\s[^>]*href=\"([^\"]+)\"[^>]*>(.*?)</a>",
                     RegexOptions.IgnoreCase | RegexOptions.Singleline | RegexOptions.Compiled).Matches(html))
        {
            var texto = WebUtility.HtmlDecode(Regex.Replace(m.Groups[2].Value, "<[^>]+>", string.Empty)).Trim();
            lista.Add((m.Groups[1].Value.Trim(), texto));
        }
        return lista;
    }

    private async Task<JsonDocument> BaixarJsonAsync(string url, CancellationToken ct)
    {
        using var resp = await _httpClient.GetAsync(url, ct).ConfigureAwait(false);
        resp.EnsureSuccessStatusCode();
        var texto = await resp.Content.ReadAsStringAsync(ct).ConfigureAwait(false);
        return JsonDocument.Parse(texto);
    }

    public void Dispose()
    {
        if (_ownsHttpClient)
        {
            _httpClient.Dispose();
        }
    }
}
