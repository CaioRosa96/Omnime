using Ace.Domain;
using Ace.Ports;

namespace Ace.Services;

/// <summary>Coordena transições de estado entre janela RSS, downloader e pós-processador de legendas.</summary>
public sealed class PipelineEpisodiosService
{
    private readonly IRepositoryPort _repo;
    private readonly IIndexerPort _indexer;
    private readonly IFileSystemPort _fs;
    private readonly ProcessadorLegendasService _processadorLegendas;
    private readonly RetradutorLegendasService _retradutor;
    private readonly AuditoriaBibliotecaService _auditoria;
    private readonly Func<CancellationToken, Task<bool>>? _assegurarDownloaderOnlineAsync;
    private readonly IDownloaderDiretoPort? _downloaderDireto;
    private IDownloaderPort _downloader;
    private IPostProcessorPort _postProcessor;
    private string _libraryDir;
    private string? _tempDownloadsDir;

    public PipelineEpisodiosService(
        IRepositoryPort repo,
        IIndexerPort indexer,
        IDownloaderPort downloader,
        IPostProcessorPort postProcessor,
        IFileSystemPort fileSystem,
        string libraryDir,
        int maxBuscaRetries = 10,
        string? tempDownloadsDir = null,
        Func<CancellationToken, Task<bool>>? assegurarDownloaderOnlineAsync = null,
        IDownloaderDiretoPort? downloaderDireto = null)
    {
        if (string.IsNullOrWhiteSpace(libraryDir))
        {
            throw new ArgumentException("libraryDir é obrigatório para PipelineEpisodiosService.", nameof(libraryDir));
        }

        _repo = repo;
        _indexer = indexer;
        _downloader = downloader;
        _postProcessor = postProcessor;
        _fs = fileSystem;
        _libraryDir = libraryDir.Trim();
        _tempDownloadsDir = tempDownloadsDir;
        _assegurarDownloaderOnlineAsync = assegurarDownloaderOnlineAsync;
        _downloaderDireto = downloaderDireto;

        _processadorLegendas = new ProcessadorLegendasService(
            _repo, _postProcessor, _fs, _libraryDir, maxBuscaRetries);
        _retradutor = new RetradutorLegendasService(
            _repo,
            _downloader,
            _fs,
            _libraryDir,
            (ep, raw, skip, pres, ct) => _processadorLegendas.ExecutarAsync(ep, raw, skip, pres, ct),
            _processadorLegendas.MarcarErroFatal);
        _auditoria = new AuditoriaBibliotecaService(_repo, _downloader, _fs);
    }

    public void DefinirLibraryDir(string novoDir)
    {
        if (string.IsNullOrWhiteSpace(novoDir))
        {
            throw new ArgumentException("libraryDir não pode ser vazio.", nameof(novoDir));
        }
        _libraryDir = novoDir.Trim();
        _processadorLegendas.DefinirLibraryDir(_libraryDir);
        _retradutor.DefinirLibraryDir(_libraryDir);
    }

    public void DefinirTempDownloadsDir(string? novoDir) => _tempDownloadsDir = novoDir;

    public void DefinirDownloader(IDownloaderPort downloader)
    {
        _downloader = downloader;
        _retradutor.DefinirDownloader(downloader);
        _auditoria.DefinirDownloader(downloader);
    }

    public void DefinirPostProcessor(IPostProcessorPort postProcessor)
    {
        _postProcessor = postProcessor;
        _processadorLegendas.DefinirPostProcessor(postProcessor);
    }

    public async Task<double> ObterProgressoDownloadAsync(TrackedEpisode ep, CancellationToken ct = default)
    {
        if (ep.Status != EpisodeStatus.Baixando || string.IsNullOrWhiteSpace(ep.TorrentHash))
        {
            return 0.0;
        }
        try
        {
            var st = await _downloader.ObterStatusTorrentAsync(ep.TorrentHash, ct).ConfigureAwait(false);
            return st is null ? 0.0 : Math.Clamp(st.Progress, 0.0, 1.0);
        }
        catch
        {
            return 0.0;
        }
    }

    public async Task<Dictionary<string, double>> ObterProgressosDownloadAsync(
        IReadOnlyList<TrackedEpisode> episodios,
        CancellationToken ct = default)
    {
        var baixando = episodios
            .Where(e => e.Status == EpisodeStatus.Baixando && !string.IsNullOrWhiteSpace(e.TorrentHash))
            .ToList();
        if (baixando.Count == 0)
        {
            return [];
        }

        try
        {
            var hashes = baixando.Select(e => e.TorrentHash!).Distinct(StringComparer.OrdinalIgnoreCase);
            var mapa = await _downloader.ObterStatusTorrentsEmLoteAsync(hashes, ct).ConfigureAwait(false);
            var resultado = new Dictionary<string, double>(StringComparer.Ordinal);
            foreach (var ep in baixando)
            {
                var key = ep.TorrentHash!.Trim().ToLowerInvariant();
                resultado[ep.EpisodeId] = mapa.TryGetValue(key, out var info)
                    ? Math.Clamp(info.Progress, 0.0, 1.0)
                    : 0.0;
            }
            return resultado;
        }
        catch
        {
            var fallback = new Dictionary<string, double>(StringComparer.Ordinal);
            foreach (var ep in baixando)
            {
                fallback[ep.EpisodeId] = await ObterProgressoDownloadAsync(ep, ct).ConfigureAwait(false);
            }
            return fallback;
        }
    }

    public TrackedEpisode ResetarErroEpisodio(TrackedEpisode ep, DateTimeOffset? agoraUtc = null)
    {
        var refUtc = (agoraUtc ?? DateTimeOffset.UtcNow).ToUniversalTime();
        var novoStatus = ep.Status is EpisodeStatus.AguardandoExibicao
            or EpisodeStatus.NaJanelaDeBusca
            or EpisodeStatus.AtrasadoOuErro
            ? (Formatadores.EpisodioLiberadoParaBusca(ep.AiringAtUtc, refUtc)
                ? EpisodeStatus.NaJanelaDeBusca
                : EpisodeStatus.AguardandoExibicao)
            : ep.Status;

        var resetado = ep with
        {
            Status = novoStatus,
            RetryCount = 0,
            ErrorMessage = null,
        };
        _repo.SalvarEpisodio(resetado);
        return resetado;
    }

    public List<TrackedEpisode> PromoverEpisodiosExibidos(DateTimeOffset? agoraUtc = null)
    {
        var refUtc = (agoraUtc ?? DateTimeOffset.UtcNow).ToUniversalTime();
        var promovidos = new List<TrackedEpisode>();
        var aguardando = _repo.ListarEpisodios(status: EpisodeStatus.AguardandoExibicao)
            .OrderBy(e => e.AnilistId)
            .ThenBy(e => e.EpisodeNumber)
            .ToList();

        var estadoOnDemand = new Dictionary<int, (bool EhOd, int Ativos, int Janela)>();
        foreach (var ep in aguardando)
        {
            if (!Formatadores.EpisodioLiberadoParaBusca(ep.AiringAtUtc, refUtc))
            {
                continue;
            }

            var aid = ep.AnilistId;
            if (!estadoOnDemand.TryGetValue(aid, out var stOd))
            {
                var obra = _repo.ObterObra(aid);
                var profile = obra?.Profile;
                if (profile is not null && GerenciadorOnDemandService.EhModoOnDemand(profile))
                {
                    var ativos = GerenciadorOnDemandService.ContarAtivos(_repo.ListarEpisodios(aid));
                    var janela = Math.Max(1, profile.OnDemandJanela);
                    stOd = (true, ativos, janela);
                }
                else
                {
                    stOd = (false, 0, 0);
                }
                estadoOnDemand[aid] = stOd;
            }

            if (stOd.EhOd)
            {
                if (stOd.Ativos >= stOd.Janela)
                {
                    continue;
                }
                estadoOnDemand[aid] = (true, stOd.Ativos + 1, stOd.Janela);
            }

            var atualizado = ep.ComStatus(EpisodeStatus.NaJanelaDeBusca, errorMessage: null);
            _repo.SalvarEpisodio(atualizado);
            promovidos.Add(atualizado);
        }
        return promovidos;
    }

    public async Task<TrackedEpisode> BuscarEEnfileirarEpisodioAsync(
        TrackedEpisode ep,
        IReadOnlyList<ReleaseCandidate>? lancamentosCache = null,
        DateTimeOffset? agoraUtc = null,
        bool forcarFuturo = false,
        Dictionary<string, IReadOnlyList<ReleaseCandidate>>? cacheBuscaCiclo = null,
        CancellationToken ct = default)
    {
        var refUtc = (agoraUtc ?? DateTimeOffset.UtcNow).ToUniversalTime();
        var liberado = Formatadores.EpisodioLiberadoParaBusca(ep.AiringAtUtc, refUtc);
        if (!forcarFuturo && !liberado)
        {
            return RebaixarParaAguardando(ep);
        }

        var obra = _repo.ObterObra(ep.AnilistId);
        if (obra is null)
        {
            return ep;
        }

        var batchExistente = await CoordenadorBatchesService.EncontrarBatchExistenteObraAsync(
            _repo, _downloader, ep.AnilistId, ep.EpisodeNumber, ct).ConfigureAwait(false);
        if (!string.IsNullOrEmpty(batchExistente))
        {
            var epReuso = ep with
            {
                Status = EpisodeStatus.Baixando,
                TorrentHash = batchExistente,
                RetryCount = 0,
                ErrorMessage = null,
            };
            _repo.SalvarEpisodio(epReuso);
            await CoordenadorBatchesService.SincronizarPrioridadesSeletivasAsync(
                _repo, _downloader, ep.AnilistId, batchExistente, ct).ConfigureAwait(false);
            return epReuso;
        }

        var canonical = obra.CanonicalTitle;
        var profile = obra.Profile;
        var aliases = SeletorReleasesService.CombinarAliases(obra, _repo.ObterAliases(ep.AnilistId), profile);
        var seasonNum = ReleaseSanitizacao.ExtrairTemporadaObra(canonical, aliases);
        var buscarTermoAsync = CriarBuscadorCacheado(cacheBuscaCiclo);

        var acumulados = new List<ReleaseCandidate>(lancamentosCache ?? []);
        if (profile.PreferirDublado)
        {
            var dublados = await _indexer.BuscarDubladoAsync(canonical, 50, ct, ep.EpisodeNumber).ConfigureAwait(false);
            acumulados = SeletorReleasesService.AcumularCandidatosUnicos(acumulados, dublados);
        }
        var (candidato, _) = SeletorReleasesService.RanquearMelhorRelease(
            acumulados, canonical, aliases, ep.EpisodeNumber, profile);

        if (!SeletorReleasesService.EhReleaseIdeal(candidato, profile))
        {
            var termosGerais = SeletorReleasesService.GerarTermosBusca(canonical, aliases);
            var termosEp = SeletorReleasesService.GerarTermosBuscaEpisodio(canonical, aliases, ep.EpisodeNumber, seasonNum);
            foreach (var termo in termosGerais.Concat(termosEp))
            {
                var encontrados = await buscarTermoAsync(termo, ct).ConfigureAwait(false);
                acumulados = SeletorReleasesService.AcumularCandidatosUnicos(acumulados, encontrados);
                (candidato, _) = SeletorReleasesService.RanquearMelhorRelease(
                    acumulados, canonical, aliases, ep.EpisodeNumber, profile);
                if (SeletorReleasesService.EhReleaseIdeal(candidato, profile))
                {
                    break;
                }
            }
        }

        if (candidato is null || string.IsNullOrEmpty(candidato.MagnetUrl))
        {
            return _processadorLegendas.RegistrarTentativaOuErro(
                ep, EpisodeStatus.NaJanelaDeBusca, "Nenhum release compatível encontrado até o momento.");
        }

        if (candidato.Fonte is FonteRelease.AnimeFire && _downloaderDireto is not null
            && candidato.MagnetUrl.StartsWith("http", StringComparison.OrdinalIgnoreCase))
        {
            var pastaDireta = CaminhosPipeline.ObterPastaTempDownloads(_libraryDir, canonical, _tempDownloadsDir);
            _fs.GarantirDiretorio(pastaDireta);
            var destino = Path.Combine(pastaDireta, $"{CaminhosPipeline.SanitizarNomePasta(canonical)} - {ep.EpisodeNumber:0.##}.m3u8");
            if (await _downloaderDireto.BaixarAsync(candidato.MagnetUrl, destino, ct).ConfigureAwait(false))
            {
                var pronto = ep with
                {
                    Status = EpisodeStatus.ProntoParaAssistir,
                    TorrentHash = null,
                    RawFilePath = destino,
                    RetryCount = 0,
                    ErrorMessage = null,
                };
                _repo.SalvarEpisodio(pronto);
                return pronto;
            }
            return _processadorLegendas.RegistrarTentativaOuErro(
                ep, EpisodeStatus.NaJanelaDeBusca, "Falha ao baixar playlist HLS dublado do AnimeFire.");
        }

        if (!await DownloaderDisponivelAsync(ct).ConfigureAwait(false))
        {
            return MarcarAguardandoDownloader(ep);
        }

        var caminhoTemp = CaminhosPipeline.ObterPastaTempDownloads(_libraryDir, canonical, _tempDownloadsDir);
        _fs.GarantirDiretorio(caminhoTemp);
        var infoHash = await _downloader.AdicionarTorrentAsync(candidato.MagnetUrl, caminhoTemp, null, ct)
            .ConfigureAwait(false);
        if (string.IsNullOrEmpty(infoHash))
        {
            if (!await DownloaderDisponivelAsync(ct).ConfigureAwait(false))
            {
                return MarcarAguardandoDownloader(ep);
            }
            return _processadorLegendas.RegistrarTentativaOuErro(
                ep, EpisodeStatus.NaJanelaDeBusca, "Falha ao enviar torrent para o qBittorrent.");
        }

        var epBaixando = ep with
        {
            Status = EpisodeStatus.Baixando,
            TorrentHash = infoHash,
            RetryCount = 0,
            ErrorMessage = null,
        };
        _repo.SalvarEpisodio(epBaixando);
        return epBaixando;
    }

    public async Task<List<TrackedEpisode>> ProcessarJanelaDeBuscaAsync(
        DateTimeOffset? agoraUtc = null,
        CancellationToken ct = default)
    {
        var refUtc = (agoraUtc ?? DateTimeOffset.UtcNow).ToUniversalTime();
        var pendentes = _repo.ListarEpisodios(status: EpisodeStatus.NaJanelaDeBusca);
        if (pendentes.Count == 0)
        {
            return [];
        }

        var liberados = new List<TrackedEpisode>();
        var rebaixados = new List<TrackedEpisode>();
        foreach (var ep in pendentes)
        {
            if (Formatadores.EpisodioLiberadoParaBusca(ep.AiringAtUtc, refUtc))
            {
                liberados.Add(ep);
            }
            else
            {
                rebaixados.Add(RebaixarParaAguardando(ep));
            }
        }

        if (liberados.Count == 0)
        {
            return rebaixados;
        }

        if (!await DownloaderDisponivelAsync(ct).ConfigureAwait(false))
        {
            return [.. rebaixados, .. liberados.Select(MarcarAguardandoDownloader)];
        }

        var cacheRss = await _indexer.ObterUltimosLancamentosAsync(75, ct).ConfigureAwait(false);
        var cacheCiclo = new Dictionary<string, IReadOnlyList<ReleaseCandidate>>(StringComparer.OrdinalIgnoreCase);
        var buscarTermoAsync = CriarBuscadorCacheado(cacheCiclo);

        var porObra = liberados
            .OrderBy(e => e.AnilistId)
            .ThenBy(e => e.EpisodeNumber)
            .GroupBy(e => e.AnilistId);

        var processadosBusca = new List<TrackedEpisode>();
        foreach (var grupo in porObra)
        {
            processadosBusca.AddRange(await ProcessarBuscaObraAsync(
                grupo.Key, grupo.ToList(), cacheRss, cacheCiclo, buscarTermoAsync, refUtc, ct).ConfigureAwait(false));
        }

        return [.. rebaixados, .. processadosBusca];
    }

    public async Task<List<TrackedEpisode>> ProcessarDownloadsELegendasAsync(CancellationToken ct = default)
    {
        var processadosIds = new HashSet<string>(StringComparer.Ordinal);
        var processados = await _auditoria.AuditarEReprocessarAsync(
            processadosIds,
            (ep, raw, token) => _processadorLegendas.ExecutarAsync(ep, raw, true, false, token),
            ct).ConfigureAwait(false);

        foreach (var ep in _repo.ListarEpisodios(status: EpisodeStatus.TraduzindoLegenda))
        {
            if (processadosIds.Contains(ep.EpisodeId))
            {
                continue;
            }
            if (!string.IsNullOrWhiteSpace(ep.RawFilePath) && _fs.ArquivoExiste(ep.RawFilePath))
            {
                processadosIds.Add(ep.EpisodeId);
                processados.Add(await _processadorLegendas.ExecutarAsync(ep, ep.RawFilePath, true, false, ct)
                    .ConfigureAwait(false));
            }
        }

        var hashesPrioVistos = new HashSet<(int Aid, string Hash)>();
        var baixandoOrdenados = _repo.ListarEpisodios(status: EpisodeStatus.Baixando)
            .OrderBy(e => e.AnilistId)
            .ThenBy(e => e.EpisodeNumber);

        foreach (var ep in baixandoOrdenados)
        {
            if (processadosIds.Contains(ep.EpisodeId) || string.IsNullOrWhiteSpace(ep.TorrentHash))
            {
                continue;
            }
            var chavePrio = (ep.AnilistId, ep.TorrentHash);
            if (hashesPrioVistos.Add(chavePrio))
            {
                await CoordenadorBatchesService.SincronizarPrioridadesSeletivasAsync(
                    _repo, _downloader, ep.AnilistId, ep.TorrentHash, ct).ConfigureAwait(false);
            }

            var obra = _repo.ObterObra(ep.AnilistId);
            var seasonNum = CoordenadorBatchesService.ObterTemporadaObra(_repo, obra);
            if (!await _downloader.EstaConcluidoParaProcessamentoAsync(ep.TorrentHash, ep.EpisodeNumber, ct)
                .ConfigureAwait(false))
            {
                continue;
            }

            var rawPath = await _downloader.ObterArquivoEpisodioAsync(ep.TorrentHash, ep.EpisodeNumber, seasonNum, ct)
                .ConfigureAwait(false);
            if (string.IsNullOrWhiteSpace(rawPath))
            {
                continue;
            }

            var epTrad = ep with
            {
                Status = EpisodeStatus.TraduzindoLegenda,
                RawFilePath = rawPath,
                ErrorMessage = null,
            };
            _repo.SalvarEpisodio(epTrad);
            processadosIds.Add(ep.EpisodeId);
            processados.Add(await _processadorLegendas.ExecutarAsync(epTrad, rawPath, true, false, ct)
                .ConfigureAwait(false));
        }

        return processados;
    }

    public Task<TrackedEpisode> ForcarTraducaoEpisodioAsync(TrackedEpisode ep, CancellationToken ct = default) =>
        _retradutor.ForcarTraducaoEpisodioAsync(ep, ct);

    private TrackedEpisode RebaixarParaAguardando(TrackedEpisode ep)
    {
        if (ep.Status != EpisodeStatus.AguardandoExibicao || ep.RetryCount != 0 || ep.ErrorMessage is not null)
        {
            var rebaixado = ep with
            {
                Status = EpisodeStatus.AguardandoExibicao,
                RetryCount = 0,
                ErrorMessage = null,
            };
            _repo.SalvarEpisodio(rebaixado);
            return rebaixado;
        }
        return ep;
    }

    private TrackedEpisode MarcarAguardandoDownloader(TrackedEpisode ep)
    {
        const string msg = "Aguardando qBittorrent ficar online para iniciar o download.";
        if (ep.Status != EpisodeStatus.NaJanelaDeBusca || ep.ErrorMessage != msg)
        {
            var atualizado = ep with
            {
                Status = EpisodeStatus.NaJanelaDeBusca,
                ErrorMessage = msg,
            };
            _repo.SalvarEpisodio(atualizado);
            return atualizado;
        }
        return ep;
    }

    private async Task<bool> DownloaderDisponivelAsync(CancellationToken ct)
    {
        try
        {
            if (await _downloader.EstaOnlineAsync(ct).ConfigureAwait(false))
            {
                return true;
            }
        }
        catch
        {
            // Tenta callback de auto-start abaixo caso configurado.
        }

        if (_assegurarDownloaderOnlineAsync is not null)
        {
            try
            {
                return await _assegurarDownloaderOnlineAsync(ct).ConfigureAwait(false);
            }
            catch
            {
                return false;
            }
        }
        return false;
    }

    private Func<string, CancellationToken, Task<IReadOnlyList<ReleaseCandidate>>> CriarBuscadorCacheado(
        Dictionary<string, IReadOnlyList<ReleaseCandidate>>? cacheCiclo)
    {
        var memoria = cacheCiclo ?? new Dictionary<string, IReadOnlyList<ReleaseCandidate>>(StringComparer.OrdinalIgnoreCase);
        return async (termo, ct) =>
        {
            var chave = termo.Trim().ToLowerInvariant();
            if (!memoria.TryGetValue(chave, out var resultados))
            {
                resultados = await _indexer.BuscarPorTermoAsync(termo, 50, ct).ConfigureAwait(false);
                memoria[chave] = resultados;
            }
            return resultados;
        };
    }

    private async Task<List<TrackedEpisode>> ProcessarBuscaObraAsync(
        int aid,
        List<TrackedEpisode> epsObra,
        IReadOnlyList<ReleaseCandidate> cacheRss,
        Dictionary<string, IReadOnlyList<ReleaseCandidate>> cacheCiclo,
        Func<string, CancellationToken, Task<IReadOnlyList<ReleaseCandidate>>> buscarTermoAsync,
        DateTimeOffset refUtc,
        CancellationToken ct)
    {
        var obra = _repo.ObterObra(aid);
        var processados = new List<TrackedEpisode>();
        var epsSemReuso = new List<TrackedEpisode>();

        foreach (var ep in epsObra)
        {
            var batchAtivo = await CoordenadorBatchesService.EncontrarBatchExistenteObraAsync(
                _repo, _downloader, aid, ep.EpisodeNumber, ct).ConfigureAwait(false);
            if (!string.IsNullOrEmpty(batchAtivo))
            {
                var epVinc = ep with
                {
                    Status = EpisodeStatus.Baixando,
                    TorrentHash = batchAtivo,
                    RetryCount = 0,
                    ErrorMessage = null,
                };
                _repo.SalvarEpisodio(epVinc);
                await CoordenadorBatchesService.SincronizarPrioridadesSeletivasAsync(
                    _repo, _downloader, aid, batchAtivo, ct).ConfigureAwait(false);
                processados.Add(epVinc);
            }
            else
            {
                epsSemReuso.Add(ep);
            }
        }

        List<TrackedEpisode> epsRestantes;
        if (obra is not null && epsSemReuso.Count > 0)
        {
            var (vinculadosBatch, restantes) = await CoordenadorBatchesService.TentarEnfileirarBatchParaObraAsync(
                _repo,
                _downloader,
                _fs,
                _libraryDir,
                obra,
                epsSemReuso,
                cacheRss,
                buscarTermoAsync,
                _tempDownloadsDir,
                ct).ConfigureAwait(false);
            processados.AddRange(vinculadosBatch);
            epsRestantes = restantes;
        }
        else
        {
            epsRestantes = epsSemReuso;
        }

        foreach (var ep in epsRestantes)
        {
            processados.Add(await BuscarEEnfileirarEpisodioAsync(
                ep, cacheRss, refUtc, forcarFuturo: false, cacheCiclo, ct).ConfigureAwait(false));
        }
        return processados;
    }
}
