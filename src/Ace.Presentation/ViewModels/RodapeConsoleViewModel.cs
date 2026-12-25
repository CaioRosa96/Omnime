namespace Ace.Presentation.ViewModels;

/// <summary>Sub-ViewModel do rodapé com status do último ciclo e buffer circular de 400 linhas.</summary>
public sealed class RodapeConsoleViewModel : ViewModelBase
{
    public const int MaxLinhasConsole = 400;

    private readonly List<string> _linhas = [];
    private IReadOnlyList<string> _logs = [];
    private IReadOnlyList<string> _logsVisiveis = [];
    private string _statusCicloTexto = "Aguardando primeiro ciclo";
    private string _mensagemStatus = "Pronto";
    private bool _ocupado;
    private bool _consoleExpandido;
    private bool _devMode;

    public IReadOnlyList<string> Logs
    {
        get => _logs;
        private set => SetField(ref _logs, value);
    }

    public IReadOnlyList<string> LogsVisiveis
    {
        get => _logsVisiveis;
        private set => SetField(ref _logsVisiveis, value);
    }

    public bool DevMode => _devMode;

    public string StatusCicloTexto
    {
        get => _statusCicloTexto;
        private set => SetField(ref _statusCicloTexto, value);
    }

    public string MensagemStatus
    {
        get => _mensagemStatus;
        set => SetField(ref _mensagemStatus, value);
    }

    public bool Ocupado
    {
        get => _ocupado;
        set => SetField(ref _ocupado, value);
    }

    public bool ConsoleExpandido
    {
        get => _consoleExpandido;
        set => SetField(ref _consoleExpandido, value);
    }

    public void DefinirLogs(IReadOnlyList<string> linhas)
    {
        _linhas.Clear();
        if (linhas.Count > MaxLinhasConsole)
        {
            _linhas.AddRange(linhas.Skip(linhas.Count - MaxLinhasConsole));
        }
        else
        {
            _linhas.AddRange(linhas);
        }
        Logs = _linhas.ToArray();
        AtualizarLogsVisiveis();
    }

    public void RegistrarLinha(string linha)
    {
        _linhas.Add(linha);
        if (_linhas.Count > MaxLinhasConsole)
        {
            _linhas.RemoveAt(0);
        }
        Logs = _linhas.ToArray();
        AtualizarLogsVisiveis();
        MensagemStatus = _devMode ? linha : LimparPrefixosTecnicos(linha);
    }

    public void LimparConsole()
    {
        _linhas.Clear();
        Logs = [];
        LogsVisiveis = [];
    }

    public void RegistrarCicloConcluido(int buscados, int processados, string? horarioLocal = null)
        => StatusCicloTexto = CycleStatusFormatter.FormatarStatusCiclo(buscados, processados, horarioLocal);

    public void AlternarConsole() => ConsoleExpandido = !ConsoleExpandido;

    public void DefinirDevMode(bool devMode)
    {
        if (SetField(ref _devMode, devMode))
        {
            if (!devMode)
            {
                ConsoleExpandido = false;
            }
            AtualizarLogsVisiveis();
        }
    }

    private void AtualizarLogsVisiveis()
    {
        LogsVisiveis = _devMode
            ? _logs
            : _linhas.Where(l => !EhLinhaTecnica(l)).ToArray();
    }

    private static bool EhLinhaTecnica(string linha) =>
        linha.Contains("[INFO]", StringComparison.OrdinalIgnoreCase)
        || linha.Contains("[DEBUG]", StringComparison.OrdinalIgnoreCase)
        || linha.Contains("[DEV]", StringComparison.OrdinalIgnoreCase);

    private static string LimparPrefixosTecnicos(string linha)
    {
        var limpa = linha
            .Replace("[INFO] ", string.Empty, StringComparison.OrdinalIgnoreCase)
            .Replace("[DEBUG] ", string.Empty, StringComparison.OrdinalIgnoreCase)
            .Replace("[DEV] ", string.Empty, StringComparison.OrdinalIgnoreCase)
            .Trim();
        return string.IsNullOrWhiteSpace(limpa) ? "Pronto" : limpa;
    }
}
