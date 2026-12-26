using System.Net;
using System.Text.RegularExpressions;
using Ace.Domain;
using Ace.Ports;

namespace Ace.Adapters.Integrations;

/// <summary>AnimeFire: catálogo PT-BR dublado com botão de download MP4 direto (720p/1080p).</summary>
public sealed class AnimeFireAdapter : IIndexerPort, IDisposable
{
    private static readonly Regex ReAnchor = new(
        "<a\\s[^>]*href=\"([^\"]+)\"[^>]*>(.*?)</a>",
        RegexOptions.IgnoreCase | RegexOptions.Singleline | RegexOptions.Compiled | RegexOptions.CultureInvariant);

    private static readonly Regex ReResolucao = new(
        @"\b(1080p|720p|480p)\b", RegexOptions.IgnoreCase | RegexOptions.Compiled | RegexOptions.CultureInvariant);

    private static readonly Regex ReEpisodio = new(
        @"(?:ep\.?|epis[óo]dio)\s*(\d+(?:\.\d+)?)",
        RegexOptions.IgnoreCase | RegexOptions.Compiled | RegexOptions.CultureInvariant);

    private readonly HttpClient _httpClient;
    private readonly bool _ownsHttpClient;
    private readonly string _baseUrl;

    public AnimeFireAdapter(
        string baseUrl = "https://www.animefire.plus",
        HttpClient? httpClient = null,
        TimeSpan? timeout = null)
    {
        _baseUrl = string.IsNullOrWhiteSpace(baseUrl) ? "https://www.animefire.plus" : baseUrl.Trim().TrimEnd('/');
        _ownsHttpClient = httpClient is null;
        _httpClient = httpClient ?? new HttpClient { Timeout = timeout ?? TimeSpan.FromSeconds(12) };
    }

    public Task<IReadOnlyList<ReleaseCandidate>> ObterUltimosLancamentosAsync(
        int limit = 75, CancellationToken ct = default) =>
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

        var paginaBusca = await BaixarTextoAsync(
            $"{_baseUrl}/pesquisar/?s={Uri.EscapeDataString(termo.Trim())}", ct).ConfigureAwait(false);
        if (string.IsNullOrWhiteSpace(paginaBusca))
        {
            return [];
        }

        var detalhe = ExtrairLinks(paginaBusca)
            .FirstOrDefault(l => l.Href.Contains("/animes/", StringComparison.OrdinalIgnoreCase)
                || l.Href.Contains("/anime/", StringComparison.OrdinalIgnoreCase));
        if (detalhe.Href.Length == 0)
        {
            return [];
        }

        var paginaEp = await BaixarTextoAsync(ResolverUrl(detalhe.Href), ct).ConfigureAwait(false);
        if (string.IsNullOrWhiteSpace(paginaEp))
        {
            return [];
        }

        var candidatos = new List<ReleaseCandidate>();
        foreach (var link in ExtrairLinks(paginaEp).Where(l => l.Href.Contains(".mp4", StringComparison.OrdinalIgnoreCase)))
        {
            var ep = ExtrairEpisodio(link.Texto) ?? episodioNumero;
            if (!ep.HasValue)
            {
                continue;
            }
            var res = ReResolucao.Match(link.Texto).Value;
            var titulo = string.IsNullOrWhiteSpace(detalhe.Texto) ? termo.Trim() : detalhe.Texto;
            var raw = $"[AnimeFire] {titulo} - {ep.Value:0.##} [Dublado] PT-BR{(string.IsNullOrEmpty(res) ? string.Empty : $" {res}")}";
            var cand = ReleaseParser.ParseRelease(
                rawTitle: raw,
                magnetUrl: ResolverUrl(link.Href),
                fonte: FonteRelease.AnimeFire);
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

    public static IReadOnlyList<(string Href, string Texto)> ExtrairLinks(string html)
    {
        var lista = new List<(string, string)>();
        if (string.IsNullOrWhiteSpace(html))
        {
            return lista;
        }
        foreach (Match m in ReAnchor.Matches(html))
        {
            var texto = WebUtility.HtmlDecode(Regex.Replace(m.Groups[2].Value, "<[^>]+>", string.Empty)).Trim();
            lista.Add((m.Groups[1].Value.Trim(), texto));
        }
        return lista;
    }

    private static double? ExtrairEpisodio(string texto)
    {
        var m = ReEpisodio.Match(texto ?? string.Empty);
        return m.Success && double.TryParse(m.Groups[1].Value, System.Globalization.NumberStyles.Float,
            System.Globalization.CultureInfo.InvariantCulture, out var ep) ? ep : null;
    }

    private string ResolverUrl(string href) =>
        Uri.IsWellFormedUriString(href, UriKind.Absolute) ? href : new Uri(new Uri(_baseUrl + "/"), href).ToString();

    private async Task<string?> BaixarTextoAsync(string url, CancellationToken ct)
    {
        try
        {
            using var resp = await _httpClient.GetAsync(url, ct).ConfigureAwait(false);
            return resp.IsSuccessStatusCode ? await resp.Content.ReadAsStringAsync(ct).ConfigureAwait(false) : null;
        }
        catch
        {
            return null;
        }
    }

    public void Dispose()
    {
        if (_ownsHttpClient)
        {
            _httpClient.Dispose();
        }
    }
}
