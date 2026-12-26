using System.Globalization;
using System.Net;
using System.Text.RegularExpressions;
using System.Xml.Linq;
using Ace.Domain;
using Ace.Ports;

namespace Ace.Adapters.Integrations;

/// <summary>Consulta lançamentos e termos específicos no RSS do Nyaa com ReleaseParser.</summary>
public sealed class NyaaRssAdapter : IIndexerPort, IDisposable
{
    private static readonly Regex ReTamanho = new(
        @"([\d.]+)\s*(TiB|GiB|MiB|KiB|TB|GB|MB|KB|B)",
        RegexOptions.IgnoreCase | RegexOptions.Compiled | RegexOptions.CultureInvariant);

    private static readonly Dictionary<string, double> FatoresTamanho = new(StringComparer.OrdinalIgnoreCase)
    {
        ["b"] = 1.0,
        ["kib"] = 1024.0,
        ["mib"] = 1024.0 * 1024.0,
        ["gib"] = 1024.0 * 1024.0 * 1024.0,
        ["tib"] = 1024.0 * 1024.0 * 1024.0 * 1024.0,
        ["kb"] = 1000.0,
        ["mb"] = 1000.0 * 1000.0,
        ["gb"] = 1000.0 * 1000.0 * 1000.0,
        ["tb"] = 1000.0 * 1000.0 * 1000.0 * 1000.0,
    };

    private static readonly string[] TrackersPadrao =
    [
        "http://nyaa.tracker.wf:7777/announce",
        "udp://open.stealth.si:80/announce",
        "udp://tracker.opentrackr.org:1337/announce",
        "udp://exodus.desync.com:6969/announce",
    ];

    private readonly HttpClient _httpClient;
    private readonly bool _ownsHttpClient;
    private readonly string _rssUrl;
    private readonly int _maxRetries;
    private readonly Func<TimeSpan, CancellationToken, Task>? _delayAsync;

    public NyaaRssAdapter(
        string rssUrl = "https://nyaa.si/?page=rss&c=1_2&f=0",
        HttpClient? httpClient = null,
        TimeSpan? timeout = null,
        int maxRetries = 3,
        Func<TimeSpan, CancellationToken, Task>? delayAsync = null)
    {
        _rssUrl = string.IsNullOrWhiteSpace(rssUrl) ? "https://nyaa.si/?page=rss&c=1_2&f=0" : rssUrl.Trim();
        _ownsHttpClient = httpClient is null;
        _httpClient = httpClient ?? new HttpClient { Timeout = timeout ?? TimeSpan.FromSeconds(12) };
        _maxRetries = Math.Max(1, maxRetries);
        _delayAsync = delayAsync;
    }

    /// <summary>Converte strings de tamanho do RSS (ex.: '1.4 GiB') para bytes inteiros.</summary>
    public static long ConverterTamanhoNyaaParaBytes(string? tamanhoStr)
    {
        if (string.IsNullOrWhiteSpace(tamanhoStr))
        {
            return 0;
        }
        var match = ReTamanho.Match(tamanhoStr.Trim());
        if (!match.Success
            || !double.TryParse(match.Groups[1].Value, NumberStyles.Float, CultureInfo.InvariantCulture, out var valor))
        {
            return 0;
        }
        var fator = FatoresTamanho.GetValueOrDefault(match.Groups[2].Value, 1.0);
        return (long)Math.Round(valor * fator, MidpointRounding.AwayFromZero);
    }

    /// <summary>Monta uma URI magnet padrão a partir do infoHash e título do release.</summary>
    public static string ConstruirMagnetNyaa(string? infoHash, string titulo)
    {
        var hashLimpo = (infoHash ?? string.Empty).Trim().ToLowerInvariant();
        if (string.IsNullOrEmpty(hashLimpo))
        {
            return string.Empty;
        }

        var parts = new List<string> { $"dn={Uri.EscapeDataString(titulo ?? string.Empty)}" };
        foreach (var tr in TrackersPadrao)
        {
            parts.Add($"tr={Uri.EscapeDataString(tr)}");
        }
        return $"magnet:?xt=urn:btih:{hashLimpo}&{string.Join('&', parts)}";
    }

    public async Task<IReadOnlyList<ReleaseCandidate>> ObterUltimosLancamentosAsync(
        int limit = 75,
        CancellationToken ct = default)
    {
        var xmlTexto = await BaixarXmlAsync(_rssUrl, ct).ConfigureAwait(false);
        return ParsearFeed(xmlTexto, limit);
    }

    public async Task<IReadOnlyList<ReleaseCandidate>> BuscarPorTermoAsync(
        string termo,
        int limit = 50,
        CancellationToken ct = default)
    {
        var urlBusca = ConstruirUrlBusca(_rssUrl, termo);
        var xmlTexto = await BaixarXmlAsync(urlBusca, ct).ConfigureAwait(false);
        return ParsearFeed(xmlTexto, limit);
    }

    public async Task<IReadOnlyList<ReleaseCandidate>> BuscarDubladoAsync(
        string termo,
        int limit = 50,
        CancellationToken ct = default,
        double? episodioNumero = null)
    {
        var xmlTexto = await BaixarXmlAsync(ConstruirUrlBusca(_rssUrl, $"[Dublado] PT-BR {termo}"), ct).ConfigureAwait(false);
        if (xmlTexto is null)
        {
            throw new HttpRequestException($"Nyaa RSS indisponível para busca dublado: {termo}");
        }
        return ParsearFeed(xmlTexto, limit)
            .Where(c => ReleaseSanitizacao.EhDubladoPt(c.RawTitle))
            .ToList();
    }

    public IReadOnlyList<ReleaseCandidate> ParsearFeed(string? xmlTexto, int limit)
    {
        if (string.IsNullOrWhiteSpace(xmlTexto) || limit <= 0)
        {
            return [];
        }

        XDocument raiz;
        try
        {
            raiz = XDocument.Parse(xmlTexto);
        }
        catch
        {
            return [];
        }

        var candidatos = new List<ReleaseCandidate>();
        foreach (var item in raiz.Descendants().Where(e => string.Equals(e.Name.LocalName, "item", StringComparison.OrdinalIgnoreCase)))
        {
            var titulo = TextoFilho(item, "title");
            if (string.IsNullOrEmpty(titulo))
            {
                continue;
            }

            var link = TextoFilho(item, "link");
            var pubDate = TextoFilho(item, "pubDate");
            var infoHash = TextoFilho(item, "infoHash").ToLowerInvariant();
            var sizeStr = TextoFilho(item, "size");

            var magnet = link.StartsWith("magnet:", StringComparison.OrdinalIgnoreCase)
                ? link
                : ConstruirMagnetNyaa(infoHash, titulo);
            if (string.IsNullOrEmpty(magnet) && !string.IsNullOrEmpty(link))
            {
                magnet = link;
            }

            var cand = ReleaseParser.ParseRelease(
                rawTitle: titulo,
                magnetUrl: magnet,
                torrentHash: infoHash,
                pubDateUtc: pubDate,
                sizeBytes: ConverterTamanhoNyaaParaBytes(sizeStr));
            if (cand is not null)
            {
                candidatos.Add(cand);
                if (candidatos.Count >= limit)
                {
                    break;
                }
            }
        }
        return candidatos;
    }

    private async Task<string?> BaixarXmlAsync(string url, CancellationToken ct)
    {
        using var resp = await HttpRetryHelper.SendWithRetryAsync(
            _httpClient,
            () => new HttpRequestMessage(HttpMethod.Get, url),
            _maxRetries,
            _delayAsync,
            ct).ConfigureAwait(false);
        if (resp is null)
        {
            return null;
        }
        return await resp.Content.ReadAsStringAsync(ct).ConfigureAwait(false);
    }

    private static string TextoFilho(XElement elemento, string nomeLocal)
    {
        var filho = elemento.Elements()
            .FirstOrDefault(e => string.Equals(e.Name.LocalName, nomeLocal, StringComparison.OrdinalIgnoreCase));
        return (filho?.Value ?? string.Empty).Trim();
    }

    private static string ConstruirUrlBusca(string baseUrl, string termo)
    {
        var uri = new UriBuilder(baseUrl);
        var pares = new List<(string K, string V)>();
        var rawQuery = uri.Query.TrimStart('?');
        if (!string.IsNullOrEmpty(rawQuery))
        {
            foreach (var segment in rawQuery.Split('&', StringSplitOptions.RemoveEmptyEntries))
            {
                var idx = segment.IndexOf('=');
                var k = idx >= 0 ? Uri.UnescapeDataString(segment[..idx].Replace('+', ' ')) : Uri.UnescapeDataString(segment);
                var v = idx >= 0 ? Uri.UnescapeDataString(segment[(idx + 1)..].Replace('+', ' ')) : string.Empty;
                if (!string.Equals(k, "q", StringComparison.Ordinal))
                {
                    pares.Add((k, v));
                }
            }
        }

        if (!string.IsNullOrWhiteSpace(termo))
        {
            pares.Add(("q", termo.Trim()));
        }

        uri.Query = string.Join('&', pares.Select(p => $"{Uri.EscapeDataString(p.K)}={Uri.EscapeDataString(p.V)}"));
        return uri.Uri.ToString();
    }

    public void Dispose()
    {
        if (_ownsHttpClient)
        {
            _httpClient.Dispose();
        }
    }
}
