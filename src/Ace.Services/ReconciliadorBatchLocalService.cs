using Ace.Domain;
using Ace.Ports;

namespace Ace.Services;

/// <summary>Reconcilia pacotes Batch locais ou no qBittorrent criando hardlinks/legendas sem tocar em seeds.</summary>
public sealed class ReconciliadorBatchLocalService
{
    private readonly IRepositoryPort _repo;
    private readonly IFileSystemPort _fs;
    private readonly ProcessadorLegendasService _processador;
    private IDownloaderPort _downloader;
    private IPostProcessorPort _postProcessor;
    private string _libraryDir;
    private string? _tempDownloadsDir;

    public ReconciliadorBatchLocalService(
        IRepositoryPort repo,
        IDownloaderPort downloader,
        IPostProcessorPort postProcessor,
        IFileSystemPort fileSystem,
        string libraryDir,
        string? tempDownloadsDir = null)
    {
        _repo = repo;
        _downloader = downloader;
        _postProcessor = postProcessor;
        _fs = fileSystem;
        _libraryDir = libraryDir;
        _tempDownloadsDir = tempDownloadsDir;
        _processador = new ProcessadorLegendasService(_repo, _postProcessor, _fs, _libraryDir);
    }

    public void DefinirLibraryDir(string novoDir)
    {
        _libraryDir = novoDir;
        _processador.DefinirLibraryDir(novoDir);
    }

    public void DefinirTempDownloadsDir(string? novoDir) => _tempDownloadsDir = novoDir;

    public void DefinirDownloader(IDownloaderPort downloader) => _downloader = downloader;

    public void DefinirPostProcessor(IPostProcessorPort postProcessor)
    {
        _postProcessor = postProcessor;
        _processador.DefinirPostProcessor(postProcessor);
    }

    public async Task<ResultadoReconciliacaoBatch> ReconciliarObraAsync(
        int anilistId,
        string? pastaExtra = null,
        CancellationToken ct = default)
    {
        var obra = _repo.ObterObra(anilistId);
        if (obra is null)
        {
            return new ResultadoReconciliacaoBatch(anilistId, Mensagem: "Obra não encontrada na Watchlist.");
        }

        var seasonNum = CoordenadorBatchesService.ObterTemporadaObra(_repo, obra);
        var mapaBatch = await ColetarMapaBatchLocalAsync(
            anilistId, obra.CanonicalTitle, seasonNum, obra.Profile, pastaExtra, ct).ConfigureAwait(false);
        if (mapaBatch.Count == 0)
        {
            return new ResultadoReconciliacaoBatch(
                anilistId,
                Mensagem: "Nenhum pacote Batch local concluído encontrado em _temp_downloads ou qBittorrent.");
        }

        var corrigidos = 0;
        var atualizadosPt = 0;
        var vinculados = 0;

        foreach (var ep in _repo.ListarEpisodios(anilistId).OrderBy(e => e.EpisodeNumber))
        {
            ct.ThrowIfCancellationRequested();
            if (!mapaBatch.TryGetValue(ep.EpisodeNumber, out var par))
            {
                continue;
            }
            if (!Formatadores.EpisodioLiberadoParaBusca(ep.AiringAtUtc))
            {
                continue;
            }

            var acao = await ReconciliarEpisodioComBatchAsync(ep, par.Entry, par.Hash, ct).ConfigureAwait(false);
            switch (acao)
            {
                case "corrigido": corrigidos++; break;
                case "atualizado_pt": atualizadosPt++; break;
                case "vinculado": vinculados++; break;
            }
        }

        var total = corrigidos + atualizadosPt + vinculados;
        var msg = total == 0
            ? $"Batch verificado ({mapaBatch.Count} arquivo(s)): nenhuma inconsistência pendente."
            : $"Batch reconciliado ({mapaBatch.Count} arq.): {corrigidos} corrigido(s), {atualizadosPt} TDL->PT, {vinculados} vinculado(s).";

        return new ResultadoReconciliacaoBatch(anilistId, mapaBatch.Count, corrigidos, atualizadosPt, vinculados, msg);
    }

    private async Task<Dictionary<double, (TorrentFileEntry Entry, string? Hash)>> ColetarMapaBatchLocalAsync(
        int anilistId,
        string canonicalTitle,
        int? seasonNum,
        SearchProfile profile,
        string? pastaExtra,
        CancellationToken ct)
    {
        var candidatos = new List<(int Score, string? Hash, IReadOnlyDictionary<double, TorrentFileEntry> Mapa)>();
        candidatos.AddRange(await ColetarCandidatosTorrentsAsync(anilistId, seasonNum, profile, ct).ConfigureAwait(false));
        candidatos.AddRange(ColetarCandidatosDisco(canonicalTitle, seasonNum, profile, pastaExtra));

        var consolidado = new Dictionary<double, (TorrentFileEntry Entry, string? Hash)>();
        foreach (var (_, th, mapa) in candidatos.OrderByDescending(c => c.Score))
        {
            foreach (var (numEp, entry) in mapa)
            {
                consolidado.TryAdd(numEp, (entry, th));
            }
        }
        return consolidado;
    }

    private async Task<List<(int Score, string? Hash, IReadOnlyDictionary<double, TorrentFileEntry> Mapa)>>
        ColetarCandidatosTorrentsAsync(int anilistId, int? seasonNum, SearchProfile profile, CancellationToken ct)
    {
        var candidatos = new List<(int, string?, IReadOnlyDictionary<double, TorrentFileEntry>)>();
        var hashesVistos = new HashSet<string>(StringComparer.OrdinalIgnoreCase);

        foreach (var ep in _repo.ListarEpisodios(anilistId))
        {
            var th = (ep.TorrentHash ?? string.Empty).Trim().ToLowerInvariant();
            if (string.IsNullOrEmpty(th) || !hashesVistos.Add(th))
            {
                continue;
            }

            IReadOnlyList<TorrentFileEntry> arquivos;
            try
            {
                arquivos = await _downloader.ListarArquivosTorrentAsync(th, ct).ConfigureAwait(false);
            }
            catch
            {
                continue;
            }

            if (arquivos.Count < 2)
            {
                continue;
            }

            var prontos = arquivos
                .Where(f => f.Progress >= 1.0 && _fs.ArquivoExiste(f.FullPath) && _fs.ObterTamanhoArquivo(f.FullPath) > 0)
                .ToArray();
            var mapa = BatchFileResolver.MapearEpisodiosDoBatch(prontos, seasonNum, profile.RecapPolicy);
            if (mapa.Count >= 2)
            {
                var relDir = Path.GetDirectoryName(mapa.Values.First().RelativePath);
                var rotulo = string.IsNullOrWhiteSpace(relDir) ? th : relDir;
                candidatos.Add((PontuarPacote(rotulo, mapa.Count, profile), th, mapa));
            }
        }
        return candidatos;
    }

    private List<(int Score, string? Hash, IReadOnlyDictionary<double, TorrentFileEntry> Mapa)> ColetarCandidatosDisco(
        string canonicalTitle,
        int? seasonNum,
        SearchProfile profile,
        string? pastaExtra)
    {
        var pastaAnime = CaminhosPipeline.SanitizarNomePasta(canonicalTitle);
        var raizesBusca = CaminhosPipeline.ListarRaizesTempDownloads(_libraryDir, _tempDownloadsDir)
            .Select(r => Path.Combine(r, pastaAnime))
            .ToList();
        if (!string.IsNullOrWhiteSpace(pastaExtra))
        {
            raizesBusca.Add(Path.GetFullPath(pastaExtra));
        }

        var porPasta = new Dictionary<string, List<TorrentFileEntry>>(StringComparer.OrdinalIgnoreCase);
        var vistos = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var idxLocal = 0;

        foreach (var raiz in raizesBusca)
        {
            if (!_fs.DiretorioExiste(raiz))
            {
                continue;
            }
            foreach (var arq in _fs.ListarArquivosRecursivo(raiz))
            {
                if (!BatchFileResolver.EhArquivoVideo(arq))
                {
                    continue;
                }
                var full = Path.GetFullPath(arq);
                if (!vistos.Add(full))
                {
                    continue;
                }
                var tam = _fs.ObterTamanhoArquivo(full);
                if (tam <= 0)
                {
                    continue;
                }
                var pai = Path.GetDirectoryName(full) ?? raiz;
                if (!porPasta.TryGetValue(pai, out var lista))
                {
                    lista = [];
                    porPasta[pai] = lista;
                }
                var rel = Path.GetRelativePath(raiz, full);
                lista.Add(new TorrentFileEntry(idxLocal++, rel, full, tam, progress: 1.0, priority: 1));
            }
        }

        var candidatos = new List<(int, string?, IReadOnlyDictionary<double, TorrentFileEntry>)>();
        foreach (var (pastaPai, entradas) in porPasta)
        {
            if (entradas.Count < 2)
            {
                continue;
            }
            var mapa = BatchFileResolver.MapearEpisodiosDoBatch(entradas, seasonNum, profile.RecapPolicy);
            if (mapa.Count >= 2)
            {
                var rotulo = Path.GetFileName(pastaPai);
                candidatos.Add((PontuarPacote(rotulo, mapa.Count, profile), null, mapa));
            }
        }
        return candidatos;
    }

    private async Task<string?> ReconciliarEpisodioComBatchAsync(
        TrackedEpisode ep,
        TorrentFileEntry entryBatch,
        string? thBatch,
        CancellationToken ct)
    {
        var novoRaw = entryBatch.FullPath;
        var ehErrado = ApontaParaEpisodioErrado(ep);
        var temProcValido = !string.IsNullOrWhiteSpace(ep.ProcessedFilePath) && _fs.ArquivoExiste(ep.ProcessedFilePath);
        var mesmoRaw = !string.IsNullOrWhiteSpace(ep.RawFilePath)
            && string.Equals(Path.GetFullPath(ep.RawFilePath), Path.GetFullPath(novoRaw), StringComparison.OrdinalIgnoreCase);
        var ehTdlSubstituivel = !ehErrado
            && temProcValido
            && string.Equals(ep.FonteLegenda, "TDL", StringComparison.OrdinalIgnoreCase)
            && !mesmoRaw;
        var ehPendente = !ehErrado && !temProcValido && !ep.IsWatched;

        if (!(ehErrado || ehTdlSubstituivel || ehPendente))
        {
            if (temProcValido && mesmoRaw && !_fs.ArquivosCompartilhamInode(ep.RawFilePath!, ep.ProcessedFilePath!))
            {
                TentarDeduplicarExistente(ep, novoRaw);
            }
            return null;
        }

        var epPrep = ep with
        {
            Status = EpisodeStatus.TraduzindoLegenda,
            TorrentHash = string.IsNullOrWhiteSpace(thBatch) ? ep.TorrentHash : thBatch,
            RawFilePath = novoRaw,
            ErrorMessage = null,
        };
        _repo.SalvarEpisodio(epPrep);

        var epRes = await _processador.ExecutarAsync(epPrep, novoRaw, skipIfTargetExists: true, ct: ct).ConfigureAwait(false);
        if (epRes.Status != EpisodeStatus.ProntoParaAssistir || string.IsNullOrWhiteSpace(epRes.ProcessedFilePath))
        {
            return null;
        }

        RemoverAntigoBibliotecaSeguro(ep.ProcessedFilePath, ep.RawFilePath, epRes.ProcessedFilePath);
        if (ep.IsWatched)
        {
            _repo.SalvarEpisodio(epRes with
            {
                Status = EpisodeStatus.Assistido,
                IsWatched = true,
                PlaybackPositionMs = ehErrado ? 0 : ep.PlaybackPositionMs,
            });
        }

        if (ehErrado) { return "corrigido"; }
        return ehTdlSubstituivel ? "atualizado_pt" : "vinculado";
    }

    private void TentarDeduplicarExistente(TrackedEpisode ep, string novoRaw)
    {
        var proc = ep.ProcessedFilePath;
        var raw = string.IsNullOrWhiteSpace(ep.RawFilePath) ? novoRaw : ep.RawFilePath;
        if (string.IsNullOrWhiteSpace(proc)) { return; }
        if (!CaminhosPipeline.PodeModificarArquivoBiblioteca(proc, raw, _libraryDir, _tempDownloadsDir).PodeModificar)
        {
            return;
        }
        var tamRaw = _fs.ObterTamanhoArquivo(raw);
        var tamProc = _fs.ObterTamanhoArquivo(proc);
        if (tamRaw <= 0 || tamRaw != tamProc) { return; }
        var hRaw = _fs.CalcularSha256Arquivo(raw);
        var hProc = _fs.CalcularSha256Arquivo(proc);
        if (!string.IsNullOrEmpty(hRaw) && string.Equals(hRaw, hProc, StringComparison.Ordinal))
        {
            _fs.CriarHardlinkOuCopiar(raw, proc);
        }
    }

    private void RemoverAntigoBibliotecaSeguro(string? antigoProc, string? antigoRaw, string novoProc)
    {
        if (string.IsNullOrWhiteSpace(antigoProc) || !_fs.ArquivoExiste(antigoProc)) { return; }
        if (string.Equals(Path.GetFullPath(antigoProc), Path.GetFullPath(novoProc), StringComparison.OrdinalIgnoreCase)) { return; }
        if (CaminhosPipeline.EstaEmPastaTempDownloads(antigoProc, _libraryDir, _tempDownloadsDir)) { return; }
        if (!CaminhosPipeline.PodeModificarArquivoBiblioteca(antigoProc, antigoRaw, _libraryDir, _tempDownloadsDir).PodeModificar) { return; }

        try { _fs.RemoverArquivo(antigoProc); }
        catch { /* Mantém fluxo se o arquivo estiver bloqueado externamente. */ }
    }

    private static bool ApontaParaEpisodioErrado(TrackedEpisode ep)
    {
        foreach (var caminho in new[] { ep.RawFilePath, ep.ProcessedFilePath })
        {
            if (string.IsNullOrWhiteSpace(caminho)) { continue; }
            var extraido = BatchFileResolver.ExtrairEpisodioDeArquivo(caminho);
            if (extraido.HasValue && Math.Abs(extraido.Value - ep.EpisodeNumber) >= 0.001)
            {
                return true;
            }
        }
        return false;
    }

    private static int PontuarPacote(string rotulo, int qtdEpisodios, SearchProfile profile)
    {
        var (temPt, temMulti, temDual, engSubOnly, engDubOnly) = ReleaseSanitizacao.ExtrairFlagsIdioma(rotulo);
        var alvoPt = (profile.TargetSubtitleLang ?? string.Empty).Trim().StartsWith("pt", StringComparison.OrdinalIgnoreCase);
        var score = qtdEpisodios * 5;
        if (temPt && alvoPt) { score += 40; }
        else if (temMulti) { score += 30; }
        else if (temDual && !engDubOnly) { score += 5; }
        if (engSubOnly && alvoPt) { score -= 15; }
        if (engDubOnly) { score -= 40; }
        return score;
    }
}
