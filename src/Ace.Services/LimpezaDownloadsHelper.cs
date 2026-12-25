using Ace.Domain;
using Ace.Ports;

namespace Ace.Services;

/// <summary>Utilitários de exclusão segura de torrents e arquivos temporários respeitando Batches.</summary>
public static class LimpezaDownloadsHelper
{
    public static bool TorrentCompartilhadoPorEpisodioAtivo(
        IRepositoryPort repo,
        string? torrentHash,
        string libraryDir,
        string? tempDownloadsDir = null,
        IReadOnlySet<string>? ignorarEpisodeIds = null,
        int? ignorarAnilistId = null)
    {
        var hashNorm = (torrentHash ?? string.Empty).Trim().ToLowerInvariant();
        if (string.IsNullOrEmpty(hashNorm))
        {
            return false;
        }

        foreach (var outro in repo.ListarEpisodios())
        {
            if (ignorarEpisodeIds is not null && ignorarEpisodeIds.Contains(outro.EpisodeId))
            {
                continue;
            }
            if (ignorarAnilistId.HasValue && outro.AnilistId == ignorarAnilistId.Value)
            {
                continue;
            }
            var outroHash = (outro.TorrentHash ?? string.Empty).Trim().ToLowerInvariant();
            if (outroHash != hashNorm)
            {
                continue;
            }
            if (EpisodioAtivoNoTemp(outro, libraryDir, tempDownloadsDir))
            {
                return true;
            }
        }
        return false;
    }

    public static bool RawCompartilhadoPorEpisodioAtivo(
        IRepositoryPort repo,
        string? rawFilePath,
        string libraryDir,
        string? tempDownloadsDir = null,
        IReadOnlySet<string>? ignorarEpisodeIds = null,
        int? ignorarAnilistId = null)
    {
        if (string.IsNullOrWhiteSpace(rawFilePath))
        {
            return false;
        }

        var rawNorm = Path.GetFullPath(rawFilePath);
        foreach (var outro in repo.ListarEpisodios())
        {
            if (ignorarEpisodeIds is not null && ignorarEpisodeIds.Contains(outro.EpisodeId))
            {
                continue;
            }
            if (ignorarAnilistId.HasValue && outro.AnilistId == ignorarAnilistId.Value)
            {
                continue;
            }
            if (string.IsNullOrWhiteSpace(outro.RawFilePath))
            {
                continue;
            }
            if (!string.Equals(Path.GetFullPath(outro.RawFilePath), rawNorm, StringComparison.OrdinalIgnoreCase))
            {
                continue;
            }
            if (EpisodioAtivoNoTemp(outro, libraryDir, tempDownloadsDir))
            {
                return true;
            }
        }
        return false;
    }

    public static void LimparPastasVaziasTemp(
        IFileSystemPort fs,
        string? caminhoInicial,
        IReadOnlyList<string> raizesTemp)
    {
        if (string.IsNullOrWhiteSpace(caminhoInicial) || raizesTemp.Count == 0)
        {
            return;
        }
        var raizesNorm = raizesTemp
            .Select(r => Path.GetFullPath(r).TrimEnd(Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar))
            .ToHashSet(StringComparer.OrdinalIgnoreCase);

        var atual = Path.GetFullPath(caminhoInicial).TrimEnd(Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar);
        while (!string.IsNullOrEmpty(atual))
        {
            if (raizesNorm.Contains(atual) || !raizesTemp.Any(r => CaminhosPipeline.EstaDentroDe(atual, r)))
            {
                break;
            }
            if (!fs.DiretorioExiste(atual) || !fs.DiretorioEstaVazio(atual))
            {
                break;
            }
            fs.RemoverDiretorio(atual);
            var pai = Path.GetDirectoryName(atual);
            if (string.IsNullOrEmpty(pai) || string.Equals(pai, atual, StringComparison.OrdinalIgnoreCase))
            {
                break;
            }
            atual = pai;
        }
    }

    public static async Task<(bool LimpezaLiberada, bool BloqueadoPorCompartilhamento)>
        RemoverTorrentETempSeExclusivoAsync(
            IRepositoryPort repo,
            IDownloaderPort? downloader,
            IFileSystemPort fs,
            string? torrentHash,
            string? rawFilePath,
            string libraryDir,
            string? tempDownloadsDir = null,
            IReadOnlySet<string>? ignorarEpisodeIds = null,
            int? ignorarAnilistId = null,
            bool downloaderJaAcionado = false,
            CancellationToken ct = default)
    {
        var compartHash = TorrentCompartilhadoPorEpisodioAtivo(
            repo, torrentHash, libraryDir, tempDownloadsDir, ignorarEpisodeIds, ignorarAnilistId);
        var compartRaw = RawCompartilhadoPorEpisodioAtivo(
            repo, rawFilePath, libraryDir, tempDownloadsDir, ignorarEpisodeIds, ignorarAnilistId);
        if (compartHash || compartRaw)
        {
            return (false, true);
        }

        var hashLimpo = (torrentHash ?? string.Empty).Trim();
        if (!downloaderJaAcionado && !string.IsNullOrEmpty(hashLimpo) && downloader is not null)
        {
            try
            {
                await downloader.RemoverTorrentAsync(hashLimpo, apagarDados: true, ct).ConfigureAwait(false);
            }
            catch
            {
                // Falha no cliente torrent não impede limpeza segura do temporário local.
            }
        }

        if (!string.IsNullOrWhiteSpace(rawFilePath)
            && fs.ArquivoExiste(rawFilePath)
            && CaminhosPipeline.EstaEmPastaTempDownloads(rawFilePath, libraryDir, tempDownloadsDir))
        {
            try
            {
                fs.RemoverArquivo(rawFilePath);
                LimparPastasVaziasTemp(
                    fs,
                    Path.GetDirectoryName(rawFilePath),
                    CaminhosPipeline.ListarRaizesTempDownloads(libraryDir, tempDownloadsDir));
            }
            catch
            {
                return (false, false);
            }
        }

        return (true, false);
    }

    private static bool EpisodioAtivoNoTemp(
        TrackedEpisode ep,
        string libraryDir,
        string? tempDownloadsDir)
    {
        if (!ep.IsWatched)
        {
            return true;
        }
        return !string.IsNullOrWhiteSpace(ep.ProcessedFilePath)
            && CaminhosPipeline.EstaEmPastaTempDownloads(ep.ProcessedFilePath, libraryDir, tempDownloadsDir);
    }
}
