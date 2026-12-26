namespace Ace.Ports;

/// <summary>Download HTTP direto de playlist HLS (AnimeFire, URL *.jpg), sem torrent.</summary>
public interface IDownloaderDiretoPort
{
    /// <summary>Baixa <paramref name="url"/> para <paramref name="destino"/>. Retorna false em erro.</summary>
    Task<bool> BaixarAsync(string url, string destino, CancellationToken ct = default);
}
