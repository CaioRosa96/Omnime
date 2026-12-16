using System.Diagnostics;

namespace Ace.Adapters.System;

/// <summary>Executa instalações silenciosas de dependências sidecar via Winget CLI.</summary>
public sealed class WingetCliAdapter
{
    public const string WingetIdMpchc = "clsid2.mpc-hc";
    public const string WingetIdQBittorrent = "qBittorrent.qBittorrent";
    public const string WingetIdMkvToolNix = "MoritzBunkus.MKVToolNix";

    public const int TimeoutPadraoSegundos = 180;

    private readonly Func<ProcessStartInfo, CancellationToken, Task<int>> _runner;
    private readonly TimeSpan _timeout;

    public WingetCliAdapter(
        Func<ProcessStartInfo, CancellationToken, Task<int>>? runner = null,
        TimeSpan? timeout = null)
    {
        _runner = runner ?? ExecutarPadraoAsync;
        _timeout = timeout ?? TimeSpan.FromSeconds(TimeoutPadraoSegundos);
    }

    public ProcessStartInfo CriarComandoInstalacao(string pacoteId)
    {
        var psi = new ProcessStartInfo
        {
            FileName = "winget",
            UseShellExecute = false,
            CreateNoWindow = true,
        };
        string[] args =
        [
            "install",
            "--id", pacoteId,
            "--exact",
            "--silent",
            "--accept-package-agreements",
            "--accept-source-agreements",
        ];
        foreach (var a in args)
        {
            psi.ArgumentList.Add(a);
        }
        return psi;
    }

    public async Task<bool> InstalarViaWingetAsync(string pacoteId, CancellationToken ct = default)
    {
        if (string.IsNullOrWhiteSpace(pacoteId))
        {
            return false;
        }
        try
        {
            using var timeoutCts = CancellationTokenSource.CreateLinkedTokenSource(ct);
            timeoutCts.CancelAfter(_timeout);
            var exitCode = await _runner(CriarComandoInstalacao(pacoteId.Trim()), timeoutCts.Token).ConfigureAwait(false);
            return exitCode == 0;
        }
        catch (OperationCanceledException) when (ct.IsCancellationRequested)
        {
            throw;
        }
        catch
        {
            return false;
        }
    }

    private static async Task<int> ExecutarPadraoAsync(ProcessStartInfo psi, CancellationToken ct)
    {
        using var proc = Process.Start(psi)
            ?? throw new InvalidOperationException("winget não encontrado no sistema.");
        try
        {
            await proc.WaitForExitAsync(ct).ConfigureAwait(false);
            return proc.ExitCode;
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
                // Ignora se processo já encerrou.
            }
            throw;
        }
    }
}
