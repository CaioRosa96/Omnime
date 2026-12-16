using Ace.Domain;
using Ace.Ports;

namespace Ace.Services;

/// <summary>Gerencia grade da temporada, obras acompanhadas e episódios do calendário.</summary>
public sealed class CatalogoWatchlistService
{
    private readonly IRepositoryPort _repo;
    private readonly IMetadataPort _metadata;
    private readonly ISeasonCachePort _seasonCache;
    private readonly IFileSystemPort _fs;
    private IDownloaderPort? _downloader;
    private string _libraryDir;
    private string? _tempDownloadsDir;

    public CatalogoWatchlistService(
        IRepositoryPort repo,
        IMetadataPort metadata,
        IFileSystemPort fileSystem,
        ISeasonCachePort? seasonCache = null,
        IDownloaderPort? downloader = null,
        string libraryDir = "",
        string? tempDownloadsDir = null)
    {
        _repo = repo;
        _metadata = metadata;
        _fs = fileSystem;
        _seasonCache = seasonCache ?? new SeasonCacheEmMemoria();
        _downloader = downloader;
        _libraryDir = libraryDir;
        _tempDownloadsDir = tempDownloadsDir;
    }

    public void DefinirDownloader(IDownloaderPort? downloader) => _downloader = downloader;

    public void DefinirLibraryDir(string novoDir) => _libraryDir = novoDir;

    public void DefinirTempDownloadsDir(string? novoDir) => _tempDownloadsDir = novoDir;

    public void DefinirCapasDir(string capasDir) => _seasonCache.DefinirCapasDir(capasDir);

    public IReadOnlyList<SeasonCatalogEntry> CarregarTemporadaCache()
    {
        var seguidos = _repo.ListarObras().Select(o => o.AnilistId).ToHashSet();
        return _seasonCache.Carregar(seguidos);
    }

    public void RegistrarItensCache(IEnumerable<SeasonCatalogEntry> itens) => _seasonCache.Registrar(itens);

    public async Task<List<SeasonCatalogEntry>> SincronizarTemporadaAsync(
        string? season = null,
        int? year = null,
        bool usarCacheSeDisponivel = false,
        CancellationToken ct = default)
    {
        var seguidos = _repo.ListarObras().ToDictionary(o => o.AnilistId);
        var idsSeguidos = seguidos.Keys.ToHashSet();

        if (usarCacheSeDisponivel && !string.IsNullOrWhiteSpace(season) && year.HasValue)
        {
            var emCache = _seasonCache.Carregar(idsSeguidos, season, year);
            if (emCache.Count > 0)
            {
                return [.. emCache];
            }
        }

        var itens = await _metadata.BuscarTemporadaAsync(season, year, ct).ConfigureAwait(false);
        var resultado = new List<SeasonCatalogEntry>(itens.Count);
        var idsSincronizados = new HashSet<int>();

        foreach (var entry in itens)
        {
            idsSincronizados.Add(entry.AnilistId);
            var entryFlag = entry.ComTracked(idsSeguidos.Contains(entry.AnilistId));
            _seasonCache.Registrar([entryFlag]);
            resultado.Add(entryFlag);

            if (seguidos.TryGetValue(entry.AnilistId, out var obraAtual))
            {
                AtualizarMetadadosObraSeNecessario(entry.AnilistId, obraAtual, entryFlag);
                SincronizarEpisodiosCalendario(entry.AnilistId, entryFlag.AiringSchedule, obraAtual.Profile);
            }
        }

        await ReconciliarObrasForaDaTemporadaAsync(seguidos, idsSincronizados, ct).ConfigureAwait(false);
        if (resultado.Count > 0)
        {
            _seasonCache.Salvar(resultado, season, year);
        }
        return resultado;
    }

    public async Task AdicionarAWatchlistAsync(
        int anilistId,
        SearchProfile profile,
        SeasonCatalogEntry? dadosObra = null,
        CancellationToken ct = default)
    {
        var info = dadosObra ?? _seasonCache.Obter(anilistId);
        if (info is null)
        {
            var ident = await _metadata.ObterDetalhesObraAsync(anilistId.ToString(), ct).ConfigureAwait(false);
            var calendario = await _metadata.ObterCalendarioObraAsync(anilistId.ToString(), ct).ConfigureAwait(false);
            var slots = calendario?.AiringSchedule
                .Select(kv => new AiringScheduleSlot(Episode: kv.Key, AiringAtUtc: kv.Value.ToString("O")))
                .ToArray() ?? [];

            info = new SeasonCatalogEntry(
                anilistId: anilistId,
                canonicalTitle: ident?.CanonicalTitle ?? $"AniList {anilistId}",
                aliases: ident?.Aliases ?? [],
                episodes: calendario?.Episodes,
                status: calendario?.Status,
                nextEpisodeNumber: calendario?.NextEpisodeNumber,
                nextAiringAtUtc: calendario?.NextAiringAtUtc?.ToString("O"),
                airingSchedule: slots);
        }

        var obraAntiga = _repo.ObterObra(anilistId);
        var iniAnt = obraAntiga?.Profile.StartFromEpisode ?? 1;
        var canonical = string.IsNullOrWhiteSpace(info.CanonicalTitle) ? $"AniList {anilistId}" : info.CanonicalTitle;

        _repo.SalvarObra(
            anilistId,
            canonical,
            profile,
            titleRomaji: canonical,
            titleEnglish: info.EnglishTitle,
            totalEpisodes: info.Episodes,
            studio: info.Studio,
            coverUrl: info.CoverUrl,
            coverLocalPath: info.CoverLocalPath);

        if (info.Aliases.Count > 0)
        {
            _repo.AdicionarAliases(anilistId, info.Aliases);
        }

        if (info.AiringSchedule.Count > 0
            && !GerenciadorOnDemandService.EhModoOnDemand(profile)
            && profile.ModoDownload != ModoDownload.Faixa)
        {
            SincronizarEpisodiosCalendario(anilistId, info.AiringSchedule, profile);
        }
        else
        {
            GerenciadorOnDemandService.InicializarEpisodiosObra(
                anilistId,
                info.Episodes,
                profile,
                _repo,
                info.AiringSchedule,
                info.Status,
                info.NextEpisodeNumber,
                info.NextAiringAtUtc);
        }

        MarcarAnterioresComoAssistidos(anilistId, profile.StartFromEpisode, iniAnt);
    }

    public bool AtualizarPerfilBusca(int anilistId, SearchProfile profile)
    {
        var obra = _repo.ObterObra(anilistId);
        if (obra is null)
        {
            return false;
        }
        var inicioAnterior = obra.Profile.StartFromEpisode;
        _repo.SalvarObra(
            anilistId,
            obra.CanonicalTitle,
            profile,
            obra.TitleRomaji,
            obra.TitleEnglish,
            obra.TitleNative,
            obra.TotalEpisodes,
            obra.Studio,
            obra.CoverUrl,
            obra.CoverLocalPath);

        MarcarAnterioresComoAssistidos(anilistId, profile.StartFromEpisode, inicioAnterior);
        return true;
    }

    public async Task<bool> RemoverDaWatchlistAsync(
        int anilistId,
        bool removerTorrentsTemp = true,
        CancellationToken ct = default)
    {
        var obra = _repo.ObterObra(anilistId);
        if (removerTorrentsTemp && !string.IsNullOrWhiteSpace(_libraryDir))
        {
            var hashesRemovidos = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            var rawsProcessados = new HashSet<string>(StringComparer.OrdinalIgnoreCase);

            foreach (var ep in _repo.ListarEpisodios(anilistId))
            {
                var thNorm = (ep.TorrentHash ?? string.Empty).Trim().ToLowerInvariant();
                var rawNorm = string.IsNullOrWhiteSpace(ep.RawFilePath) ? string.Empty : Path.GetFullPath(ep.RawFilePath);
                var thParaLimpar = !string.IsNullOrEmpty(thNorm) && !hashesRemovidos.Contains(thNorm) ? ep.TorrentHash : null;
                var rawParaLimpar = !string.IsNullOrEmpty(rawNorm) && !rawsProcessados.Contains(rawNorm) ? ep.RawFilePath : null;
                if (thParaLimpar is null && rawParaLimpar is null)
                {
                    continue;
                }

                var (limpou, bloqueado) = await LimpezaDownloadsHelper.RemoverTorrentETempSeExclusivoAsync(
                    _repo,
                    _downloader,
                    _fs,
                    thParaLimpar ?? ep.TorrentHash,
                    rawParaLimpar,
                    _libraryDir,
                    _tempDownloadsDir,
                    ignorarAnilistId: anilistId,
                    downloaderJaAcionado: hashesRemovidos.Contains(thNorm),
                    ct: ct).ConfigureAwait(false);

                if (!bloqueado && limpou)
                {
                    if (!string.IsNullOrEmpty(thNorm))
                    {
                        hashesRemovidos.Add(thNorm);
                    }
                    if (!string.IsNullOrEmpty(rawNorm))
                    {
                        rawsProcessados.Add(rawNorm);
                    }
                }
            }

            if (obra is not null)
            {
                var raizesTemp = CaminhosPipeline.ListarRaizesTempDownloads(_libraryDir, _tempDownloadsDir);
                var pastaSanitizada = CaminhosPipeline.SanitizarNomePasta(obra.CanonicalTitle);
                foreach (var raiz in raizesTemp)
                {
                    LimpezaDownloadsHelper.LimparPastasVaziasTemp(_fs, Path.Combine(raiz, pastaSanitizada), raizesTemp);
                }
            }
        }
        return _repo.RemoverObra(anilistId);
    }

    public IReadOnlyDictionary<string, int> LimparCacheDisco() => _seasonCache.LimparDisco();

    private void AtualizarMetadadosObraSeNecessario(int aid, TrackedMedia obraAtual, SeasonCatalogEntry info)
    {
        if (info.Episodes.HasValue && info.Episodes.Value != obraAtual.TotalEpisodes)
        {
            _repo.SalvarObra(
                aid,
                obraAtual.CanonicalTitle,
                obraAtual.Profile,
                obraAtual.TitleRomaji,
                obraAtual.TitleEnglish ?? info.EnglishTitle,
                obraAtual.TitleNative,
                info.Episodes.Value,
                obraAtual.Studio ?? info.Studio,
                obraAtual.CoverUrl ?? info.CoverUrl,
                obraAtual.CoverLocalPath ?? info.CoverLocalPath);
        }
    }

    private async Task ReconciliarObrasForaDaTemporadaAsync(
        IReadOnlyDictionary<int, TrackedMedia> seguidos,
        IReadOnlySet<int> idsSincronizados,
        CancellationToken ct)
    {
        foreach (var (aid, obraAtual) in seguidos)
        {
            if (idsSincronizados.Contains(aid))
            {
                continue;
            }
            var epsObra = _repo.ListarEpisodios(aid);
            var precisa = epsObra.Any(e =>
                e.Status is EpisodeStatus.AguardandoExibicao or EpisodeStatus.NaJanelaDeBusca or EpisodeStatus.AtrasadoOuErro
                && string.IsNullOrWhiteSpace(e.ProcessedFilePath)
                && string.IsNullOrWhiteSpace(e.TorrentHash));
            if (!precisa)
            {
                continue;
            }

            var cal = await _metadata.ObterCalendarioObraAsync(aid.ToString(), ct).ConfigureAwait(false);
            if (cal is null)
            {
                continue;
            }
            if (cal.Episodes.HasValue && cal.Episodes.Value != obraAtual.TotalEpisodes)
            {
                _repo.SalvarObra(
                    aid,
                    obraAtual.CanonicalTitle,
                    obraAtual.Profile,
                    obraAtual.TitleRomaji,
                    obraAtual.TitleEnglish,
                    obraAtual.TitleNative,
                    cal.Episodes.Value,
                    obraAtual.Studio,
                    obraAtual.CoverUrl,
                    obraAtual.CoverLocalPath);
            }
            if (cal.AiringSchedule.Count == 0)
            {
                continue;
            }

            var slots = cal.AiringSchedule
                .Select(kv => new AiringScheduleSlot(Episode: kv.Key, AiringAtUtc: kv.Value.ToString("O")))
                .ToArray();
            SincronizarEpisodiosCalendario(aid, slots, obraAtual.Profile);
        }
    }

    private void MarcarAnterioresComoAssistidos(int anilistId, int startFromEpisode, int inicioAnterior)
    {
        var agoraUtc = DateTimeOffset.UtcNow;
        foreach (var ep in _repo.ListarEpisodios(anilistId))
        {
            if (ep.EpisodeNumber < startFromEpisode
                && ep.Status is EpisodeStatus.AguardandoExibicao or EpisodeStatus.NaJanelaDeBusca or EpisodeStatus.AtrasadoOuErro)
            {
                _repo.SalvarEpisodio(ep with { Status = EpisodeStatus.Assistido, IsWatched = true, ErrorMessage = null });
            }
            else if (startFromEpisode < inicioAnterior
                && ep.EpisodeNumber >= startFromEpisode
                && ep.EpisodeNumber < inicioAnterior
                && ep.Status == EpisodeStatus.Assistido
                && ep.ProcessedFilePath is null
                && ep.PlaybackPositionMs <= 0)
            {
                var novoSt = Formatadores.EpisodioLiberadoParaBusca(ep.AiringAtUtc, agoraUtc)
                    ? EpisodeStatus.NaJanelaDeBusca
                    : EpisodeStatus.AguardandoExibicao;
                _repo.SalvarEpisodio(ep with { Status = novoSt, IsWatched = false, ErrorMessage = null });
            }
        }
    }

    private void SincronizarEpisodiosCalendario(
        int anilistId,
        IReadOnlyList<AiringScheduleSlot> scheduleNodes,
        SearchProfile profile,
        DateTimeOffset? agoraUtc = null)
    {
        var refUtc = (agoraUtc ?? DateTimeOffset.UtcNow).ToUniversalTime();
        var ehOnDemand = GerenciadorOnDemandService.EhModoOnDemand(profile);
        var ehFaixa = profile.ModoDownload == ModoDownload.Faixa;
        var janela = Math.Max(1, profile.OnDemandJanela);
        var ativosAtuais = ehOnDemand ? GerenciadorOnDemandService.ContarAtivos(_repo.ListarEpisodios(anilistId)) : 0;

        foreach (var node in scheduleNodes)
        {
            if (!node.Episode.HasValue)
            {
                continue;
            }
            double epNum = node.Episode.Value;
            if (Math.Abs((epNum % 1.0) - 0.5) < 1e-9 && profile.RecapPolicy == RecapPolicy.Ignorar)
            {
                continue;
            }

            var dtAiring = node.AiringAt.HasValue
                ? DateTimeOffset.FromUnixTimeSeconds(node.AiringAt.Value)
                : Formatadores.ParseIsoUtc(node.AiringAtUtc);
            if (!dtAiring.HasValue)
            {
                continue;
            }

            var epId = TrackedEpisode.GerarId(anilistId, epNum);
            var isoAiring = dtAiring.Value.ToString("O");
            var liberado = Formatadores.EpisodioLiberadoParaBusca(dtAiring.Value, refUtc);
            var existente = _repo.ObterEpisodio(epId);
            if (existente is not null)
            {
                ReconciliarEpisodioExistente(existente, isoAiring, liberado);
                continue;
            }
            if (ehFaixa && (epNum < Math.Max(1, profile.FaixaInicio) || (profile.FaixaFim.HasValue && epNum > profile.FaixaFim.Value)))
            {
                continue;
            }

            var jaAssistido = epNum < profile.StartFromEpisode;
            if (ehOnDemand && !jaAssistido && liberado)
            {
                if (ativosAtuais >= janela)
                {
                    continue;
                }
                ativosAtuais++;
            }

            var st = jaAssistido
                ? EpisodeStatus.Assistido
                : (liberado ? EpisodeStatus.NaJanelaDeBusca : EpisodeStatus.AguardandoExibicao);

            _repo.SalvarEpisodio(new TrackedEpisode(
                epId, anilistId, epNum, isoAiring, st, IsWatched: jaAssistido));
        }
    }

    private void ReconciliarEpisodioExistente(TrackedEpisode existente, string isoAiring, bool liberado)
    {
        var semMidia = string.IsNullOrWhiteSpace(existente.TorrentHash)
            && string.IsNullOrWhiteSpace(existente.RawFilePath)
            && string.IsNullOrWhiteSpace(existente.ProcessedFilePath)
            && !existente.IsWatched;

        if (!liberado
            && semMidia
            && existente.Status is EpisodeStatus.AguardandoExibicao or EpisodeStatus.NaJanelaDeBusca or EpisodeStatus.AtrasadoOuErro)
        {
            if (existente.AiringAtUtc != isoAiring
                || existente.Status != EpisodeStatus.AguardandoExibicao
                || existente.RetryCount != 0
                || existente.ErrorMessage is not null)
            {
                _repo.SalvarEpisodio(existente with
                {
                    AiringAtUtc = isoAiring,
                    Status = EpisodeStatus.AguardandoExibicao,
                    RetryCount = 0,
                    ErrorMessage = null,
                });
            }
        }
        else if (existente.Status == EpisodeStatus.AguardandoExibicao && existente.AiringAtUtc != isoAiring)
        {
            _repo.SalvarEpisodio(existente with { AiringAtUtc = isoAiring });
        }
    }

    private sealed class SeasonCacheEmMemoria : ISeasonCachePort
    {
        private readonly Dictionary<int, SeasonCatalogEntry> _itens = [];
        private readonly Dictionary<(string Season, int Year), List<SeasonCatalogEntry>> _temporadas = [];
        private List<SeasonCatalogEntry> _ultimaTemporada = [];

        public void DefinirCapasDir(string capasDir) { }

        public SeasonCatalogEntry? Obter(int anilistId) => _itens.GetValueOrDefault(anilistId);

        public void Registrar(IEnumerable<SeasonCatalogEntry> itens)
        {
            foreach (var item in itens)
            {
                _itens[item.AnilistId] = item;
            }
        }

        public void Salvar(IEnumerable<SeasonCatalogEntry> itens, string? season = null, int? year = null)
        {
            var lista = itens.ToList();
            Registrar(lista);
            _ultimaTemporada = lista;
            if (!string.IsNullOrWhiteSpace(season) && year.HasValue)
            {
                _temporadas[(season.Trim().ToUpperInvariant(), year.Value)] = lista;
            }
        }

        public IReadOnlyList<SeasonCatalogEntry> Carregar(
            IReadOnlySet<int> idsSeguidos,
            string? season = null,
            int? year = null)
        {
            var baseList = !string.IsNullOrWhiteSpace(season) && year.HasValue
                ? _temporadas.GetValueOrDefault((season.Trim().ToUpperInvariant(), year.Value), [])
                : _ultimaTemporada;
            return baseList.Select(item => item.ComTracked(idsSeguidos.Contains(item.AnilistId))).ToList();
        }

        public IReadOnlyDictionary<string, int> LimparDisco()
        {
            _itens.Clear();
            _temporadas.Clear();
            _ultimaTemporada.Clear();
            return new Dictionary<string, int>
            {
                ["capas_removidas"] = 0,
                ["cache_temporada_removido"] = 0,
            };
        }
    }
}
