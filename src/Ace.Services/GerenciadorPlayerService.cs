using Ace.Domain;
using Ace.Ports;

namespace Ace.Services;

/// <summary>Controla ciclo de vida do player externo, check-in >= 85% e exclusão segura de vídeo.</summary>
public sealed class GerenciadorPlayerService
{
    private readonly IRepositoryPort _repo;
    private readonly IFileSystemPort _fs;
    private readonly Action<AppEvent> _emitirEvento;
    private readonly Func<bool> _autoDeleteProvider;
    private IPlayerPort _player;
    private IDownloaderPort? _downloader;
    private string _libraryDir;
    private string? _tempDownloadsDir;

    public string? ActivePlayerEpisodeId { get; private set; }

    public GerenciadorPlayerService(
        IRepositoryPort repo,
        IPlayerPort player,
        IFileSystemPort fileSystem,
        string libraryDir,
        Action<AppEvent> emitirEvento,
        Func<bool>? autoDeleteProvider = null,
        IDownloaderPort? downloader = null,
        string? tempDownloadsDir = null)
    {
        _repo = repo;
        _player = player;
        _fs = fileSystem;
        _libraryDir = libraryDir;
        _emitirEvento = emitirEvento;
        _autoDeleteProvider = autoDeleteProvider ?? (() => false);
        _downloader = downloader;
        _tempDownloadsDir = tempDownloadsDir;
    }

    public void DefinirLibraryDir(string novoDir) => _libraryDir = novoDir;

    public void DefinirTempDownloadsDir(string? novoDir) => _tempDownloadsDir = novoDir;

    public void DefinirPlayer(IPlayerPort player) => _player = player;

    public void DefinirDownloader(IDownloaderPort? downloader) => _downloader = downloader;

    public async Task<bool> ReproduzirEpisodioAsync(
        string episodeId,
        bool fromBeginning = false,
        CancellationToken ct = default)
    {
        var ep = _repo.ObterEpisodio(episodeId);
        if (ep is null || string.IsNullOrWhiteSpace(ep.ProcessedFilePath))
        {
            return false;
        }

        var reiniciar = fromBeginning
            || ep.IsWatched
            || ep.Status == EpisodeStatus.Assistido
            || ep.PlaybackRatio >= Formatadores.LimiarAssistidoRatio;

        var startMs = reiniciar ? 0 : ep.PlaybackPositionMs;
        if (!await _player.ReproduzirAsync(ep.ProcessedFilePath, startMs, ct).ConfigureAwait(false))
        {
            return false;
        }

        ActivePlayerEpisodeId = episodeId;
        if (ep.Status == EpisodeStatus.ProntoParaAssistir)
        {
            _repo.SalvarEpisodio(ep.ComStatus(EpisodeStatus.EmAndamento));
        }

        var novos = await GerenciadorOnDemandService.VerificarEAvancarJanelaAsync(
            ep.AnilistId, _repo, downloader: _downloader, ct: ct).ConfigureAwait(false);
        foreach (var n in novos)
        {
            _emitirEvento(new EpisodioAtualizado(n));
        }
        return true;
    }

    public async Task<TrackedEpisode?> MonitorarSessaoPlayerAtivaAsync(CancellationToken ct = default)
    {
        var epId = ActivePlayerEpisodeId;
        if (string.IsNullOrEmpty(epId))
        {
            return null;
        }

        var epAtual = _repo.ObterEpisodio(epId);
        if (epAtual is null)
        {
            ActivePlayerEpisodeId = null;
            return null;
        }

        var status = await _player.ObterStatusReproducaoAsync(ct).ConfigureAwait(false);
        var mesmoArquivo = ArquivoCorrespondeAoEpisodio(status.Filepath, epAtual);
        TrackedEpisode? atualizado = null;

        if (status.PositionMs > 0 && mesmoArquivo)
        {
            var dur = status.DurationMs > 0 ? status.DurationMs : epAtual.DurationMs;
            bool? assistido = Formatadores.AtingiuLimiarAssistido(status.PositionMs, dur) ? true : null;
            _repo.AtualizarReproducao(epId, status.PositionMs, dur, assistido);
            atualizado = _repo.ObterEpisodio(epId);
        }

        if (!status.IsRunning || (!string.IsNullOrEmpty(status.Filepath) && !mesmoArquivo))
        {
            ActivePlayerEpisodeId = null;
            var epFinal = atualizado ?? epAtual;
            if (mesmoArquivo
                && epFinal.IsWatched
                && !string.IsNullOrWhiteSpace(epFinal.ProcessedFilePath)
                && _autoDeleteProvider())
            {
                atualizado = await ConcluirEpisodioAsync(epId, excluirVideo: true, ct).ConfigureAwait(false);
            }
        }
        return atualizado;
    }

    public void EncerrarPlayerAtivoSeEpisodio(string episodeId)
    {
        if (ActivePlayerEpisodeId == episodeId)
        {
            try
            {
                _player.Parar();
            }
            catch
            {
                // Ignora falhas ao encerrar player externo.
            }
            ActivePlayerEpisodeId = null;
        }
    }

    public async Task<bool> ExcluirVideoBibliotecaAsync(TrackedEpisode ep, CancellationToken ct = default)
    {
        if (!string.IsNullOrWhiteSpace(ep.ProcessedFilePath))
        {
            var (pode, motivo) = CaminhosPipeline.PodeModificarArquivoBiblioteca(
                ep.ProcessedFilePath, ep.RawFilePath, _libraryDir, _tempDownloadsDir);
            if (!pode)
            {
                _emitirEvento(new LogEmitido("WARNING", $"[SEGURANCA] Exclusão bloqueada: {motivo}"));
                return false;
            }

            EncerrarPlayerAtivoSeEpisodio(ep.EpisodeId);
            try
            {
                if (_fs.ArquivoExiste(ep.ProcessedFilePath))
                {
                    _fs.RemoverArquivo(ep.ProcessedFilePath);
                    _emitirEvento(new LogEmitido("INFO", $"Arquivo de vídeo excluído: {ep.ProcessedFilePath}"));
                }
            }
            catch (Exception exc)
            {
                _emitirEvento(new LogEmitido("WARNING", $"Aviso: Não foi possível excluir o vídeo {ep.ProcessedFilePath}: {exc.Message}"));
                return false;
            }
        }

        var limparRaw = false;
        if (!string.IsNullOrWhiteSpace(ep.TorrentHash) || !string.IsNullOrWhiteSpace(ep.RawFilePath))
        {
            var (removidoTemp, _) = await LimpezaDownloadsHelper.RemoverTorrentETempSeExclusivoAsync(
                _repo,
                _downloader,
                _fs,
                ep.TorrentHash,
                ep.RawFilePath,
                _libraryDir,
                _tempDownloadsDir,
                ignorarEpisodeIds: new HashSet<string>(StringComparer.Ordinal) { ep.EpisodeId },
                ct: ct).ConfigureAwait(false);
            limparRaw = removidoTemp;
        }

        if (!string.IsNullOrWhiteSpace(ep.ProcessedFilePath) || limparRaw)
        {
            _repo.LimparArquivoProcessado(ep.EpisodeId, limparRaw);
        }
        return true;
    }

    public async Task<TrackedEpisode?> ConcluirEpisodioAsync(
        string episodeId,
        bool excluirVideo = false,
        CancellationToken ct = default)
    {
        var ep = _repo.ObterEpisodio(episodeId);
        if (ep is null)
        {
            return null;
        }

        if (excluirVideo
            && (!string.IsNullOrWhiteSpace(ep.ProcessedFilePath)
                || !string.IsNullOrWhiteSpace(ep.RawFilePath)
                || !string.IsNullOrWhiteSpace(ep.TorrentHash)))
        {
            await ExcluirVideoBibliotecaAsync(ep, ct).ConfigureAwait(false);
        }

        var epAtualizado = _repo.ObterEpisodio(episodeId) ?? ep;
        var novo = epAtualizado with
        {
            IsWatched = true,
            Status = EpisodeStatus.Assistido,
            ErrorMessage = null,
        };
        _repo.SalvarEpisodio(novo);
        _emitirEvento(new EpisodioAtualizado(novo));

        var novos = await GerenciadorOnDemandService.VerificarEAvancarJanelaAsync(
            ep.AnilistId, _repo, downloader: _downloader, ct: ct).ConfigureAwait(false);
        foreach (var n in novos)
        {
            _emitirEvento(new EpisodioAtualizado(n));
        }
        return novo;
    }

    public async Task<TrackedEpisode?> AlternarEpisodioAssistidoAsync(
        string episodeId,
        bool watched,
        DateTimeOffset? agoraUtc = null,
        CancellationToken ct = default)
    {
        var ep = _repo.ObterEpisodio(episodeId);
        if (ep is null)
        {
            return null;
        }

        var statusDesmarcado = !string.IsNullOrWhiteSpace(ep.ProcessedFilePath)
            ? EpisodeStatus.ProntoParaAssistir
            : (Formatadores.EpisodioLiberadoParaBusca(ep.AiringAtUtc, agoraUtc)
                ? EpisodeStatus.NaJanelaDeBusca
                : EpisodeStatus.AguardandoExibicao);

        var novo = ep with
        {
            IsWatched = watched,
            Status = watched ? EpisodeStatus.Assistido : statusDesmarcado,
            PlaybackPositionMs = watched ? ep.PlaybackPositionMs : 0,
            ErrorMessage = null,
        };
        _repo.SalvarEpisodio(novo);
        _emitirEvento(new EpisodioAtualizado(novo));

        if (watched)
        {
            var novos = await GerenciadorOnDemandService.VerificarEAvancarJanelaAsync(
                ep.AnilistId, _repo, agoraUtc, _downloader, ct).ConfigureAwait(false);
            foreach (var n in novos)
            {
                _emitirEvento(new EpisodioAtualizado(n));
            }
        }
        return novo;
    }

    private static bool ArquivoCorrespondeAoEpisodio(string? filepathPlayer, TrackedEpisode? ep)
    {
        if (string.IsNullOrWhiteSpace(filepathPlayer) || ep is null)
        {
            return true;
        }
        var caminhos = new[] { ep.ProcessedFilePath, ep.RawFilePath }
            .Where(c => !string.IsNullOrWhiteSpace(c))
            .Select(c => c!)
            .ToArray();
        if (caminhos.Length == 0)
        {
            return true;
        }

        var fpAbs = Path.GetFullPath(filepathPlayer);
        var fpBase = Path.GetFileName(filepathPlayer);
        foreach (var cam in caminhos)
        {
            if (string.Equals(fpAbs, Path.GetFullPath(cam), StringComparison.OrdinalIgnoreCase))
            {
                return true;
            }
            if (!string.IsNullOrEmpty(fpBase)
                && string.Equals(fpBase, Path.GetFileName(cam), StringComparison.OrdinalIgnoreCase))
            {
                return true;
            }
        }
        return false;
    }
}
