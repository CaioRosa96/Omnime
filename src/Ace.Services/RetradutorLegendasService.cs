using Ace.Domain;
using Ace.Ports;

namespace Ace.Services;

/// <summary>Isola a regra de retradução de legendas, backup temporário e restauração em falha.</summary>
public sealed class RetradutorLegendasService
{
    private readonly IRepositoryPort _repo;
    private readonly IFileSystemPort _fs;
    private readonly Func<TrackedEpisode, string, bool, bool, CancellationToken, Task<TrackedEpisode>> _executarPosProcessamento;
    private readonly Func<TrackedEpisode, string, TrackedEpisode> _marcarErroFatal;
    private IDownloaderPort _downloader;
    private string _libraryDir;

    public RetradutorLegendasService(
        IRepositoryPort repo,
        IDownloaderPort downloader,
        IFileSystemPort fileSystem,
        string libraryDir,
        Func<TrackedEpisode, string, bool, bool, CancellationToken, Task<TrackedEpisode>> executarPosProcessamentoAsync,
        Func<TrackedEpisode, string, TrackedEpisode> marcarErroFatal)
    {
        _repo = repo;
        _downloader = downloader;
        _fs = fileSystem;
        _libraryDir = libraryDir;
        _executarPosProcessamento = executarPosProcessamentoAsync;
        _marcarErroFatal = marcarErroFatal;
    }

    public void DefinirLibraryDir(string novoDir) => _libraryDir = novoDir;

    public void DefinirDownloader(IDownloaderPort downloader) => _downloader = downloader;

    public async Task<TrackedEpisode> ForcarTraducaoEpisodioAsync(
        TrackedEpisode ep,
        CancellationToken ct = default)
    {
        var caminhoAntigo = ep.ProcessedFilePath;
        string? caminhoRenomeado = null;

        if (!string.IsNullOrWhiteSpace(caminhoAntigo)
            && _fs.ArquivoExiste(caminhoAntigo)
            && CaminhosPipeline.PodeModificarArquivoBiblioteca(caminhoAntigo, ep.RawFilePath, _libraryDir).PodeModificar)
        {
            var candidato = CaminhosPipeline.GerarCaminhoLegendaErrada(caminhoAntigo, _fs);
            try
            {
                _fs.MoverArquivo(caminhoAntigo, candidato, overwrite: true);
                caminhoRenomeado = candidato;
            }
            catch (Exception exc)
            {
                var atualizado = ep with { ErrorMessage = $"Falha ao renomear arquivo atual: {exc.Message}" };
                _repo.SalvarEpisodio(atualizado);
                return atualizado;
            }
        }

        var (fontePath, usouRenomeado) = await ResolverFonteRetraducaoAsync(ep, caminhoRenomeado, caminhoAntigo, ct)
            .ConfigureAwait(false);
        if (string.IsNullOrWhiteSpace(fontePath))
        {
            RestaurarArquivoRenomeado(caminhoRenomeado, caminhoAntigo);
            return _marcarErroFatal(ep, "Arquivo de vídeo não encontrado para retraduzir legenda.");
        }

        var epTrad = ep with { Status = EpisodeStatus.TraduzindoLegenda, ErrorMessage = null };
        _repo.SalvarEpisodio(epTrad);
        var resultado = await _executarPosProcessamento(epTrad, fontePath, false, usouRenomeado, ct)
            .ConfigureAwait(false);

        if (resultado.Status == EpisodeStatus.ProntoParaAssistir
            && !string.IsNullOrWhiteSpace(resultado.ProcessedFilePath)
            && _fs.ArquivoExiste(resultado.ProcessedFilePath))
        {
            return ConcluirSubstituicaoRetraducao(resultado, caminhoRenomeado);
        }

        if (!string.IsNullOrWhiteSpace(caminhoRenomeado)
            && _fs.ArquivoExiste(caminhoRenomeado)
            && !string.IsNullOrWhiteSpace(caminhoAntigo)
            && !_fs.ArquivoExiste(caminhoAntigo))
        {
            if (RestaurarArquivoRenomeado(caminhoRenomeado, caminhoAntigo))
            {
                resultado = resultado with { ProcessedFilePath = caminhoAntigo };
                _repo.SalvarEpisodio(resultado);
            }
        }
        return resultado;
    }

    private async Task<(string? FontePath, bool UsouRenomeado)> ResolverFonteRetraducaoAsync(
        TrackedEpisode ep,
        string? caminhoRenomeado,
        string? caminhoAntigo,
        CancellationToken ct)
    {
        if (!string.IsNullOrWhiteSpace(ep.RawFilePath) && _fs.ArquivoExiste(ep.RawFilePath))
        {
            return (ep.RawFilePath, false);
        }
        if (!string.IsNullOrEmpty(ep.TorrentHash))
        {
            var obra = _repo.ObterObra(ep.AnilistId);
            var seasonNum = CoordenadorBatchesService.ObterTemporadaObra(_repo, obra);
            var candRaw = await _downloader.ObterArquivoEpisodioAsync(ep.TorrentHash, ep.EpisodeNumber, seasonNum, ct)
                .ConfigureAwait(false);
            if (!string.IsNullOrWhiteSpace(candRaw) && _fs.ArquivoExiste(candRaw))
            {
                return (candRaw, false);
            }
        }
        if (!string.IsNullOrWhiteSpace(caminhoRenomeado) && _fs.ArquivoExiste(caminhoRenomeado))
        {
            return (caminhoRenomeado, true);
        }
        if (!string.IsNullOrWhiteSpace(caminhoAntigo) && _fs.ArquivoExiste(caminhoAntigo))
        {
            return (caminhoAntigo, true);
        }
        return (null, false);
    }

    private bool RestaurarArquivoRenomeado(string? caminhoRenomeado, string? caminhoAntigo)
    {
        if (!string.IsNullOrWhiteSpace(caminhoRenomeado)
            && _fs.ArquivoExiste(caminhoRenomeado)
            && !string.IsNullOrWhiteSpace(caminhoAntigo)
            && !_fs.ArquivoExiste(caminhoAntigo))
        {
            try
            {
                _fs.MoverArquivo(caminhoRenomeado, caminhoAntigo, overwrite: true);
                return true;
            }
            catch
            {
                return false;
            }
        }
        return false;
    }

    private TrackedEpisode ConcluirSubstituicaoRetraducao(TrackedEpisode resultado, string? caminhoRenomeado)
    {
        var caminhoFinal = resultado.ProcessedFilePath!;
        if (!string.IsNullOrWhiteSpace(caminhoRenomeado)
            && _fs.ArquivoExiste(caminhoRenomeado)
            && !string.Equals(Path.GetFullPath(caminhoRenomeado), Path.GetFullPath(caminhoFinal), StringComparison.OrdinalIgnoreCase))
        {
            try
            {
                _fs.RemoverArquivo(caminhoRenomeado);
            }
            catch
            {
                // Mantém execução resiliente mesmo se remoção posterior falhar.
            }
        }

        if (Path.GetFileName(caminhoFinal).Contains("_legenda_errada", StringComparison.OrdinalIgnoreCase))
        {
            var caminhoLimpo = CaminhosPipeline.LimparNomePosRetraducao(caminhoFinal);
            if (!string.Equals(Path.GetFullPath(caminhoLimpo), Path.GetFullPath(caminhoFinal), StringComparison.OrdinalIgnoreCase))
            {
                try
                {
                    _fs.MoverArquivo(caminhoFinal, caminhoLimpo, overwrite: true);
                    caminhoFinal = caminhoLimpo;
                }
                catch
                {
                    // Mantém caminho atual se renomeação final falhar.
                }
            }
        }

        if (caminhoFinal != resultado.ProcessedFilePath)
        {
            resultado = resultado with { ProcessedFilePath = caminhoFinal };
            _repo.SalvarEpisodio(resultado);
        }
        return resultado;
    }
}
