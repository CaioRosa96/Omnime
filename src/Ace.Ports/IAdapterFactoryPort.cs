namespace Ace.Ports;

/// <summary>Contrato para criação e recarga de adaptadores a partir de ConfiguracaoSistema.</summary>
public interface IAdapterFactoryPort
{
    ICoverCachePort CriarCoverCache(ConfiguracaoSistema cfg);

    IMetadataPort CriarMetadata(ConfiguracaoSistema cfg, ICoverCachePort coverCache);

    IIndexerPort CriarIndexer(ConfiguracaoSistema cfg);

    IDownloaderPort CriarDownloader(ConfiguracaoSistema cfg);

    IPostProcessorPort CriarPostProcessor(ConfiguracaoSistema cfg);

    IPlayerPort CriarPlayer(ConfiguracaoSistema cfg);

    ISynopsisTranslatorPort CriarSynopsisTranslator(ConfiguracaoSistema cfg);

    (IDownloaderPort? Downloader, IPostProcessorPort? PostProcessor, IPlayerPort? Player)
        RecarregarSeConcreto(
            ConfiguracaoSistema cfg,
            IDownloaderPort downloader,
            IPostProcessorPort postProcessor,
            IPlayerPort player);
}
