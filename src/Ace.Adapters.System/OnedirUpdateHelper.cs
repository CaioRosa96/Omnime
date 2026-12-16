using System.Diagnostics;
using System.Text;
using Ace.Ports;

namespace Ace.Adapters.System;

/// <summary>Staging e substituição atômica --onedir com backup .bak, rollback e preservação de dados do usuário.</summary>
public static class OnedirUpdateHelper
{
    public const string PastaBackup = ".ace_backup_update";

    public static readonly IReadOnlySet<string> ItensProtegidosUsuario = new HashSet<string>(StringComparer.OrdinalIgnoreCase)
    {
        ".env",
        "preferencias.json",
        "ace.db",
        "ace.db-wal",
        "ace.db-shm",
        "ace.db-journal",
        "omnime.db",
        "omnime.db-wal",
        "omnime.db-shm",
        "omnime.db-journal",
        "Biblioteca",
        "cache_capas",
        "logs",
        "bin",
        "qbittorrent_profile",
        "_temp_downloads",
        "unins000.exe",
        "unins000.dat",
        "unins000.msg",
        PastaBackup,
    };

    public static bool EhItemProtegido(string nome)
        => ItensProtegidosUsuario.Contains(nome)
           || nome.EndsWith("_temp_downloads", StringComparison.OrdinalIgnoreCase)
           || EhArquivoDesinstaladorInno(nome);

    private static bool EhArquivoDesinstaladorInno(string nome)
        => nome.StartsWith("unins", StringComparison.OrdinalIgnoreCase)
           && (nome.EndsWith(".exe", StringComparison.OrdinalIgnoreCase)
               || nome.EndsWith(".dat", StringComparison.OrdinalIgnoreCase)
               || nome.EndsWith(".msg", StringComparison.OrdinalIgnoreCase));

    public static bool VerificarPermissaoEscrita(string diretorio)
    {
        if (string.IsNullOrWhiteSpace(diretorio) || !Directory.Exists(diretorio))
        {
            return false;
        }
        var sentinela = Path.Combine(diretorio, $".ace_write_test_{Guid.NewGuid():N}.tmp");
        try
        {
            File.WriteAllText(sentinela, "ok");
            File.Delete(sentinela);
            return true;
        }
        catch
        {
            return false;
        }
    }

    public static string AchatarPastaUnicaExtracao(string pastaRaiz)
    {
        if (File.Exists(Path.Combine(pastaRaiz, "ACE.exe")))
        {
            return pastaRaiz;
        }
        var subpastas = Directory.GetDirectories(pastaRaiz);
        if (subpastas.Length == 1 && File.Exists(Path.Combine(subpastas[0], "ACE.exe")))
        {
            return subpastas[0];
        }
        return pastaRaiz;
    }

    public static bool ValidarEstruturaPacoteExtraido(string pastaExtraida)
        => !string.IsNullOrWhiteSpace(pastaExtraida)
           && Directory.Exists(pastaExtraida)
           && File.Exists(Path.Combine(pastaExtraida, "ACE.exe"));

    public static void AplicarSubstituicaoDiretaComRollback(
        string diretorioApp,
        string diretorioExtraido,
        Func<string, string, bool>? copiadorCustom = null)
    {
        var appDir = Path.GetFullPath(diretorioApp);
        var srcDir = Path.GetFullPath(diretorioExtraido);
        var backupDir = Path.Combine(appDir, PastaBackup);

        if (Directory.Exists(backupDir))
        {
            Directory.Delete(backupDir, recursive: true);
        }
        Directory.CreateDirectory(backupDir);

        try
        {
            MoverNaoProtegidos(appDir, backupDir);
            CopiarNaoProtegidos(srcDir, appDir, copiadorCustom);
            if (Directory.Exists(backupDir))
            {
                Directory.Delete(backupDir, recursive: true);
            }
        }
        catch
        {
            RestaurarBackup(appDir, backupDir);
            throw;
        }
    }

    public static string GerarScriptSubstituicaoPs1(PlanoAplicacaoAtualizacao plano, int pidAtual)
    {
        var appDir = Path.GetFullPath(plano.DiretorioApp).Replace("'", "''");
        var srcDir = Path.GetFullPath(plano.DiretorioExtraido).Replace("'", "''");
        var staging = Path.GetFullPath(plano.DiretorioStaging).Replace("'", "''");
        var caminhoPs1 = Path.Combine(plano.DiretorioStaging, "aplicar_atualizacao.ps1");

        var sb = new StringBuilder();
        sb.AppendLine("$ErrorActionPreference = 'Stop'");
        sb.AppendLine($"$targetPid = {pidAtual}");
        sb.AppendLine("for ($i = 0; $i -lt 30; $i++) {");
        sb.AppendLine("  if (-not (Get-Process -Id $targetPid -ErrorAction SilentlyContinue)) { break }");
        sb.AppendLine("  Start-Sleep -Seconds 1");
        sb.AppendLine("}");
        sb.AppendLine("if (Get-Process -Id $targetPid -ErrorAction SilentlyContinue) {");
        sb.AppendLine("  Write-Error 'Processo do ACE nao encerrou dentro do tempo limite.'");
        sb.AppendLine("  exit 1");
        sb.AppendLine("}");
        sb.AppendLine($"$appDir = '{appDir}'");
        sb.AppendLine($"$srcDir = '{srcDir}'");
        sb.AppendLine($"$backupDir = Join-Path $appDir '{PastaBackup}'");
        sb.AppendLine("$protegidos = @('.env','preferencias.json','ace.db','ace.db-wal','ace.db-shm','ace.db-journal','omnime.db','omnime.db-wal','omnime.db-shm','omnime.db-journal','Biblioteca','cache_capas','logs','bin','qbittorrent_profile','_temp_downloads','unins000.exe','unins000.dat','unins000.msg','.ace_backup_update')");
        sb.AppendLine("function Test-ItemProtegido($nome) { return ($protegidos -contains $nome) -or $nome.EndsWith('_temp_downloads', 'OrdinalIgnoreCase') -or ($nome -match '^unins\\d*\\.(exe|dat|msg)$') }");
        sb.AppendLine("if (Test-Path $backupDir) { Remove-Item $backupDir -Recurse -Force }");
        sb.AppendLine("New-Item -ItemType Directory -Path $backupDir -Force | Out-Null");
        sb.AppendLine("try {");
        sb.AppendLine("  Get-ChildItem -Path $appDir -Force | Where-Object { -not (Test-ItemProtegido $_.Name) } | ForEach-Object { Move-Item $_.FullName -Destination (Join-Path $backupDir $_.Name) -Force }");
        sb.AppendLine("  Get-ChildItem -Path $srcDir -Force | Where-Object { -not (Test-ItemProtegido $_.Name) } | ForEach-Object { Copy-Item $_.FullName -Destination (Join-Path $appDir $_.Name) -Recurse -Force }");
        sb.AppendLine("  Remove-Item $backupDir -Recurse -Force -ErrorAction SilentlyContinue");
        sb.AppendLine("} catch {");
        sb.AppendLine("  Get-ChildItem -Path $appDir -Force | Where-Object { -not (Test-ItemProtegido $_.Name) } | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue");
        sb.AppendLine("  if (Test-Path $backupDir) { Get-ChildItem -Path $backupDir -Force | ForEach-Object { Move-Item $_.FullName -Destination (Join-Path $appDir $_.Name) -Force } }");
        sb.AppendLine("  Remove-Item $backupDir -Recurse -Force -ErrorAction SilentlyContinue");
        sb.AppendLine("  exit 1");
        sb.AppendLine("}");
        sb.AppendLine("Start-Process -FilePath (Join-Path $appDir 'ACE.exe') -WorkingDirectory $appDir");
        sb.AppendLine($"Remove-Item -Path '{staging}' -Recurse -Force -ErrorAction SilentlyContinue");

        File.WriteAllText(caminhoPs1, sb.ToString(), new UTF8Encoding(encoderShouldEmitUTF8Identifier: true));
        return caminhoPs1;
    }

    public static bool DispararScriptSubstituicao(string caminhoPs1)
    {
        var psi = new ProcessStartInfo
        {
            FileName = "powershell.exe",
            UseShellExecute = false,
            CreateNoWindow = true,
        };
        psi.ArgumentList.Add("-NoProfile");
        psi.ArgumentList.Add("-NonInteractive");
        psi.ArgumentList.Add("-ExecutionPolicy");
        psi.ArgumentList.Add("Bypass");
        psi.ArgumentList.Add("-WindowStyle");
        psi.ArgumentList.Add("Hidden");
        psi.ArgumentList.Add("-File");
        psi.ArgumentList.Add(caminhoPs1);
        Process.Start(psi);
        return true;
    }

    private static void MoverNaoProtegidos(string origem, string destino)
    {
        foreach (var entry in Directory.EnumerateFileSystemEntries(origem))
        {
            var nome = Path.GetFileName(entry);
            if (EhItemProtegido(nome))
            {
                continue;
            }
            var alvo = Path.Combine(destino, nome);
            if (Directory.Exists(entry))
            {
                Directory.Move(entry, alvo);
            }
            else
            {
                File.Move(entry, alvo, overwrite: true);
            }
        }
    }

    private static void CopiarNaoProtegidos(
        string origem,
        string destino,
        Func<string, string, bool>? copiadorCustom)
    {
        foreach (var entry in Directory.EnumerateFileSystemEntries(origem))
        {
            var nome = Path.GetFileName(entry);
            if (EhItemProtegido(nome))
            {
                continue;
            }
            var alvo = Path.Combine(destino, nome);
            if (Directory.Exists(entry))
            {
                Directory.CreateDirectory(alvo);
                CopiarNaoProtegidos(entry, alvo, copiadorCustom);
            }
            else
            {
                if (copiadorCustom is not null)
                {
                    if (!copiadorCustom(entry, alvo))
                    {
                        throw new IOException($"Falha simulada ao copiar arquivo de atualização: {nome}");
                    }
                }
                else
                {
                    File.Copy(entry, alvo, overwrite: true);
                }
            }
        }
    }

    private static void RestaurarBackup(string appDir, string backupDir)
    {
        foreach (var entry in Directory.EnumerateFileSystemEntries(appDir))
        {
            var nome = Path.GetFileName(entry);
            if (EhItemProtegido(nome))
            {
                continue;
            }
            try
            {
                if (Directory.Exists(entry))
                {
                    Directory.Delete(entry, recursive: true);
                }
                else
                {
                    File.Delete(entry);
                }
            }
            catch
            {
                // Melhor esforço na limpeza parcial antes do restore.
            }
        }

        if (Directory.Exists(backupDir))
        {
            foreach (var entry in Directory.EnumerateFileSystemEntries(backupDir))
            {
                var nome = Path.GetFileName(entry);
                var alvo = Path.Combine(appDir, nome);
                if (Directory.Exists(entry))
                {
                    Directory.Move(entry, alvo);
                }
                else
                {
                    File.Move(entry, alvo, overwrite: true);
                }
            }
            Directory.Delete(backupDir, recursive: true);
        }
    }
}
