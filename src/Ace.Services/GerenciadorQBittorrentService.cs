using Ace.Domain;
using Ace.Ports;

namespace Ace.Services;

/// <summary>Coordena diagnóstico e ciclo de vida do qBittorrent no modo gerenciado Zero-Config.</summary>
public sealed class GerenciadorQBittorrentService
{
    private readonly IManagedQBittorrentPort _managedQb;
    private readonly IConfigStorePort _configStore;
    private readonly Action<string>? _log;
    private readonly Func<ConfiguracaoSistema, IDownloaderPort>? _recarregarDownloader;
    private readonly Func<IDownloaderPort>? _obterDownloaderAtual;

    public GerenciadorQBittorrentService(
        IManagedQBittorrentPort managedQb,
        IConfigStorePort configStore,
        Action<string>? log = null,
        Func<ConfiguracaoSistema, IDownloaderPort>? recarregarDownloader = null,
        Func<IDownloaderPort>? obterDownloaderAtual = null)
    {
        _managedQb = managedQb;
        _configStore = configStore;
        _log = log;
        _recarregarDownloader = recarregarDownloader;
        _obterDownloaderAtual = obterDownloaderAtual;
    }

    public string DetectarExecutavel(string? caminhoConfigurado = null) =>
        _managedQb.DetectarExecutavel(caminhoConfigurado ?? string.Empty);

    public async Task<bool> AssegurarDownloaderParaPipelineAsync(
        IDownloaderPort? downloader = null,
        ConfiguracaoSistema? configOverride = null,
        CancellationToken ct = default)
    {
        var dlAtual = _obterDownloaderAtual?.Invoke() ?? downloader;
        if (dlAtual is not null && await dlAtual.EstaOnlineAsync(ct).ConfigureAwait(false))
        {
            return true;
        }
        var cfg = configOverride ?? _configStore.Carregar();
        if (cfg.QbModo != ModoQBittorrent.Gerenciado || dlAtual is null)
        {
            return false;
        }
        var (iniciado, _, _) = await GarantirGerenciadoEmExecucaoAsync(dlAtual, cfg, forcar: false, ct).ConfigureAwait(false);
        return iniciado;
    }

    public static async Task<DiagnosticoConexaoDownloader> DiagnosticarDownloaderAlvoAsync(
        IDownloaderPort downloader,
        string urlPadrao = "",
        CancellationToken ct = default)
    {
        if (downloader is IDownloaderDiagnosticsPort diag)
        {
            return await diag.DiagnosticarConexaoAsync(ct).ConfigureAwait(false);
        }
        var online = await downloader.EstaOnlineAsync(ct).ConfigureAwait(false);
        return new DiagnosticoConexaoDownloader(
            online,
            online ? StatusConexaoDownloader.Conectado : StatusConexaoDownloader.OfflineRecusado,
            online ? "Conexão estabelecida com sucesso!" : "qBittorrent offline ou inacessível.",
            UrlTestada: urlPadrao);
    }

    public async Task<DiagnosticoConexaoDownloader> DiagnosticarQBittorrentAsync(
        IDownloaderPort downloader,
        ConfiguracaoSistema? configOverride = null,
        CancellationToken ct = default)
    {
        var cfg = configOverride ?? _configStore.Carregar();
        if (cfg.QbModo == ModoQBittorrent.Gerenciado)
        {
            var exe = _managedQb.DetectarExecutavel(cfg.QbExePath ?? string.Empty);
            if (string.IsNullOrWhiteSpace(exe))
            {
                return new DiagnosticoConexaoDownloader(
                    false,
                    StatusConexaoDownloader.NaoInstalado,
                    "qBittorrent não encontrado. Instale com 1 clique ou selecione o executável.",
                    UrlTestada: cfg.QbUrl);
            }
        }
        return await DiagnosticarDownloaderAlvoAsync(downloader, cfg.QbUrl, ct).ConfigureAwait(false);
    }

    public Task<(bool Iniciado, ResultadoPreparacaoQB? Preparacao, string Mensagem)>
        GarantirGerenciadoNoBootAsync(
            IDownloaderPort downloader,
            ConfiguracaoSistema? configOverride = null,
            CancellationToken ct = default)
    {
        var cfg = configOverride ?? _configStore.Carregar();
        if (cfg.QbModo != ModoQBittorrent.Gerenciado)
        {
            return Task.FromResult<(bool, ResultadoPreparacaoQB?, string)>((false, null, "Modo manual ativo: o ACE não inicia nem encerra o qBittorrent."));
        }
        if (!cfg.OnboardingDispensado && !PossuiConfiguracaoPersistida())
        {
            _log?.Invoke("[INFO] Instalação virgem detectada: adiando inicialização do qBittorrent até a conclusão do Assistente Inicial.");
            return Task.FromResult<(bool, ResultadoPreparacaoQB?, string)>((false, null, "Instalação virgem aguardando Assistente Inicial."));
        }
        return GarantirGerenciadoEmExecucaoAsync(downloader, cfg, forcar: false, ct);
    }

    private bool PossuiConfiguracaoPersistida()
    {
        string[] bases = [_configStore.ObterDiretorioExecucao(), _configStore.ObterDiretorioProjeto()];
        foreach (var dir in bases.Distinct(StringComparer.OrdinalIgnoreCase))
        {
            if (string.IsNullOrWhiteSpace(dir)) { continue; }
            if (File.Exists(Path.Combine(dir, ".env")) || File.Exists(Path.Combine(dir, "preferencias.json")))
            {
                return true;
            }
        }
        return false;
    }

    public async Task<(bool Iniciado, ResultadoPreparacaoQB? Preparacao, string Mensagem)>
        GarantirGerenciadoEmExecucaoAsync(
            IDownloaderPort downloader,
            ConfiguracaoSistema? configOverride = null,
            bool forcar = false,
            CancellationToken ct = default)
    {
        var cfg = configOverride ?? _configStore.Carregar();
        if (cfg.QbModo != ModoQBittorrent.Gerenciado && !forcar)
        {
            return (false, null, "Modo manual ativo: o ACE não inicia nem encerra o qBittorrent.");
        }

        var exe = _managedQb.DetectarExecutavel(cfg.QbExePath ?? string.Empty);
        if (string.IsNullOrWhiteSpace(exe))
        {
            _log?.Invoke("[AVISO] Executável do qBittorrent não encontrado para inicialização gerenciada.");
            return (false, null, "Executável do qBittorrent não encontrado.");
        }

        var urlAtual = string.IsNullOrWhiteSpace(cfg.QbUrl) ? "http://127.0.0.1:18080" : cfg.QbUrl;
        var perfilDir = string.IsNullOrWhiteSpace(cfg.QbProfileDir)
            ? Path.Combine(_configStore.ObterDiretorioProjeto(), "qbittorrent_profile")
            : cfg.QbProfileDir;
        var usuario = string.IsNullOrWhiteSpace(cfg.QbUsername) ? "ace" : cfg.QbUsername;

        var prep = _managedQb.GarantirPerfilECredenciais(perfilDir, urlAtual, usuario, cfg.QbPassword ?? string.Empty);
        var downloaderSonda = downloader;
        if (prep.AlterouCredenciais
            || !string.Equals(cfg.QbUrl, prep.Url, StringComparison.OrdinalIgnoreCase)
            || !string.Equals(cfg.QbUsername, prep.Usuario, StringComparison.Ordinal)
            || !string.Equals(cfg.QbPassword, prep.Senha, StringComparison.Ordinal)
            || !string.Equals(cfg.QbProfileDir, perfilDir, StringComparison.OrdinalIgnoreCase)
            || !string.Equals(cfg.QbExePath, exe, StringComparison.OrdinalIgnoreCase))
        {
            var atualizada = cfg with
            {
                QbUrl = prep.Url,
                QbUsername = prep.Usuario,
                QbPassword = prep.Senha,
                QbExePath = exe,
                QbProfileDir = perfilDir,
            };
            var envPath = Path.Combine(_configStore.ObterDiretorioProjeto(), ".env");
            _configStore.Salvar(envPath, atualizada);
            if (_recarregarDownloader is not null)
            {
                downloaderSonda = _recarregarDownloader(atualizada);
            }
        }
        else if (_obterDownloaderAtual is not null)
        {
            downloaderSonda = _obterDownloaderAtual();
        }

        var (ok, msg) = await Task.Run(
            () => _managedQb.GarantirEmExecucao(
                exe,
                perfilDir,
                prep.Url,
                () => downloaderSonda.EstaOnlineAsync(CancellationToken.None).GetAwaiter().GetResult(),
                forcar),
            ct).ConfigureAwait(false);

        _log?.Invoke(ok ? $"[INFO] {msg}" : $"[AVISO] {msg}");
        return (ok, prep, msg);
    }

    public bool EncerrarSeGerenciado(
        ConfiguracaoSistema? configOverride = null,
        IDownloaderDiagnosticsPort? diagnostics = null)
    {
        var cfg = configOverride ?? _configStore.Carregar();
        if (cfg.QbModo != ModoQBittorrent.Gerenciado || !cfg.QbEncerrarAoSair)
        {
            return false;
        }

        return _managedQb.EncerrarSeGerenciado(() =>
        {
            if (diagnostics is null)
            {
                return false;
            }
            try
            {
                return diagnostics.EncerrarAplicacaoAsync(CancellationToken.None)
                    .GetAwaiter().GetResult();
            }
            catch
            {
                return false;
            }
        });
    }
}
