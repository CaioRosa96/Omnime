using Ace.Ports;

namespace Ace.Adapters.Integrations;

/// <summary>Baixa playlist HLS direto (AnimeFire, URL *.jpg) em streaming para o caminho de destino.</summary>
public sealed class DownloadDiretoAdapter : IDownloaderDiretoPort, IDisposable
{
    private readonly HttpClient _httpClient;
    private readonly bool _ownsHttpClient;

    public DownloadDiretoAdapter(HttpClient? httpClient = null, TimeSpan? timeout = null)
    {
        _ownsHttpClient = httpClient is null;
        _httpClient = httpClient ?? new HttpClient { Timeout = timeout ?? TimeSpan.FromMinutes(30) };
    }

    public async Task<bool> BaixarAsync(string url, string destino, CancellationToken ct = default)
    {
        if (string.IsNullOrWhiteSpace(url) || string.IsNullOrWhiteSpace(destino))
        {
            return false;
        }
        try
        {
            var dir = Path.GetDirectoryName(destino);
            if (!string.IsNullOrEmpty(dir))
            {
                Directory.CreateDirectory(dir);
            }
            using var resp = await _httpClient.GetAsync(url, HttpCompletionOption.ResponseHeadersRead, ct)
                .ConfigureAwait(false);
            if (!resp.IsSuccessStatusCode)
            {
                return false;
            }
            await using var entrada = await resp.Content.ReadAsStreamAsync(ct).ConfigureAwait(false);
            await using var saida = File.Create(destino);
            await entrada.CopyToAsync(saida, ct).ConfigureAwait(false);
            return true;
        }
        catch
        {
            return false;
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
