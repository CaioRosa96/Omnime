using System.Diagnostics;
using Ace.Adapters.Persistence;
using Ace.Adapters.System;
using Ace.Domain;
using Ace.Ports;
using Ace.Services;

namespace Ace.E2E.Tests;

public sealed class FluxoCompletoE2ETests : IDisposable
{
    private readonly string _tempDir;

    public FluxoCompletoE2ETests()
    {
        _tempDir = Path.Combine(Path.GetTempPath(), "ace_e2e_" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(_tempDir);
    }

    public void Dispose()
    {
        try { if (Directory.Exists(_tempDir)) { Directory.Delete(_tempDir, recursive: true); } }
        catch { /* Ignora lock transitório do Windows ao limpar pasta temporária. */ }
    }

    [Fact]
    public async Task E2E_FluxoCompletoSqliteECarencia30Minutos()
    {
        var libDir = Path.Combine(_tempDir, "Biblioteca");
        var tempDlDir = Path.Combine(_tempDir, "TempDownloads");
        var dbPath = Path.Combine(_tempDir, "e2e.db");
        Directory.CreateDirectory(libDir);
        Directory.CreateDirectory(tempDlDir);

        using var repo = new SqliteRepository(dbPath);
        var fs = new WindowsNtfsFileSystemAdapter();
        var indexer = new FakeIndexerE2E();
        var downloader = new FakeDownloaderE2E();
        var post = new FakePostProcessorE2E();
        var player = new FakePlayerE2E();

        var agora = new DateTimeOffset(2026, 6, 15, 18, 0, 0, TimeSpan.Zero);
        repo.SalvarObra(501, "Frieren", new SearchProfile(preferredGroups: ["SubsPlease"], resolution: "1080p"));
        // Ep 1 exibido há 2h (liberado); Ep 2 exibido há apenas 10 min (bloqueado pela carência de 30 min)
        repo.SalvarEpisodio(new TrackedEpisode("501:ep01", 501, 1.0, agora.AddHours(-2).ToString("O"), EpisodeStatus.AguardandoExibicao));
        repo.SalvarEpisodio(new TrackedEpisode("501:ep02", 501, 2.0, agora.AddMinutes(-10).ToString("O"), EpisodeStatus.AguardandoExibicao));

        var hash1 = "1111111111111111111111111111111111111111";
        indexer.Lancamentos.Add(ReleaseParser.ParseRelease("[SubsPlease] Frieren - 01 (1080p) [PT-BR]", $"magnet:?xt=urn:btih:{hash1}", hash1)!);
        indexer.Lancamentos.Add(ReleaseParser.ParseRelease("[SubsPlease] Frieren - 02 (1080p) [PT-BR]", "magnet:?xt=urn:btih:2222222222222222222222222222222222222222", "2222222222222222222222222222222222222222")!);

        var pipeline = new PipelineEpisodiosService(repo, indexer, downloader, post, fs, libDir, tempDownloadsDir: tempDlDir);
        var playerMgr = new GerenciadorPlayerService(repo, player, fs, libDir, _ => { }, downloader: downloader, tempDownloadsDir: tempDlDir);
        using var coord = new CoordenadorCicloPipelineService(repo, pipeline, playerMgr, _ => { });

        var r1 = await coord.ExecutarCicloSchedulerAsync(agora);
        Assert.Equal(1, r1["promovidos"]);
        Assert.Equal(EpisodeStatus.Baixando, repo.ObterEpisodio("501:ep01")!.Status);
        Assert.Equal(EpisodeStatus.AguardandoExibicao, repo.ObterEpisodio("501:ep02")!.Status);

        // Conclui torrent no sistema de arquivos real
        var rawDir = Path.Combine(tempDlDir, "Frieren");
        Directory.CreateDirectory(rawDir);
        var rawFile = Path.Combine(rawDir, "Frieren - 01.mkv");
        await File.WriteAllBytesAsync(rawFile, new byte[2048]);
        downloader.Torrents[hash1] = new TorrentStatus(hash1, "Frieren - 01", "uploading", 1.0, rawDir);
        downloader.Arquivos[hash1] = [new(0, "Frieren - 01.mkv", rawFile, 2048, 1.0, 1)];

        var r2 = await coord.ExecutarCicloSchedulerAsync(agora);
        Assert.Equal(1, r2["processados"]);
        var ep1Pronto = repo.ObterEpisodio("501:ep01")!;
        Assert.Equal(EpisodeStatus.ProntoParaAssistir, ep1Pronto.Status);
        Assert.True(File.Exists(ep1Pronto.ProcessedFilePath));

        // Reprodução >= 85% marca como assistido automaticamente
        Assert.True(await playerMgr.ReproduzirEpisodioAsync("501:ep01"));
        player.Sessao = new PlayerSessionStatus(true, ep1Pronto.ProcessedFilePath, 900_000, 1_000_000, 2);
        await playerMgr.MonitorarSessaoPlayerAtivaAsync();
        Assert.Equal(EpisodeStatus.Assistido, repo.ObterEpisodio("501:ep01")!.Status);
    }

    [Fact]
    public async Task E2E_LimpezaSeletivaProtegeArquivosAtivosEBatchNoSqliteReal()
    {
        var libDir = Path.Combine(_tempDir, "LibClean");
        var tempDlDir = Path.Combine(_tempDir, "TempClean");
        var dbPath = Path.Combine(_tempDir, "clean.db");
        Directory.CreateDirectory(libDir);
        Directory.CreateDirectory(tempDlDir);

        using var repo = new SqliteRepository(dbPath);
        var fs = new WindowsNtfsFileSystemAdapter();
        var downloader = new FakeDownloaderE2E();

        var epAtivoPath = Path.Combine(libDir, "Anime", "Ep01.mkv");
        var manualNaObraAtiva = Path.Combine(libDir, "Anime", "ExtraManual.mkv");
        var orfaoLibPath = Path.Combine(libDir, "ObraRemovida", "Orfao.mkv");
        var orfaoTempPath = Path.Combine(tempDlDir, "sobra_antiga.mkv");
        Directory.CreateDirectory(Path.GetDirectoryName(epAtivoPath)!);
        Directory.CreateDirectory(Path.GetDirectoryName(orfaoLibPath)!);
        await File.WriteAllBytesAsync(epAtivoPath, new byte[1024]);
        await File.WriteAllBytesAsync(manualNaObraAtiva, new byte[1024]);
        await File.WriteAllBytesAsync(orfaoLibPath, new byte[1024]);
        await File.WriteAllBytesAsync(orfaoTempPath, new byte[1024]);

        repo.SalvarObra(601, "Anime", new SearchProfile());
        repo.SalvarEpisodio(new TrackedEpisode(
            "601:ep01", 601, 1.0, DateTimeOffset.UtcNow.AddDays(-1).ToString("O"),
            EpisodeStatus.ProntoParaAssistir, ProcessedFilePath: epAtivoPath));

        var limpeza = new LimpezaOrfaosService(repo, fs, libDir, downloader, tempDlDir);
        var res = await limpeza.LimparSobrasAsync(incluirSobrasTemp: true, incluirOrfaosBiblioteca: true, removerTorrentsOrfaos: true);

        Assert.True(File.Exists(epAtivoPath));
        Assert.True(File.Exists(manualNaObraAtiva));
        Assert.False(File.Exists(orfaoLibPath));
        Assert.False(File.Exists(orfaoTempPath));
        Assert.True(res.ArquivosRemovidos + res.ArquivosBibliotecaRemovidos >= 2);
    }

    [Fact]
    public async Task E2E_CliCheckEMockCheckExecutamComCodigoZero()
    {
        var baseDir = AppContext.BaseDirectory;
        var exePath = Path.Combine(baseDir, "ACE.exe");
        var dllPath = Path.Combine(baseDir, "ACE.dll");
        var usaExe = File.Exists(exePath);

        foreach (var flag in new[] { "--check", "--mock-check" })
        {
            var isoDir = Path.Combine(_tempDir, "cli_" + flag.TrimStart('-'));
            Directory.CreateDirectory(isoDir);
            var psi = new ProcessStartInfo
            {
                FileName = usaExe ? exePath : "dotnet",
                Arguments = usaExe ? flag : $"\"{dllPath}\" {flag}",
                WorkingDirectory = isoDir,
                RedirectStandardOutput = true,
                RedirectStandardError = true,
                UseShellExecute = false,
                CreateNoWindow = true,
            };
            psi.Environment["ACE_DB_PATH"] = Path.Combine(isoDir, "cli.db");
            psi.Environment["ACE_LIBRARY_DIR"] = Path.Combine(isoDir, "Biblioteca");
            psi.Environment["ACE_LOG_DIR"] = Path.Combine(isoDir, "logs");
            psi.Environment["QBITTORRENT_PROFILE_DIR"] = Path.Combine(isoDir, "qb");

            using var proc = Process.Start(psi)!;
            var stdout = await proc.StandardOutput.ReadToEndAsync();
            var stderr = await proc.StandardError.ReadToEndAsync();
            await proc.WaitForExitAsync();

            Assert.True(proc.ExitCode == 0, $"Falha {flag} (exit {proc.ExitCode}): {stderr}\n{stdout}");
            Assert.Contains("[OK]", stdout, StringComparison.Ordinal);
        }
    }

    private sealed class FakeIndexerE2E : IIndexerPort
    {
        public List<ReleaseCandidate> Lancamentos { get; } = [];
        public Task<IReadOnlyList<ReleaseCandidate>> ObterUltimosLancamentosAsync(int limit = 75, CancellationToken ct = default)
            => Task.FromResult<IReadOnlyList<ReleaseCandidate>>(Lancamentos.Take(limit).ToList());
        public Task<IReadOnlyList<ReleaseCandidate>> BuscarPorTermoAsync(string termo, int limit = 50, CancellationToken ct = default)
            => Task.FromResult<IReadOnlyList<ReleaseCandidate>>(Lancamentos);
        public Task<IReadOnlyList<ReleaseCandidate>> BuscarDubladoAsync(string termo, int limit = 50, CancellationToken ct = default, double? episodioNumero = null)
            => Task.FromResult<IReadOnlyList<ReleaseCandidate>>([]);
    }

    private sealed class FakeDownloaderE2E : IDownloaderPort
    {
        public Dictionary<string, TorrentStatus> Torrents { get; } = new(StringComparer.OrdinalIgnoreCase);
        public Dictionary<string, List<TorrentFileEntry>> Arquivos { get; } = new(StringComparer.OrdinalIgnoreCase);
        public Task<bool> EstaOnlineAsync(CancellationToken ct = default) => Task.FromResult(true);
        public Task<string?> AdicionarTorrentAsync(string magnetUrl, string? savePath = null, string? category = null, CancellationToken ct = default)
        {
            var hash = magnetUrl.Contains("1111") ? "1111111111111111111111111111111111111111" : "2222222222222222222222222222222222222222";
            Torrents[hash] = new TorrentStatus(hash, "E2E", "downloading", 0.5, savePath ?? "");
            return Task.FromResult<string?>(hash);
        }
        public Task<TorrentStatus?> ObterStatusTorrentAsync(string h, CancellationToken ct = default) => Task.FromResult(Torrents.GetValueOrDefault(h));
        public Task<IReadOnlyDictionary<string, TorrentStatus>> ObterStatusTorrentsEmLoteAsync(IEnumerable<string> hashes, CancellationToken ct = default)
            => Task.FromResult<IReadOnlyDictionary<string, TorrentStatus>>(Torrents);
        public Task<IReadOnlyList<TorrentFileEntry>> ListarArquivosTorrentAsync(string h, CancellationToken ct = default)
            => Task.FromResult<IReadOnlyList<TorrentFileEntry>>(Arquivos.TryGetValue(h, out var l) ? l : []);
        public Task<bool> DefinirPrioridadeArquivosAsync(string h, IEnumerable<int> ids, int p, CancellationToken ct = default) => Task.FromResult(true);
        public Task<string?> ObterArquivoPrincipalAsync(string h, CancellationToken ct = default)
            => Task.FromResult(Arquivos.TryGetValue(h, out var l) ? l.FirstOrDefault()?.FullPath : null);
        public Task<string?> ObterArquivoEpisodioAsync(string h, double ep, int? s = null, CancellationToken ct = default) => ObterArquivoPrincipalAsync(h, ct);
        public Task<bool> EstaConcluidoParaProcessamentoAsync(string h, double? ep = null, CancellationToken ct = default)
            => Task.FromResult(Torrents.TryGetValue(h, out var st) && st.Progress >= 1.0 && st.State == "uploading");
        public Task<bool> MoverTorrentAsync(string h, string p, CancellationToken ct = default) => Task.FromResult(true);
        public Task<bool> RemoverTorrentAsync(string h, bool apagarDados = false, CancellationToken ct = default) => Task.FromResult(Torrents.Remove(h));
    }

    private sealed class FakePostProcessorE2E : IPostProcessorPort
    {
        public bool EstaDisponivel() => true;
        public Task<PostProcessResult> ProcessarEpisodioAsync(PostProcessRequest req, CancellationToken ct = default)
            => Task.FromResult(new PostProcessResult(true, 2, true, false, null));
    }

    private sealed class FakePlayerE2E : IPlayerPort
    {
        public PlayerSessionStatus Sessao { get; set; } = new(false, null, 0, 0, 0);
        public bool EstaDisponivel() => true;
        public Task<bool> ReproduzirAsync(string filePath, long startMs = 0, CancellationToken ct = default)
        {
            Sessao = new PlayerSessionStatus(true, filePath, startMs, 1_000_000, 2);
            return Task.FromResult(true);
        }
        public Task<PlayerSessionStatus> ObterStatusReproducaoAsync(CancellationToken ct = default) => Task.FromResult(Sessao);
        public void Parar() => Sessao = Sessao with { IsRunning = false, State = 0 };
    }
}
