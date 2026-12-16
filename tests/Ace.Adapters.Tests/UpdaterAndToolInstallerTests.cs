using global::System.IO.Compression;
using global::System.Net;
using global::System.Security.Cryptography;
using global::System.Text;
using Ace.Adapters.Integrations;
using Ace.Adapters.Persistence;
using Ace.Adapters.System;
using Ace.Desktop.Controllers;
using Ace.Desktop.Infra;
using Ace.Domain;
using Ace.Ports;
using Ace.Services;

namespace Ace.Adapters.Tests;

public sealed class UpdaterAndToolInstallerTests : IDisposable
{
    private readonly string _tempDir = Directory.CreateTempSubdirectory("ace_upd_test_").FullName;

    public void Dispose()
    {
        try { Directory.Delete(_tempDir, recursive: true); } catch { }
    }

    [Fact]
    public void SemVerHelper_ComparaVersoesPreReleaseEManifesto()
    {
        Assert.True(SemVerHelper.VersaoMaisRecente("v2.0.0", "1.9.0"));
        Assert.True(SemVerHelper.VersaoMaisRecente("v2.0.0", "2.0.0-rc.1"));
        Assert.False(SemVerHelper.VersaoMaisRecente("v2.0.0-rc.1", "2.0.0"));
        Assert.False(SemVerHelper.VersaoMaisRecente("v1.9.0", "1.9.0"));

        var tradDir = Path.Combine(_tempDir, "trad");
        SemVerHelper.GravarManifestoTradutor(tradDir, "v1.4.2", "tdl-cli.exe", "ABC123");
        var lido = SemVerHelper.LerManifestoTradutor(tradDir);
        Assert.Equal("1.4.2", lido["tag"]);
        Assert.Equal("tdl-cli.exe", lido["asset"]);
        Assert.Equal("abc123", lido["sha256"]);
    }

    [Fact]
    public void GithubReleaseAdapter_ExtrairZipSeguro_BloqueiaZipSlip()
    {
        var zipPath = Path.Combine(_tempDir, "malicioso.zip");
        using (var archive = ZipFile.Open(zipPath, ZipArchiveMode.Create))
        {
            var entry = archive.CreateEntry("../evil.exe");
            using var w = new StreamWriter(entry.Open());
            w.Write("malicious");
        }

        var destino = Path.Combine(_tempDir, "ext");
        Assert.Throws<InvalidOperationException>(() => GithubReleaseAdapter.ExtrairZipSeguro(zipPath, destino));
    }

    [Fact]
    public async Task AceUpdaterAdapter_RejeitaHashAusenteEDivergenteEPreparaValido()
    {
        var zipBytes = CriarZipPacoteAceValido();
        var shaReal = Convert.ToHexStringLower(SHA256.HashData(zipBytes));

        var handler = new StubHttpMessageHandler((req, _) =>
        {
            var url = req.RequestUri!.ToString();
            if (url.EndsWith("releases/latest", StringComparison.Ordinal))
            {
                var json = $$"""
                {
                  "tag_name": "v2.1.0",
                  "html_url": "https://github.com/CaioRosa96/Omnime/releases/tag/v2.1.0",
                  "body": "Notas",
                  "assets": [
                    {"name": "ACE-v2.1.0-win64.zip", "browser_download_url": "https://github.com/CaioRosa96/Omnime/releases/download/v2.1.0/ACE-v2.1.0-win64.zip"},
                    {"name": "SHA256SUMS.txt", "browser_download_url": "https://github.com/CaioRosa96/Omnime/releases/download/v2.1.0/SHA256SUMS.txt"}
                  ]
                }
                """;
                return new HttpResponseMessage(HttpStatusCode.OK) { Content = new StringContent(json, Encoding.UTF8, "application/json") };
            }
            if (url.EndsWith("SHA256SUMS.txt", StringComparison.Ordinal))
            {
                return new HttpResponseMessage(HttpStatusCode.OK) { Content = new StringContent($"{shaReal}  ACE-v2.1.0-win64.zip\n", Encoding.UTF8) };
            }
            return new HttpResponseMessage(HttpStatusCode.OK) { Content = new ByteArrayContent(zipBytes) };
        });

        using var http = new HttpClient(handler);
        using var github = new GithubReleaseAdapter(http);
        var detector = new DetectorFerramentas(_tempDir);
        var installer = new SidecarToolInstaller(detector, github, new WingetCliAdapter());
        var appDir = Directory.CreateDirectory(Path.Combine(_tempDir, "app")).FullName;
        var updater = new AceUpdaterAdapter(detector, github, installer, appDir, executandoCompiladoOverride: true);

        var semSha = new ResultadoVerificacaoAtualizacao("ace", "2.0.0", "2.1.0", true, true, "", "https://github.com/CaioRosa96/Omnime/releases/download/v2.1.0/ACE-v2.1.0-win64.zip", "ACE-v2.1.0-win64.zip", "");
        await Assert.ThrowsAsync<InvalidOperationException>(() => updater.PrepararAtualizacaoAceAsync(semSha));

        var shaErrado = semSha with { Sha256Esperado = new string('0', 64) };
        await Assert.ThrowsAsync<InvalidOperationException>(() => updater.PrepararAtualizacaoAceAsync(shaErrado));

        var verif = await updater.VerificarAtualizacaoAceAsync("2.0.0-rc.1");
        Assert.True(verif.Disponivel);
        Assert.True(verif.PodeAutoAtualizar);
        Assert.Equal(shaReal, verif.Sha256Esperado);

        var plano = await updater.PrepararAtualizacaoAceAsync(verif);
        Assert.True(File.Exists(Path.Combine(plano.DiretorioExtraido, "ACE.exe")));
        try { Directory.Delete(plano.DiretorioStaging, recursive: true); } catch { }
    }

    [Fact]
    public void OnedirUpdateHelper_PreservaDadosEFazRollbackEmFalha()
    {
        var appDir = Directory.CreateDirectory(Path.Combine(_tempDir, "app_rb")).FullName;
        var srcDir = Directory.CreateDirectory(Path.Combine(_tempDir, "src_rb")).FullName;

        File.WriteAllText(Path.Combine(appDir, "ACE.exe"), "v1");
        File.WriteAllText(Path.Combine(appDir, ".env"), "SECRET=1");
        File.WriteAllText(Path.Combine(appDir, "ace.db"), "db_data");
        Directory.CreateDirectory(Path.Combine(appDir, "Biblioteca"));
        File.WriteAllText(Path.Combine(appDir, "Biblioteca", "ep1.mkv"), "video");

        File.WriteAllText(Path.Combine(srcDir, "ACE.exe"), "v2");
        File.WriteAllText(Path.Combine(srcDir, "ACE.dll"), "dll_v2");

        Assert.Throws<IOException>(() =>
            OnedirUpdateHelper.AplicarSubstituicaoDiretaComRollback(appDir, srcDir, (_, dst) => !dst.EndsWith("ACE.dll", StringComparison.Ordinal)));

        Assert.Equal("v1", File.ReadAllText(Path.Combine(appDir, "ACE.exe")));
        Assert.False(File.Exists(Path.Combine(appDir, "ACE.dll")));
        Assert.Equal("SECRET=1", File.ReadAllText(Path.Combine(appDir, ".env")));

        OnedirUpdateHelper.AplicarSubstituicaoDiretaComRollback(appDir, srcDir);
        Assert.Equal("v2", File.ReadAllText(Path.Combine(appDir, "ACE.exe")));
        Assert.True(File.Exists(Path.Combine(appDir, "ACE.dll")));
        Assert.Equal("SECRET=1", File.ReadAllText(Path.Combine(appDir, ".env")));
        Assert.Equal("db_data", File.ReadAllText(Path.Combine(appDir, "ace.db")));
        Assert.True(File.Exists(Path.Combine(appDir, "Biblioteca", "ep1.mkv")));
    }

    [Fact]
    public void MpchcRegistryConfigurator_BloqueiaQuandoAtivoEAtualizaIniPortatil()
    {
        Assert.False(MpchcRegistryConfigurator.GarantirWebServerRegistroHkcu(
            (_, _) => Assert.Fail("Não deveria gravar com MPC-HC ativo"),
            () => true));

        string? chaveGravada = null;
        Assert.True(MpchcRegistryConfigurator.GarantirWebServerRegistroHkcu(
            (ch, _) => chaveGravada = ch,
            () => false));
        Assert.Equal(MpchcRegistryConfigurator.SubchaveRegistro, chaveGravada);

        var pastaIni = Directory.CreateDirectory(Path.Combine(_tempDir, "mpc")).FullName;
        var iniPath = Path.Combine(pastaIni, "mpc-hc64.ini");
        File.WriteAllText(iniPath, "[Settings]\nCustomKey=preserve\nEnableWebServer=0\n");

        MpchcRegistryConfigurator.GarantirConfigIniPortatil(pastaIni);
        var conteudo = File.ReadAllText(iniPath);
        Assert.Contains("CustomKey=preserve", conteudo);
        Assert.Contains("EnableWebServer=1", conteudo);
        Assert.Contains("WebServerPort=13579", conteudo);
    }

    [Fact]
    public void ConfiguracaoController_RecarregaAdaptadoresADuranteExecucao()
    {
        var projDir = Directory.CreateDirectory(Path.Combine(_tempDir, "proj")).FullName;
        var bib1 = Directory.CreateDirectory(Path.Combine(projDir, "Bib1")).FullName;
        var bib2 = Directory.CreateDirectory(Path.Combine(projDir, "Bib2")).FullName;
        File.WriteAllText(Path.Combine(projDir, ".env"), $"ACE_LIBRARY_DIR={bib1}\nQBITTORRENT_URL=http://127.0.0.1:18080\n");

        var store = new EnvJsonConfigStore(projDir, projDir, new Dictionary<string, string>());
        var cfg = store.Carregar();
        var detector = new DetectorFerramentas(projDir);
        var factory = new AceAdapterFactory(detector, projDir);
        using var repo = new SqliteRepository(Path.Combine(projDir, "ace.db"));
        var meta = factory.CriarMetadata(cfg, factory.CriarCoverCache(cfg));
        var idx = factory.CriarIndexer(cfg);
        var dl1 = factory.CriarDownloader(cfg);
        var pp1 = factory.CriarPostProcessor(cfg);
        var pl1 = factory.CriarPlayer(cfg);
        var fs = new WindowsNtfsFileSystemAdapter();
        var pipeline = new PipelineEpisodiosService(repo, idx, dl1, pp1, fs, bib1);
        var playerMgr = new GerenciadorPlayerService(repo, pl1, fs, bib1, _ => { });
        var catalogo = new CatalogoWatchlistService(repo, meta, fs);
        var otimizador = new OtimizadorBibliotecaService(repo, fs, bib1);
        using var agendador = new AgendadorCiclos(_ => Task.CompletedTask);

        var ctrl = new ConfiguracaoController(store, factory, repo, agendador, detector, pipeline, playerMgr, catalogo, otimizador, dl1, pp1, pl1, () => false, () => [], _ => { }, () => { });
        ctrl.SalvarConfiguracao(cfg with { LibraryDir = bib2, QbUrl = "http://127.0.0.1:18099" });

        Assert.NotSame(dl1, ctrl.DownloaderAtivo);
        Assert.NotSame(pl1, ctrl.PlayerAtivo);
        Assert.Equal(bib2, ctrl.ObterConfiguracaoAtual().LibraryDir);
        (ctrl.DownloaderAtivo as IDisposable)?.Dispose();
        (ctrl.PlayerAtivo as IDisposable)?.Dispose();
        (meta as IDisposable)?.Dispose();
        (idx as IDisposable)?.Dispose();
    }

    [Fact]
    public void OnedirUpdateHelper_GeraScriptComBomUtf8ProtegeDesinstaladorEAbortaSePidPreso()
    {
        var appDir = Directory.CreateDirectory(Path.Combine(_tempDir, "app_inno")).FullName;
        var srcDir = Directory.CreateDirectory(Path.Combine(_tempDir, "src_inno")).FullName;
        var staging = Directory.CreateDirectory(Path.Combine(_tempDir, "staging_inno")).FullName;

        File.WriteAllText(Path.Combine(appDir, "ACE.exe"), "v1");
        File.WriteAllText(Path.Combine(appDir, "unins000.exe"), "unins_exe");
        File.WriteAllText(Path.Combine(appDir, "unins000.dat"), "unins_dat");
        File.WriteAllText(Path.Combine(srcDir, "ACE.exe"), "v2");

        OnedirUpdateHelper.AplicarSubstituicaoDiretaComRollback(appDir, srcDir);
        Assert.True(File.Exists(Path.Combine(appDir, "unins000.exe")));
        Assert.True(File.Exists(Path.Combine(appDir, "unins000.dat")));

        var plano = new PlanoAplicacaoAtualizacao("2.1.0", appDir, staging, srcDir, Path.Combine(staging, "ace.zip"), "abc");
        var ps1Path = OnedirUpdateHelper.GerarScriptSubstituicaoPs1(plano, 9999);
        var bytes = File.ReadAllBytes(ps1Path);
        Assert.True(bytes.Length >= 3 && bytes[0] == 0xEF && bytes[1] == 0xBB && bytes[2] == 0xBF);

        var texto = File.ReadAllText(ps1Path);
        Assert.Contains("unins000.exe", texto, StringComparison.OrdinalIgnoreCase);
        Assert.Contains("unins000.dat", texto, StringComparison.OrdinalIgnoreCase);
        Assert.Contains("if (Get-Process -Id $targetPid", texto, StringComparison.Ordinal);
        Assert.Contains("exit 1", texto, StringComparison.Ordinal);
    }

    private static byte[] CriarZipPacoteAceValido()
    {
        using var ms = new MemoryStream();
        using (var archive = new ZipArchive(ms, ZipArchiveMode.Create, leaveOpen: true))
        {
            var e = archive.CreateEntry("ACE/ACE.exe");
            using var w = new StreamWriter(e.Open());
            w.Write("exe-binary-stub");
        }
        return ms.ToArray();
    }
}
