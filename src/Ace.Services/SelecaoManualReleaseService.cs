using Ace.Domain;
using Ace.Ports;

namespace Ace.Services;

/// <summary>Representa um release candidato ranqueado para seleção manual na UI.</summary>
public sealed record ReleaseCandidatoPontuado(
    ReleaseCandidate Candidato,
    int Pontuacao,
    bool Recomendado);

/// <summary>Lista releases candidatos no indexador e enfileira manualmente um torrent escolhido pelo usuário.</summary>
public sealed class SelecaoManualReleaseService
{
    private readonly IRepositoryPort _repo;
    private readonly IIndexerPort _indexer;
    private readonly IFileSystemPort _fs;
    private IDownloaderPort _downloader;
    private string _libraryDir;
    private string? _tempDownloadsDir;

    public SelecaoManualReleaseService(
        IRepositoryPort repo,
        IIndexerPort indexer,
        IDownloaderPort downloader,
        IFileSystemPort fileSystem,
        string libraryDir,
        string? tempDownloadsDir = null)
    {
        _repo = repo;
        _indexer = indexer;
        _downloader = downloader;
        _fs = fileSystem;
        _libraryDir = libraryDir;
        _tempDownloadsDir = tempDownloadsDir;
    }

    public void DefinirDownloader(IDownloaderPort downloader) => _downloader = downloader;

    public void DefinirLibraryDir(string novoDir) => _libraryDir = novoDir;

    public void DefinirTempDownloadsDir(string? novoDir) => _tempDownloadsDir = novoDir;

    public async Task<IReadOnlyList<ReleaseCandidatoPontuado>> ListarCandidatosEpisodioAsync(
        string episodeId,
        CancellationToken ct = default)
    {
        var ep = _repo.ObterEpisodio(episodeId);
        var obra = ep is null ? null : _repo.ObterObra(ep.AnilistId);
        if (ep is null || obra is null)
        {
            return [];
        }

        var aliases = SeletorReleasesService.CombinarAliases(obra, _repo.ObterAliases(ep.AnilistId), obra.Profile);
        var seasonNum = ReleaseSanitizacao.ExtrairTemporadaObra(obra.CanonicalTitle, aliases);

        var acumulados = new List<ReleaseCandidate>(
            await _indexer.ObterUltimosLancamentosAsync(75, ct).ConfigureAwait(false));

        var termosEp = SeletorReleasesService.GerarTermosBuscaEpisodio(
            obra.CanonicalTitle, aliases, ep.EpisodeNumber, seasonNum);
        var termosGerais = SeletorReleasesService.GerarTermosBusca(obra.CanonicalTitle, aliases).Take(2);

        foreach (var termo in termosEp.Concat(termosGerais))
        {
            ct.ThrowIfCancellationRequested();
            var encontrados = await _indexer.BuscarPorTermoAsync(termo, 50, ct).ConfigureAwait(false);
            acumulados = SeletorReleasesService.AcumularCandidatosUnicos(acumulados, encontrados);
        }

        var ordenados = acumulados
            .Where(c => !string.IsNullOrWhiteSpace(c.MagnetUrl)
                        && ReleaseParser.CorrespondeAoAnime(c.ParsedTitle, obra.CanonicalTitle, aliases, c.RawTitle)
                        && (c.IsBatch
                            ? SeletorReleasesService.BatchCobreEpisodio(c, ep.EpisodeNumber)
                            : Math.Abs(c.EpisodeNumber - ep.EpisodeNumber) < 0.001))
            .Select(c =>
            {
                var score = ReleaseParser.CalcularPontuacaoPerfil(c, obra.Profile);
                if (c.IsBatch && obra.Profile.PreferirBatch == true && score >= 0)
                {
                    score += 15;
                }
                return (Candidato: c, Score: score);
            })
            .OrderByDescending(x => x.Score)
            .ThenByDescending(x => x.Candidato.HasPtSub)
            .ThenByDescending(x => x.Candidato.HasMultiSub)
            .ThenByDescending(x => x.Candidato.SizeBytes)
            .ToList();

        var resultado = new List<ReleaseCandidatoPontuado>(ordenados.Count);
        var marcouRecomendado = false;
        foreach (var (cand, score) in ordenados)
        {
            var rec = !marcouRecomendado && score >= 0;
            if (rec)
            {
                marcouRecomendado = true;
            }
            resultado.Add(new ReleaseCandidatoPontuado(cand, score, rec));
        }

        return resultado;
    }

    public async Task<TrackedEpisode?> EnfileirarCandidatoManualAsync(
        string episodeId,
        ReleaseCandidate candidato,
        CancellationToken ct = default)
    {
        var ep = _repo.ObterEpisodio(episodeId);
        var obra = ep is null ? null : _repo.ObterObra(ep.AnilistId);
        if (ep is null || obra is null || string.IsNullOrWhiteSpace(candidato.MagnetUrl))
        {
            return null;
        }

        var caminhoTemp = CaminhosPipeline.ObterPastaTempDownloads(_libraryDir, obra.CanonicalTitle, _tempDownloadsDir);
        _fs.GarantirDiretorio(caminhoTemp);

        var infoHash = await _downloader.AdicionarTorrentAsync(candidato.MagnetUrl, caminhoTemp, null, ct)
            .ConfigureAwait(false);
        if (string.IsNullOrWhiteSpace(infoHash))
        {
            throw new InvalidOperationException(
                "O qBittorrent não aceitou o torrent selecionado. Verifique se o serviço está online.");
        }

        var atualizado = ep with
        {
            Status = EpisodeStatus.Baixando,
            TorrentHash = infoHash,
            RetryCount = 0,
            ErrorMessage = null,
        };
        _repo.SalvarEpisodio(atualizado);

        if (candidato.IsBatch)
        {
            PropagarBatchManual(obra.AnilistId, ep.EpisodeId, infoHash, candidato);
            await CoordenadorBatchesService.SincronizarPrioridadesSeletivasAsync(
                _repo, _downloader, obra.AnilistId, infoHash, ct).ConfigureAwait(false);
        }

        return atualizado;
    }

    private void PropagarBatchManual(
        int anilistId,
        string epPrincipalId,
        string infoHash,
        ReleaseCandidate candidato)
    {
        var agora = DateTimeOffset.UtcNow;
        foreach (var outro in _repo.ListarEpisodios(anilistId))
        {
            if (outro.EpisodeId == epPrincipalId || outro.IsWatched)
            {
                continue;
            }
            if (outro.Status is not (EpisodeStatus.NaJanelaDeBusca or EpisodeStatus.AtrasadoOuErro))
            {
                continue;
            }
            if (!Formatadores.EpisodioLiberadoParaBusca(outro.AiringAtUtc, agora))
            {
                continue;
            }
            if (!SeletorReleasesService.BatchCobreEpisodio(candidato, outro.EpisodeNumber))
            {
                continue;
            }

            _repo.SalvarEpisodio(outro with
            {
                Status = EpisodeStatus.Baixando,
                TorrentHash = infoHash,
                RetryCount = 0,
                ErrorMessage = null,
            });
        }
    }
}
