using Ace.Domain;
using Ace.Ports;
using Ace.Presentation;
using Ace.Services;

namespace Ace.Desktop.Controllers;

/// <summary>Subcontrolador de execução de ciclos, busca/seleção manual e reprodução monitorada de episódios.</summary>
public sealed class EpisodiosController : IEpisodiosControllerPort, IDisposable
{
    private readonly CoordenadorCicloPipelineService _coordenador;
    private readonly GerenciadorPlayerService _playerMgr;
    private readonly IRepositoryPort? _repo;
    private readonly SelecaoManualReleaseService? _selecaoManual;
    private readonly SubstituicaoPtService? _substituicaoPt;
    private readonly Func<bool> _devModeProvider;
    private readonly Func<CancellationToken, Task<bool>> _atualizarQbOnlineAsync;
    private readonly Func<int?, bool>? _abrirPastaBiblioteca;
    private readonly Action<bool>? _definirAutoDelete;
    private readonly Action<string> _log;
    private readonly Action _notificarAtualizacao;
    private readonly Lock _monitorLock = new();
    private CancellationTokenSource? _monitorCts;

    public EpisodiosController(
        CoordenadorCicloPipelineService coordenador,
        GerenciadorPlayerService playerMgr,
        Func<bool> devModeProvider,
        Func<CancellationToken, Task<bool>> atualizarQbOnlineAsync,
        Action<string> log,
        Action notificarAtualizacao,
        SelecaoManualReleaseService? selecaoManual = null,
        SubstituicaoPtService? substituicaoPt = null,
        IRepositoryPort? repo = null,
        Func<int?, bool>? abrirPastaBiblioteca = null,
        Action<bool>? definirAutoDelete = null)
    {
        _coordenador = coordenador;
        _playerMgr = playerMgr;
        _repo = repo;
        _selecaoManual = selecaoManual;
        _substituicaoPt = substituicaoPt;
        _devModeProvider = devModeProvider;
        _atualizarQbOnlineAsync = atualizarQbOnlineAsync;
        _abrirPastaBiblioteca = abrirPastaBiblioteca;
        _definirAutoDelete = definirAutoDelete;
        _log = log;
        _notificarAtualizacao = notificarAtualizacao;
    }

    public async Task ExecutarCicloAgoraAsync(CancellationToken ct = default)
    {
        await _atualizarQbOnlineAsync(ct).ConfigureAwait(false);
        var resumo = await _coordenador.ExecutarCicloSchedulerAsync(null, ct).ConfigureAwait(false);
        _log($"[INFO] Ciclo manual concluído (promovidos={resumo["promovidos"]}, buscados={resumo["buscados"]}, processados={resumo["processados"]}).");
        _notificarAtualizacao();
    }

    public async Task BuscarEpisodioManualAsync(string episodeId, CancellationToken ct = default)
    {
        await _coordenador.BuscarEpisodioManualAsync(episodeId, forcarFuturo: _devModeProvider(), ct: ct).ConfigureAwait(false);
        _notificarAtualizacao();
    }

    public Task ReproduzirEpisodioAsync(string episodeId, CancellationToken ct = default)
        => ReproduzirEpisodioAsync(episodeId, fromBeginning: false, ct);

    public async Task ReproduzirEpisodioAsync(string episodeId, bool fromBeginning, CancellationToken ct = default)
    {
        var iniciou = await _playerMgr.ReproduzirEpisodioAsync(episodeId, fromBeginning, ct).ConfigureAwait(false);
        if (iniciou)
        {
            IniciarLoopMonitoramentoPlayer();
        }
        else
        {
            _log("[AVISO] Não foi possível iniciar a reprodução. Verifique se o vídeo existe e se o MPC-HC está configurado.");
        }
        _notificarAtualizacao();
    }

    public async Task AlternarAssistidoAsync(string episodeId, bool watched, CancellationToken ct = default)
    {
        await _playerMgr.AlternarEpisodioAssistidoAsync(episodeId, watched, ct: ct).ConfigureAwait(false);
        _notificarAtualizacao();
    }

    public Task<(bool Concluido, bool Excluido, string Mensagem)> ConcluirEpisodioAsync(
        string episodeId,
        bool excluirVideo,
        bool sempreExcluir = false,
        CancellationToken ct = default)
        => ConcluirEpisodioCoreAsync(episodeId, excluirVideo, sempreExcluir, ct);

    private async Task<(bool Concluido, bool Excluido, string Mensagem)> ConcluirEpisodioCoreAsync(
        string episodeId, bool excluirVideo, bool sempreExcluir, CancellationToken ct)
    {
        if (sempreExcluir) { _definirAutoDelete?.Invoke(true); }
        var tinhaArquivo = !string.IsNullOrWhiteSpace(_repo?.ObterEpisodio(episodeId)?.ProcessedFilePath);
        var ep = await _playerMgr.ConcluirEpisodioAsync(episodeId, excluirVideo, ct).ConfigureAwait(false);
        if (ep is null) { return (false, false, "Episódio não encontrado."); }
        var excluiu = excluirVideo && tinhaArquivo && string.IsNullOrWhiteSpace(ep.ProcessedFilePath);
        var msg = excluiu ? "Episódio concluído e arquivo da Biblioteca excluído."
            : (excluirVideo && tinhaArquivo ? "Episódio marcado como assistido; arquivo preservado (em seeding ou protegido)."
                : "Episódio marcado como assistido.");
        _log($"[INFO] {msg}");
        _notificarAtualizacao();
        return (true, excluiu, msg);
    }

    public bool AbrirPastaEpisodio(string episodeId)
    {
        var ep = _repo?.ObterEpisodio(episodeId);
        if (ep is null || _abrirPastaBiblioteca is null) { return false; }
        return _abrirPastaBiblioteca(ep.AnilistId);
    }

    public Task ResetarErroEpisodioAsync(string episodeId, CancellationToken ct = default)
    {
        var ep = _coordenador.ResetarErroEpisodio(episodeId);
        if (ep is not null)
        {
            _log($"[DEV] Erro resetado para {episodeId} -> {ep.Status.ToWire()}.");
            _notificarAtualizacao();
        }
        return Task.CompletedTask;
    }

    public async Task<IReadOnlyList<ReleaseCandidateItemDto>> ListarCandidatosEpisodioAsync(
        string episodeId,
        CancellationToken ct = default)
    {
        if (_selecaoManual is null) { return []; }
        var lista = await _selecaoManual.ListarCandidatosEpisodioAsync(episodeId, ct).ConfigureAwait(false);
        return lista
            .Select(x => ReleaseCandidateItemDto.Criar(x.Candidato, x.Pontuacao, x.Recomendado))
            .ToArray();
    }

    public async Task EnfileirarReleaseManualAsync(
        string episodeId,
        ReleaseCandidate candidato,
        CancellationToken ct = default)
    {
        if (_selecaoManual is null) { return; }
        await _selecaoManual.EnfileirarCandidatoManualAsync(episodeId, candidato, ct).ConfigureAwait(false);
        _log($"[INFO] Release manual enfileirado para {episodeId}: {candidato.RawTitle}");
        _notificarAtualizacao();
    }

    public async Task ForcarTraducaoEpisodioAsync(string episodeId, CancellationToken ct = default)
    {
        var ep = await _coordenador.ForcarTraducaoEpisodioAsync(episodeId, ct).ConfigureAwait(false);
        if (ep is not null)
        {
            _log($"[INFO] Retradução de {episodeId} concluída -> {ep.Status.ToWire()}.");
            _notificarAtualizacao();
        }
    }

    public async Task<(ReleaseCandidate? Candidato, string? Erro)> BuscarCandidatoSubstituicaoPtAsync(
        string episodeId,
        CancellationToken ct = default)
    {
        if (_substituicaoPt is null) { return (null, "Serviço de substituição PT-BR indisponível."); }
        var (cand, erro) = await _substituicaoPt.BuscarReleasePtAsync(episodeId, ct).ConfigureAwait(false);
        if (cand is null)
        {
            _log($"[SUBSTITUICAO_PT] {erro ?? "Nenhum release PT-BR encontrado."}");
            _notificarAtualizacao();
        }
        return (cand, erro);
    }

    public async Task<(bool Iniciado, string Mensagem)> ConfirmarSubstituicaoPtAsync(
        string episodeId,
        ReleaseCandidate candidato,
        CancellationToken ct = default)
    {
        if (_substituicaoPt is null) { return (false, "Serviço de substituição PT-BR indisponível."); }
        await _substituicaoPt.IniciarSubstituicaoAsync(episodeId, candidato, ct).ConfigureAwait(false);
        var msgOk = $"Download PT-BR iniciado: {candidato.RawTitle}";
        _log($"[SUBSTITUICAO_PT] {msgOk}");
        _notificarAtualizacao();
        return (true, msgOk);
    }

    public async Task<(bool Iniciado, string Mensagem)> BuscarEIniciarSubstituicaoPtAsync(
        string episodeId,
        CancellationToken ct = default)
    {
        var (cand, erro) = await BuscarCandidatoSubstituicaoPtAsync(episodeId, ct).ConfigureAwait(false);
        if (cand is null)
        {
            return (false, erro ?? "Nenhum release PT-BR encontrado.");
        }
        return await ConfirmarSubstituicaoPtAsync(episodeId, cand, ct).ConfigureAwait(false);
    }

    public async Task CancelarSubstituicaoPtAsync(string episodeId, CancellationToken ct = default)
    {
        if (_substituicaoPt is null) { return; }
        await _substituicaoPt.CancelarSubstituicaoAsync(episodeId, ct).ConfigureAwait(false);
        _log($"[SUBSTITUICAO_PT] Substituição cancelada para {episodeId}.");
        _notificarAtualizacao();
    }

    private void IniciarLoopMonitoramentoPlayer()
    {
        CancellationToken token;
        lock (_monitorLock)
        {
            _monitorCts?.Cancel();
            _monitorCts?.Dispose();
            _monitorCts = new CancellationTokenSource();
            token = _monitorCts.Token;
        }

        _ = Task.Run(async () =>
        {
            using var timer = new PeriodicTimer(TimeSpan.FromSeconds(2));
            try
            {
                while (await timer.WaitForNextTickAsync(token).ConfigureAwait(false))
                {
                    if (string.IsNullOrEmpty(_playerMgr.ActivePlayerEpisodeId)) { break; }
                    await _playerMgr.MonitorarSessaoPlayerAtivaAsync(token).ConfigureAwait(false);
                }
            }
            catch (OperationCanceledException) { }
        }, token);
    }

    public void Dispose()
    {
        lock (_monitorLock)
        {
            _monitorCts?.Cancel();
            _monitorCts?.Dispose();
            _monitorCts = null;
        }
    }
}
