using Ace.Desktop.Infra;
using Ace.Domain;
using Ace.Ports;
using Ace.Presentation;
using Ace.Services;

namespace Ace.Desktop.Controllers;

/// <summary>Subcontrolador auxiliar de diagnóstico técnico sanitizado e limpeza de caches Dev.</summary>
public sealed class DiagnosticoDevController
{
    private readonly IRepositoryPort _repo;
    private readonly IConfigStorePort _configStore;
    private readonly IFileSystemPort _fs;
    private readonly CatalogoWatchlistService _catalogo;
    private readonly TradutorSinopsesService _tradutorSinopses;
    private readonly ISystemLauncherPort _launcher;
    private readonly Func<SystemStatusDto> _statusProvider;
    private readonly Func<ConfiguracaoSistema> _configProvider;
    private readonly Func<string>? _nivelLogProvider;
    private readonly Action? _aoLimparCachesGrade;
    private readonly Action<string> _log;
    private readonly Action _notificarAtualizacao;

    public DiagnosticoDevController(
        IRepositoryPort repo,
        IConfigStorePort configStore,
        IFileSystemPort fileSystem,
        CatalogoWatchlistService catalogo,
        TradutorSinopsesService tradutorSinopses,
        ISystemLauncherPort launcher,
        Func<SystemStatusDto> statusProvider,
        Func<ConfiguracaoSistema> configProvider,
        Action<string> log,
        Action notificarAtualizacao,
        Func<string>? nivelLogProvider = null,
        Action? aoLimparCachesGrade = null)
    {
        _repo = repo;
        _configStore = configStore;
        _fs = fileSystem;
        _catalogo = catalogo;
        _tradutorSinopses = tradutorSinopses;
        _launcher = launcher;
        _statusProvider = statusProvider;
        _configProvider = configProvider;
        _log = log;
        _notificarAtualizacao = notificarAtualizacao;
        _nivelLogProvider = nivelLogProvider;
        _aoLimparCachesGrade = aoLimparCachesGrade;
    }

    public DiagnosticoAmbienteDto ColetarDiagnosticoAmbiente()
    {
        var snap = DiagnosticoSistemaService.Coletar(
            _repo, _configStore, _fs, nivelLog: _nivelLogProvider?.Invoke());
        var cfg = _configProvider();
        var (capasArqs, capasBytes) = MedirPastaCapas(snap.CapasDir);

        var caminhos = new Dictionary<string, string>(StringComparer.Ordinal)
        {
            ["Projeto"] = snap.DiretorioProjeto,
            ["Biblioteca"] = snap.LibraryDir,
            ["TempDownloads"] = CaminhosPipeline.ObterPastaTempDownloads(snap.LibraryDir, tempDownloadsDir: cfg.TempDownloadsDir),
            ["BancoDados"] = snap.DbPath,
            ["Logs"] = snap.LogDir,
            ["CapasCache"] = snap.CapasDir,
            ["QbUrl"] = snap.QbUrl,
            ["QbProfile"] = snap.QbProfileDir,
            ["QbExe"] = snap.QbExePath,
            ["MpchcExe"] = snap.MpchcExePath,
            ["TradutorExe"] = snap.TradutorExePath,
            ["NivelLog"] = snap.NivelLog,
            ["ConfigEnv"] = snap.EnvExiste ? "Presente" : "Ausente",
            ["PreferenciasJson"] = snap.PreferenciasExiste ? "Presente" : "Ausente",
            ["CacheTemporada"] = snap.TemporadaCacheExiste ? "Presente" : "Ausente",
        };

        return new DiagnosticoAmbienteDto(
            InfoVersao.Tag,
            snap.VersaoRuntime,
            snap.SistemaOperacional,
            snap.DevMode,
            _statusProvider(),
            snap.TotalObras,
            snap.TotalEpisodios,
            snap.EpisodiosPorStatus,
            snap.BancoExiste,
            snap.BancoBytes,
            capasArqs,
            capasBytes,
            caminhos);
    }

    public ResultadoLimpezaCacheDevDto LimparCachesTemporadaESinopses()
    {
        var resTemp = _catalogo.LimparCacheDisco();
        var removidasSinopses = _tradutorSinopses.LimparCacheDisco();
        var capasRemovidas = LimparCapasEmDisco(_configProvider().CapasDir);
        CoverBitmapCache.Shared.Limpar();

        var arquivosTemp = resTemp.GetValueOrDefault("cache_temporada_removido");
        var msg = $"Caches limpos: {arquivosTemp} arquivo(s) de temporada, {capasRemovidas} capa(s) e {removidasSinopses} sinopse(s) em disco.";
        _log($"[DEV] {msg}");
        _aoLimparCachesGrade?.Invoke();
        _notificarAtualizacao();
        return new ResultadoLimpezaCacheDevDto(arquivosTemp, removidasSinopses, msg, capasRemovidas);
    }

    public bool AbrirPastaBanco()
    {
        var dbPath = _configProvider().DbPath;
        var dir = string.IsNullOrWhiteSpace(dbPath) ? _configStore.ObterDiretorioProjeto() : Path.GetDirectoryName(Path.GetFullPath(dbPath));
        if (string.IsNullOrWhiteSpace(dir)) { return false; }
        Directory.CreateDirectory(dir);
        return _launcher.AbrirPasta(dir);
    }

    public bool AbrirPastaCache()
    {
        var dir = _configProvider().CapasDir;
        if (string.IsNullOrWhiteSpace(dir)) { return false; }
        Directory.CreateDirectory(dir);
        return _launcher.AbrirPasta(dir);
    }

    private int LimparCapasEmDisco(string capasDir)
    {
        if (string.IsNullOrWhiteSpace(capasDir) || !Directory.Exists(capasDir)) { return 0; }
        var removidas = 0;
        foreach (var arq in _fs.ListarArquivosRecursivo(capasDir))
        {
            var ext = Path.GetExtension(arq);
            if (!ext.Equals(".jpg", StringComparison.OrdinalIgnoreCase)
                && !ext.Equals(".jpeg", StringComparison.OrdinalIgnoreCase)
                && !ext.Equals(".png", StringComparison.OrdinalIgnoreCase)
                && !ext.Equals(".webp", StringComparison.OrdinalIgnoreCase))
            {
                continue;
            }
            try
            {
                _fs.RemoverArquivo(arq);
                removidas++;
            }
            catch
            {
                // Ignora miniatura em uso momentâneo.
            }
        }
        return removidas;
    }

    private (int Arquivos, long Bytes) MedirPastaCapas(string capasDir)
    {
        if (string.IsNullOrWhiteSpace(capasDir) || !Directory.Exists(capasDir)) { return (0, 0); }
        var arqs = _fs.ListarArquivosRecursivo(capasDir);
        long bytes = 0;
        foreach (var arq in arqs) { bytes += Math.Max(0, _fs.ObterTamanhoArquivo(arq)); }
        return (arqs.Count, bytes);
    }
}
