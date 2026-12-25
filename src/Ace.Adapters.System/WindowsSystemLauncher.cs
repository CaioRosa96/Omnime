using System.Diagnostics;
using Ace.Ports;

namespace Ace.Adapters.System;

/// <summary>Implementa abertura de pastas no Explorer e URLs HTTP/HTTPS no navegador padrão.</summary>
public sealed class WindowsSystemLauncher : ISystemLauncherPort
{
    public bool AbrirPasta(string pasta)
    {
        if (string.IsNullOrWhiteSpace(pasta) || !Directory.Exists(pasta))
        {
            return false;
        }
        try
        {
            Process.Start(new ProcessStartInfo
            {
                FileName = Path.GetFullPath(pasta),
                UseShellExecute = true,
            });
            return true;
        }
        catch
        {
            return false;
        }
    }

    public bool AbrirUrl(string url)
    {
        var limpa = (url ?? string.Empty).Trim();
        if (!Uri.TryCreate(limpa, UriKind.Absolute, out var uri)
            || (uri.Scheme != Uri.UriSchemeHttps && uri.Scheme != Uri.UriSchemeHttp))
        {
            return false;
        }
        try
        {
            Process.Start(new ProcessStartInfo
            {
                FileName = uri.ToString(),
                UseShellExecute = true,
            });
            return true;
        }
        catch
        {
            return false;
        }
    }
}
