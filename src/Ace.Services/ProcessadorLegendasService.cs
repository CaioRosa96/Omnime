using Ace.Domain;
using Ace.Ports;

namespace Ace.Services;

/// <summary>Encapsula a execução do pós-processador de legendas e persistência do resultado na Biblioteca.</summary>
public sealed class ProcessadorLegendasService
{
    private readonly IRepositoryPort _repo;
    private readonly IFileSystemPort _fs;
    private IPostProcessorPort _postProcessor;
    private string _libraryDir;
    private readonly int _maxRetries;

    public ProcessadorLegendasService(
        IRepositoryPort repo,
        IPostProcessorPort postProcessor,
        IFileSystemPort fileSystem,
        string libraryDir,
        int maxRetries = 10)
    {
        _repo = repo;
        _postProcessor = postProcessor;
        _fs = fileSystem;
        _libraryDir = libraryDir;
        _maxRetries = Math.Max(1, maxRetries);
    }

    public void DefinirLibraryDir(string novoDir) => _libraryDir = novoDir;

    public void DefinirPostProcessor(IPostProcessorPort postProcessor) => _postProcessor = postProcessor;

    public async Task<TrackedEpisode> ExecutarAsync(
        TrackedEpisode ep,
        string rawPath,
        bool skipIfTargetExists = true,
        bool preservarRawExistente = false,
        CancellationToken ct = default)
    {
        var obra = _repo.ObterObra(ep.AnilistId);
        var canonical = obra?.CanonicalTitle ?? $"Anime {ep.AnilistId}";
        var profile = obra?.Profile ?? new SearchProfile();
        var pastaDestino = Path.Combine(_libraryDir, CaminhosPipeline.SanitizarNomePasta(canonical));
        _fs.GarantirDiretorio(pastaDestino);
        var rawParaBanco = preservarRawExistente ? ep.RawFilePath : rawPath;

        var res = await _postProcessor.ProcessarEpisodioAsync(
            new PostProcessRequest(
                InputMkvPath: rawPath,
                OutputDir: pastaDestino,
                CanonicalAnimeTitle: canonical,
                AnilistId: ep.AnilistId,
                TargetLang: profile.TargetSubtitleLang,
                EnableWhisper: profile.EnableWhisper,
                SkipIfTargetExists: skipIfTargetExists,
                Overwrite: true),
            ct).ConfigureAwait(false);

        if (res.SkippedAlreadyExists)
        {
            var destinoCopia = Path.Combine(pastaDestino, Path.GetFileName(rawPath));
            try
            {
                if (!_fs.CriarHardlinkOuCopiar(rawPath, destinoCopia)
                    || !_fs.ArquivoExiste(destinoCopia)
                    || _fs.ObterTamanhoArquivo(destinoCopia) <= 0)
                {
                    return MarcarErroFatal(ep, $"Falha ao vincular/copiar arquivo para a biblioteca: {destinoCopia}");
                }
                return SalvarPronto(ep, rawParaBanco, destinoCopia, "ORIGINAL_PT");
            }
            catch (Exception exc)
            {
                return MarcarErroFatal(ep, $"Falha ao copiar arquivo para a biblioteca: {exc.Message}");
            }
        }

        if (res.Success)
        {
            var finalPath = string.IsNullOrWhiteSpace(res.OutputVideoPath)
                ? Path.Combine(pastaDestino, Path.GetFileName(rawPath))
                : res.OutputVideoPath;

            if (string.IsNullOrWhiteSpace(finalPath)
                || !_fs.ArquivoExiste(finalPath)
                || _fs.ObterTamanhoArquivo(finalPath) <= 0)
            {
                return RegistrarTentativaOuErro(
                    ep,
                    EpisodeStatus.TraduzindoLegenda,
                    $"Arquivo final não encontrado na biblioteca: {finalPath}");
            }
            return SalvarPronto(ep, rawParaBanco, finalPath, "TDL");
        }

        if (res.ShouldRetry)
        {
            return RegistrarTentativaOuErro(
                ep,
                EpisodeStatus.TraduzindoLegenda,
                res.ErrorMessage ?? "Falha temporária na tradução.");
        }

        return MarcarErroFatal(ep, res.ErrorMessage ?? "Falha no pós-processamento da legenda.");
    }

    public TrackedEpisode SalvarPronto(
        TrackedEpisode ep,
        string? rawPath,
        string processedPath,
        string? fonteLegenda = null)
    {
        var fonte = !string.IsNullOrWhiteSpace(fonteLegenda)
            ? fonteLegenda
            : (string.IsNullOrWhiteSpace(ep.FonteLegenda) ? "PENDENTE" : ep.FonteLegenda);

        var final = ep with
        {
            Status = EpisodeStatus.ProntoParaAssistir,
            RawFilePath = rawPath,
            ProcessedFilePath = processedPath,
            FonteLegenda = fonte,
            EmSubstituicao = false,
            ErrorMessage = null,
        };
        _repo.SalvarEpisodio(final);
        return final;
    }

    public TrackedEpisode RegistrarTentativaOuErro(
        TrackedEpisode ep,
        EpisodeStatus statusContinuacao,
        string mensagem)
    {
        var novoRetry = ep.RetryCount + 1;
        var novoStatus = novoRetry >= _maxRetries ? EpisodeStatus.AtrasadoOuErro : statusContinuacao;
        var atualizado = ep with
        {
            Status = novoStatus,
            RetryCount = novoRetry,
            ErrorMessage = mensagem,
        };
        _repo.SalvarEpisodio(atualizado);
        return atualizado;
    }

    public TrackedEpisode MarcarErroFatal(TrackedEpisode ep, string mensagem)
    {
        var atualizado = ep with
        {
            Status = EpisodeStatus.AtrasadoOuErro,
            ErrorMessage = mensagem,
        };
        _repo.SalvarEpisodio(atualizado);
        return atualizado;
    }
}
