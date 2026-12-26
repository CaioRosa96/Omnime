using Ace.Domain;
using Ace.Ports;

namespace Ace.Adapters.Integrations;

/// <summary>LegendasBR: seção de torrents dublados (clássicos e shounens completos).</summary>
public sealed class LegendasBrAdapter : IIndexerPort, IDisposable
{
    private readonly HttpClient _httpClient;
    private readonly bool _ownsHttpClient;
    private readonly string _baseUrl;

    public LegendasBrAdapter(
        string baseUrl = "https://legendasbr.com",
        HttpClient? httpClient = null,
        TimeSpan? timeout = null)
    {
        _baseUrl = string.IsNullOrWhiteSpace(baseUrl) ? "https://legendasbr.com" : baseUrl.Trim().TrimEnd('/');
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

        var pagina = await BaixarTextoAsync($"{_baseUrl}/?s={Uri.EscapeDataString(termo.Trim() + " Dublado")}", ct)
            .ConfigureAwait(false);
        if (string.IsNullOrWhiteSpace(pagina))
        {
            return [];
        }

        var links = AnimeFireAdapter.ExtrairLinks(pagina);
        var candidatos = ParsearLinks(links, limit, episodioNumero);
        if (candidatos.Count > 0)
        {
            return candidatos;
        }

        var detalhe = links.FirstOrDefault(l => l.Href.StartsWith(_baseUrl, StringComparison.OrdinalIgnoreCase)
            && !l.Href.Contains(".torrent", StringComparison.OrdinalIgnoreCase)
            && l.Href.Contains("torrent", StringComparison.OrdinalIgnoreCase));
        if (detalhe.Href.Length == 0)
        {
            return [];
        }

        var paginaDetalhe = await BaixarTextoAsync(detalhe.Href, ct).ConfigureAwait(false);
        return string.IsNullOrWhiteSpace(paginaDetalhe)
            ? []
            : ParsearLinks(AnimeFireAdapter.ExtrairLinks(paginaDetalhe), limit, episodioNumero);
    }

    private static List<ReleaseCandidate> ParsearLinks(
        IReadOnlyList<(string Href, string Texto)> links, int limit, double? episodioNumero)
    {
        var candidatos = new List<ReleaseCandidate>();
        foreach (var link in links)
        {
            var ehMagnet = link.Href.StartsWith("magnet:", StringComparison.OrdinalIgnoreCase);
            var ehTorrent = link.Href.Contains(".torrent", StringComparison.OrdinalIgnoreCase);
            if ((!ehMagnet && !ehTorrent) || string.IsNullOrWhiteSpace(link.Texto))
            {
                continue;
            }
            var raw = ReleaseSanitizacao.EhDubladoPt(link.Texto) ? link.Texto : $"{link.Texto} [Dublado] PT-BR";
            var cand = ReleaseParser.ParseRelease(
                rawTitle: raw,
                magnetUrl: link.Href,
                fonte: FonteRelease.LegendasBr);
            if (cand is null && episodioNumero.HasValue)
            {
                cand = ReleaseParser.ParseRelease(
                    rawTitle: $"{link.Texto} - {episodioNumero.Value:0.##} [Dublado] PT-BR",
                    magnetUrl: link.Href,
                    fonte: FonteRelease.LegendasBr);
            }
            if (cand is not null)
            {
                candidatos.Add(cand with { Group = "LegendasBR" });
                if (candidatos.Count >= limit)
                {
                    break;
                }
            }
        }
        return candidatos;
    }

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
