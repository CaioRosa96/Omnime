using Ace.Ports;

namespace Ace.Adapters.Persistence;

/// <summary>Armazena miniaturas/capas de animes em disco de forma atômica e thread-safe.</summary>
public sealed class LocalCoverCacheAdapter : ICoverCachePort
{
    public string CapasDir { get; }

    public LocalCoverCacheAdapter(string? capasDir = null)
    {
        CapasDir = capasDir ?? AcePaths.ObterCapasDirPadrao();
    }

    public string? ObterCaminhoCapa(int anilistId)
    {
        var destino = Path.Combine(CapasDir, $"{anilistId}.jpg");
        return File.Exists(destino) ? destino : null;
    }

    public string? ArmazenarCapa(int anilistId, byte[] conteudoBytes)
    {
        if (conteudoBytes is null || conteudoBytes.Length == 0)
        {
            return null;
        }

        Directory.CreateDirectory(CapasDir);
        var destino = Path.Combine(CapasDir, $"{anilistId}.jpg");
        if (File.Exists(destino))
        {
            return destino;
        }

        var tmp = $"{destino}.{Guid.NewGuid():N}.tmp";
        try
        {
            File.WriteAllBytes(tmp, conteudoBytes);
            File.Move(tmp, destino, overwrite: true);
            return destino;
        }
        catch
        {
            if (File.Exists(tmp))
            {
                try
                {
                    File.Delete(tmp);
                }
                catch
                {
                    // Ignora falha ao limpar temporário.
                }
            }
            return null;
        }
    }
}
