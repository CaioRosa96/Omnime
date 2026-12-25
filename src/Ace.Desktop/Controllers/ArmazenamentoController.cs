using Ace.Domain;
using Ace.Ports;
using Ace.Presentation;
using Ace.Services;

namespace Ace.Desktop.Controllers;

/// <summary>Subcontrolador de otimização de hardlinks, limpeza de sobras, assistidos e pastas da Biblioteca.</summary>
public sealed class ArmazenamentoController : IArmazenamentoControllerPort
{
    private readonly IRepositoryPort _repo;
    private readonly OtimizadorBibliotecaService _otimizador;
    private readonly StorageStatsService _storageStats;
    private readonly CoordenadorBibliotecaService? _coordenadorBib;
    private readonly GerenciadorPlayerService _playerMgr;
    private readonly ISystemLauncherPort _launcher;
    private readonly Func<string> _libraryDirProvider;
    private readonly Func<ConfiguracaoSistema>? _configProvider;
    private readonly Action<ConfiguracaoSistema>? _salvarConfigCallback;
    private readonly Action<string> _log;
    private readonly Action _notificarAtualizacao;

    public ArmazenamentoController(
        IRepositoryPort repo,
        OtimizadorBibliotecaService otimizador,
        StorageStatsService storageStats,
        GerenciadorPlayerService playerMgr,
        ISystemLauncherPort launcher,
        Func<string> libraryDirProvider,
        Action<string> log,
        Action notificarAtualizacao,
        CoordenadorBibliotecaService? coordenadorBib = null,
        Func<ConfiguracaoSistema>? configProvider = null,
        Action<ConfiguracaoSistema>? salvarConfigCallback = null)
    {
        _repo = repo;
        _otimizador = otimizador;
        _storageStats = storageStats;
        _coordenadorBib = coordenadorBib;
        _playerMgr = playerMgr;
        _launcher = launcher;
        _libraryDirProvider = libraryDirProvider;
        _configProvider = configProvider;
        _salvarConfigCallback = salvarConfigCallback;
        _log = log;
        _notificarAtualizacao = notificarAtualizacao;
    }

    public Task<ResultadoOtimizacaoBiblioteca> OtimizarHardlinksAsync(CancellationToken ct = default)
    {
        var resultado = _coordenadorBib?.OtimizarHardlinks() ?? _otimizador.DeduplicarHardlinks();
        _log($"[INFO] {resultado.Mensagem}");
        _notificarAtualizacao();
        return Task.FromResult(resultado);
    }

    public Task<DiagnosticoArmazenamentoDisco> InspecionarArmazenamentoAsync(CancellationToken ct = default) =>
        _coordenadorBib is not null
            ? _coordenadorBib.InspecionarDiscoAsync(ct)
            : Task.FromResult(new DiagnosticoArmazenamentoDisco(PastaBiblioteca: _libraryDirProvider()));

    public Task<ResultadoLimpezaSobrasDisco> LimparSobrasDiscoAsync(
        bool removerTorrentsOrfaos = true,
        CancellationToken ct = default) =>
        LimparSobrasDiscoAsync(true, false, removerTorrentsOrfaos, ct);

    public async Task<ResultadoLimpezaSobrasDisco> LimparSobrasDiscoAsync(
        bool incluirSobrasTemp,
        bool incluirOrfaosBiblioteca,
        bool removerTorrentsOrfaos = true,
        CancellationToken ct = default)
    {
        if (_coordenadorBib is null)
        {
            return new ResultadoLimpezaSobrasDisco();
        }
        var res = await _coordenadorBib.LimparSobrasAsync(
            incluirSobrasTemp, incluirOrfaosBiblioteca, removerTorrentsOrfaos, ct).ConfigureAwait(false);
        _log($"[INFO] Sobras removidas: {res.ArquivosRemovidos} arquivo(s), {res.TorrentsRemovidos} torrent(s), {Formatadores.FormatarTamanhoBytes(res.BytesLiberados)} liberado(s).");
        _notificarAtualizacao();
        return res;
    }

    public bool PossuiArquivosParaMigrar(string pastaOrigem) =>
        _coordenadorBib?.PossuiArquivosParaMigrar(pastaOrigem) ?? false;

    public async Task<ResultadoMigracaoBiblioteca> MigrarTempDownloadsLegadoAsync(CancellationToken ct = default)
    {
        if (_coordenadorBib is null)
        {
            return new ResultadoMigracaoBiblioteca(false, false, _libraryDirProvider(), _libraryDirProvider(), 0, 0, 0, "", "Coordenador indisponível.");
        }
        var cfg = _configProvider?.Invoke();
        var res = await _coordenadorBib.MigrarTempDownloadsLegadoAsync(_libraryDirProvider(), cfg?.TempDownloadsDir, ct).ConfigureAwait(false);
        _log(res.Success ? $"[INFO] {res.Message}" : $"[AVISO] {res.Message}");
        _notificarAtualizacao();
        return res;
    }

    public ResultadoMigracaoBiblioteca AvaliarMigracaoBiblioteca(string novaPasta) =>
        _coordenadorBib is not null
            ? _coordenadorBib.AvaliarMigracao(_libraryDirProvider(), novaPasta)
            : new ResultadoMigracaoBiblioteca(false, false, _libraryDirProvider(), novaPasta, 0, 0, 0, "", "Coordenador indisponível.");

    public async Task<ResultadoMigracaoBiblioteca> MigrarBibliotecaAsync(
        string novaPasta,
        CancellationToken ct = default)
    {
        if (_coordenadorBib is null)
        {
            return new ResultadoMigracaoBiblioteca(false, false, _libraryDirProvider(), novaPasta, 0, 0, 0, "", "Coordenador indisponível.");
        }
        var atual = _libraryDirProvider();
        var res = await _coordenadorBib.MigrarBibliotecaAsync(atual, novaPasta, ct).ConfigureAwait(false);
        if (res.Success && _configProvider is not null && _salvarConfigCallback is not null)
        {
            var cfg = _configProvider();
            _salvarConfigCallback(cfg with { LibraryDir = res.NewLibraryDir, TempDownloadsDir = res.TempDownloadsDir });
        }
        _log(res.Success ? $"[INFO] {res.Message}" : $"[AVISO] {res.Message}");
        _notificarAtualizacao();
        return res;
    }

    public async Task<(int Removidos, long BytesLiberados, string Mensagem)> LimparAssistidosObraAsync(
        int anilistId,
        CancellationToken ct = default)
    {
        var res = await _storageStats.LimparAssistidosObraAsync(
            anilistId,
            _playerMgr.EncerrarPlayerAtivoSeEpisodio,
            ct).ConfigureAwait(false);
        _log($"[INFO] {res.Mensagem}");
        _notificarAtualizacao();
        return (res.ArquivosRemovidos, res.BytesLiberados, res.Mensagem);
    }

    public async Task<(int Removidos, long BytesLiberados, string Mensagem)> LimparTodosAssistidosAsync(
        CancellationToken ct = default)
    {
        var totalArqs = 0;
        long totalBytes = 0;
        foreach (var obra in _repo.ListarObras())
        {
            var res = await _storageStats.LimparAssistidosObraAsync(
                obra.AnilistId,
                _playerMgr.EncerrarPlayerAtivoSeEpisodio,
                ct).ConfigureAwait(false);
            totalArqs += res.ArquivosRemovidos;
            totalBytes += res.BytesLiberados;
        }
        var msg = totalArqs > 0
            ? $"Limpeza concluída: {totalArqs} vídeo(s) assistido(s) removido(s) ({Formatadores.FormatarTamanhoBytes(totalBytes)} liberados)."
            : "Nenhum vídeo assistido localizado para remoção.";
        _log($"[INFO] {msg}");
        _notificarAtualizacao();
        return (totalArqs, totalBytes, msg);
    }

    public bool AbrirPastaBiblioteca(int? anilistId = null)
    {
        var raiz = _libraryDirProvider();
        if (string.IsNullOrWhiteSpace(raiz)) { return false; }
        Directory.CreateDirectory(raiz);
        var alvo = raiz;
        if (anilistId.HasValue)
        {
            var obra = _repo.ObterObra(anilistId.Value);
            if (obra is not null)
            {
                var pastaObra = Path.Combine(raiz, CaminhosPipeline.SanitizarNomePasta(obra.CanonicalTitle));
                if (Directory.Exists(pastaObra)) { alvo = pastaObra; }
            }
        }
        return _launcher.AbrirPasta(alvo);
    }
}
