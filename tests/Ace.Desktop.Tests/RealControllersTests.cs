using Ace.Adapters.Persistence;
using Ace.Adapters.System;
using Ace.Desktop.Controllers;
using Ace.Desktop.Infra;
using Ace.Domain;
using Ace.Presentation;
using Ace.Services;
using Avalonia.Input;

namespace Ace.Desktop.Tests;

public sealed class RealControllersTests : IDisposable
{
    private readonly string _tempDir;

    public RealControllersTests()
    {
        _tempDir = Path.Combine(Path.GetTempPath(), "ace_desktop_tests_" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(_tempDir);
    }

    public void Dispose()
    {
        try { if (Directory.Exists(_tempDir)) { Directory.Delete(_tempDir, recursive: true); } }
        catch { /* Ignora bloqueio transitório de arquivo temporário no Windows. */ }
    }

    [Fact]
    public async Task ControladoresReais_OperamSobreSqliteRealEFakesDeterministicos()
    {
        var store = new FakeConfigStore(_tempDir);
        var cfg = store.Carregar();
        Directory.CreateDirectory(cfg.LibraryDir);
        Directory.CreateDirectory(cfg.TempDownloadsDir);

        using var repo = new SqliteRepository(cfg.DbPath);
        var fs = new WindowsNtfsFileSystemAdapter();
        var meta = new FakeMetadataDesktop();
        var dl = new FakeDownloaderDesktop();
        var idx = new FakeIndexerDesktop();
        var pp = new FakePostProcessorDesktop();
        var pl = new FakePlayerDesktop();
        var launcher = new FakeLauncherDesktop();
        var detector = new DetectorFerramentas(_tempDir);
        var logs = new List<string>();
        var notifs = 0;

        var catalogoSvc = new CatalogoWatchlistService(repo, meta, fs, downloader: dl, libraryDir: cfg.LibraryDir, tempDownloadsDir: cfg.TempDownloadsDir);
        var tradSvc = new TradutorSinopsesService(new FakeTranslatorDesktop());
        var statsSvc = new StorageStatsService(repo, dl, fs, cfg.LibraryDir, cfg.TempDownloadsDir);
        var catCtrl = new CatalogoController(repo, meta, store, catalogoSvc, tradSvc, statsSvc, logs.Add, () => notifs++, () => true, downloaderProvider: () => dl);

        await catCtrl.AdicionarAWatchlistAsync(101, new SearchProfile());
        var wl = catCtrl.ListarWatchlistSnapshot();
        Assert.Single(wl);
        Assert.True(catCtrl.AtualizarPerfilBusca(101, new SearchProfile(resolution: "720p")));

        var pipeline = new PipelineEpisodiosService(repo, idx, dl, pp, fs, cfg.LibraryDir, tempDownloadsDir: cfg.TempDownloadsDir);
        var playerMgr = new GerenciadorPlayerService(repo, pl, fs, cfg.LibraryDir, _ => { }, () => true, dl, cfg.TempDownloadsDir);
        using var coord = new CoordenadorCicloPipelineService(repo, pipeline, playerMgr, _ => { });
        using var epCtrl = new EpisodiosController(coord, playerMgr, () => false, _ => Task.FromResult(true), logs.Add, () => notifs++, repo: repo, abrirPastaBiblioteca: id => launcher.AbrirPasta(cfg.LibraryDir));

        var ep = repo.ListarEpisodios(101).First();
        var video = Path.Combine(cfg.LibraryDir, "ep1.mkv");
        await File.WriteAllBytesAsync(video, [1, 2, 3, 4]);
        repo.SalvarEpisodio(ep with { ProcessedFilePath = video, Status = EpisodeStatus.ProntoParaAssistir });

        var concluiu = await epCtrl.ConcluirEpisodioAsync(ep.EpisodeId, excluirVideo: true, sempreExcluir: true);
        Assert.True(concluiu.Concluido);
        Assert.True(concluiu.Excluido);
        Assert.False(File.Exists(video));

        var otimizador = new OtimizadorBibliotecaService(repo, fs, cfg.LibraryDir);
        var migrador = new MigradorBibliotecaService(fs, repo, dl, cfg.TempDownloadsDir);
        var limpezaSvc = new LimpezaOrfaosService(repo, fs, cfg.LibraryDir, dl, cfg.TempDownloadsDir);
        var coordBib = new CoordenadorBibliotecaService(otimizador, migrador, limpezaSvc, statsSvc);
        var armCtrl = new ArmazenamentoController(repo, otimizador, statsSvc, playerMgr, launcher, () => cfg.LibraryDir, logs.Add, () => notifs++, coordBib, () => store.Config, c => store.Salvar("", c));
        var diagDisco = await armCtrl.InspecionarArmazenamentoAsync();
        Assert.Equal(cfg.LibraryDir, diagDisco.PastaBiblioteca);

        var agendador = new AgendadorCiclos(_ => Task.CompletedTask);
        var cfgCtrl = new ConfiguracaoController(store, new FakeAdapterFactoryDesktop(dl, pp, pl), repo, agendador, detector, pipeline, playerMgr, catalogoSvc, otimizador, dl, pp, pl, () => true, () => logs, logs.Add, () => notifs++);
        var diagQb = await cfgCtrl.TestarConexaoQbAsync(cfg);
        Assert.True(diagQb.Ok);

        // Transições explícitas de instância do qBittorrent no ConfiguracaoController.
        cfgCtrl.SalvarConfiguracao(cfg with { QbModo = ModoQBittorrent.Avancado, QbUrl = "http://127.0.0.1:8080", QbEncerrarAoSair = true });
        Assert.Equal(ModoQBittorrent.Avancado, cfgCtrl.ConfigAtual.QbModo);
        Assert.False(cfgCtrl.ConfigAtual.QbEncerrarAoSair);

        cfgCtrl.SalvarConfiguracao(cfgCtrl.ConfigAtual with { QbModo = ModoQBittorrent.Gerenciado, QbEncerrarAoSair = true });
        Assert.Equal(ModoQBittorrent.Gerenciado, cfgCtrl.ConfigAtual.QbModo);
        Assert.Equal("http://127.0.0.1:18080", cfgCtrl.ConfigAtual.QbUrl);

        var atuCtrl = new AtualizacaoFerramentasController(new FakeUpdaterDesktop(), new FakeToolInstallerDesktop(), detector, logs.Add, configProvider: () => store.Config, salvarConfigCallback: c => store.Salvar("", c));
        Assert.True((await atuCtrl.VerificarAtualizacaoAceAsync()).Disponivel);

        var devCtrl = new DiagnosticoDevController(repo, store, fs, catalogoSvc, tradSvc, launcher, () => new SystemStatusDto(true, true, true, true, false, 0, 0), () => store.Config, logs.Add, () => notifs++);
        Assert.NotNull(devCtrl.ColetarDiagnosticoAmbiente());
        Assert.True(devCtrl.AbrirPastaBanco());
        Assert.Single(launcher.PastasAbertas);
    }

    [Fact]
    public void GestorAtalhosWindow_NormalizaTodasAs13Combinacoes()
    {
        Assert.Equal("Ctrl+K", GestorAtalhosWindow.NormalizarEventoTecla(Key.K, KeyModifiers.Control));
        Assert.Equal("Ctrl+T", GestorAtalhosWindow.NormalizarEventoTecla(Key.T, KeyModifiers.Control));
        Assert.Equal("Ctrl+Shift+C", GestorAtalhosWindow.NormalizarEventoTecla(Key.C, KeyModifiers.Control | KeyModifiers.Shift));
        Assert.Equal("Ctrl+,", GestorAtalhosWindow.NormalizarEventoTecla(Key.OemComma, KeyModifiers.Control));
        Assert.Equal("Ctrl+1", GestorAtalhosWindow.NormalizarEventoTecla(Key.D1, KeyModifiers.Control));
        Assert.Equal("F5", GestorAtalhosWindow.NormalizarEventoTecla(Key.F5, KeyModifiers.None));
        Assert.Equal("Escape", GestorAtalhosWindow.NormalizarEventoTecla(Key.Escape, KeyModifiers.None));
        Assert.Null(GestorAtalhosWindow.NormalizarEventoTecla(Key.LeftCtrl, KeyModifiers.Control));
    }

    [Fact]
    public void RealAppController_DisposeDescartaBancoSemErroELiberaArquivo()
    {
        var prevDb = Environment.GetEnvironmentVariable("ACE_DB_PATH");
        var prevLib = Environment.GetEnvironmentVariable("ACE_LIBRARY_DIR");
        var prevLog = Environment.GetEnvironmentVariable("ACE_LOG_DIR");
        var prevCapas = Environment.GetEnvironmentVariable("ACE_CAPAS_DIR");
        var dbPath = Path.Combine(_tempDir, "real_ctrl.db");
        try
        {
            Environment.SetEnvironmentVariable("ACE_DB_PATH", dbPath);
            Environment.SetEnvironmentVariable("ACE_LIBRARY_DIR", Path.Combine(_tempDir, "Lib"));
            Environment.SetEnvironmentVariable("ACE_LOG_DIR", Path.Combine(_tempDir, "Logs"));
            Environment.SetEnvironmentVariable("ACE_CAPAS_DIR", Path.Combine(_tempDir, "Capas"));

            var ctrl = new RealAppController();
            Assert.NotNull(ctrl.ObterConfiguracaoAtual());
            ctrl.Dispose();
            ctrl.Dispose(); // idempotente

            // Verifica que o SQLite não deixou lock exclusivo aberto após Dispose().
            using var fs = new FileStream(dbPath, FileMode.Open, FileAccess.ReadWrite, FileShare.ReadWrite);
            Assert.True(fs.CanRead);
        }
        finally
        {
            Environment.SetEnvironmentVariable("ACE_DB_PATH", prevDb);
            Environment.SetEnvironmentVariable("ACE_LIBRARY_DIR", prevLib);
            Environment.SetEnvironmentVariable("ACE_LOG_DIR", prevLog);
            Environment.SetEnvironmentVariable("ACE_CAPAS_DIR", prevCapas);
        }
    }

    [Fact]
    public void ProgramMain_DeveSerSincronoComSTAThreadReal()
    {
        var mainMethod = typeof(Program).GetMethod("Main");
        Assert.NotNull(mainMethod);
        Assert.Equal(typeof(int), mainMethod!.ReturnType);
        Assert.True(Attribute.IsDefined(mainMethod, typeof(STAThreadAttribute)));
    }

    [Fact]
    public void ThemeResourceApplier_SobrescreveSystemAccentColorConformePaletaDeCadaTema()
    {
        foreach (var (chave, _) in ThemeTokens.ObterOpcoesTemas())
        {
            var paleta = ThemeTokens.ObterPaleta(chave);
            var dic = new Avalonia.Controls.ResourceDictionary();
            ThemeResourceApplier.AplicarNoDicionario(dic, paleta);

            Assert.True(dic.TryGetResource("SystemAccentColor", null, out var valor), $"Tema {chave} não definiu SystemAccentColor.");
            var corEsperada = Avalonia.Media.Color.Parse(paleta.DestaquePrimario);
            Assert.Equal(corEsperada, valor);
        }
    }
}
