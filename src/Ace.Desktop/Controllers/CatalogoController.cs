using Ace.Domain;
using Ace.Ports;
using Ace.Presentation;
using Ace.Services;

namespace Ace.Desktop.Controllers;

/// <summary>Subcontrolador de catálogo sazonal, busca global, capas, sinopses PT-BR e Watchlist.</summary>
public sealed class CatalogoController : ICatalogoControllerPort
{
    private readonly IRepositoryPort _repo;
    private readonly IMetadataPort _metadata;
    private readonly IConfigStorePort _configStore;
    private readonly CatalogoWatchlistService _catalogo;
    private readonly TradutorSinopsesService _tradutorSinopses;
    private readonly StorageStatsService _storageStats;
    private readonly ReconciliadorBatchLocalService? _reconciliador;
    private readonly Func<IDownloaderPort>? _downloaderProvider;
    private readonly Func<bool> _devModeProvider;
    private readonly Action<string> _log;
    private readonly Action _notificarAtualizacao;
    private long _syncSeq;

    public CatalogoController(
        IRepositoryPort repo,
        IMetadataPort metadata,
        IConfigStorePort configStore,
        CatalogoWatchlistService catalogo,
        TradutorSinopsesService tradutorSinopses,
        StorageStatsService storageStats,
        Action<string> log,
        Action notificarAtualizacao,
        Func<bool>? devModeProvider = null,
        ReconciliadorBatchLocalService? reconciliador = null,
        Func<IDownloaderPort>? downloaderProvider = null)
    {
        _repo = repo;
        _metadata = metadata;
        _configStore = configStore;
        _catalogo = catalogo;
        _tradutorSinopses = tradutorSinopses;
        _storageStats = storageStats;
        _log = log;
        _notificarAtualizacao = notificarAtualizacao;
        _devModeProvider = devModeProvider ?? (() => false);
        _reconciliador = reconciliador;
        _downloaderProvider = downloaderProvider;
    }

    public Task<IReadOnlyList<AnimeSeasonCardDto>> CarregarTemporadaCacheAsync(CancellationToken ct = default)
    {
        var itens = _catalogo.CarregarTemporadaCache()
            .Select(ConverterSeasonComCache)
            .ToArray();
        return Task.FromResult<IReadOnlyList<AnimeSeasonCardDto>>(itens);
    }

    public Task<IReadOnlyList<AnimeSeasonCardDto>> SincronizarTemporadaAsync(CancellationToken ct = default)
        => SincronizarTemporadaAsync(null, null, forcarRede: false, ct);

    public Task<IReadOnlyList<AnimeSeasonCardDto>> SincronizarTemporadaAsync(
        string? season,
        int? year,
        CancellationToken ct = default)
        => SincronizarTemporadaAsync(season, year, forcarRede: false, ct);

    public async Task<IReadOnlyList<AnimeSeasonCardDto>> SincronizarTemporadaAsync(
        string? season,
        int? year,
        bool forcarRede,
        CancellationToken ct = default)
    {
        var seq = Interlocked.Increment(ref _syncSeq);
        var usarCache = !forcarRede && !string.IsNullOrWhiteSpace(season) && year.HasValue;
        var lista = await _catalogo.SincronizarTemporadaAsync(season, year, usarCacheSeDisponivel: usarCache, ct: ct).ConfigureAwait(false);
        var dtos = lista.Select(ConverterSeasonComCache).ToArray();
        if (seq == Volatile.Read(ref _syncSeq))
        {
            _notificarAtualizacao();
        }
        return dtos;
    }

    public async Task<IReadOnlyList<AnimeSeasonCardDto>> BuscarAnimesGlobalAsync(
        string query,
        int page = 1,
        CancellationToken ct = default)
    {
        var itens = await _metadata.BuscarAnimesPorTextoAsync(query, page, ct).ConfigureAwait(false);
        if (itens.Count == 0)
        {
            return [];
        }
        var seguidos = _repo.ListarObras().Select(o => o.AnilistId).ToHashSet();
        var marcados = itens.Select(e => e.ComTracked(seguidos.Contains(e.AnilistId))).ToArray();
        _catalogo.RegistrarItensCache(marcados);
        return marcados.Select(ConverterSeasonComCache).ToArray();
    }

    public Task<string?> TraduzirSinopseAsync(int anilistId, string sinopseOriginal, CancellationToken ct = default)
        => _tradutorSinopses.TraduzirSinopseAsync(anilistId, sinopseOriginal, "pt", ct);

    public Task<string?> BaixarCapaAsync(int anilistId, string? coverUrl, CancellationToken ct = default)
        => _metadata.BaixarCapaAsync(anilistId, coverUrl, ct);

    public IReadOnlyList<TrackedAnimeDto> ListarWatchlistSnapshot()
    {
        var obras = _repo.ListarObras();
        var agrupados = _repo.ListarEpisodiosAgrupados();
        var progressos = ConsultarProgressosDownloadSeguros(agrupados);
        var espaco = _storageStats.CalcularEspacoObras(agrupados);
        var recolhidos = _configStore.ObterAnimesRecolhidos();
        var lista = new List<TrackedAnimeDto>(obras.Count);

        var dev = _devModeProvider();
        foreach (var obra in obras)
        {
            var eps = agrupados.TryGetValue(obra.AnilistId, out var encontrados) ? encontrados : [];
            espaco.BytesPorObra.TryGetValue(obra.AnilistId, out var bytesObra);
            espaco.BytesAssistidosPorObra.TryGetValue(obra.AnilistId, out var bytesAssistidos);
            lista.Add(PresentationMappers.ConverterTrackedAnimeParaDto(
                obra,
                eps,
                progressos: progressos,
                diskBytes: bytesObra,
                watchedBytes: bytesAssistidos,
                isCollapsed: recolhidos.Contains(obra.AnilistId),
                devMode: dev));
        }
        return lista;
    }

    public Task AdicionarAWatchlistAsync(int anilistId, CancellationToken ct = default)
        => AdicionarAWatchlistAsync(anilistId, new SearchProfile(), ct);

    public async Task AdicionarAWatchlistAsync(int anilistId, SearchProfile perfilInicial, CancellationToken ct = default)
    {
        await _catalogo.AdicionarAWatchlistAsync(anilistId, perfilInicial, ct: ct).ConfigureAwait(false);
        _log($"[INFO] Obra {anilistId} adicionada à Watchlist.");
        _notificarAtualizacao();
    }

    public async Task RemoverDaWatchlistAsync(int anilistId, CancellationToken ct = default)
    {
        await _catalogo.RemoverDaWatchlistAsync(anilistId, removerTorrentsTemp: true, ct: ct).ConfigureAwait(false);
        _log($"[INFO] Obra {anilistId} removida da Watchlist.");
        _notificarAtualizacao();
    }

    public bool AtualizarPerfilBusca(int anilistId, SearchProfile novoPerfil)
    {
        var ok = _catalogo.AtualizarPerfilBusca(anilistId, novoPerfil);
        if (ok)
        {
            _log($"[INFO] Perfil de busca atualizado para obra {anilistId}.");
            _notificarAtualizacao();
        }
        return ok;
    }

    public IReadOnlySet<int> ObterAnimesRecolhidos() => _configStore.ObterAnimesRecolhidos();

    public void SalvarAnimesRecolhidos(IEnumerable<int> ids) => _configStore.SalvarAnimesRecolhidos(ids);

    public async Task<ResultadoReconciliacaoBatch> ReconciliarBatchObraAsync(
        int anilistId,
        string? pastaExtra = null,
        CancellationToken ct = default)
    {
        if (_reconciliador is null)
        {
            return new ResultadoReconciliacaoBatch(anilistId, Mensagem: "Serviço de reconciliação Batch indisponível.");
        }
        var res = await _reconciliador.ReconciliarObraAsync(anilistId, pastaExtra, ct).ConfigureAwait(false);
        _log($"[RECONCILIACAO] {res.Mensagem}");
        _notificarAtualizacao();
        return res;
    }

    private IReadOnlyDictionary<string, TorrentStatus>? ConsultarProgressosDownloadSeguros(
        IReadOnlyDictionary<int, IReadOnlyList<TrackedEpisode>> agrupados)
    {
        if (_downloaderProvider is null) { return null; }
        var hashes = agrupados.Values
            .SelectMany(eps => eps)
            .Where(e => !e.IsWatched
                && (e.Status == EpisodeStatus.Baixando || e.EmSubstituicao)
                && !string.IsNullOrWhiteSpace(e.TorrentHash))
            .Select(e => e.TorrentHash!.Trim())
            .Distinct(StringComparer.OrdinalIgnoreCase)
            .ToArray();
        if (hashes.Length == 0) { return null; }

        try
        {
            using var cts = new CancellationTokenSource(TimeSpan.FromMilliseconds(900));
            return _downloaderProvider().ObterStatusTorrentsEmLoteAsync(hashes, cts.Token).GetAwaiter().GetResult();
        }
        catch
        {
            return null;
        }
    }

    private AnimeSeasonCardDto ConverterSeasonComCache(SeasonCatalogEntry entry)
    {
        var pt = _tradutorSinopses.ObterTraducaoCache(entry.AnilistId, entry.SynopsisShort);
        return PresentationMappers.ConverterSeasonEntryParaDto(entry, pt, _devModeProvider());
    }
}
