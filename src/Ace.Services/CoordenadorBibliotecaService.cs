using Ace.Domain;

namespace Ace.Services;

/// <summary>Fachada única para inspeção, limpeza de sobras, otimização NTFS e migração da Biblioteca.</summary>
public sealed class CoordenadorBibliotecaService
{
    private readonly OtimizadorBibliotecaService _otimizador;
    private readonly MigradorBibliotecaService _migrador;
    private readonly LimpezaOrfaosService _limpeza;
    private readonly StorageStatsService _storageStats;
    private readonly SemaphoreSlim? _cicloLock;

    public CoordenadorBibliotecaService(
        OtimizadorBibliotecaService otimizador,
        MigradorBibliotecaService migrador,
        LimpezaOrfaosService limpeza,
        StorageStatsService storageStats,
        SemaphoreSlim? cicloLock = null)
    {
        _otimizador = otimizador;
        _migrador = migrador;
        _limpeza = limpeza;
        _storageStats = storageStats;
        _cicloLock = cicloLock;
    }

    public bool PossuiArquivosParaMigrar(string? pastaOrigem) =>
        _migrador.PossuiArquivosParaMigrar(pastaOrigem);

    public Task<DiagnosticoArmazenamentoDisco> InspecionarDiscoAsync(CancellationToken ct = default) =>
        _limpeza.InspecionarDiscoAsync(ct);

    public Task<ResultadoLimpezaSobrasDisco> LimparSobrasAsync(
        bool removerTorrentsOrfaos = true,
        CancellationToken ct = default) =>
        LimparSobrasAsync(true, false, removerTorrentsOrfaos, ct);

    public async Task<ResultadoLimpezaSobrasDisco> LimparSobrasAsync(
        bool incluirSobrasTemp,
        bool incluirOrfaosBiblioteca,
        bool removerTorrentsOrfaos = true,
        CancellationToken ct = default)
    {
        if (_cicloLock is null)
        {
            return await _limpeza.LimparSobrasAsync(incluirSobrasTemp, incluirOrfaosBiblioteca, removerTorrentsOrfaos, ct).ConfigureAwait(false);
        }
        await _cicloLock.WaitAsync(ct).ConfigureAwait(false);
        try
        {
            return await _limpeza.LimparSobrasAsync(incluirSobrasTemp, incluirOrfaosBiblioteca, removerTorrentsOrfaos, ct).ConfigureAwait(false);
        }
        finally { _cicloLock.Release(); }
    }

    public ResultadoMigracaoBiblioteca AvaliarMigracao(string origemDir, string destinoDir) =>
        _migrador.AvaliarEspacoMigracao(origemDir, destinoDir);

    public ResultadoMigracaoBiblioteca MigrarBiblioteca(string origemDir, string destinoDir) =>
        MigrarBibliotecaAsync(origemDir, destinoDir).GetAwaiter().GetResult();

    public async Task<ResultadoMigracaoBiblioteca> MigrarBibliotecaAsync(
        string origemDir,
        string destinoDir,
        CancellationToken ct = default)
    {
        if (_cicloLock is null)
        {
            return await _migrador.MigrarBibliotecaAsync(origemDir, destinoDir, ct).ConfigureAwait(false);
        }
        await _cicloLock.WaitAsync(ct).ConfigureAwait(false);
        try
        {
            return await _migrador.MigrarBibliotecaAsync(origemDir, destinoDir, ct).ConfigureAwait(false);
        }
        finally { _cicloLock.Release(); }
    }

    public async Task<ResultadoMigracaoBiblioteca> MigrarTempDownloadsLegadoAsync(
        string libraryDir,
        string? tempDownloadsDir = null,
        CancellationToken ct = default)
    {
        if (_cicloLock is null)
        {
            return await _migrador.MigrarTempDownloadsLegadoAsync(libraryDir, tempDownloadsDir, ct).ConfigureAwait(false);
        }
        await _cicloLock.WaitAsync(ct).ConfigureAwait(false);
        try
        {
            return await _migrador.MigrarTempDownloadsLegadoAsync(libraryDir, tempDownloadsDir, ct).ConfigureAwait(false);
        }
        finally { _cicloLock.Release(); }
    }

    public ResultadoOtimizacaoBiblioteca OtimizarHardlinks()
    {
        if (_cicloLock is null)
        {
            return _otimizador.DeduplicarHardlinks();
        }
        _cicloLock.Wait();
        try
        {
            return _otimizador.DeduplicarHardlinks();
        }
        finally { _cicloLock.Release(); }
    }

    public Task<ResultadoLimpezaAssistidos> LimparAssistidosObraAsync(
        int anilistId,
        Action<string>? encerrarPlayerCallback = null,
        CancellationToken ct = default) =>
        _storageStats.LimparAssistidosObraAsync(anilistId, encerrarPlayerCallback, ct);
}
