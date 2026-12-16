using Ace.Domain;
using Ace.Ports;

namespace Ace.Services;

/// <summary>Verifica episódios marcados como PRONTO_PARA_ASSISTIR cujo arquivo sumiu e os reprocessa.</summary>
public sealed class AuditoriaBibliotecaService
{
    private readonly IRepositoryPort _repo;
    private readonly IFileSystemPort _fs;
    private IDownloaderPort _downloader;

    public AuditoriaBibliotecaService(
        IRepositoryPort repo,
        IDownloaderPort downloader,
        IFileSystemPort fileSystem)
    {
        _repo = repo;
        _downloader = downloader;
        _fs = fileSystem;
    }

    public void DefinirDownloader(IDownloaderPort downloader) => _downloader = downloader;

    public async Task<List<TrackedEpisode>> AuditarEReprocessarAsync(
        HashSet<string> processadosIds,
        Func<TrackedEpisode, string, CancellationToken, Task<TrackedEpisode>> executarPosProcessamentoAsync,
        CancellationToken ct = default)
    {
        var reprocessados = new List<TrackedEpisode>();
        foreach (var ep in _repo.ListarEpisodios(status: EpisodeStatus.ProntoParaAssistir))
        {
            if (processadosIds.Contains(ep.EpisodeId))
            {
                continue;
            }
            if (!string.IsNullOrWhiteSpace(ep.ProcessedFilePath) && _fs.ArquivoExiste(ep.ProcessedFilePath))
            {
                continue;
            }

            var rawRec = !string.IsNullOrWhiteSpace(ep.RawFilePath) && _fs.ArquivoExiste(ep.RawFilePath)
                ? ep.RawFilePath
                : null;

            if (rawRec is null && !string.IsNullOrEmpty(ep.TorrentHash))
            {
                var obra = _repo.ObterObra(ep.AnilistId);
                var seasonNum = CoordenadorBatchesService.ObterTemporadaObra(_repo, obra);
                var candRaw = await _downloader.ObterArquivoEpisodioAsync(
                    ep.TorrentHash, ep.EpisodeNumber, seasonNum, ct).ConfigureAwait(false);
                if (!string.IsNullOrWhiteSpace(candRaw) && _fs.ArquivoExiste(candRaw))
                {
                    rawRec = candRaw;
                }
            }

            if (!string.IsNullOrWhiteSpace(rawRec))
            {
                var epTrad = ep with
                {
                    Status = EpisodeStatus.TraduzindoLegenda,
                    RawFilePath = rawRec,
                    ErrorMessage = null,
                };
                _repo.SalvarEpisodio(epTrad);
                processadosIds.Add(ep.EpisodeId);
                reprocessados.Add(await executarPosProcessamentoAsync(epTrad, rawRec, ct).ConfigureAwait(false));
            }
            else
            {
                var epAusente = ep with
                {
                    Status = EpisodeStatus.AtrasadoOuErro,
                    ProcessedFilePath = null,
                    RawFilePath = null,
                    TorrentHash = null,
                    ErrorMessage = "Arquivo de vídeo não encontrado no disco. Clique em Buscar Agora ou Marcar Assistido.",
                };
                _repo.SalvarEpisodio(epAusente);
                _repo.LimparArquivoProcessado(ep.EpisodeId, limparRaw: true);
                reprocessados.Add(epAusente);
            }
        }
        return reprocessados;
    }
}
