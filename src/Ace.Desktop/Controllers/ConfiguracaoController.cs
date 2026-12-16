using Ace.Adapters.System;
using Ace.Domain;
using Ace.Ports;
using Ace.Presentation;
using Ace.Services;

namespace Ace.Desktop.Controllers;

/// <summary>Subcontrolador de configurações, tema, agendador e recarga a quente de adaptadores.</summary>
public sealed partial class ConfiguracaoController : IConfiguracaoControllerPort
{
    private readonly IConfigStorePort _configStore;
    private readonly IAdapterFactoryPort _factory;
    private readonly IRepositoryPort _repo;
    private readonly AgendadorCiclos _agendador;
    private readonly DetectorFerramentas _detector;
    private readonly PipelineEpisodiosService _pipeline;
    private readonly GerenciadorPlayerService _playerMgr;
    private readonly CatalogoWatchlistService _catalogo;
    private readonly OtimizadorBibliotecaService _otimizador;
    private readonly StorageStatsService? _storageStats;
    private readonly TradutorSinopsesService? _tradutorSinopses;
    private readonly LimpezaOrfaosService? _limpeza;
    private readonly MigradorBibliotecaService? _migrador;
    private readonly SelecaoManualReleaseService? _selecaoManual;
    private readonly GerenciadorQBittorrentService? _qbService;
    private readonly ISystemLauncherPort? _launcher;
    private readonly Action<ConfiguracaoSistema, IDownloaderPort?, IPostProcessorPort?>? _aoRecarregarExtras;
    private DiagnosticoDevController? _diagDev;
    private readonly Func<bool> _qbOnlineProvider;
    private readonly Func<DiagnosticoConexaoDownloader?>? _qbDiagProvider;
    private readonly Func<IReadOnlyList<string>> _logsProvider;
    private readonly Func<string>? _nivelLogGetter;
    private readonly Action<string>? _nivelLogSetter;
    private readonly Action<string> _log;
    private readonly Action _notificarAtualizacao;

    public ConfiguracaoController(
        IConfigStorePort configStore,
        IAdapterFactoryPort factory,
        IRepositoryPort repo,
        AgendadorCiclos agendador,
        DetectorFerramentas detector,
        PipelineEpisodiosService pipeline,
        GerenciadorPlayerService playerMgr,
        CatalogoWatchlistService catalogo,
        OtimizadorBibliotecaService otimizador,
        IDownloaderPort downloaderInicial,
        IPostProcessorPort postProcessorInicial,
        IPlayerPort playerInicial,
        Func<bool> qbOnlineProvider,
        Func<IReadOnlyList<string>> logsProvider,
        Action<string> log,
        Action notificarAtualizacao,
        StorageStatsService? storageStats = null,
        TradutorSinopsesService? tradutorSinopses = null,
        LimpezaOrfaosService? limpeza = null,
        GerenciadorQBittorrentService? qbService = null,
        ISystemLauncherPort? launcher = null,
        SelecaoManualReleaseService? selecaoManual = null,
        Action<ConfiguracaoSistema, IDownloaderPort?, IPostProcessorPort?>? aoRecarregarExtras = null,
        MigradorBibliotecaService? migrador = null,
        Func<DiagnosticoConexaoDownloader?>? qbDiagProvider = null,
        Func<string>? nivelLogGetter = null,
        Action<string>? nivelLogSetter = null)
    {
        _configStore = configStore;
        _factory = factory;
        _repo = repo;
        _agendador = agendador;
        _detector = detector;
        _pipeline = pipeline;
        _playerMgr = playerMgr;
        _catalogo = catalogo;
        _otimizador = otimizador;
        _storageStats = storageStats;
        _tradutorSinopses = tradutorSinopses;
        _limpeza = limpeza;
        _migrador = migrador;
        _selecaoManual = selecaoManual;
        _qbService = qbService;
        _launcher = launcher;
        _aoRecarregarExtras = aoRecarregarExtras;
        DownloaderAtivo = downloaderInicial;
        PostProcessorAtivo = postProcessorInicial;
        PlayerAtivo = playerInicial;
        _qbOnlineProvider = qbOnlineProvider;
        _qbDiagProvider = qbDiagProvider;
        _logsProvider = logsProvider;
        _nivelLogGetter = nivelLogGetter;
        _nivelLogSetter = nivelLogSetter;
        _log = log;
        _notificarAtualizacao = notificarAtualizacao;
        ConfigAtual = configStore.Carregar();
    }

    public ConfiguracaoSistema ConfigAtual { get; private set; }
    public IDownloaderPort DownloaderAtivo { get; private set; }
    public IPostProcessorPort PostProcessorAtivo { get; private set; }
    public IPlayerPort PlayerAtivo { get; private set; }

    public ConfiguracaoSistema ObterConfiguracaoAtual() => ConfigAtual;

    public void AtualizarAutoDeleteWatched(bool ativo)
    {
        if (ConfigAtual.AutoDeleteWatchedVideo == ativo) { return; }
        SalvarConfiguracao(ConfigAtual with { AutoDeleteWatchedVideo = ativo });
    }

    public void SalvarConfiguracao(ConfiguracaoSistema novaConfig)
    {
        var cfgAnterior = ConfigAtual;
        var configNormalizada = NormalizarConfiguracaoQb(cfgAnterior, novaConfig);
        var encerrouGerenciado = cfgAnterior.QbModo == ModoQBittorrent.Gerenciado
            && configNormalizada.QbModo == ModoQBittorrent.Avancado;

        var caminhoEnv = Path.Combine(_configStore.ObterDiretorioProjeto(), ".env");
        _configStore.Salvar(caminhoEnv, configNormalizada);
        ConfigAtual = _configStore.Carregar();

        if (encerrouGerenciado && _qbService is not null)
        {
            _log("[INFO] Encerrando instância dedicada do ACE (qBittorrent) após troca para 1 instância única.");
            _ = Task.Run(() => _qbService.EncerrarSeGerenciado(cfgAnterior with { QbEncerrarAoSair = true }));
        }

        PropagarDiretorios(ConfigAtual);
        var (dl, pp, pl) = _factory.RecarregarSeConcreto(ConfigAtual, DownloaderAtivo, PostProcessorAtivo, PlayerAtivo);
        AplicarAdaptadoresRecarregados(ConfigAtual, dl, pp, pl);
        _nivelLogSetter?.Invoke(ConfigAtual.DevMode ? "DEBUG" : "INFO");

        _log("[INFO] Configurações salvas e adaptadores recarregados.");
        _notificarAtualizacao();
    }

    private static ConfiguracaoSistema NormalizarConfiguracaoQb(
        ConfiguracaoSistema anterior,
        ConfiguracaoSistema nova)
    {
        if (nova.QbModo == ModoQBittorrent.Avancado)
        {
            return nova with { QbEncerrarAoSair = false };
        }

        if (anterior.QbModo == ModoQBittorrent.Avancado
            && (string.IsNullOrWhiteSpace(nova.QbUrl)
                || nova.QbUrl.Trim().Contains(":8080", StringComparison.Ordinal)))
        {
            return nova with { QbUrl = "http://127.0.0.1:18080" };
        }

        return nova;
    }

    private void PropagarDiretorios(ConfiguracaoSistema cfg)
    {
        if (!string.IsNullOrWhiteSpace(cfg.LibraryDir))
        {
            Directory.CreateDirectory(cfg.LibraryDir);
            _pipeline.DefinirLibraryDir(cfg.LibraryDir);
            _playerMgr.DefinirLibraryDir(cfg.LibraryDir);
            _catalogo.DefinirLibraryDir(cfg.LibraryDir);
            _otimizador.DefinirLibraryDir(cfg.LibraryDir);
            _storageStats?.DefinirLibraryDir(cfg.LibraryDir);
            _selecaoManual?.DefinirLibraryDir(cfg.LibraryDir);
        }

        _pipeline.DefinirTempDownloadsDir(cfg.TempDownloadsDir);
        _playerMgr.DefinirTempDownloadsDir(cfg.TempDownloadsDir);
        _catalogo.DefinirTempDownloadsDir(cfg.TempDownloadsDir);
        _otimizador.DefinirTempDownloadsDir(cfg.TempDownloadsDir);
        _storageStats?.DefinirTempDownloadsDir(cfg.TempDownloadsDir);
        _limpeza?.DefinirLibraryDir(cfg.LibraryDir);
        _limpeza?.DefinirTempDownloadsDir(cfg.TempDownloadsDir);
        _migrador?.DefinirTempDownloadsDir(cfg.TempDownloadsDir);
        _selecaoManual?.DefinirTempDownloadsDir(cfg.TempDownloadsDir);
        _catalogo.DefinirCapasDir(cfg.CapasDir);
        _tradutorSinopses?.DefinirCapasDir(cfg.CapasDir);
    }

    private void AplicarAdaptadoresRecarregados(
        ConfiguracaoSistema cfg,
        IDownloaderPort? dl,
        IPostProcessorPort? pp,
        IPlayerPort? pl)
    {
        if (dl is not null)
        {
            DownloaderAtivo = dl;
            _pipeline.DefinirDownloader(dl);
            _playerMgr.DefinirDownloader(dl);
            _catalogo.DefinirDownloader(dl);
            _storageStats?.DefinirDownloader(dl);
            _limpeza?.DefinirDownloader(dl);
            _migrador?.DefinirDownloader(dl);
            _selecaoManual?.DefinirDownloader(dl);
        }
        if (pp is not null)
        {
            PostProcessorAtivo = pp;
            _pipeline.DefinirPostProcessor(pp);
        }
        if (pl is not null)
        {
            PlayerAtivo = pl;
            _playerMgr.DefinirPlayer(pl);
        }
        _aoRecarregarExtras?.Invoke(cfg, dl, pp);
    }
}
