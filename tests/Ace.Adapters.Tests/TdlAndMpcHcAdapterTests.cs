using System.Net;
using System.Text;
using Ace.Adapters.System;
using Ace.Domain;

namespace Ace.Adapters.Tests;

public sealed class TdlAndMpcHcAdapterTests : IDisposable
{
    private readonly string _tempDir;

    public TdlAndMpcHcAdapterTests()
    {
        _tempDir = Path.Combine(Path.GetTempPath(), $"ace_sys_test_{Guid.NewGuid():N}");
        Directory.CreateDirectory(_tempDir);
    }

    public void Dispose()
    {
        if (Directory.Exists(_tempDir))
        {
            Directory.Delete(_tempDir, recursive: true);
        }
    }

    [Fact]
    public async Task TdlCliSidecarAdapter_MontaComandoInjetaPathEMapeiaCodigosDeSaida()
    {
        var mkvDir = Path.Combine(_tempDir, "bin", "mkvtoolnix");
        var mkvExe = Path.Combine(mkvDir, "mkvmerge.exe");
        var tdlExe = Path.Combine(_tempDir, "bin", "TradutorLegendas", "tdl-cli.exe");
        Directory.CreateDirectory(mkvDir);
        Directory.CreateDirectory(Path.GetDirectoryName(tdlExe)!);
        File.WriteAllBytes(mkvExe, []);
        File.WriteAllBytes(tdlExe, []);

        global::System.Diagnostics.ProcessStartInfo? capturedPsi = null;
        var exitAtual = 0;
        var stdoutAtual = """{"status":"ok","output_video_path":"D:\\Biblioteca\\Frieren\\01.mkv"}""";

        var adapter = new TdlCliSidecarAdapter(
            tdlExe,
            diretorioBase: _tempDir,
            runner: (psi, _) =>
            {
                capturedPsi = psi;
                return Task.FromResult((exitAtual, stdoutAtual, string.Empty));
            });

        Assert.True(adapter.EstaDisponivel());
        Assert.True(adapter.MkvToolNixDisponivel());

        var req = new PostProcessRequest(@"D:\Temp\01.mkv", @"D:\Biblioteca\Frieren", "Frieren", 101, "pt-br", true);
        var resOk = await adapter.ProcessarEpisodioAsync(req);

        Assert.True(resOk.Success);
        Assert.Equal(@"D:\Biblioteca\Frieren\01.mkv", resOk.OutputVideoPath);
        Assert.NotNull(capturedPsi);
        Assert.Equal("1", capturedPsi!.Environment["PYTHONUTF8"]);
        Assert.Contains(mkvDir, capturedPsi.Environment["PATH"]);
        Assert.Contains("--headless", capturedPsi.ArgumentList);
        Assert.Contains("--enable-whisper", capturedPsi.ArgumentList);

        // Código 2: idioma já existente -> skipped_already_exists
        exitAtual = (int)CodigoSaidaCli.IgnoradoIdiomaExistente;
        stdoutAtual = string.Empty;
        var resSkip = await adapter.ProcessarEpisodioAsync(req);
        Assert.True(resSkip.Success);
        Assert.True(resSkip.SkippedAlreadyExists);

        // Código 3: erro transitório de rede -> should_retry
        exitAtual = (int)CodigoSaidaCli.ErroRedeOuDisjuntor;
        var resRetry = await adapter.ProcessarEpisodioAsync(req);
        Assert.False(resRetry.Success);
        Assert.True(resRetry.ShouldRetry);

        // Código 0 sem JSON válido -> erro fatal
        exitAtual = 0;
        stdoutAtual = "log sem json";
        var resSemJson = await adapter.ProcessarEpisodioAsync(req);
        Assert.False(resSemJson.Success);
        Assert.False(resSemJson.ShouldRetry);
    }

    [Fact]
    public async Task MpcHcWindowsAdapter_LeVariablesHtmlEFazFallbackParaIniPortatil()
    {
        var mpcExe = Path.Combine(_tempDir, "mpc-hc64.exe");
        var video = Path.Combine(_tempDir, "ep01.mkv");
        var ini = Path.Combine(_tempDir, "mpc-hc64.ini");
        File.WriteAllBytes(mpcExe, []);
        File.WriteAllBytes(video, []);
        File.WriteAllText(ini, $"[Settings]\nFile Name 0={video}\nFile Position 0=450000000\n");

        var retornarHtml = true;
        var handler = new StubHttpMessageHandler((_, _) =>
        {
            if (retornarHtml)
            {
                var html = $"""<p id="filepath">{video}</p><p id="position">120000</p><p id="duration">1440000</p><p id="state">2</p>""";
                return new HttpResponseMessage(HttpStatusCode.OK)
                {
                    Content = new StringContent(html, Encoding.UTF8, "text/html"),
                };
            }
            return new HttpResponseMessage(HttpStatusCode.ServiceUnavailable);
        });

        using var http = new HttpClient(handler);
        using var mpc = new MpcHcWindowsAdapter(mpcExe, httpClient: http, processStarter: _ => null);

        Assert.True(await mpc.ReproduzirAsync(video, 5000));
        var stOnline = await mpc.ObterStatusReproducaoAsync();
        Assert.True(stOnline.IsRunning);
        Assert.Equal(120_000, stOnline.PositionMs);
        Assert.Equal(1_440_000, stOnline.DurationMs);

        retornarHtml = false;
        var stFallback = await mpc.ObterStatusReproducaoAsync();
        Assert.False(stFallback.IsRunning);
        Assert.Equal(45_000, stFallback.PositionMs);
    }

    [Fact]
    public void DetectorFerramentas_RespeitaPrecedenciaPortatilEExtraToolDirs()
    {
        var extraDir = Path.Combine(_tempDir, "custom_tdl");
        Directory.CreateDirectory(extraDir);
        var pyScript = Path.Combine(extraDir, "TradutorLegendas26.py");
        var venvPy = Path.Combine(extraDir, "venv", "Scripts", "python.exe");
        Directory.CreateDirectory(Path.GetDirectoryName(venvPy)!);
        File.WriteAllText(pyScript, "print('ok')");
        File.WriteAllBytes(venvPy, []);

        var detector = new DetectorFerramentas(
            _tempDir,
            envGetter: key => key == "ACE_EXTRA_TOOL_DIRS" ? extraDir : null);

        var detSistema = detector.DetectarTradutor();
        Assert.True(detSistema.Encontrado);
        Assert.Equal(DetectorFerramentas.OrigemSistema, detSistema.Origem);
        Assert.Equal(Path.GetFullPath(venvPy), detSistema.PythonPath);

        // Colocar binário portátil em bin/TradutorLegendas deve vencer a busca no sistema
        var portatil = Path.Combine(_tempDir, "bin", "TradutorLegendas", "tdl-cli.exe");
        Directory.CreateDirectory(Path.GetDirectoryName(portatil)!);
        File.WriteAllBytes(portatil, []);

        var detPortatil = detector.DetectarTradutor();
        Assert.True(detPortatil.Encontrado);
        Assert.Equal(DetectorFerramentas.OrigemPortatil, detPortatil.Origem);
        Assert.Equal(Path.GetFullPath(portatil), detPortatil.Caminho);
    }

    [Fact]
    public async Task TdlCliSidecarAdapter_EncerraProcessoEmTimeoutReal()
    {
        var cmdPath = Path.Combine(_tempDir, "sleep_tdl.cmd");
        File.WriteAllText(cmdPath, "@echo off\r\nping -n 20 127.0.0.1 >nul\r\n");

        var adapter = new TdlCliSidecarAdapter(
            cmdPath,
            diretorioBase: _tempDir,
            timeout: TimeSpan.FromMilliseconds(200));

        var req = new PostProcessRequest(@"D:\Temp\01.mkv", @"D:\Biblioteca\Frieren", "Frieren", 101);
        var res = await adapter.ProcessarEpisodioAsync(req);

        Assert.False(res.Success);
        Assert.True(res.ShouldRetry);
        Assert.Contains("Timeout", res.ErrorMessage, StringComparison.OrdinalIgnoreCase);
    }

    [Fact]
    public void MpcHcWindowsAdapter_LeIniPortatilEmUtf16Le()
    {
        var mpcExe = Path.Combine(_tempDir, "mpc-hc64.exe");
        var video = Path.Combine(_tempDir, "ep_utf16.mkv");
        var ini = Path.Combine(_tempDir, "mpc-hc64.ini");
        File.WriteAllBytes(mpcExe, []);
        File.WriteAllBytes(video, []);
        File.WriteAllText(ini, $"[Settings]\r\nFile Name 0={video}\r\nFile Position 0=600000000\r\n", Encoding.Unicode);

        Assert.Equal(60_000, MpcHcWindowsAdapter.LerPosicaoIniPortatil(mpcExe, video));
    }

    [Fact]
    public void DetectorFerramentas_DetectaDistTradutorEIdentificaExecutavelLegadoSemHeadless()
    {
        Assert.True(DetectorFerramentas.EhExecutavelTradutorLegadoSemHeadless(@"F:\TDL\dist\TaradutorLegendas\TaradutorLegendas.exe"));
        Assert.True(DetectorFerramentas.EhExecutavelTradutorLegadoSemHeadless("TradutorLegendas_Classico.exe"));
        Assert.False(DetectorFerramentas.EhExecutavelTradutorLegadoSemHeadless("TradutorLegendas.exe"));
        Assert.False(DetectorFerramentas.EhExecutavelTradutorLegadoSemHeadless("TradutorLegendas26.py"));

        var raiz = Path.Combine(_tempDir, "pai");
        var projeto = Path.Combine(raiz, "ACE");
        var exeDist = Path.Combine(raiz, "TDL", "dist", "TradutorLegendas", "TradutorLegendas.exe");
        Directory.CreateDirectory(projeto);
        Directory.CreateDirectory(Path.GetDirectoryName(exeDist)!);
        File.WriteAllBytes(exeDist, []);

        var det = new DetectorFerramentas(projeto, envGetter: _ => null).DetectarTradutor();
        Assert.True(det.Encontrado);
        Assert.Equal(Path.GetFullPath(exeDist), det.Caminho);
    }

    [Fact]
    public async Task MpcHcWindowsAdapter_PassaStartAntesDePlayParaRetomadaConfiavel()
    {
        var mpcExe = Path.Combine(_tempDir, "mpc-hc64.exe");
        var video = Path.Combine(_tempDir, "ep03.mkv");
        File.WriteAllBytes(mpcExe, []);
        File.WriteAllBytes(video, []);

        IReadOnlyList<string>? capturado = null;
        using var mpc = new MpcHcWindowsAdapter(mpcExe, processStarter: args => { capturado = args; return null; });

        Assert.True(await mpc.ReproduzirAsync(video, 120_000));
        Assert.NotNull(capturado);
        var lista = capturado!.ToList();
        var idxStart = lista.IndexOf("/start");
        var idxPlay = lista.IndexOf("/play");
        Assert.True(idxStart > 1, "Flag /start deve ser enviada após o caminho do vídeo.");
        Assert.Equal("120000", lista[idxStart + 1]);
        Assert.True(idxStart < idxPlay, "No clsid2/mpc-hc, /start <ms> deve preceder /play para garantir seek.");
    }
}
