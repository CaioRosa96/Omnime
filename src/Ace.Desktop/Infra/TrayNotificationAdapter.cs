using Ace.Ports;
using Avalonia.Controls;
using Avalonia.Threading;

namespace Ace.Desktop.Infra;

/// <summary>Adaptador discreto de notificações do sistema via bandeja do Avalonia.</summary>
public sealed class TrayNotificationAdapter : INotificationPort
{
    private readonly Lock _sync = new();
    private TrayIcon? _trayIcon;
    private Action<string>? _log;
    private string _ultimoChave = string.Empty;

    public void VincularTrayIcon(TrayIcon? trayIcon)
    {
        lock (_sync)
        {
            _trayIcon = trayIcon;
        }
    }

    public void ConfigurarLog(Action<string>? log)
    {
        lock (_sync)
        {
            _log = log;
        }
    }

    public void Notificar(string titulo, string mensagem)
    {
        var t = (titulo ?? string.Empty).Trim();
        var m = (mensagem ?? string.Empty).Trim();
        if (string.IsNullOrEmpty(t) && string.IsNullOrEmpty(m))
        {
            return;
        }

        var chave = $"{t}|{m}";
        TrayIcon? tray;
        Action<string>? log;
        lock (_sync)
        {
            if (string.Equals(_ultimoChave, chave, StringComparison.Ordinal))
            {
                return;
            }
            _ultimoChave = chave;
            tray = _trayIcon;
            log = _log;
        }

        var textoCompleto = string.IsNullOrEmpty(m) ? t : $"{t}: {m}";
        log?.Invoke($"[INFO] {textoCompleto}");

        if (tray is not null)
        {
            Dispatcher.UIThread.Post(() =>
            {
                tray.ToolTipText = $"ACE — {textoCompleto}";
            });
        }
    }
}
