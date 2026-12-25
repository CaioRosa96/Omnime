using System.Runtime.InteropServices;
using Ace.Domain;
using Ace.Ports;

namespace Ace.Services;

/// <summary>Snapshot imutável de diagnóstico técnico sem exposição de credenciais ou segredos.</summary>
public sealed record SnapshotDiagnosticoSistema(
    string VersaoRuntime,
    string SistemaOperacional,
    bool DevMode,
    string DiretorioProjeto,
    string LibraryDir,
    string DbPath,
    string LogDir,
    string CapasDir,
    string QbUrl,
    string QbModo,
    bool BancoExiste,
    long BancoBytes,
    int TotalObras,
    int TotalEpisodios,
    IReadOnlyDictionary<string, int> EpisodiosPorStatus,
    IReadOnlyDictionary<string, string> Integracoes,
    string VersaoApp = InfoVersao.Numero,
    string NivelLog = "INFO",
    string TradutorExePath = "",
    string TradutorPythonPath = "",
    string MpchcExePath = "",
    string QbExePath = "",
    string QbProfileDir = "",
    bool EnvExiste = false,
    bool PreferenciasExiste = false,
    bool TemporadaCacheExiste = false);

/// <summary>Consolida métricas operacionais, caminhos e estado do banco sem expor segredos.</summary>
public static class DiagnosticoSistemaService
{
    public static SnapshotDiagnosticoSistema Coletar(
        IRepositoryPort repo,
        IConfigStorePort configStore,
        IFileSystemPort fileSystem,
        IReadOnlyDictionary<string, string>? statusIntegracoes = null,
        string? nivelLog = null)
    {
        var cfg = configStore.Carregar();
        var projDir = configStore.ObterDiretorioProjeto();
        var obras = repo.ListarObras();
        var episodios = repo.ListarEpisodios();

        var porStatus = new Dictionary<string, int>(StringComparer.Ordinal);
        foreach (var ep in episodios)
        {
            var chave = ep.Status.ToWire();
            porStatus[chave] = porStatus.GetValueOrDefault(chave) + 1;
        }

        var bancoExiste = fileSystem.ArquivoExiste(cfg.DbPath);
        var bancoBytes = bancoExiste ? fileSystem.ObterTamanhoArquivo(cfg.DbPath) : 0L;
        var envExiste = !string.IsNullOrWhiteSpace(projDir) && fileSystem.ArquivoExiste(Path.Combine(projDir, ".env"));
        var prefsExiste = !string.IsNullOrWhiteSpace(projDir) && fileSystem.ArquivoExiste(Path.Combine(projDir, "preferencias.json"));
        var seasonCacheExiste = !string.IsNullOrWhiteSpace(cfg.CapasDir) && fileSystem.ArquivoExiste(Path.Combine(cfg.CapasDir, "temporada_cache.json"));

        return new SnapshotDiagnosticoSistema(
            VersaoRuntime: RuntimeInformation.FrameworkDescription,
            SistemaOperacional: RuntimeInformation.OSDescription,
            DevMode: cfg.DevMode,
            DiretorioProjeto: projDir,
            LibraryDir: cfg.LibraryDir,
            DbPath: cfg.DbPath,
            LogDir: cfg.LogDir,
            CapasDir: cfg.CapasDir,
            QbUrl: cfg.QbUrl,
            QbModo: cfg.QbModo.ToWire(),
            BancoExiste: bancoExiste,
            BancoBytes: bancoBytes,
            TotalObras: obras.Count,
            TotalEpisodios: episodios.Count,
            EpisodiosPorStatus: porStatus,
            Integracoes: statusIntegracoes is null
                ? new Dictionary<string, string>()
                : new Dictionary<string, string>(statusIntegracoes, StringComparer.Ordinal),
            VersaoApp: InfoVersao.Numero,
            NivelLog: string.IsNullOrWhiteSpace(nivelLog) ? (cfg.DevMode ? "DEBUG" : "INFO") : nivelLog,
            TradutorExePath: cfg.TradutorExePath,
            TradutorPythonPath: cfg.TradutorPythonPath ?? string.Empty,
            MpchcExePath: cfg.MpchcExePath,
            QbExePath: cfg.QbExePath,
            QbProfileDir: cfg.QbProfileDir,
            EnvExiste: envExiste,
            PreferenciasExiste: prefsExiste,
            TemporadaCacheExiste: seasonCacheExiste);
    }
}
