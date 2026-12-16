namespace Ace.Ports;

/// <summary>Resultado imutável da preparação de perfil isolado e credenciais da WebUI.</summary>
public sealed record ResultadoPreparacaoQB(
    string Url,
    string Usuario,
    string Senha,
    int Porta,
    string IniPath,
    bool AlterouCredenciais = false);

/// <summary>Contrato para gerenciar instância isolada do qBittorrent sem acoplar ao sistema operacional.</summary>
public interface IManagedQBittorrentPort
{
    string DetectarExecutavel(string caminhoCustomizado = "");

    ResultadoPreparacaoQB GarantirPerfilECredenciais(
        string profileDir,
        string urlAtual,
        string usuarioAtual,
        string senhaAtual);

    (bool Sucesso, string Mensagem) GarantirEmExecucao(
        string exePath,
        string profileDir,
        string url,
        Func<bool> testarOnline,
        bool forcar = false);

    bool EncerrarSeGerenciado(Func<bool> encerrarApiCallback);
}
