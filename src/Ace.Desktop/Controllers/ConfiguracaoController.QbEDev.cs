using Ace.Domain;
using Ace.Ports;
using Ace.Presentation;
using Ace.Services;

namespace Ace.Desktop.Controllers;

/// <summary>Métodos de status, qBittorrent, nível de log, agendador e delegação Dev do ConfiguracaoController.</summary>
public sealed partial class ConfiguracaoController
{
    public SystemStatusDto ObterStatusSistema()
    {
        var eps = _repo.ListarEpisodios();
        var pendentes = eps.Count(e => e.Status is EpisodeStatus.NaJanelaDeBusca or EpisodeStatus.AtrasadoOuErro or EpisodeStatus.AguardandoExibicao);
        var baixando = eps.Count(e => e.Status is EpisodeStatus.Baixando or EpisodeStatus.TraduzindoLegenda);
        var qbDiag = _qbDiagProvider?.Invoke();
        var online = _qbOnlineProvider();
        var codigo = qbDiag?.Codigo ?? (online ? StatusConexaoDownloader.Conectado : StatusConexaoDownloader.OfflineRecusado);

        return new SystemStatusDto(
            QbittorrentOnline: online,
            TradutorDisponivel: PostProcessorAtivo.EstaDisponivel(),
            MkvtoolnixDisponivel: _detector.DetectarMkvToolNix().Encontrado,
            MpchcDisponivel: PlayerAtivo.EstaDisponivel(),
            SchedulerAtivo: _agendador.Ativo,
            EpisodiosPendentes: pendentes,
            EpisodiosBaixando: baixando,
            DevMode: ConfigAtual.DevMode,
            ModoQb: ConfigAtual.QbModo == ModoQBittorrent.Gerenciado ? "zero_config" : "manual",
            QbProcessoGerenciado: ConfigAtual.QbModo == ModoQBittorrent.Gerenciado && _detector.DetectarQBittorrent().Encontrado,
            QbittorrentStatusCodigo: codigo,
            QbittorrentStatusDetalhe: qbDiag?.Mensagem ?? string.Empty,
            ActivePlayerEpisodeId: _playerMgr.ActivePlayerEpisodeId);
    }

    public string ObterNivelLog() => _nivelLogGetter?.Invoke() ?? (ConfigAtual.DevMode ? "DEBUG" : "INFO");

    public void DefinirNivelLog(string nivel)
    {
        var normalizado = string.Equals((nivel ?? string.Empty).Trim(), "DEBUG", StringComparison.OrdinalIgnoreCase)
            ? "DEBUG"
            : "INFO";
        _nivelLogSetter?.Invoke(normalizado);
        _log($"[INFO] Nível de log alterado para {normalizado}.");
    }

    public Task<DiagnosticoConexaoDownloader> TestarConexaoQbAsync(CancellationToken ct = default)
        => GerenciadorQBittorrentService.DiagnosticarDownloaderAlvoAsync(DownloaderAtivo, ConfigAtual.QbUrl, ct);

    public async Task<DiagnosticoConexaoDownloader> TestarConexaoQbAsync(
        ConfiguracaoSistema configTransitoria,
        CancellationToken ct = default)
    {
        var dlTemp = _factory.CriarDownloader(configTransitoria);
        try
        {
            return await GerenciadorQBittorrentService
                .DiagnosticarDownloaderAlvoAsync(dlTemp, configTransitoria.QbUrl, ct)
                .ConfigureAwait(false);
        }
        finally { (dlTemp as IDisposable)?.Dispose(); }
    }

    public IDownloaderPort AplicarDownloaderRecarregado(ConfiguracaoSistema novaConfig)
    {
        ConfigAtual = _configStore.Carregar();
        var (dl, _, _) = _factory.RecarregarSeConcreto(novaConfig, DownloaderAtivo, PostProcessorAtivo, PlayerAtivo);
        if (dl is null) { return DownloaderAtivo; }
        AplicarAdaptadoresRecarregados(novaConfig, dl, null, null);
        return dl;
    }

    public async Task<(bool Iniciado, string Mensagem)> IniciarQbGerenciadoAsync(CancellationToken ct = default)
    {
        if (_qbService is null)
        {
            return (false, "Serviço gerenciado do qBittorrent indisponível.");
        }
        var (ok, _, msg) = await _qbService.GarantirGerenciadoEmExecucaoAsync(
            DownloaderAtivo, ConfigAtual, forcar: true, ct).ConfigureAwait(false);
        ConfigAtual = _configStore.Carregar();
        var (dl, _, _) = _factory.RecarregarSeConcreto(ConfigAtual, DownloaderAtivo, PostProcessorAtivo, PlayerAtivo);
        AplicarAdaptadoresRecarregados(ConfigAtual, dl, null, null);
        _notificarAtualizacao();
        return (ok, msg);
    }

    public bool AbrirUrl(string url) => !string.IsNullOrWhiteSpace(url) && (_launcher?.AbrirUrl(url) ?? false);

    public bool AbrirPastaLogs()
    {
        var dir = ConfigAtual.LogDir;
        if (string.IsNullOrWhiteSpace(dir)) { return false; }
        Directory.CreateDirectory(dir);
        return _launcher?.AbrirPasta(dir) ?? false;
    }

    public string ObterTemaAtual() => ConfigAtual.Tema;

    public void SalvarTema(string tema)
    {
        _configStore.SalvarTema(tema);
        ConfigAtual = ConfigAtual with { Tema = tema };
        _notificarAtualizacao();
    }

    public void AlternarScheduler(bool ativo)
    {
        _agendador.Alternar(ativo);
        _log($"[INFO] Agendador automático {(ativo ? "ativado" : "pausado")}.");
        _notificarAtualizacao();
    }

    public void VincularDiagnosticoDev(DiagnosticoDevController diagDev) => _diagDev = diagDev;

    public bool AbrirPastaBanco() => _diagDev?.AbrirPastaBanco() ?? false;
    public bool AbrirPastaCache() => _diagDev?.AbrirPastaCache() ?? false;
    public DiagnosticoAmbienteDto ColetarDiagnosticoAmbiente() => _diagDev!.ColetarDiagnosticoAmbiente();
    public ResultadoLimpezaCacheDevDto LimparCachesTemporadaESinopses() => _diagDev!.LimparCachesTemporadaESinopses();
    public IReadOnlyList<string> ObterLogsRecentes() => _logsProvider();
}
