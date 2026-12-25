using System.Diagnostics;
using System.Globalization;
using System.Net;
using System.Text;
using System.Text.RegularExpressions;
using Ace.Domain;
using Ace.Ports;
using Microsoft.Win32;

namespace Ace.Adapters.System;

/// <summary>Lança o MPC-HC com retomada via CLI e monitora progresso via WebUI, INI portátil ou Registro.</summary>
public sealed class MpcHcWindowsAdapter : IPlayerPort, IDisposable
{
    private static readonly Regex ReVariavelMpc = new(
        @"<p\s+id=[""']([^""']+)[""'][^>]*>(.*?)</p>",
        RegexOptions.IgnoreCase | RegexOptions.Singleline | RegexOptions.Compiled);

    private readonly string _exePath;
    private readonly int _webPort;
    private readonly HttpClient _httpClient;
    private readonly bool _ownsHttpClient;
    private readonly Func<IReadOnlyList<string>, Process?> _processStarter;
    private Process? _processo;
    private string? _ultimoArquivo;

    public MpcHcWindowsAdapter(
        string? exePath = null,
        int webPort = 13579,
        HttpClient? httpClient = null,
        TimeSpan? timeout = null,
        Func<IReadOnlyList<string>, Process?>? processStarter = null)
    {
        _exePath = (exePath ?? string.Empty).Trim();
        _webPort = webPort;
        _ownsHttpClient = httpClient is null;
        _httpClient = httpClient ?? new HttpClient { Timeout = timeout ?? TimeSpan.FromMilliseconds(1500) };
        _processStarter = processStarter ?? IniciarProcessoPadrao;
    }

    public bool EstaDisponivel() =>
        !string.IsNullOrEmpty(_exePath) && File.Exists(_exePath);

    public Task<bool> ReproduzirAsync(string filePath, long startMs = 0, CancellationToken ct = default)
    {
        if (!EstaDisponivel() || string.IsNullOrWhiteSpace(filePath) || !File.Exists(filePath))
        {
            return Task.FromResult(false);
        }

        var caminhoAbs = Path.GetFullPath(filePath);
        var cmd = new List<string> { _exePath, caminhoAbs };
        if (startMs > 0)
        {
            cmd.Add("/start");
            cmd.Add(startMs.ToString(CultureInfo.InvariantCulture));
        }
        cmd.Add("/play");

        try
        {
            _processo = _processStarter(cmd);
            _ultimoArquivo = caminhoAbs;
            return Task.FromResult(true);
        }
        catch
        {
            return Task.FromResult(false);
        }
    }

    public async Task<PlayerSessionStatus> ObterStatusReproducaoAsync(CancellationToken ct = default)
    {
        var url = $"http://127.0.0.1:{_webPort}/variables.html";
        try
        {
            using var resp = await _httpClient.GetAsync(url, ct).ConfigureAwait(false);
            if (resp.StatusCode == HttpStatusCode.OK)
            {
                var html = await resp.Content.ReadAsStringAsync(ct).ConfigureAwait(false);
                var dados = ExtrairVariaveisHtml(html);
                if (dados.Count > 0)
                {
                    var filepath = dados.GetValueOrDefault("filepath");
                    if (string.IsNullOrEmpty(filepath))
                    {
                        filepath = _ultimoArquivo;
                    }
                    return new PlayerSessionStatus(
                        IsRunning: true,
                        Filepath: filepath,
                        PositionMs: ParaInteiro(dados.GetValueOrDefault("position")),
                        DurationMs: ParaInteiro(dados.GetValueOrDefault("duration")),
                        State: (int)ParaInteiro(dados.GetValueOrDefault("state")));
                }
            }
        }
        catch (OperationCanceledException) when (ct.IsCancellationRequested)
        {
            throw;
        }
        catch
        {
            // Fallback para processo / INI portátil / Registro Windows.
        }

        var emExecucao = _processo is not null && !_processo.HasExited;
        var posFallback = LerPosicaoIniPortatil(_exePath, _ultimoArquivo);
        if (posFallback <= 0)
        {
            posFallback = LerPosicaoRegistroWindows(_ultimoArquivo);
        }
        return new PlayerSessionStatus(
            IsRunning: emExecucao,
            Filepath: _ultimoArquivo,
            PositionMs: posFallback,
            DurationMs: 0,
            State: emExecucao ? 2 : 0);
    }

    public void Parar()
    {
        if (_processo is null)
        {
            return;
        }
        try
        {
            if (!_processo.HasExited)
            {
                _processo.Kill(entireProcessTree: true);
                _processo.WaitForExit(2000);
            }
        }
        catch
        {
            // Ignora falha ao encerrar processo externo.
        }
        finally
        {
            _processo.Dispose();
            _processo = null;
        }
    }

    public static Dictionary<string, string> ExtrairVariaveisHtml(string? htmlTexto)
    {
        var variaveis = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        if (string.IsNullOrWhiteSpace(htmlTexto))
        {
            return variaveis;
        }
        foreach (Match match in ReVariavelMpc.Matches(htmlTexto))
        {
            var chave = match.Groups[1].Value.Trim().ToLowerInvariant();
            var valor = WebUtility.HtmlDecode(match.Groups[2].Value.Trim());
            variaveis[chave] = valor;
        }
        return variaveis;
    }

    public static long NormalizarPosicaoMpc(long bruto) =>
        bruto > 86_400_000 ? bruto / 10_000 : bruto;

    public static long LerPosicaoIniPortatil(string? exePath, string? filePath)
    {
        if (string.IsNullOrWhiteSpace(exePath) || string.IsNullOrWhiteSpace(filePath))
        {
            return 0;
        }
        var pasta = Path.GetDirectoryName(Path.GetFullPath(exePath));
        if (string.IsNullOrEmpty(pasta))
        {
            return 0;
        }
        var stem = Path.GetFileNameWithoutExtension(exePath);
        var candidatos = new[] { $"{stem}.ini", "mpc-hc64.ini", "mpc-hc.ini" }
            .Distinct(StringComparer.OrdinalIgnoreCase);
        var alvo = Path.GetFullPath(filePath);

        foreach (var nomeIni in candidatos)
        {
            var caminhoIni = Path.Combine(pasta, nomeIni);
            if (!File.Exists(caminhoIni))
            {
                continue;
            }
            var pares = LerParesIni(caminhoIni);
            for (var idx = 0; idx < 50; idx++)
            {
                if (!pares.TryGetValue($"file name {idx}", out var nomeVal) || string.IsNullOrWhiteSpace(nomeVal))
                {
                    continue;
                }
                if (string.Equals(Path.GetFullPath(nomeVal), alvo, StringComparison.OrdinalIgnoreCase)
                    && pares.TryGetValue($"file position {idx}", out var posVal)
                    && long.TryParse(posVal, NumberStyles.Integer, CultureInfo.InvariantCulture, out var posBruta))
                {
                    return NormalizarPosicaoMpc(posBruta);
                }
            }
        }
        return 0;
    }

    public static long LerPosicaoRegistroWindows(string? filePath)
    {
        if (!OperatingSystem.IsWindows() || string.IsNullOrWhiteSpace(filePath))
        {
            return 0;
        }
        try
        {
            var alvo = Path.GetFullPath(filePath);
            using var key = Registry.CurrentUser.OpenSubKey(@"Software\MPC-HC\MPC-HC\Settings");
            if (key is null)
            {
                return 0;
            }
            for (var idx = 0; idx < 20; idx++)
            {
                var nomeVal = Convert.ToString(key.GetValue($"File Name {idx}"));
                if (string.IsNullOrWhiteSpace(nomeVal))
                {
                    continue;
                }
                if (string.Equals(Path.GetFullPath(nomeVal), alvo, StringComparison.OrdinalIgnoreCase))
                {
                    var posRaw = key.GetValue($"File Position {idx}");
                    if (posRaw is not null && long.TryParse(Convert.ToString(posRaw, CultureInfo.InvariantCulture), out var posBruta))
                    {
                        return NormalizarPosicaoMpc(posBruta);
                    }
                }
            }
        }
        catch
        {
            return 0;
        }
        return 0;
    }

    private static Dictionary<string, string> LerParesIni(string caminhoIni)
    {
        var pares = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        Encoding[] encodings = [Encoding.UTF8, Encoding.Unicode, Encoding.Latin1];
        foreach (var enc in encodings)
        {
            try
            {
                var texto = File.ReadAllText(caminhoIni, enc);
                if (texto.Contains('\0'))
                {
                    continue;
                }
                foreach (var linha in texto.Split(["\r\n", "\n"], StringSplitOptions.None))
                {
                    var limpa = linha.Trim();
                    if (string.IsNullOrEmpty(limpa)
                        || limpa.StartsWith('[')
                        || limpa.StartsWith(';')
                        || limpa.StartsWith('#')
                        || !limpa.Contains('='))
                    {
                        continue;
                    }
                    var idx = limpa.IndexOf('=');
                    pares[limpa[..idx].Trim().ToLowerInvariant()] = limpa[(idx + 1)..].Trim().Trim('"');
                }
                return pares;
            }
            catch
            {
                // Tenta próximo encoding compatível (UTF-8 / UTF-16 LE / Latin-1).
            }
        }
        return pares;
    }

    private static long ParaInteiro(string? valor, long padrao = 0)
    {
        if (string.IsNullOrWhiteSpace(valor))
        {
            return padrao;
        }
        return double.TryParse(valor.Trim(), NumberStyles.Float, CultureInfo.InvariantCulture, out var num)
            ? (long)num
            : padrao;
    }

    private static Process? IniciarProcessoPadrao(IReadOnlyList<string> cmd)
    {
        var psi = new ProcessStartInfo
        {
            FileName = cmd[0],
            UseShellExecute = false,
        };
        for (var i = 1; i < cmd.Count; i++)
        {
            psi.ArgumentList.Add(cmd[i]);
        }
        return Process.Start(psi);
    }

    public void Dispose()
    {
        _processo?.Dispose();
        if (_ownsHttpClient)
        {
            _httpClient.Dispose();
        }
    }
}
