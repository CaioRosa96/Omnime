using Ace.Adapters.Integrations;
using Ace.Adapters.Persistence;
using Ace.Adapters.System;
using Ace.Ports;

namespace Ace.Desktop.Infra;

/// <summary>Fábrica e recarregador a quente de adaptadores concretos a partir de ConfiguracaoSistema.</summary>
public sealed class AceAdapterFactory : IAdapterFactoryPort
{
    private readonly DetectorFerramentas _detector;
    private readonly string _diretorioProjeto;
    private readonly Action<string>? _log;

    public AceAdapterFactory(DetectorFerramentas detector, string diretorioProjeto, Action<string>? log = null)
    {
        _detector = detector ?? throw new ArgumentNullException(nameof(detector));
        _log = log;
        _diretorioProjeto = string.IsNullOrWhiteSpace(diretorioProjeto)
            ? AppContext.BaseDirectory
            : Path.GetFullPath(diretorioProjeto);
    }

    public ICoverCachePort CriarCoverCache(ConfiguracaoSistema cfg)
        => new LocalCoverCacheAdapter(cfg.CapasDir);

    public IMetadataPort CriarMetadata(ConfiguracaoSistema cfg, ICoverCachePort coverCache)
        => new AniListGraphQlAdapter(coverCache, cfg.AnilistApiUrl);

    public IIndexerPort CriarIndexer(ConfiguracaoSistema cfg)
        => new IndexerDubladoComposto(
            new NyaaRssAdapter(cfg.NyaaRssUrl),
            new AnimeFireAdapter(cfg.AnimeFireUrl),
            _log);

    public IDownloaderDiretoPort CriarDownloaderDireto() => new DownloadDiretoAdapter();

    public IDownloaderPort CriarDownloader(ConfiguracaoSistema cfg)
        => new QBittorrentWebUiAdapter(cfg.QbUrl, cfg.QbUsername, cfg.QbPassword, cfg.QbCategory);

    public IPostProcessorPort CriarPostProcessor(ConfiguracaoSistema cfg)
    {
        var tdlDet = _detector.DetectarTradutor();
        var mkvDet = _detector.DetectarMkvToolNix();
        var tradConfigOk = !string.IsNullOrWhiteSpace(cfg.TradutorExePath) && File.Exists(cfg.TradutorExePath);
        var tradExe = tradConfigOk ? cfg.TradutorExePath : tdlDet.Caminho;
        var pyConfigOk = !string.IsNullOrWhiteSpace(cfg.TradutorPythonPath) && File.Exists(cfg.TradutorPythonPath);
        var pyPath = pyConfigOk ? cfg.TradutorPythonPath : tdlDet.PythonPath;
        var mkvExe = mkvDet.Encontrado ? mkvDet.Caminho : null;
        return new TdlCliSidecarAdapter(tradExe, pyPath, _diretorioProjeto, mkvExe);
    }

    public IPlayerPort CriarPlayer(ConfiguracaoSistema cfg)
    {
        var mpcDet = _detector.DetectarMpchc();
        var mpcConfigOk = !string.IsNullOrWhiteSpace(cfg.MpchcExePath) && File.Exists(cfg.MpchcExePath);
        var mpcExe = mpcConfigOk ? cfg.MpchcExePath : mpcDet.Caminho;
        return new MpcHcWindowsAdapter(mpcExe);
    }

    public ISynopsisTranslatorPort CriarSynopsisTranslator(ConfiguracaoSistema cfg)
        => new GoogleTranslateAdapter();

    public (IDownloaderPort? Downloader, IPostProcessorPort? PostProcessor, IPlayerPort? Player)
        RecarregarSeConcreto(
            ConfiguracaoSistema cfg,
            IDownloaderPort downloader,
            IPostProcessorPort postProcessor,
            IPlayerPort player)
    {
        IDownloaderPort? novoDl = null;
        if (downloader is QBittorrentWebUiAdapter dlAntigo)
        {
            novoDl = CriarDownloader(cfg);
            dlAntigo.Dispose();
        }

        IPostProcessorPort? novoPp = null;
        if (postProcessor is TdlCliSidecarAdapter)
        {
            novoPp = CriarPostProcessor(cfg);
        }

        IPlayerPort? novoPlayer = null;
        if (player is MpcHcWindowsAdapter playerAntigo)
        {
            novoPlayer = CriarPlayer(cfg);
            playerAntigo.Dispose();
        }

        return (novoDl, novoPp, novoPlayer);
    }
}
