using System.IO.Compression;

namespace Ace.Adapters.Integrations;

/// <summary>Operações seguras de download streaming HTTPS GitHub e extração ZIP anti-Zip-Slip.</summary>
public static class GithubDownloadHelper
{
    public static async Task<string> BaixarTextoSeguroAsync(
        HttpClient httpClient,
        string url,
        CancellationToken ct = default)
    {
        GithubReleaseAdapter.ValidarUrlGithubHttps(url);
        using var req = new HttpRequestMessage(HttpMethod.Get, url);
        req.Headers.TryAddWithoutValidation("User-Agent", "ACE-Updater");

        using var resp = await httpClient.SendAsync(req, ct).ConfigureAwait(false);
        resp.EnsureSuccessStatusCode();
        ValidarDestinoPosRedirect(resp);
        return await resp.Content.ReadAsStringAsync(ct).ConfigureAwait(false);
    }

    public static async Task BaixarArquivoSeguroAsync(
        HttpClient httpClient,
        string url,
        string caminhoDestino,
        Action<double, string>? aoProgredir = null,
        CancellationToken ct = default)
    {
        GithubReleaseAdapter.ValidarUrlGithubHttps(url);
        var destinoAbs = Path.GetFullPath(caminhoDestino);
        var pastaPai = Path.GetDirectoryName(destinoAbs);
        if (!string.IsNullOrEmpty(pastaPai))
        {
            Directory.CreateDirectory(pastaPai);
        }

        var caminhoParcial = $"{destinoAbs}.part";
        using var req = new HttpRequestMessage(HttpMethod.Get, url);
        req.Headers.TryAddWithoutValidation("User-Agent", "ACE-Updater");

        using var resp = await httpClient.SendAsync(req, HttpCompletionOption.ResponseHeadersRead, ct).ConfigureAwait(false);
        resp.EnsureSuccessStatusCode();
        ValidarDestinoPosRedirect(resp);

        var totalBytes = resp.Content.Headers.ContentLength ?? -1L;
        await using (var origem = await resp.Content.ReadAsStreamAsync(ct).ConfigureAwait(false))
        await using (var destino = new FileStream(caminhoParcial, FileMode.Create, FileAccess.Write, FileShare.None, 65536, useAsync: true))
        {
            var buffer = new byte[65536];
            long lidos = 0;
            int n;
            while ((n = await origem.ReadAsync(buffer, ct).ConfigureAwait(false)) > 0)
            {
                await destino.WriteAsync(buffer.AsMemory(0, n), ct).ConfigureAwait(false);
                lidos += n;
                if (aoProgredir is not null && totalBytes > 0)
                {
                    var frac = Math.Clamp((double)lidos / totalBytes, 0.0, 1.0);
                    aoProgredir(frac, $"Baixando pacote ({Math.Round(frac * 100)}%)...");
                }
            }
        }

        File.Move(caminhoParcial, destinoAbs, overwrite: true);
    }

    public static void ExtrairZipSeguro(string caminhoZip, string pastaDestino)
    {
        var raiz = Path.GetFullPath(pastaDestino);
        Directory.CreateDirectory(raiz);
        var prefixoRaiz = raiz.EndsWith(Path.DirectorySeparatorChar)
            ? raiz
            : raiz + Path.DirectorySeparatorChar;

        using var archive = ZipFile.OpenRead(caminhoZip);
        foreach (var entry in archive.Entries)
        {
            var caminhoRelativo = entry.FullName.Replace('/', Path.DirectorySeparatorChar);
            var destino = Path.GetFullPath(Path.Combine(raiz, caminhoRelativo));
            if (!destino.StartsWith(prefixoRaiz, StringComparison.OrdinalIgnoreCase)
                && !string.Equals(destino, raiz, StringComparison.OrdinalIgnoreCase))
            {
                throw new InvalidOperationException($"Entrada ZIP insegura bloqueada (Zip-Slip): {entry.FullName}");
            }

            if (string.IsNullOrEmpty(entry.Name))
            {
                Directory.CreateDirectory(destino);
                continue;
            }

            var pai = Path.GetDirectoryName(destino);
            if (!string.IsNullOrEmpty(pai))
            {
                Directory.CreateDirectory(pai);
            }
            entry.ExtractToFile(destino, overwrite: true);
        }
    }

    private static void ValidarDestinoPosRedirect(HttpResponseMessage resp)
    {
        var uriFinal = resp.RequestMessage?.RequestUri?.ToString();
        if (!string.IsNullOrWhiteSpace(uriFinal))
        {
            GithubReleaseAdapter.ValidarUrlGithubHttps(uriFinal);
        }
    }
}
