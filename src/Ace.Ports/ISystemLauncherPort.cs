namespace Ace.Ports;

/// <summary>Contrato para acionar o explorador de arquivos e navegador padrão.</summary>
public interface ISystemLauncherPort
{
    bool AbrirPasta(string pasta);

    bool AbrirUrl(string url);
}
