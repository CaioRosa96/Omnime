using Ace.Domain;

namespace Ace.Ports;

/// <summary>Contrato formal para enfileiramento e monitoramento de downloads torrent.</summary>
public interface IDownloaderPort
{
    Task<bool> EstaOnlineAsync(CancellationToken ct = default);

    Task<string?> AdicionarTorrentAsync(
        string magnetUrl,
        string? savePath = null,
        string? category = null,
        CancellationToken ct = default);

    Task<TorrentStatus?> ObterStatusTorrentAsync(string torrentHash, CancellationToken ct = default);

    Task<IReadOnlyDictionary<string, TorrentStatus>> ObterStatusTorrentsEmLoteAsync(
        IEnumerable<string> torrentHashes,
        CancellationToken ct = default);

    Task<IReadOnlyList<TorrentFileEntry>> ListarArquivosTorrentAsync(
        string torrentHash,
        CancellationToken ct = default);

    Task<bool> DefinirPrioridadeArquivosAsync(
        string torrentHash,
        IEnumerable<int> fileIds,
        int priority,
        CancellationToken ct = default);

    Task<string?> ObterArquivoPrincipalAsync(string torrentHash, CancellationToken ct = default);

    Task<string?> ObterArquivoEpisodioAsync(
        string torrentHash,
        double episodeNumber,
        int? seasonNumber = null,
        CancellationToken ct = default);

    Task<bool> EstaConcluidoParaProcessamentoAsync(
        string torrentHash,
        double? episodeNumber = null,
        CancellationToken ct = default);

    Task<bool> MoverTorrentAsync(string torrentHash, string novoSavePath, CancellationToken ct = default);

    Task<bool> RemoverTorrentAsync(
        string torrentHash,
        bool apagarDados = false,
        CancellationToken ct = default);
}

/// <summary>Extensão opcional para diagnóstico granular e encerramento gracioso do cliente.</summary>
public interface IDownloaderDiagnosticsPort
{
    Task<DiagnosticoConexaoDownloader> DiagnosticarConexaoAsync(CancellationToken ct = default);

    Task<bool> EncerrarAplicacaoAsync(CancellationToken ct = default);
}
