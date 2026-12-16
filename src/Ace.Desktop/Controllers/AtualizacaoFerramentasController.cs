using Ace.Adapters.System;
using Ace.Domain;
using Ace.Ports;
using Ace.Presentation;

namespace Ace.Desktop.Controllers;

/// <summary>Subcontrolador de verificação de atualizações e provisionamento de ferramentas sidecar.</summary>
public sealed class AtualizacaoFerramentasController : IAtualizacaoFerramentasControllerPort
{
    private readonly IUpdaterPort _updater;
    private readonly IToolInstallerPort _installer;
    private readonly DetectorFerramentas _detector;
    private readonly Func<CancellationToken, Task<(bool Iniciado, string Mensagem)>>? _iniciarQbGerenciadoAsync;
    private readonly Action? _aoSolicitarEncerramento;
    private readonly Func<ConfiguracaoSistema>? _configProvider;
    private readonly Action<ConfiguracaoSistema>? _salvarConfigCallback;
    private readonly Action? _notificarAtualizacao;
    private readonly Action<string>? _log;

    public AtualizacaoFerramentasController(
        IUpdaterPort updater,
        IToolInstallerPort installer,
        DetectorFerramentas detector,
        Action<string>? log = null,
        Func<CancellationToken, Task<(bool Iniciado, string Mensagem)>>? iniciarQbGerenciadoAsync = null,
        Action? aoSolicitarEncerramento = null,
        Func<ConfiguracaoSistema>? configProvider = null,
        Action<ConfiguracaoSistema>? salvarConfigCallback = null,
        Action? notificarAtualizacao = null)
    {
        _updater = updater ?? throw new ArgumentNullException(nameof(updater));
        _installer = installer ?? throw new ArgumentNullException(nameof(installer));
        _detector = detector ?? throw new ArgumentNullException(nameof(detector));
        _log = log;
        _iniciarQbGerenciadoAsync = iniciarQbGerenciadoAsync;
        _aoSolicitarEncerramento = aoSolicitarEncerramento;
        _configProvider = configProvider;
        _salvarConfigCallback = salvarConfigCallback;
        _notificarAtualizacao = notificarAtualizacao;
    }

    public DiagnosticoFerramentasDto DetectarFerramentas()
    {
        var qb = _detector.DetectarQBittorrent();
        var mpc = _detector.DetectarMpchc();
        var tdl = _detector.DetectarTradutor();
        var mkv = _detector.DetectarMkvToolNix();
        return new DiagnosticoFerramentasDto(
            qb.Encontrado, qb.Caminho, qb.Origem,
            mpc.Encontrado, mpc.Caminho, mpc.Origem,
            tdl.Encontrado, tdl.Caminho, tdl.Origem,
            mkv.Encontrado, mkv.Caminho, mkv.Origem);
    }

    public Task<ResultadoVerificacaoAtualizacao> VerificarAtualizacaoAceAsync(CancellationToken ct = default)
        => _updater.VerificarAtualizacaoAceAsync(InfoVersao.Numero, ct);

    public Task<ResultadoVerificacaoAtualizacao> VerificarAtualizacaoTradutorAsync(CancellationToken ct = default)
        => _updater.VerificarAtualizacaoTradutorAsync(ct);

    public Task<PlanoAplicacaoAtualizacao> PrepararAtualizacaoAceAsync(
        ResultadoVerificacaoAtualizacao resultado,
        Action<double, string>? aoProgredir = null,
        CancellationToken ct = default)
        => _updater.PrepararAtualizacaoAceAsync(resultado, aoProgredir, ct);

    public bool AplicarAtualizacaoAce(PlanoAplicacaoAtualizacao plano)
    {
        var ok = _updater.AplicarAtualizacaoAce(plano);
        _log?.Invoke(ok
            ? $"[INFO] Atualização ACE v{plano.VersaoDestino} aplicada; encerrando para substituir arquivos."
            : "[AVISO] Não foi possível aplicar atualização ACE neste modo de execução.");
        if (ok)
        {
            _aoSolicitarEncerramento?.Invoke();
        }
        return ok;
    }

    public async Task<string> BaixarTradutorPortatilAsync(
        Action<double, string>? aoProgredir = null,
        CancellationToken ct = default)
    {
        var caminho = await _installer.BaixarTradutorAsync(aoProgredir, ct).ConfigureAwait(false);
        PersistirCaminhoFerramentaDetectada("tradutor", caminho);
        _log?.Invoke($"[INFO] TradutorDeLegendas instalado em {caminho}");
        return caminho;
    }

    public async Task<string> BaixarMpchcPortatilAsync(
        Action<double, string>? aoProgredir = null,
        CancellationToken ct = default)
    {
        var caminho = await _installer.BaixarMpchcPortatilAsync(aoProgredir, ct).ConfigureAwait(false);
        _installer.ConfigurarWebServerMpchcSistema();
        PersistirCaminhoFerramentaDetectada("mpchc", caminho);
        _log?.Invoke($"[INFO] MPC-HC portátil pronto em {caminho}");
        return caminho;
    }

    public async Task<bool> InstalarViaWingetAsync(string ferramenta, CancellationToken ct = default)
    {
        var chave = (ferramenta ?? string.Empty).Trim().ToLowerInvariant();
        var pacoteId = chave switch
        {
            "mpchc" or "mpc-hc" => _installer.WingetIdMpchc,
            "qbittorrent" or "qb" => _installer.WingetIdQBittorrent,
            "mkvtoolnix" or "mkvmerge" => _installer.WingetIdMkvToolNix,
            _ => throw new ArgumentException($"Ferramenta desconhecida para Winget: {ferramenta}", nameof(ferramenta))
        };

        var ok = await _installer.InstalarViaWingetAsync(pacoteId, ct).ConfigureAwait(false);
        if (ok && chave is "mpchc" or "mpc-hc")
        {
            _installer.ConfigurarWebServerMpchcSistema();
            PersistirCaminhoFerramentaDetectada("mpchc", _detector.DetectarMpchc().Caminho);
        }
        else if (ok && chave is "qbittorrent" or "qb")
        {
            PersistirCaminhoFerramentaDetectada("qbittorrent", _detector.DetectarQBittorrent().Caminho);
        }
        else if (ok)
        {
            _notificarAtualizacao?.Invoke();
        }

        _log?.Invoke(ok
            ? $"[INFO] Instalação via Winget concluída: {pacoteId}."
            : $"[AVISO] Instalação via Winget falhou para {pacoteId}.");
        return ok;
    }

    public async Task<string> AtualizarTradutorAsync(
        Action<double, string>? aoProgredir = null,
        CancellationToken ct = default)
    {
        var caminho = await _updater.AtualizarTradutorAsync(aoProgredir, ct).ConfigureAwait(false);
        PersistirCaminhoFerramentaDetectada("tradutor", caminho);
        _log?.Invoke($"[INFO] TradutorDeLegendas atualizado em {caminho}");
        return caminho;
    }

    public async Task<(bool Sucesso, string Mensagem)> PrepararTudoAutomaticamenteAsync(
        Action<double, string>? aoProgredir = null,
        CancellationToken ct = default)
    {
        var det = DetectarFerramentas();
        var erros = new List<string>();

        await ExecutarEtapaOnboardingAsync(!det.TradutorEncontrado, 0.15, "Baixando Tradutor de Legendas...",
            () => BaixarTradutorPortatilAsync((p, m) => aoProgredir?.Invoke(0.10 + p * 0.25, m), ct), erros, aoProgredir).ConfigureAwait(false);
        await ExecutarEtapaOnboardingAsync(!det.MpchcEncontrado, 0.40, "Baixando MPC-HC portátil...",
            () => BaixarMpchcPortatilAsync((p, m) => aoProgredir?.Invoke(0.40 + p * 0.25, m), ct), erros, aoProgredir).ConfigureAwait(false);
        await ExecutarEtapaOnboardingAsync(!det.MkvToolNixEncontrado, 0.70, "Instalando MKVToolNix via Winget...",
            async () => { if (!await InstalarViaWingetAsync("mkvtoolnix", ct).ConfigureAwait(false)) { throw new InvalidOperationException("Falha no Winget MKVToolNix."); } }, erros, aoProgredir).ConfigureAwait(false);
        await ExecutarEtapaOnboardingAsync(!det.QbEncontrado, 0.85, "Instalando qBittorrent via Winget...",
            async () => { if (!await InstalarViaWingetAsync("qbittorrent", ct).ConfigureAwait(false)) { throw new InvalidOperationException("Falha no Winget qBittorrent."); } }, erros, aoProgredir).ConfigureAwait(false);

        var modoAtual = _configProvider?.Invoke().QbModo ?? ModoQBittorrent.Gerenciado;
        if (modoAtual == ModoQBittorrent.Avancado)
        {
            aoProgredir?.Invoke(0.95, "Modo instância única ativo: usando seu qBittorrent atual.");
        }
        else if (_iniciarQbGerenciadoAsync is not null)
        {
            aoProgredir?.Invoke(0.95, "Iniciando instância dedicada do ACE (qBittorrent)...");
            var (qbOk, qbMsg) = await _iniciarQbGerenciadoAsync(ct).ConfigureAwait(false);
            if (!qbOk) { erros.Add(qbMsg); }
        }

        var atual = DetectarFerramentas();
        aoProgredir?.Invoke(1.0, atual.TotalProntas == 4 ? "Todas as 4 ferramentas prontas!" : $"Prontas: {atual.TotalProntas}/4");
        var ok = erros.Count == 0 && atual.TotalProntas == 4;
        var msg = ok
            ? "Todas as 4 ferramentas essenciais estão configuradas e prontas."
            : $"Preparação concluída parcialmente ({atual.TotalProntas}/4). {string.Join(" ", erros)}".Trim();
        return (ok, msg);
    }

    private void PersistirCaminhoFerramentaDetectada(string tipo, string? caminho)
    {
        if (string.IsNullOrWhiteSpace(caminho) || _configProvider is null || _salvarConfigCallback is null)
        {
            _notificarAtualizacao?.Invoke();
            return;
        }

        var cfg = _configProvider();
        var atualizada = tipo switch
        {
            "tradutor" => cfg with { TradutorExePath = caminho.Trim() },
            "mpchc" => cfg with { MpchcExePath = caminho.Trim() },
            "qbittorrent" => cfg with { QbExePath = caminho.Trim() },
            _ => cfg,
        };
        if (atualizada != cfg)
        {
            _salvarConfigCallback(atualizada);
        }
        else
        {
            _notificarAtualizacao?.Invoke();
        }
    }

    private static async Task ExecutarEtapaOnboardingAsync(
        bool executar,
        double progresso,
        string titulo,
        Func<Task> acao,
        List<string> erros,
        Action<double, string>? aoProgredir)
    {
        if (!executar) { return; }
        aoProgredir?.Invoke(progresso, titulo);
        try { await acao().ConfigureAwait(false); }
        catch (Exception ex) { erros.Add(ex.Message); }
    }
}
