using Ace.Domain;
using Ace.Ports;

namespace Ace.Services.Tests.Fakes;

public sealed class InMemoryRepositoryFake : IRepositoryPort
{
    private readonly Dictionary<int, TrackedMedia> _obras = [];
    private readonly Dictionary<int, HashSet<string>> _aliases = [];
    private readonly Dictionary<string, TrackedEpisode> _episodios = new(StringComparer.Ordinal);

    public void SalvarObra(
        int anilistId,
        string canonicalTitle,
        SearchProfile profile,
        string? titleRomaji = null,
        string? titleEnglish = null,
        string? titleNative = null,
        int? totalEpisodes = null,
        string? studio = null,
        string? coverUrl = null,
        string? coverLocalPath = null)
    {
        _obras[anilistId] = new TrackedMedia(
            anilistId, canonicalTitle, profile, titleRomaji, titleEnglish,
            titleNative, totalEpisodes, studio, coverUrl, coverLocalPath);
        if (profile.CustomAliases.Count > 0)
        {
            AdicionarAliases(anilistId, profile.CustomAliases);
        }
    }

    public bool RemoverObra(int anilistId)
    {
        _aliases.Remove(anilistId);
        foreach (var key in _episodios.Values.Where(e => e.AnilistId == anilistId).Select(e => e.EpisodeId).ToArray())
        {
            _episodios.Remove(key);
        }
        return _obras.Remove(anilistId);
    }

    public TrackedMedia? ObterObra(int anilistId) => _obras.GetValueOrDefault(anilistId);

    public IReadOnlyList<TrackedMedia> ListarObras() =>
        _obras.Values.OrderBy(o => o.CanonicalTitle, StringComparer.Ordinal).ToList();

    public void AdicionarAliases(int anilistId, IEnumerable<string> aliases)
    {
        if (!_aliases.TryGetValue(anilistId, out var set))
        {
            set = new HashSet<string>(StringComparer.Ordinal);
            _aliases[anilistId] = set;
        }
        foreach (var a in aliases.Where(x => !string.IsNullOrWhiteSpace(x)))
        {
            set.Add(a.Trim());
        }
    }

    public IReadOnlyList<string> ObterAliases(int anilistId) =>
        _aliases.TryGetValue(anilistId, out var set) ? set.ToList() : [];

    public void SalvarEpisodio(TrackedEpisode ep) => _episodios[ep.EpisodeId] = ep;

    public TrackedEpisode? ObterEpisodio(string episodeId) => _episodios.GetValueOrDefault(episodeId);

    public TrackedEpisode? ObterEpisodioPorNumero(int anilistId, double episodeNumber) =>
        _episodios.Values.FirstOrDefault(e =>
            e.AnilistId == anilistId && Math.Abs(e.EpisodeNumber - episodeNumber) < 0.001);

    public IReadOnlyList<TrackedEpisode> ListarEpisodios(int? anilistId = null, EpisodeStatus? status = null) =>
        _episodios.Values
            .Where(e => (!anilistId.HasValue || e.AnilistId == anilistId.Value)
                && (!status.HasValue || e.Status == status.Value))
            .OrderBy(e => e.EpisodeNumber)
            .ToList();

    public IReadOnlyDictionary<int, IReadOnlyList<TrackedEpisode>> ListarEpisodiosAgrupados() =>
        _episodios.Values
            .GroupBy(e => e.AnilistId)
            .ToDictionary(g => g.Key, g => (IReadOnlyList<TrackedEpisode>)g.OrderBy(e => e.EpisodeNumber).ToList());

    public bool AtualizarReproducao(string episodeId, long positionMs, long durationMs, bool? isWatched = null)
    {
        if (!_episodios.TryGetValue(episodeId, out var ep))
        {
            return false;
        }
        var watched = isWatched ?? (Formatadores.AtingiuLimiarAssistido(positionMs, durationMs) ? true : ep.IsWatched);
        _episodios[episodeId] = ep with
        {
            PlaybackPositionMs = positionMs,
            DurationMs = durationMs,
            IsWatched = watched,
            Status = watched ? EpisodeStatus.Assistido : ep.Status,
        };
        return true;
    }

    public bool LimparArquivoProcessado(string episodeId, bool limparRaw = false)
    {
        if (!_episodios.TryGetValue(episodeId, out var ep))
        {
            return false;
        }
        _episodios[episodeId] = limparRaw
            ? ep with { ProcessedFilePath = null, RawFilePath = null, TorrentHash = null }
            : ep with { ProcessedFilePath = null };
        return true;
    }

    public void CheckpointWal() { }
    public void Encerrar() { }
}

public sealed class InMemoryFileSystemFake : IFileSystemPort
{
    private readonly Dictionary<string, long> _arquivos = new(StringComparer.OrdinalIgnoreCase);
    private readonly Dictionary<string, string> _inodes = new(StringComparer.OrdinalIgnoreCase);
    private readonly Dictionary<string, string> _hashes = new(StringComparer.OrdinalIgnoreCase);
    private readonly HashSet<string> _diretorios = new(StringComparer.OrdinalIgnoreCase);
    private int _nextInode = 1;

    public long EspacoLivreSimuladoBytes { get; set; } = 100L * 1024 * 1024 * 1024;

    public void AdicionarArquivo(string caminho, long tamanho = 1_000_000, string? hashConteudo = null, string? inode = null)
    {
        var abs = Path.GetFullPath(caminho);
        _arquivos[abs] = tamanho;
        _inodes[abs] = inode ?? $"ino_{Interlocked.Increment(ref _nextInode)}";
        _hashes[abs] = hashConteudo ?? $"hash_{abs}";
        var dir = Path.GetDirectoryName(abs);
        if (!string.IsNullOrEmpty(dir))
        {
            _diretorios.Add(dir);
        }
    }

    public bool ArquivoExiste(string caminho) => _arquivos.ContainsKey(Path.GetFullPath(caminho));

    public bool DiretorioExiste(string caminho) =>
        _diretorios.Contains(Path.GetFullPath(caminho).TrimEnd(Path.DirectorySeparatorChar));

    public void GarantirDiretorio(string caminho) =>
        _diretorios.Add(Path.GetFullPath(caminho).TrimEnd(Path.DirectorySeparatorChar));

    public long ObterTamanhoArquivo(string caminho) =>
        _arquivos.GetValueOrDefault(Path.GetFullPath(caminho), 0L);

    public long ObterEspacoLivreBytes(string caminho) => EspacoLivreSimuladoBytes;

    public bool CriarHardlinkOuCopiar(string origem, string destino)
    {
        var origAbs = Path.GetFullPath(origem);
        if (!_arquivos.TryGetValue(origAbs, out var size))
        {
            return false;
        }
        var destAbs = Path.GetFullPath(destino);
        _arquivos[destAbs] = size;
        _inodes[destAbs] = _inodes.GetValueOrDefault(origAbs, origAbs);
        _hashes[destAbs] = _hashes.GetValueOrDefault(origAbs, origAbs);
        var dir = Path.GetDirectoryName(destAbs);
        if (!string.IsNullOrEmpty(dir))
        {
            _diretorios.Add(dir);
        }
        return true;
    }

    public void MoverArquivo(string origem, string destino, bool overwrite = true)
    {
        var origAbs = Path.GetFullPath(origem);
        if (_arquivos.Remove(origAbs, out var size))
        {
            var ino = _inodes.Remove(origAbs, out var i) ? i : null;
            var hash = _hashes.Remove(origAbs, out var h) ? h : null;
            AdicionarArquivo(destino, size, hash, ino);
        }
    }

    public void RemoverArquivo(string caminho)
    {
        var abs = Path.GetFullPath(caminho);
        _arquivos.Remove(abs);
        _inodes.Remove(abs);
        _hashes.Remove(abs);
    }

    public bool DiretorioEstaVazio(string caminho)
    {
        var dir = Path.GetFullPath(caminho).TrimEnd(Path.DirectorySeparatorChar) + Path.DirectorySeparatorChar;
        return !_arquivos.Keys.Any(k => k.StartsWith(dir, StringComparison.OrdinalIgnoreCase));
    }

    public void RemoverDiretorio(string caminho) =>
        _diretorios.Remove(Path.GetFullPath(caminho).TrimEnd(Path.DirectorySeparatorChar));

    public string? ObterChaveInode(string caminho)
    {
        var abs = Path.GetFullPath(caminho);
        return _inodes.GetValueOrDefault(abs);
    }

    public bool ArquivosCompartilhamInode(string caminhoA, string caminhoB)
    {
        var a = ObterChaveInode(caminhoA);
        var b = ObterChaveInode(caminhoB);
        return !string.IsNullOrEmpty(a) && string.Equals(a, b, StringComparison.Ordinal);
    }

    public string? CalcularSha256Arquivo(string caminho) =>
        _hashes.GetValueOrDefault(Path.GetFullPath(caminho));

    public IReadOnlyList<string> ListarArquivosRecursivo(string raiz)
    {
        if (string.IsNullOrWhiteSpace(raiz))
        {
            return [];
        }
        var prefix = Path.GetFullPath(raiz).TrimEnd(Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar)
            + Path.DirectorySeparatorChar;
        return _arquivos.Keys
            .Where(p => p.StartsWith(prefix, StringComparison.OrdinalIgnoreCase))
            .OrderBy(p => p, StringComparer.OrdinalIgnoreCase)
            .ToArray();
    }

    public IReadOnlyList<string> ListarSubdiretoriosRecursivo(string raiz)
    {
        if (string.IsNullOrWhiteSpace(raiz))
        {
            return [];
        }
        var prefix = Path.GetFullPath(raiz).TrimEnd(Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar)
            + Path.DirectorySeparatorChar;
        return _diretorios
            .Where(p => p.StartsWith(prefix, StringComparison.OrdinalIgnoreCase))
            .OrderBy(p => p, StringComparer.OrdinalIgnoreCase)
            .ToArray();
    }
}

public sealed class FakeIndexer : IIndexerPort
{
    public List<ReleaseCandidate> UltimosLancamentos { get; } = [];
    public Dictionary<string, List<ReleaseCandidate>> PorTermo { get; } = new(StringComparer.OrdinalIgnoreCase);
    public int ChamadasBuscaPorTermo { get; private set; }

    public Task<IReadOnlyList<ReleaseCandidate>> ObterUltimosLancamentosAsync(
        int limit = 75, CancellationToken ct = default) =>
        Task.FromResult<IReadOnlyList<ReleaseCandidate>>(UltimosLancamentos.Take(limit).ToList());

    public Task<IReadOnlyList<ReleaseCandidate>> BuscarPorTermoAsync(
        string termo, int limit = 50, CancellationToken ct = default)
    {
        ChamadasBuscaPorTermo++;
        foreach (var kv in PorTermo)
        {
            if (termo.Contains(kv.Key, StringComparison.OrdinalIgnoreCase))
            {
                return Task.FromResult<IReadOnlyList<ReleaseCandidate>>(kv.Value.Take(limit).ToList());
            }
        }
        return Task.FromResult<IReadOnlyList<ReleaseCandidate>>([]);
    }

    public List<ReleaseCandidate> Dublados { get; } = [];

    public Task<IReadOnlyList<ReleaseCandidate>> BuscarDubladoAsync(
        string termo, int limit = 50, CancellationToken ct = default, double? episodioNumero = null)
        => Task.FromResult<IReadOnlyList<ReleaseCandidate>>(
            Dublados.Where(c => episodioNumero is null || c.EpisodeNumber == episodioNumero.Value).Take(limit).ToList());
}

public sealed class FakeDownloader : IDownloaderPort
{
    public bool Online { get; set; } = true;
    public Dictionary<string, TorrentStatus> Torrents { get; } = new(StringComparer.OrdinalIgnoreCase);
    public Dictionary<string, List<TorrentFileEntry>> Arquivos { get; } = new(StringComparer.OrdinalIgnoreCase);
    public List<(string Hash, int[] FileIds, int Priority)> PrioridadesAplicadas { get; } = [];
    public List<string> TorrentsRemovidos { get; } = [];

    public Task<bool> EstaOnlineAsync(CancellationToken ct = default) => Task.FromResult(Online);

    public Task<string?> AdicionarTorrentAsync(
        string magnetUrl, string? savePath = null, string? category = null, CancellationToken ct = default)
    {
        if (!Online)
        {
            return Task.FromResult<string?>(null);
        }
        var marker = "xt=urn:btih:";
        var idx = magnetUrl.IndexOf(marker, StringComparison.OrdinalIgnoreCase);
        var hash = idx >= 0 ? magnetUrl[(idx + marker.Length)..].Split('&')[0].ToLowerInvariant() : Guid.NewGuid().ToString("N");
        if (!Torrents.ContainsKey(hash))
        {
            Torrents[hash] = new TorrentStatus(hash, "FakeTorrent", "downloading", 0.5, savePath ?? @"D:\Temp");
        }
        return Task.FromResult<string?>(hash);
    }

    public Task<TorrentStatus?> ObterStatusTorrentAsync(string torrentHash, CancellationToken ct = default) =>
        Task.FromResult(Torrents.GetValueOrDefault(torrentHash.ToLowerInvariant()));

    public Task<IReadOnlyDictionary<string, TorrentStatus>> ObterStatusTorrentsEmLoteAsync(
        IEnumerable<string> torrentHashes, CancellationToken ct = default)
    {
        var dict = torrentHashes
            .Select(h => h.ToLowerInvariant())
            .Where(Torrents.ContainsKey)
            .Distinct()
            .ToDictionary(h => h, h => Torrents[h]);
        return Task.FromResult<IReadOnlyDictionary<string, TorrentStatus>>(dict);
    }

    public Task<IReadOnlyList<TorrentFileEntry>> ListarArquivosTorrentAsync(
        string torrentHash, CancellationToken ct = default) =>
        Task.FromResult<IReadOnlyList<TorrentFileEntry>>(
            Arquivos.TryGetValue(torrentHash.ToLowerInvariant(), out var lista) ? lista : []);

    public Task<bool> DefinirPrioridadeArquivosAsync(
        string torrentHash, IEnumerable<int> fileIds, int priority, CancellationToken ct = default)
    {
        PrioridadesAplicadas.Add((torrentHash.ToLowerInvariant(), fileIds.ToArray(), priority));
        return Task.FromResult(true);
    }

    public Task<string?> ObterArquivoPrincipalAsync(string torrentHash, CancellationToken ct = default)
    {
        if (Arquivos.TryGetValue(torrentHash.ToLowerInvariant(), out var lista) && lista.Count > 0)
        {
            return Task.FromResult<string?>(lista.MaxBy(a => a.SizeBytes)?.FullPath);
        }
        return Task.FromResult<string?>(null);
    }

    public Task<string?> ObterArquivoEpisodioAsync(
        string torrentHash, double episodeNumber, int? seasonNumber = null, CancellationToken ct = default)
    {
        if (Arquivos.TryGetValue(torrentHash.ToLowerInvariant(), out var lista))
        {
            return Task.FromResult(BatchFileResolver.ResolverArquivoEpisodio(lista, episodeNumber, seasonNumber)?.FullPath);
        }
        return Task.FromResult<string?>(null);
    }

    public Task<bool> EstaConcluidoParaProcessamentoAsync(
        string torrentHash, double? episodeNumber = null, CancellationToken ct = default)
    {
        if (!Torrents.TryGetValue(torrentHash.ToLowerInvariant(), out var st))
        {
            return Task.FromResult(false);
        }
        if (episodeNumber.HasValue && Arquivos.TryGetValue(torrentHash.ToLowerInvariant(), out var lista) && lista.Count > 0)
        {
            var entry = BatchFileResolver.ResolverArquivoEpisodio(lista, episodeNumber.Value);
            return Task.FromResult(entry is not null && entry.Priority > 0 && entry.Progress >= 1.0);
        }
        return Task.FromResult(st.Progress >= 1.0 && st.State is "uploading" or "stalledUP");
    }

    public Task<bool> MoverTorrentAsync(string torrentHash, string novoSavePath, CancellationToken ct = default) =>
        Task.FromResult(true);

    public Task<bool> RemoverTorrentAsync(string torrentHash, bool apagarDados = false, CancellationToken ct = default)
    {
        TorrentsRemovidos.Add(torrentHash.ToLowerInvariant());
        Torrents.Remove(torrentHash.ToLowerInvariant());
        return Task.FromResult(true);
    }
}

public sealed class FakePostProcessor(InMemoryFileSystemFake fs) : IPostProcessorPort
{
    public bool SkipAsOriginalPt { get; set; }

    public bool EstaDisponivel() => true;

    public Task<PostProcessResult> ProcessarEpisodioAsync(PostProcessRequest req, CancellationToken ct = default)
    {
        if (SkipAsOriginalPt)
        {
            return Task.FromResult(new PostProcessResult(true, 2, true, false, null));
        }
        var outPath = Path.Combine(req.OutputDir, Path.GetFileName(req.InputMkvPath));
        fs.AdicionarArquivo(outPath, 500_000);
        return Task.FromResult(new PostProcessResult(true, 0, false, false, outPath));
    }
}

public sealed class FakePlayer : IPlayerPort
{
    public PlayerSessionStatus Session { get; set; } = new(false, null, 0, 0, 0);
    public bool ParadoChamado { get; private set; }

    public bool EstaDisponivel() => true;

    public Task<bool> ReproduzirAsync(string filePath, long startMs = 0, CancellationToken ct = default)
    {
        Session = new PlayerSessionStatus(true, filePath, startMs, 1_000_000, 2);
        return Task.FromResult(true);
    }

    public Task<PlayerSessionStatus> ObterStatusReproducaoAsync(CancellationToken ct = default) =>
        Task.FromResult(Session);

    public void Parar()
    {
        ParadoChamado = true;
        Session = Session with { IsRunning = false, State = 0 };
    }
}

public sealed class FakeSynopsisTranslator : ISynopsisTranslatorPort
{
    public int Chamadas { get; private set; }
    public string ResultadoFixo { get; set; } = "Sinopse traduzida.";

    public bool EstaDisponivel() => true;

    public async Task<string?> TraduzirTextoAsync(string texto, string idiomaDestino = "pt", CancellationToken ct = default)
    {
        Chamadas++;
        await Task.Delay(15, ct).ConfigureAwait(false);
        return ResultadoFixo;
    }

    public void Fechar() { }
}
