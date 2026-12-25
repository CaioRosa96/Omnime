using System.Diagnostics;
using System.IO.Compression;
using System.Security.Cryptography;
using System.Text;
using Ace.Domain;
using Ace.Ports;

namespace Ace.Adapters.System;

/// <summary>
/// Adaptador sidecar (Mera Agregação GPLv2) que provisiona sob demanda em bin/doom/ e executa
/// o Chocolate Doom 3.1.1 em processo isolado com Freedoom: Phase 1 (freedoom1.wad, BSD-3-Clause).
/// </summary>
public sealed class DoomSidecarAdapter : IDoomEasterEggPort
{
    public const string PastaDoom = "doom";
    public const string ExeChocolateDoom = "chocolate-doom.exe";
    public const string NomeWadFreedoom = "freedoom1.wad";

    private readonly string _pastaDoom;
    private readonly Func<string, string, Action<double, string>?, CancellationToken, Task> _baixarArquivoAsync;
    private readonly Func<ProcessStartInfo, Process?> _processStarter;
    private readonly Lock _procLock = new();
    private Process? _processoAtual;

    public DoomSidecarAdapter(
        string diretorioBase,
        Func<string, string, Action<double, string>?, CancellationToken, Task> baixarArquivoAsync,
        Func<ProcessStartInfo, Process?>? processStarter = null)
    {
        if (string.IsNullOrWhiteSpace(diretorioBase))
        {
            throw new ArgumentException("Diretório base inválido.", nameof(diretorioBase));
        }
        _pastaDoom = Path.Combine(Path.GetFullPath(diretorioBase), DetectorFerramentas.NomePastaBin, PastaDoom);
        _baixarArquivoAsync = baixarArquivoAsync ?? throw new ArgumentNullException(nameof(baixarArquivoAsync));
        _processStarter = processStarter ?? (psi => Process.Start(psi));
    }

    public StatusDoomSidecar VerificarInstalacao()
    {
        var caminhoExe = Path.Combine(_pastaDoom, ExeChocolateDoom);
        var caminhoWad = Path.Combine(_pastaDoom, NomeWadFreedoom);
        return new StatusDoomSidecar(
            EngineInstalada: File.Exists(caminhoExe),
            WadInstalado: File.Exists(caminhoWad),
            PastaCache: _pastaDoom,
            CaminhoEngine: caminhoExe,
            CaminhoWad: caminhoWad);
    }

    public async Task<StatusDoomSidecar> ProvisionarAsync(
        Action<double, string>? aoProgredir = null,
        CancellationToken ct = default)
    {
        Directory.CreateDirectory(_pastaDoom);
        var atual = VerificarInstalacao();
        if (atual.ProntoParaJogar)
        {
            aoProgredir?.Invoke(1.0, "Chocolate Doom 3.1.1 e Freedoom: Phase 1 já estão prontos.");
            return atual;
        }

        var precisaEngine = !atual.EngineInstalada;
        var precisaWad = !atual.WadInstalado;
        var tmpDir = Directory.CreateTempSubdirectory("ace_doom_").FullName;

        try
        {
            if (precisaEngine)
            {
                var pesoBase = 0.0;
                var pesoFaixa = precisaWad ? 0.35 : 0.95;
                var zipEngine = Path.Combine(tmpDir, "chocolate-doom-3.1.1-win64.zip");
                aoProgredir?.Invoke(pesoBase, "Baixando Chocolate Doom 3.1.1 (9,3 MB)...");
                await _baixarArquivoAsync(
                    InfoVersao.UrlChocolateDoomZip,
                    zipEngine,
                    (f, _) => aoProgredir?.Invoke(pesoBase + (f * pesoFaixa), $"Baixando Chocolate Doom 3.1.1 ({Math.Round(f * 100)}%)..."),
                    ct).ConfigureAwait(false);

                ValidarSha256Obrigatorio(zipEngine, InfoVersao.Sha256ChocolateDoomZip, "chocolate-doom-3.1.1-win64.zip");
                aoProgredir?.Invoke(pesoBase + pesoFaixa, "Extraindo Chocolate Doom 3.1.1...");
                ExtrairChocolateDoom(zipEngine, tmpDir, _pastaDoom);
            }

            if (precisaWad)
            {
                var pesoBase = precisaEngine ? 0.38 : 0.0;
                var pesoFaixa = precisaEngine ? 0.58 : 0.95;
                var zipWad = Path.Combine(tmpDir, "freedoom-0.13.0.zip");
                aoProgredir?.Invoke(pesoBase, "Baixando Freedoom: Phase 1 (23,0 MB)...");
                await _baixarArquivoAsync(
                    InfoVersao.UrlFreedoomZip,
                    zipWad,
                    (f, _) => aoProgredir?.Invoke(pesoBase + (f * pesoFaixa), $"Baixando Freedoom: Phase 1 ({Math.Round(f * 100)}%)..."),
                    ct).ConfigureAwait(false);

                ValidarSha256Obrigatorio(zipWad, InfoVersao.Sha256FreedoomZip, "freedoom-0.13.0.zip");
                aoProgredir?.Invoke(0.97, "Extraindo Freedoom: Phase 1 (freedoom1.wad)...");
                ExtrairFreedoomPhase1(zipWad, _pastaDoom);
            }

            var final = VerificarInstalacao();
            if (!final.ProntoParaJogar)
            {
                throw new InvalidOperationException("Falha ao validar arquivos extraídos do Chocolate Doom ou Freedoom: Phase 1.");
            }
            aoProgredir?.Invoke(1.0, "Pronto para jogar!");
            return final;
        }
        finally
        {
            try { Directory.Delete(tmpDir, recursive: true); } catch { }
        }
    }

    public async Task<int> ExecutarPartidaAsync(CancellationToken ct = default)
    {
        var status = VerificarInstalacao();
        if (!status.ProntoParaJogar)
        {
            throw new InvalidOperationException("Chocolate Doom 3.1.1 ou freedoom1.wad não encontrados em bin/doom/.");
        }

        var pastaSaves = Path.Combine(_pastaDoom, "saves");
        Directory.CreateDirectory(pastaSaves);

        var psi = CriarStartInfo(status.CaminhoEngine, status.CaminhoWad, _pastaDoom, pastaSaves);
        var processo = _processStarter(psi)
            ?? throw new InvalidOperationException("Não foi possível iniciar o processo do Chocolate Doom.");

        lock (_procLock)
        {
            _processoAtual = processo;
        }

        try
        {
            await processo.WaitForExitAsync(ct).ConfigureAwait(false);
            return processo.ExitCode;
        }
        catch (OperationCanceledException)
        {
            EncerrarPartida();
            throw;
        }
        finally
        {
            lock (_procLock)
            {
                if (ReferenceEquals(_processoAtual, processo))
                {
                    _processoAtual = null;
                }
            }
            processo.Dispose();
        }
    }

    public void EncerrarPartida()
    {
        Process? proc;
        lock (_procLock)
        {
            proc = _processoAtual;
            _processoAtual = null;
        }
        if (proc is null)
        {
            return;
        }
        try
        {
            if (!proc.HasExited)
            {
                proc.Kill(entireProcessTree: true);
                proc.WaitForExit(2000);
            }
        }
        catch
        {
            // Ignora falha caso o processo já tenha sido finalizado pelo usuário.
        }
    }

    public void Dispose() => EncerrarPartida();

    /// <summary>Monta os argumentos isolados forçando exclusivamente o IWAD livre freedoom1.wad.</summary>
    public static ProcessStartInfo CriarStartInfo(
        string caminhoEngine,
        string caminhoWad,
        string pastaDoom,
        string pastaSaves)
    {
        var psi = new ProcessStartInfo
        {
            FileName = caminhoEngine,
            WorkingDirectory = pastaDoom,
            UseShellExecute = false,
        };
        psi.ArgumentList.Add("-iwad");
        psi.ArgumentList.Add(caminhoWad);
        psi.ArgumentList.Add("-savedir");
        psi.ArgumentList.Add(pastaSaves);
        psi.ArgumentList.Add("-config");
        psi.ArgumentList.Add(Path.Combine(pastaDoom, "default.cfg"));
        psi.ArgumentList.Add("-extraconfig");
        psi.ArgumentList.Add(Path.Combine(pastaDoom, "chocolate-doom.cfg"));
        return psi;
    }

    public static void ValidarSha256Obrigatorio(string caminhoArquivo, string sha256Esperado, string nomePacote)
    {
        using var fs = File.OpenRead(caminhoArquivo);
        var atual = Convert.ToHexStringLower(SHA256.HashData(fs));
        var esperado = sha256Esperado.Trim().ToLowerInvariant();
        if (atual.Length != esperado.Length
            || !CryptographicOperations.FixedTimeEquals(Encoding.ASCII.GetBytes(atual), Encoding.ASCII.GetBytes(esperado)))
        {
            throw new InvalidOperationException($"Verificação SHA-256 falhou para '{nomePacote}'.");
        }
    }

    private static void ExtrairChocolateDoom(string caminhoZip, string tmpDir, string destinoDoom)
    {
        var pastaExt = Path.Combine(tmpDir, "engine_ext");
        ExtrairZipSeguro(caminhoZip, pastaExt);
        var origem = AchatarSubpastaUnica(pastaExt);
        CopiarDiretorio(origem, destinoDoom);
    }

    private static void ExtrairFreedoomPhase1(string caminhoZip, string destinoDoom)
    {
        using var archive = ZipFile.OpenRead(caminhoZip);
        var extraiuWad = false;
        foreach (var entry in archive.Entries)
        {
            if (string.IsNullOrEmpty(entry.Name))
            {
                continue;
            }
            if (string.Equals(entry.Name, NomeWadFreedoom, StringComparison.OrdinalIgnoreCase))
            {
                entry.ExtractToFile(Path.Combine(destinoDoom, NomeWadFreedoom), overwrite: true);
                extraiuWad = true;
            }
            else if (string.Equals(entry.Name, "COPYING.txt", StringComparison.OrdinalIgnoreCase))
            {
                entry.ExtractToFile(Path.Combine(destinoDoom, "FREEDOOM-COPYING.txt"), overwrite: true);
            }
            else if (string.Equals(entry.Name, "CREDITS.txt", StringComparison.OrdinalIgnoreCase))
            {
                entry.ExtractToFile(Path.Combine(destinoDoom, "FREEDOOM-CREDITS.txt"), overwrite: true);
            }
        }
        if (!extraiuWad)
        {
            throw new InvalidOperationException("Arquivo freedoom1.wad não encontrado dentro do pacote Freedoom.");
        }
    }

    private static void ExtrairZipSeguro(string caminhoZip, string pastaDestino)
    {
        var raiz = Path.GetFullPath(pastaDestino);
        Directory.CreateDirectory(raiz);
        var prefixo = raiz.EndsWith(Path.DirectorySeparatorChar) ? raiz : raiz + Path.DirectorySeparatorChar;

        using var archive = ZipFile.OpenRead(caminhoZip);
        foreach (var entry in archive.Entries)
        {
            var rel = entry.FullName.Replace('/', Path.DirectorySeparatorChar);
            var destino = Path.GetFullPath(Path.Combine(raiz, rel));
            if (!destino.StartsWith(prefixo, StringComparison.OrdinalIgnoreCase)
                && !string.Equals(destino, raiz, StringComparison.OrdinalIgnoreCase))
            {
                throw new InvalidOperationException($"Entrada ZIP insegura bloqueada (Zip-Slip): {entry.FullName}");
            }
            if (string.IsNullOrEmpty(entry.Name))
            {
                Directory.CreateDirectory(destino);
                continue;
            }
            var pai = Path.GetDirectoryName(destino);
            if (!string.IsNullOrEmpty(pai))
            {
                Directory.CreateDirectory(pai);
            }
            entry.ExtractToFile(destino, overwrite: true);
        }
    }

    private static string AchatarSubpastaUnica(string pasta)
    {
        var arquivos = Directory.GetFiles(pasta);
        var dirs = Directory.GetDirectories(pasta);
        return arquivos.Length == 0 && dirs.Length == 1 ? dirs[0] : pasta;
    }

    private static void CopiarDiretorio(string origem, string destino)
    {
        foreach (var dir in Directory.GetDirectories(origem, "*", SearchOption.AllDirectories))
        {
            Directory.CreateDirectory(Path.Combine(destino, Path.GetRelativePath(origem, dir)));
        }
        foreach (var arq in Directory.GetFiles(origem, "*", SearchOption.AllDirectories))
        {
            var alvo = Path.Combine(destino, Path.GetRelativePath(origem, arq));
            var pai = Path.GetDirectoryName(alvo);
            if (!string.IsNullOrEmpty(pai))
            {
                Directory.CreateDirectory(pai);
            }
            File.Copy(arq, alvo, overwrite: true);
        }
    }
}
