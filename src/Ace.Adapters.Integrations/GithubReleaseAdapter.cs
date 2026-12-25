using System.Net;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

namespace Ace.Adapters.Integrations;

/// <summary>Asset de uma release publicada no GitHub.</summary>
public sealed record GithubReleaseAsset(string Name, string DownloadUrl, string? Digest = null);

/// <summary>Metadados essenciais de uma release do GitHub.</summary>
public sealed record GithubReleaseInfo(
    string TagName,
    string HtmlUrl,
    string Body,
    IReadOnlyList<GithubReleaseAsset> Assets);

/// <summary>Cliente seguro para consulta de releases no GitHub e verificação SHA-256.</summary>
public sealed class GithubReleaseAdapter : IDisposable
{
    public static readonly IReadOnlySet<string> HostsGithubPermitidos = new HashSet<string>(StringComparer.OrdinalIgnoreCase)
    {
        "github.com",
        "api.github.com",
        "objects.githubusercontent.com",
        "release-assets.githubusercontent.com",
        "github-releases.githubusercontent.com",
    };

    private readonly HttpClient _httpClient;
    private readonly bool _ownsHttpClient;

    public GithubReleaseAdapter(HttpClient? httpClient = null, TimeSpan? timeout = null)
    {
        _ownsHttpClient = httpClient is null;
        _httpClient = httpClient ?? new HttpClient { Timeout = timeout ?? TimeSpan.FromSeconds(15) };
    }

    /// <summary>Exige protocolo HTTPS e domínio oficial do GitHub para downloads/API.</summary>
    public static void ValidarUrlGithubHttps(string? url)
    {
        var bruta = (url ?? string.Empty).Trim();
        if (!Uri.TryCreate(bruta, UriKind.Absolute, out var uri)
            || !string.Equals(uri.Scheme, Uri.UriSchemeHttps, StringComparison.OrdinalIgnoreCase)
            || !HostsGithubPermitidos.Contains(uri.Host))
        {
            throw new InvalidOperationException($"URL de atualização/download não confiável bloqueada: {bruta}");
        }
    }

    /// <summary>Interpreta SHA256SUMS.txt (&lt;hash&gt; &lt;arquivo&gt; ou &lt;hash&gt; *&lt;arquivo&gt;).</summary>
    public static Dictionary<string, string> ParsearSha256Sums(string? conteudo)
    {
        var mapa = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        if (string.IsNullOrWhiteSpace(conteudo))
        {
            return mapa;
        }

        foreach (var linha in conteudo.Split(['\r', '\n'], StringSplitOptions.RemoveEmptyEntries))
        {
            var limpa = linha.Trim();
            if (string.IsNullOrEmpty(limpa) || limpa.StartsWith('#'))
            {
                continue;
            }
            var idxEspaco = IndexOfWhitespace(limpa);
            if (idxEspaco <= 0)
            {
                continue;
            }
            var digest = limpa[..idxEspaco].Trim().ToLowerInvariant();
            var nome = limpa[idxEspaco..].Trim().TrimStart('*').Trim();
            var nomeBase = Path.GetFileName(nome);
            if (EhHexSha256Valido(digest) && !string.IsNullOrEmpty(nomeBase))
            {
                mapa[nomeBase] = digest;
            }
        }
        return mapa;
    }

    public static string? ExtrairSha256DoChecksumFile(string? conteudo, string nomeAsset)
    {
        var baseNome = Path.GetFileName((nomeAsset ?? string.Empty).Trim());
        if (string.IsNullOrEmpty(baseNome))
        {
            return null;
        }
        return ParsearSha256Sums(conteudo).GetValueOrDefault(baseNome);
    }

    public static string CalcularSha256Arquivo(string caminho)
    {
        using var stream = File.OpenRead(caminho);
        return Convert.ToHexStringLower(SHA256.HashData(stream));
    }

    public static bool VerificarSha256(string caminho, string? sha256Esperado)
    {
        var esperado = (sha256Esperado ?? string.Empty).Trim().ToLowerInvariant();
        if (esperado.StartsWith("sha256:", StringComparison.Ordinal))
        {
            esperado = esperado["sha256:".Length..].Trim();
        }
        if (!EhHexSha256Valido(esperado) || !File.Exists(caminho))
        {
            return false;
        }

        var atual = CalcularSha256Arquivo(caminho);
        return CryptographicOperations.FixedTimeEquals(
            Encoding.ASCII.GetBytes(atual),
            Encoding.ASCII.GetBytes(esperado));
    }

    public async Task<GithubReleaseInfo?> ObterUltimaReleaseAsync(
        string apiUrl,
        CancellationToken ct = default)
    {
        ValidarUrlGithubHttps(apiUrl);
        using var req = new HttpRequestMessage(HttpMethod.Get, apiUrl);
        req.Headers.TryAddWithoutValidation("Accept", "application/vnd.github+json");
        req.Headers.TryAddWithoutValidation("User-Agent", "ACE-Updater");

        using var resp = await _httpClient.SendAsync(req, ct).ConfigureAwait(false);
        if (resp.StatusCode is HttpStatusCode.Forbidden or HttpStatusCode.TooManyRequests)
        {
            throw new HttpRequestException($"Limite de consultas da API do GitHub atingido (HTTP {(int)resp.StatusCode}).", null, resp.StatusCode);
        }
        if (!resp.IsSuccessStatusCode)
        {
            return null;
        }

        var json = await resp.Content.ReadAsStringAsync(ct).ConfigureAwait(false);
        using var doc = JsonDocument.Parse(json);
        var root = doc.RootElement;
        if (root.ValueKind != JsonValueKind.Object)
        {
            return null;
        }

        if (root.TryGetProperty("draft", out var draftEl) && draftEl.ValueKind == JsonValueKind.True)
        {
            return null;
        }
        if (root.TryGetProperty("prerelease", out var preEl) && preEl.ValueKind == JsonValueKind.True)
        {
            return null;
        }

        var assets = new List<GithubReleaseAsset>();
        if (root.TryGetProperty("assets", out var assetsEl) && assetsEl.ValueKind == JsonValueKind.Array)
        {
            foreach (var asset in assetsEl.EnumerateArray())
            {
                var name = GetString(asset, "name");
                var dlUrl = GetString(asset, "browser_download_url");
                var digest = GetString(asset, "digest");
                if (!string.IsNullOrEmpty(name) && !string.IsNullOrEmpty(dlUrl))
                {
                    assets.Add(new GithubReleaseAsset(name, dlUrl, string.IsNullOrEmpty(digest) ? null : digest));
                }
            }
        }

        return new GithubReleaseInfo(
            TagName: GetString(root, "tag_name"),
            HtmlUrl: GetString(root, "html_url"),
            Body: GetString(root, "body"),
            Assets: assets);
    }

    public Task<string> BaixarTextoSeguroAsync(string url, CancellationToken ct = default)
        => GithubDownloadHelper.BaixarTextoSeguroAsync(_httpClient, url, ct);

    public Task BaixarArquivoSeguroAsync(
        string url,
        string caminhoDestino,
        Action<double, string>? aoProgredir = null,
        CancellationToken ct = default)
        => GithubDownloadHelper.BaixarArquivoSeguroAsync(_httpClient, url, caminhoDestino, aoProgredir, ct);

    public async Task<string?> ResolverSha256AssetAsync(
        GithubReleaseInfo release,
        GithubReleaseAsset asset,
        CancellationToken ct = default)
    {
        if (!string.IsNullOrWhiteSpace(asset.Digest))
        {
            var dig = asset.Digest.Trim();
            if (dig.StartsWith("sha256:", StringComparison.OrdinalIgnoreCase))
            {
                dig = dig["sha256:".Length..].Trim();
            }
            if (EhHexSha256Valido(dig.ToLowerInvariant()))
            {
                return dig.ToLowerInvariant();
            }
        }

        var sumsAsset = release.Assets.FirstOrDefault(a =>
            string.Equals(a.Name, "SHA256SUMS.txt", StringComparison.OrdinalIgnoreCase)
            || string.Equals(a.Name, "SHA256SUMS", StringComparison.OrdinalIgnoreCase));
        if (sumsAsset is null || string.IsNullOrWhiteSpace(sumsAsset.DownloadUrl))
        {
            return null;
        }

        var conteudo = await BaixarTextoSeguroAsync(sumsAsset.DownloadUrl, ct).ConfigureAwait(false);
        return ExtrairSha256DoChecksumFile(conteudo, asset.Name);
    }

    public static void ExtrairZipSeguro(string caminhoZip, string pastaDestino)
        => GithubDownloadHelper.ExtrairZipSeguro(caminhoZip, pastaDestino);

    public void Dispose()
    {
        if (_ownsHttpClient)
        {
            _httpClient.Dispose();
        }
    }

    private static int IndexOfWhitespace(string texto)
    {
        for (var i = 0; i < texto.Length; i++)
        {
            if (char.IsWhiteSpace(texto[i]))
            {
                return i;
            }
        }
        return -1;
    }

    private static bool EhHexSha256Valido(string texto) =>
        texto.Length == 64 && texto.All(c => (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'));

    private static string GetString(JsonElement el, string prop) =>
        el.TryGetProperty(prop, out var v) && v.ValueKind == JsonValueKind.String ? (v.GetString() ?? string.Empty) : string.Empty;
}
