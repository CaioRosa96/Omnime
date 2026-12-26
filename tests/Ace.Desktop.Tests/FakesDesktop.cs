using Ace.Domain;
using Ace.Ports;

namespace Ace.Desktop.Tests;

internal sealed class FakeConfigStore(string tempRoot) : IConfigStorePort
{
    public ConfiguracaoSistema Config { get; set; } = new()
    {
        LibraryDir = Path.Combine(tempRoot, "Biblioteca"),
        TempDownloadsDir = Path.Combine(tempRoot, "TempDownloads"),
        DbPath = Path.Combine(tempRoot, "ace.db"),
        LogDir = Path.Combine(tempRoot, "logs"),
        CapasDir = Path.Combine(tempRoot, "capas"),
    };

    private readonly HashSet<int> _recolhidos = [];

    public ConfiguracaoSistema Carregar() => Config;
    public void Salvar(string caminhoEnv, ConfiguracaoSistema config) => Config = config;
    public void Resetar() => Config = new ConfiguracaoSistema();
    public string ObterDiretorioProjeto() => tempRoot;
    public string ObterDiretorioExecucao() => tempRoot;
    public string ObterDbPath() => Config.DbPath;
    public string ObterCapasDir() => Config.CapasDir;
    public string ObterLogDir() => Config.LogDir;
    public IReadOnlySet<int> ObterAnimesRecolhidos() => _recolhidos.ToHashSet();
    public void SalvarAnimesRecolhidos(IEnumerable<int> ids) { _recolhidos.Clear(); foreach (var id in ids) { _recolhidos.Add(id); } }
    public void SalvarTema(string tema) => Config = Config with { Tema = tema };
}

internal sealed class FakeMetadataDesktop : IMetadataPort
{
    public Task<IReadOnlyList<SeasonCatalogEntry>> BuscarTemporadaAsync(string? season = null, int? year = null, CancellationToken ct = default)
        => Task.FromResult<IReadOnlyList<SeasonCatalogEntry>>([
            new(101, "Dandadan", studio: "Science SARU", episodes: 12, synopsisShort: "Sinopse", nextEpisodeNumber: 1, airingTimeLocal: "20:00", weekdayIndex: 3, popularity: 999),
        ]);

    public Task<IReadOnlyList<SeasonCatalogEntry>> BuscarAnimesPorTextoAsync(string query, int page = 1, CancellationToken ct = default)
        => BuscarTemporadaAsync(ct: ct);

    public Task<MediaIdentity?> ObterDetalhesObraAsync(string externalId, CancellationToken ct = default)
        => Task.FromResult<MediaIdentity?>(new MediaIdentity("101", "Dandadan"));

    public Task<CalendarioObraAniList?> ObterCalendarioObraAsync(string externalId, CancellationToken ct = default)
        => Task.FromResult<CalendarioObraAniList?>(new CalendarioObraAniList(12, "RELEASING", 2, DateTimeOffset.UtcNow.AddDays(3), new Dictionary<int, DateTimeOffset>
        {
            [1] = DateTimeOffset.UtcNow.AddHours(-2),
        }));

    public Task<IReadOnlyList<string>> BuscarPersonagensAsync(string externalId, CancellationToken ct = default) => Task.FromResult<IReadOnlyList<string>>([]);
    public Task<string?> BaixarCapaAsync(int anilistId, string? coverUrl, CancellationToken ct = default) => Task.FromResult<string?>(null);
    public void Fechar() { }
}

internal sealed class FakeDownloaderDesktop : IDownloaderPort
{
    public bool Online { get; set; } = true;
    public Dictionary<string, TorrentStatus> Torrents { get; } = new(StringComparer.OrdinalIgnoreCase);

    public Task<bool> EstaOnlineAsync(CancellationToken ct = default) => Task.FromResult(Online);
    public Task<string?> AdicionarTorrentAsync(string magnetUrl, string? savePath = null, string? category = null, CancellationToken ct = default) => Task.FromResult<string?>("aaaa");
    public Task<TorrentStatus?> ObterStatusTorrentAsync(string torrentHash, CancellationToken ct = default) => Task.FromResult(Torrents.GetValueOrDefault(torrentHash));
    public Task<IReadOnlyDictionary<string, TorrentStatus>> ObterStatusTorrentsEmLoteAsync(IEnumerable<string> torrentHashes, CancellationToken ct = default)
        => Task.FromResult<IReadOnlyDictionary<string, TorrentStatus>>(Torrents);
    public Task<IReadOnlyList<TorrentFileEntry>> ListarArquivosTorrentAsync(string torrentHash, CancellationToken ct = default) => Task.FromResult<IReadOnlyList<TorrentFileEntry>>([]);
    public Task<bool> DefinirPrioridadeArquivosAsync(string torrentHash, IEnumerable<int> fileIds, int priority, CancellationToken ct = default) => Task.FromResult(true);
    public Task<string?> ObterArquivoPrincipalAsync(string torrentHash, CancellationToken ct = default) => Task.FromResult<string?>(null);
    public Task<string?> ObterArquivoEpisodioAsync(string torrentHash, double episodeNumber, int? seasonNumber = null, CancellationToken ct = default) => Task.FromResult<string?>(null);
    public Task<bool> EstaConcluidoParaProcessamentoAsync(string torrentHash, double? episodeNumber = null, CancellationToken ct = default) => Task.FromResult(false);
    public Task<bool> MoverTorrentAsync(string torrentHash, string novoSavePath, CancellationToken ct = default) => Task.FromResult(true);
    public Task<bool> RemoverTorrentAsync(string torrentHash, bool apagarDados = false, CancellationToken ct = default) => Task.FromResult(Torrents.Remove(torrentHash));
    public Task<DiagnosticoConexaoDownloader> DiagnosticarConexaoAsync(CancellationToken ct = default)
        => Task.FromResult(new DiagnosticoConexaoDownloader(Online, Online ? StatusConexaoDownloader.Conectado : StatusConexaoDownloader.OfflineRecusado, Online ? "OK" : "Offline", "v5.0", "http://127.0.0.1:18080"));
    public Task<bool> EncerrarAplicacaoAsync(CancellationToken ct = default) => Task.FromResult(true);
}

internal sealed class FakeIndexerDesktop : IIndexerPort
{
    public Task<IReadOnlyList<ReleaseCandidate>> ObterUltimosLancamentosAsync(int limit = 75, CancellationToken ct = default) => Task.FromResult<IReadOnlyList<ReleaseCandidate>>([]);
    public Task<IReadOnlyList<ReleaseCandidate>> BuscarPorTermoAsync(string termo, int limit = 50, CancellationToken ct = default) => Task.FromResult<IReadOnlyList<ReleaseCandidate>>([]);
    public Task<IReadOnlyList<ReleaseCandidate>> BuscarDubladoAsync(string termo, int limit = 50, CancellationToken ct = default, double? episodioNumero = null) => Task.FromResult<IReadOnlyList<ReleaseCandidate>>([]);
}

internal sealed class FakePostProcessorDesktop : IPostProcessorPort
{
    public bool EstaDisponivel() => true;
    public Task<PostProcessResult> ProcessarEpisodioAsync(PostProcessRequest req, CancellationToken ct = default)
        => Task.FromResult(new PostProcessResult(true, 0, false, false, req.InputMkvPath));
}

internal sealed class FakePlayerDesktop : IPlayerPort
{
    public bool EstaDisponivel() => true;
    public Task<bool> ReproduzirAsync(string filePath, long startMs = 0, CancellationToken ct = default) => Task.FromResult(true);
    public Task<PlayerSessionStatus> ObterStatusReproducaoAsync(CancellationToken ct = default) => Task.FromResult(new PlayerSessionStatus(false, null, 0, 0, 0));
    public void Parar() { }
}

internal sealed class FakeTranslatorDesktop : ISynopsisTranslatorPort
{
    public bool EstaDisponivel() => true;
    public Task<string?> TraduzirTextoAsync(string texto, string idiomaDestino = "pt", CancellationToken ct = default) => Task.FromResult<string?>("Sinopse PT-BR.");
    public void Fechar() { }
}

internal sealed class FakeUpdaterDesktop : IUpdaterPort
{
    public bool Aplicou { get; private set; }
    public bool ExecutandoCompilado() => false;
    public Task<ResultadoVerificacaoAtualizacao> VerificarAtualizacaoAceAsync(string versaoAtual, CancellationToken ct = default)
        => Task.FromResult(new ResultadoVerificacaoAtualizacao("ace", versaoAtual, "9.9.9", Disponivel: true, PodeAutoAtualizar: false));
    public Task<ResultadoVerificacaoAtualizacao> VerificarAtualizacaoTradutorAsync(CancellationToken ct = default)
        => Task.FromResult(new ResultadoVerificacaoAtualizacao("tradutor", "1.0.0", "1.0.0", Disponivel: false, PodeAutoAtualizar: false));
    public Task<PlanoAplicacaoAtualizacao> PrepararAtualizacaoAceAsync(ResultadoVerificacaoAtualizacao resultado, Action<double, string>? aoProgredir = null, CancellationToken ct = default)
        => Task.FromResult(new PlanoAplicacaoAtualizacao(resultado.VersaoDisponivel, "pastaApp", "staging", "extraido", "zip", "sha"));
    public bool AplicarAtualizacaoAce(PlanoAplicacaoAtualizacao plano) { Aplicou = true; return true; }
    public Task<string> AtualizarTradutorAsync(Action<double, string>? aoProgredir = null, CancellationToken ct = default)
        => Task.FromResult(@"C:\bin\TradutorLegendas.exe");
}

internal sealed class FakeToolInstallerDesktop : IToolInstallerPort
{
    public string WingetIdMpchc => "clsid2.mpc-hc";
    public string WingetIdQBittorrent => "qBittorrent.qBittorrent";
    public string WingetIdMkvToolNix => "MoritzBunkus.MKVToolNix";
    public Task<string> BaixarTradutorAsync(Action<double, string>? aoProgredir = null, CancellationToken ct = default) => Task.FromResult(@"C:\bin\TradutorLegendas.exe");
    public Task<string> BaixarMpchcPortatilAsync(Action<double, string>? aoProgredir = null, CancellationToken ct = default) => Task.FromResult(@"C:\bin\mpc-hc\mpc-hc64.exe");
    public Task<bool> InstalarViaWingetAsync(string pacoteId, CancellationToken ct = default) => Task.FromResult(true);
    public bool ConfigurarWebServerMpchcSistema() => true;
}

internal sealed class FakeLauncherDesktop : ISystemLauncherPort
{
    public List<string> PastasAbertas { get; } = [];
    public List<string> UrlsAbertas { get; } = [];
    public bool AbrirPasta(string pasta) { PastasAbertas.Add(pasta); return true; }
    public bool AbrirUrl(string url) { UrlsAbertas.Add(url); return true; }
}

internal sealed class FakeAdapterFactoryDesktop(IDownloaderPort dl, IPostProcessorPort pp, IPlayerPort pl) : IAdapterFactoryPort
{
    public ICoverCachePort CriarCoverCache(ConfiguracaoSistema cfg) => throw new NotImplementedException();
    public IMetadataPort CriarMetadata(ConfiguracaoSistema cfg, ICoverCachePort coverCache) => throw new NotImplementedException();
    public IIndexerPort CriarIndexer(ConfiguracaoSistema cfg) => throw new NotImplementedException();
    public IDownloaderPort CriarDownloader(ConfiguracaoSistema cfg) => dl;
    public IPostProcessorPort CriarPostProcessor(ConfiguracaoSistema cfg) => pp;
    public IPlayerPort CriarPlayer(ConfiguracaoSistema cfg) => pl;
    public ISynopsisTranslatorPort CriarSynopsisTranslator(ConfiguracaoSistema cfg) => new FakeTranslatorDesktop();
    public (IDownloaderPort? Downloader, IPostProcessorPort? PostProcessor, IPlayerPort? Player) RecarregarSeConcreto(
        ConfiguracaoSistema cfg, IDownloaderPort downloader, IPostProcessorPort postProcessor, IPlayerPort player)
        => (dl, pp, pl);
}
