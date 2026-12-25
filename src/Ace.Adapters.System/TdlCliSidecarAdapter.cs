using System.Diagnostics;
using System.Globalization;
using System.Text;
using System.Text.Json;
using Ace.Domain;
using Ace.Ports;

namespace Ace.Adapters.System;

/// <summary>Invoca o TradutorLegendas / TDL via CLI Headless com isolamento de processo.</summary>
public sealed class TdlCliSidecarAdapter : IPostProcessorPort
{
    public delegate Task<(int ExitCode, string Stdout, string Stderr)> ProcessRunner(
        ProcessStartInfo startInfo,
        CancellationToken ct);

    private readonly string _executablePath;
    private readonly string? _pythonVenvPath;
    private readonly string _diretorioBase;
    private readonly string? _mkvtoolnixPath;
    private readonly ProcessRunner _runner;
    private readonly TimeSpan _timeout;

    public TdlCliSidecarAdapter(
        string executablePath,
        string? pythonVenvPath = null,
        string? diretorioBase = null,
        string? mkvtoolnixPath = null,
        ProcessRunner? runner = null,
        TimeSpan? timeout = null)
    {
        _executablePath = executablePath ?? string.Empty;
        var ehPy = !string.IsNullOrWhiteSpace(_executablePath)
            && _executablePath.Trim().EndsWith(".py", StringComparison.OrdinalIgnoreCase);

        if (ehPy && string.IsNullOrWhiteSpace(pythonVenvPath))
        {
            pythonVenvPath = DetectorFerramentas.ResolverPythonVenv(_executablePath);
        }

        _pythonVenvPath = ehPy ? pythonVenvPath : null;
        _diretorioBase = string.IsNullOrWhiteSpace(diretorioBase)
            ? AppContext.BaseDirectory
            : Path.GetFullPath(diretorioBase);
        _mkvtoolnixPath = string.IsNullOrWhiteSpace(mkvtoolnixPath) ? null : mkvtoolnixPath.Trim();
        _runner = runner ?? ExecutarProcessoPadraoAsync;
        _timeout = timeout ?? TimeSpan.FromSeconds(900);
    }

    public bool UsaPythonVenv =>
        !string.IsNullOrWhiteSpace(_pythonVenvPath)
        && !string.IsNullOrWhiteSpace(_executablePath)
        && _executablePath.Trim().EndsWith(".py", StringComparison.OrdinalIgnoreCase);

    public bool EstaDisponivel()
    {
        if (string.IsNullOrWhiteSpace(_executablePath))
        {
            return false;
        }
        if (_executablePath.Trim().EndsWith(".py", StringComparison.OrdinalIgnoreCase))
        {
            return !string.IsNullOrWhiteSpace(_pythonVenvPath)
                && File.Exists(_pythonVenvPath)
                && File.Exists(_executablePath);
        }
        return File.Exists(_executablePath);
    }

    public string ResolverMkvmergePath()
    {
        if (!string.IsNullOrWhiteSpace(_mkvtoolnixPath) && File.Exists(_mkvtoolnixPath))
        {
            return _mkvtoolnixPath;
        }
        var det = new DetectorFerramentas(_diretorioBase).DetectarMkvToolNix();
        return det.Encontrado ? det.Caminho : string.Empty;
    }

    public bool MkvToolNixDisponivel() => !string.IsNullOrEmpty(ResolverMkvmergePath());

    public ProcessStartInfo CriarProcessStartInfo(PostProcessRequest req)
    {
        var args = MontarArgumentos(req);
        var fileName = UsaPythonVenv ? _pythonVenvPath! : _executablePath;

        var psi = new ProcessStartInfo
        {
            FileName = fileName,
            UseShellExecute = false,
            CreateNoWindow = true,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            StandardOutputEncoding = Encoding.UTF8,
            StandardErrorEncoding = Encoding.UTF8,
        };

        if (UsaPythonVenv)
        {
            psi.ArgumentList.Add(_executablePath);
        }
        foreach (var arg in args)
        {
            psi.ArgumentList.Add(arg);
        }

        psi.Environment["PYTHONUTF8"] = "1";
        psi.Environment["PYTHONIOENCODING"] = "utf-8";

        var mkvExe = ResolverMkvmergePath();
        if (!string.IsNullOrEmpty(mkvExe))
        {
            var pastaMkv = Path.GetDirectoryName(Path.GetFullPath(mkvExe));
            if (!string.IsNullOrEmpty(pastaMkv))
            {
                var pathAtual = psi.Environment.TryGetValue("PATH", out var p) ? (p ?? string.Empty) : string.Empty;
                var partes = pathAtual
                    .Split(Path.PathSeparator, StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries)
                    .Select(Path.GetFullPath);
                if (!partes.Contains(pastaMkv, StringComparer.OrdinalIgnoreCase))
                {
                    psi.Environment["PATH"] = string.IsNullOrEmpty(pathAtual)
                        ? pastaMkv
                        : $"{pastaMkv}{Path.PathSeparator}{pathAtual}";
                }
            }
        }

        return psi;
    }

    public IReadOnlyList<string> MontarArgumentos(PostProcessRequest req)
    {
        var args = new List<string>
        {
            "--headless",
            "--input", req.InputMkvPath,
            "--output-dir", req.OutputDir,
            "--dest", NormalizarIdiomaDestino(req.TargetLang),
            "--anime-title", req.CanonicalAnimeTitle,
            "--json-output",
        };
        if (req.SkipIfTargetExists)
        {
            args.Add("--skip-if-target-exists");
        }
        if (req.Overwrite)
        {
            args.Add("--overwrite");
        }
        if (req.AnilistId.HasValue)
        {
            args.Add("--anilist-id");
            args.Add(req.AnilistId.Value.ToString(CultureInfo.InvariantCulture));
        }
        if (req.EnableWhisper)
        {
            args.Add("--enable-whisper");
        }
        return args;
    }

    public async Task<PostProcessResult> ProcessarEpisodioAsync(
        PostProcessRequest req,
        CancellationToken ct = default)
    {
        var psi = CriarProcessStartInfo(req);

        int exitCode;
        string stdout;
        string stderr;
        try
        {
            using var timeoutCts = CancellationTokenSource.CreateLinkedTokenSource(ct);
            timeoutCts.CancelAfter(_timeout);
            (exitCode, stdout, stderr) = await _runner(psi, timeoutCts.Token).ConfigureAwait(false);
        }
        catch (OperationCanceledException exc) when (!ct.IsCancellationRequested)
        {
            return new PostProcessResult(
                false,
                (int)CodigoSaidaCli.ErroRedeOuDisjuntor,
                false,
                true,
                null,
                $"Timeout de {(int)_timeout.TotalSeconds}s excedido ao processar legendas: {exc.Message}");
        }
        catch (Exception exc) when (exc is not OperationCanceledException)
        {
            return new PostProcessResult(
                false,
                (int)CodigoSaidaCli.ErroFatalArquivo,
                false,
                false,
                null,
                $"Falha ao executar processo do tradutor: {exc.Message}");
        }

        var (outputVideo, errorFromJson) = ExtrairJsonStdout(stdout);
        var errorMsg = errorFromJson ?? ResumirErroStderr(stderr);

        if (exitCode == (int)CodigoSaidaCli.Sucesso)
        {
            if (string.IsNullOrWhiteSpace(outputVideo))
            {
                var nomeArq = string.IsNullOrWhiteSpace(_executablePath) ? "Tradutor" : Path.GetFileName(_executablePath);
                return new PostProcessResult(
                    false,
                    (int)CodigoSaidaCli.ErroFatalArquivo,
                    false,
                    false,
                    null,
                    $"'{nomeArq}' finalizou com código 0 sem JSON headless válido (verifique se suporta --headless; use TradutorLegendas26.py com venv ou TradutorLegendas.exe atual).");
            }
            return new PostProcessResult(true, exitCode, false, false, outputVideo, null);
        }

        if (exitCode == (int)CodigoSaidaCli.IgnoradoIdiomaExistente)
        {
            return new PostProcessResult(
                true,
                exitCode,
                true,
                false,
                string.IsNullOrWhiteSpace(outputVideo) ? req.InputMkvPath : outputVideo,
                null);
        }

        if (exitCode == (int)CodigoSaidaCli.ErroRedeOuDisjuntor)
        {
            return new PostProcessResult(
                false, exitCode, false, true, null,
                errorMsg ?? "Disjuntor aberto ou falha temporária de rede.");
        }

        if (exitCode == (int)CodigoSaidaCli.SemLegendaDisponivel)
        {
            return new PostProcessResult(
                false, exitCode, false, false, null,
                errorMsg ?? "Vídeo sem legendas embutidas compatíveis.");
        }

        if (exitCode == (int)CodigoSaidaCli.DependenciaAusente)
        {
            return new PostProcessResult(
                false, exitCode, false, false, null,
                errorMsg ?? "Dependências externas (MKVToolNix) ausentes.");
        }

        return new PostProcessResult(
            false, exitCode, false, false, null,
            errorMsg ?? $"Falha no pós-processamento (exit code {exitCode}).");
    }

    public static string NormalizarIdiomaDestino(string? targetLang)
    {
        var limpo = (targetLang ?? string.Empty).Trim().ToLowerInvariant();
        return limpo switch
        {
            "" or "pt-br" or "pt_br" or "por" => "pt",
            "eng" => "en",
            "spa" => "es",
            "jpn" => "ja",
            _ => limpo,
        };
    }

    public static (string? OutputVideoPath, string? ErrorMessage) ExtrairJsonStdout(string? stdout)
    {
        if (string.IsNullOrWhiteSpace(stdout))
        {
            return (null, null);
        }

        var linhas = stdout.Split(['\r', '\n'], StringSplitOptions.RemoveEmptyEntries);
        for (var i = linhas.Length - 1; i >= 0; i--)
        {
            var limpa = linhas[i].Trim();
            if (!limpa.StartsWith('{') || !limpa.EndsWith('}'))
            {
                continue;
            }
            try
            {
                using var doc = JsonDocument.Parse(limpa);
                if (doc.RootElement.ValueKind != JsonValueKind.Object)
                {
                    continue;
                }
                var outPath = doc.RootElement.TryGetProperty("output_video_path", out var oEl)
                    && oEl.ValueKind == JsonValueKind.String
                    ? oEl.GetString()
                    : null;
                var errMsg = doc.RootElement.TryGetProperty("error_message", out var eEl)
                    && eEl.ValueKind == JsonValueKind.String
                    ? eEl.GetString()
                    : null;
                return (outPath, errMsg);
            }
            catch
            {
                // Continua buscando outra linha JSON válida.
            }
        }
        return (null, null);
    }

    private static string? ResumirErroStderr(string? stderrLimpo, int limite = 300)
    {
        var bruto = (stderrLimpo ?? string.Empty).Trim();
        if (string.IsNullOrEmpty(bruto))
        {
            return null;
        }
        var linhas = bruto
            .Split(['\r', '\n'], StringSplitOptions.RemoveEmptyEntries)
            .Select(l => l.Trim())
            .Where(l => !string.IsNullOrEmpty(l) && l.Any(c => c is not ('^' or '~' or '-')))
            .ToList();

        var resumo = linhas.Count > 1 || bruto.Contains("Traceback (most recent call last):", StringComparison.Ordinal)
            ? (linhas.Count > 0 ? linhas[^1] : bruto)
            : string.Join(' ', bruto.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries));

        if (resumo.Length > limite)
        {
            return resumo[..Math.Max(1, limite - 3)].TrimEnd() + "...";
        }
        return resumo;
    }

    private static async Task<(int ExitCode, string Stdout, string Stderr)> ExecutarProcessoPadraoAsync(
        ProcessStartInfo psi,
        CancellationToken ct)
    {
        using var proc = Process.Start(psi)
            ?? throw new InvalidOperationException("Não foi possível iniciar o processo do tradutor.");

        try
        {
            var stdoutTask = proc.StandardOutput.ReadToEndAsync(ct);
            var stderrTask = proc.StandardError.ReadToEndAsync(ct);
            await proc.WaitForExitAsync(ct).ConfigureAwait(false);
            var stdout = await stdoutTask.ConfigureAwait(false);
            var stderr = await stderrTask.ConfigureAwait(false);
            return (proc.ExitCode, stdout, stderr);
        }
        catch (OperationCanceledException)
        {
            try
            {
                if (!proc.HasExited)
                {
                    proc.Kill(entireProcessTree: true);
                }
            }
            catch
            {
                // Processo pode já ter encerrado durante a tentativa de kill.
            }
            throw;
        }
    }
}
