using Ace.Domain;
using Ace.Ports;

namespace Ace.Services;

/// <summary>Centraliza reuso de hashes compartilhados, enfileiramento de batch e prioridades seletivas.</summary>
public static class CoordenadorBatchesService
{
    private static readonly HashSet<EpisodeStatus> StatusAtivosPrioridade =
    [
        EpisodeStatus.NaJanelaDeBusca,
        EpisodeStatus.Baixando,
        EpisodeStatus.TraduzindoLegenda,
        EpisodeStatus.ProntoParaAssistir,
        EpisodeStatus.EmAndamento,
    ];

    public static int? ObterTemporadaObra(IRepositoryPort repo, TrackedMedia? obra)
    {
        if (obra is null)
        {
            return null;
        }
        var aliases = SeletorReleasesService.CombinarAliases(obra, repo.ObterAliases(obra.AnilistId), obra.Profile);
        return ReleaseSanitizacao.ExtrairTemporadaObra(obra.CanonicalTitle, aliases);
    }

    public static async Task SincronizarPrioridadesSeletivasAsync(
        IRepositoryPort repo,
        IDownloaderPort downloader,
        int anilistId,
        string torrentHash,
        CancellationToken ct = default)
    {
        var obra = repo.ObterObra(anilistId);
        if (obra is null || string.IsNullOrWhiteSpace(torrentHash))
        {
            return;
        }
        var profile = obra.Profile;
        if (profile.ModoDownload is not (ModoDownload.OnDemand or ModoDownload.Faixa))
        {
            return;
        }

        var arquivos = await downloader.ListarArquivosTorrentAsync(torrentHash, ct).ConfigureAwait(false);
        if (arquivos.Count < 2)
        {
            return;
        }

        var seasonNum = ObterTemporadaObra(repo, obra);
        var mapaEps = BatchFileResolver.MapearEpisodiosDoBatch(arquivos, seasonNum, profile.RecapPolicy);
        if (mapaEps.Count < 2)
        {
            return;
        }

        var epsObra = repo.ListarEpisodios(anilistId);
        HashSet<double> numsAtivos;
        if (profile.ModoDownload == ModoDownload.OnDemand)
        {
            numsAtivos = epsObra
                .Where(e => !e.IsWatched && StatusAtivosPrioridade.Contains(e.Status))
                .Select(e => e.EpisodeNumber)
                .ToHashSet();
        }
        else
        {
            var ini = (double)Math.Max(1, profile.FaixaInicio);
            var fim = profile.FaixaFim.HasValue ? (double)profile.FaixaFim.Value : double.PositiveInfinity;
            numsAtivos = epsObra
                .Where(e => !e.IsWatched
                    && StatusAtivosPrioridade.Contains(e.Status)
                    && e.EpisodeNumber >= ini - 0.001
                    && e.EpisodeNumber <= fim + 0.001)
                .Select(e => e.EpisodeNumber)
                .ToHashSet();
        }

        var idsAtivos = mapaEps
            .Where(kv => numsAtivos.Any(n => Math.Abs(n - kv.Key) < 0.001))
            .Select(kv => kv.Value.Index)
            .Distinct()
            .Order()
            .ToArray();

        var setAtivos = idsAtivos.ToHashSet();
        var idsInativos = arquivos
            .Where(f => !setAtivos.Contains(f.Index) && f.Progress < 1.0)
            .Select(f => f.Index)
            .Distinct()
            .Order()
            .ToArray();

        if (idsAtivos.Length > 0)
        {
            await downloader.DefinirPrioridadeArquivosAsync(torrentHash, idsAtivos, 1, ct).ConfigureAwait(false);
        }
        if (idsInativos.Length > 0)
        {
            await downloader.DefinirPrioridadeArquivosAsync(torrentHash, idsInativos, 0, ct).ConfigureAwait(false);
        }
    }

    public static async Task<string?> EncontrarBatchExistenteObraAsync(
        IRepositoryPort repo,
        IDownloaderPort downloader,
        int anilistId,
        double episodeNumber,
        CancellationToken ct = default)
    {
        var obra = repo.ObterObra(anilistId);
        if (obra is null)
        {
            return null;
        }

        var epsObra = repo.ListarEpisodios(anilistId);
        var contagem = epsObra
            .Where(e => !string.IsNullOrWhiteSpace(e.TorrentHash))
            .GroupBy(e => e.TorrentHash!.Trim().ToLowerInvariant(), StringComparer.Ordinal)
            .OrderByDescending(g => g.Count())
            .Select(g => (Hash: g.Key, Qtd: g.Count()))
            .ToList();

        if (contagem.Count == 0)
        {
            return null;
        }

        var seasonNum = ObterTemporadaObra(repo, obra);
        foreach (var (th, qtd) in contagem)
        {
            var st = await downloader.ObterStatusTorrentAsync(th, ct).ConfigureAwait(false);
            if (st is null)
            {
                continue;
            }
            var arquivos = await downloader.ListarArquivosTorrentAsync(th, ct).ConfigureAwait(false);
            if (arquivos.Count >= 2)
            {
                var entry = BatchFileResolver.ResolverArquivoEpisodio(
                    arquivos, episodeNumber, seasonNum, obra.Profile.RecapPolicy);
                if (entry is not null)
                {
                    return th;
                }
            }
            else if (qtd >= 2 && arquivos.Count == 0)
            {
                return th;
            }
        }
        return null;
    }

    public static async Task<List<TrackedEpisode>> VincularNovosOnDemandAoBatchAsync(
        IRepositoryPort repo,
        IDownloaderPort downloader,
        int anilistId,
        IReadOnlyList<TrackedEpisode> novos,
        CancellationToken ct = default)
    {
        if (novos.Count == 0)
        {
            return [];
        }

        var resultado = new List<TrackedEpisode>(novos.Count);
        var hashesSincronizar = new HashSet<string>(StringComparer.OrdinalIgnoreCase);

        foreach (var ep in novos)
        {
            var batchHash = await EncontrarBatchExistenteObraAsync(repo, downloader, anilistId, ep.EpisodeNumber, ct)
                .ConfigureAwait(false);
            if (!string.IsNullOrEmpty(batchHash))
            {
                var vinculado = ep with
                {
                    Status = EpisodeStatus.Baixando,
                    TorrentHash = batchHash,
                    RetryCount = 0,
                    ErrorMessage = null,
                };
                repo.SalvarEpisodio(vinculado);
                resultado.Add(vinculado);
                hashesSincronizar.Add(batchHash);
            }
            else
            {
                resultado.Add(ep);
            }
        }

        foreach (var th in hashesSincronizar)
        {
            await SincronizarPrioridadesSeletivasAsync(repo, downloader, anilistId, th, ct).ConfigureAwait(false);
        }
        return resultado;
    }

    public static async Task<(List<TrackedEpisode> Vinculados, List<TrackedEpisode> Restantes)>
        TentarEnfileirarBatchParaObraAsync(
            IRepositoryPort repo,
            IDownloaderPort downloader,
            IFileSystemPort fileSystem,
            string libraryDir,
            TrackedMedia obra,
            IReadOnlyList<TrackedEpisode> episodiosPendentes,
            IReadOnlyList<ReleaseCandidate> lancamentosRss,
            Func<string, CancellationToken, Task<IReadOnlyList<ReleaseCandidate>>> buscarTermoCacheadoAsync,
            string? tempDownloadsDir = null,
            CancellationToken ct = default)
    {
        if (episodiosPendentes.Count == 0)
        {
            return ([], []);
        }

        var profile = obra.Profile;
        var prefereBatch = SearchProfile.ResolverPreferirBatch(profile.ModoDownload, profile.PreferirBatch);
        var deveBuscarBatch = prefereBatch && (
            episodiosPendentes.Count >= 2
            || (profile.ModoDownload is ModoDownload.Padrao or ModoDownload.Faixa && profile.PreferirBatch == true));

        if (!deveBuscarBatch)
        {
            return ([], [.. episodiosPendentes]);
        }

        var aliases = SeletorReleasesService.CombinarAliases(obra, repo.ObterAliases(obra.AnilistId), profile);
        var alvosNums = episodiosPendentes.Select(e => e.EpisodeNumber).ToArray();
        var acumulados = new List<ReleaseCandidate>(lancamentosRss);
        var (melhorBatch, _) = SeletorReleasesService.RanquearMelhorBatch(
            acumulados, obra.CanonicalTitle, aliases, profile, alvosNums);

        if (!SeletorReleasesService.EhReleaseIdeal(melhorBatch, profile))
        {
            foreach (var termo in SeletorReleasesService.GerarTermosBusca(obra.CanonicalTitle, aliases))
            {
                var encontrados = await buscarTermoCacheadoAsync(termo, ct).ConfigureAwait(false);
                acumulados = SeletorReleasesService.AcumularCandidatosUnicos(acumulados, encontrados);
                (melhorBatch, _) = SeletorReleasesService.RanquearMelhorBatch(
                    acumulados, obra.CanonicalTitle, aliases, profile, alvosNums);
                if (SeletorReleasesService.EhReleaseIdeal(melhorBatch, profile))
                {
                    break;
                }
            }
        }

        if (melhorBatch is null || string.IsNullOrEmpty(melhorBatch.MagnetUrl))
        {
            return ([], [.. episodiosPendentes]);
        }

        var pastaTemp = CaminhosPipeline.ObterPastaTempDownloads(libraryDir, obra.CanonicalTitle, tempDownloadsDir);
        fileSystem.GarantirDiretorio(pastaTemp);
        var infoHash = await downloader.AdicionarTorrentAsync(melhorBatch.MagnetUrl, pastaTemp, null, ct)
            .ConfigureAwait(false);
        if (string.IsNullOrEmpty(infoHash))
        {
            return ([], [.. episodiosPendentes]);
        }

        var vinculados = new List<TrackedEpisode>();
        var restantes = new List<TrackedEpisode>();
        foreach (var ep in episodiosPendentes)
        {
            if (SeletorReleasesService.BatchCobreEpisodio(melhorBatch, ep.EpisodeNumber))
            {
                var epDl = ep with
                {
                    Status = EpisodeStatus.Baixando,
                    TorrentHash = infoHash,
                    RetryCount = 0,
                    ErrorMessage = null,
                };
                repo.SalvarEpisodio(epDl);
                vinculados.Add(epDl);
            }
            else
            {
                restantes.Add(ep);
            }
        }

        if (vinculados.Count > 0)
        {
            await SincronizarPrioridadesSeletivasAsync(repo, downloader, obra.AnilistId, infoHash, ct)
                .ConfigureAwait(false);
        }
        return (vinculados, restantes);
    }
}
