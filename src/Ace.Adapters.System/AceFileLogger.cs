using System.Globalization;
using System.Text;

namespace Ace.Adapters.System;

/// <summary>Logger persistente diário em disco com retenção de 7 dias, teto de 20 MB e hooks globais.</summary>
public sealed class AceFileLogger : IDisposable
{
    public const long TetoArquivoBytes = 20L * 1024 * 1024;
    public const int DiasRetencaoPadrao = 7;

    private readonly Lock _sync = new();
    private string _pastaLogs;
    private string _nivel;
    private bool _hooksInstalados;
    private bool _disposed;

    public AceFileLogger(string? pastaLogs = null, string nivelInicial = "INFO")
    {
        _pastaLogs = ResolverPastaLogsGravavel(pastaLogs);
        _nivel = NormalizarNivel(nivelInicial);
        ExpurgarLogsAntigos();
    }

    public string PastaLogs => _pastaLogs;

    public string NivelAtual
    {
        get { lock (_sync) { return _nivel; } }
    }

    public void DefinirNivel(string? nivel)
    {
        lock (_sync)
        {
            _nivel = NormalizarNivel(nivel);
        }
    }

    public void DefinirPastaLogs(string? novaPasta)
    {
        lock (_sync)
        {
            _pastaLogs = ResolverPastaLogsGravavel(novaPasta);
        }
    }

    public void RegistrarLinha(string linha)
    {
        if (_disposed || string.IsNullOrWhiteSpace(linha))
        {
            return;
        }

        string pasta;
        string nivel;
        lock (_sync)
        {
            if (_disposed) { return; }
            pasta = _pastaLogs;
            nivel = _nivel;
        }

        if (nivel == "INFO" && EhLinhaDebug(linha))
        {
            return;
        }

        var dataStamp = DateTime.Now.ToString("yyyyMMdd", CultureInfo.InvariantCulture);
        var caminho = Path.Combine(pasta, $"ace_{dataStamp}.log");
        var texto = linha.EndsWith('\n') ? linha : $"{linha}{Environment.NewLine}";

        lock (_sync)
        {
            try
            {
                Directory.CreateDirectory(pasta);
                var tamAtual = File.Exists(caminho) ? new FileInfo(caminho).Length : 0L;
                if (tamAtual + Encoding.UTF8.GetByteCount(texto) > TetoArquivoBytes)
                {
                    var rot = $"{caminho}.bak";
                    File.Move(caminho, rot, overwrite: true);
                }
                File.AppendAllText(caminho, texto, Encoding.UTF8);
            }
            catch
            {
                // Falha de gravação em disco nunca interrompe o loop principal da aplicação.
            }
        }
    }

    public int ExpurgarLogsAntigos(int diasRetencao = DiasRetencaoPadrao, DateTime? referenciaLocal = null)
    {
        var limite = (referenciaLocal ?? DateTime.Now).AddDays(-Math.Max(1, diasRetencao));
        var removidos = 0;
        string pasta;
        lock (_sync) { pasta = _pastaLogs; }

        if (!Directory.Exists(pasta)) { return 0; }
        foreach (var arq in Directory.EnumerateFiles(pasta, "*.log*"))
        {
            try
            {
                var nome = Path.GetFileName(arq);
                if (!nome.StartsWith("ace_", StringComparison.OrdinalIgnoreCase)
                    && !nome.StartsWith("omnime_", StringComparison.OrdinalIgnoreCase))
                {
                    continue;
                }
                if (File.GetLastWriteTime(arq) < limite)
                {
                    File.Delete(arq);
                    removidos++;
                }
            }
            catch
            {
                // Ignora arquivo bloqueado ou sem permissão durante expurgo.
            }
        }
        return removidos;
    }

    public void InstalarHooksExcecao()
    {
        lock (_sync)
        {
            if (_hooksInstalados) { return; }
            _hooksInstalados = true;
        }
        AppDomain.CurrentDomain.UnhandledException += AoCapturarUnhandledException;
        TaskScheduler.UnobservedTaskException += AoCapturarUnobservedTaskException;
    }

    private void AoCapturarUnhandledException(object sender, UnhandledExceptionEventArgs e)
    {
        var desc = e.ExceptionObject is Exception ex ? $"{ex.GetType().Name}: {ex.Message}" : "Erro fatal desconhecido";
        RegistrarLinha($"{DateTime.Now:HH:mm:ss} [ERRO] Exceção não tratada (terminating={e.IsTerminating}): {desc}");
    }

    private void AoCapturarUnobservedTaskException(object? sender, UnobservedTaskExceptionEventArgs e)
    {
        var ex = e.Exception.Flatten();
        RegistrarLinha($"{DateTime.Now:HH:mm:ss} [ERRO] Tarefa em segundo plano falhou: {ex.InnerException?.Message ?? ex.Message}");
    }

    private static string NormalizarNivel(string? nivel) =>
        string.Equals((nivel ?? string.Empty).Trim(), "DEBUG", StringComparison.OrdinalIgnoreCase)
            ? "DEBUG"
            : "INFO";

    private static bool EhLinhaDebug(string linha) =>
        linha.Contains("[DEBUG]", StringComparison.OrdinalIgnoreCase)
        || linha.Contains("[DEV]", StringComparison.OrdinalIgnoreCase);

    private static string ResolverPastaLogsGravavel(string? desejada)
    {
        string[] candidatos =
        [
            desejada ?? string.Empty,
            Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "ACE", "logs"),
            Path.Combine(Path.GetTempPath(), "ace_logs"),
        ];

        foreach (var cand in candidatos)
        {
            var limpo = cand.Trim();
            if (string.IsNullOrEmpty(limpo)) { continue; }
            try
            {
                var abs = Path.GetFullPath(limpo);
                Directory.CreateDirectory(abs);
                var sent = Path.Combine(abs, $".w_{Guid.NewGuid():N}.tmp");
                File.WriteAllText(sent, "ok");
                File.Delete(sent);
                return abs;
            }
            catch
            {
                // Fallback automático para diretório com permissão de escrita.
            }
        }
        return Path.Combine(Path.GetTempPath(), "ace_logs");
    }

    public void Dispose()
    {
        lock (_sync)
        {
            if (_disposed) { return; }
            _disposed = true;
            if (_hooksInstalados)
            {
                AppDomain.CurrentDomain.UnhandledException -= AoCapturarUnhandledException;
                TaskScheduler.UnobservedTaskException -= AoCapturarUnobservedTaskException;
                _hooksInstalados = false;
            }
        }
    }
}
