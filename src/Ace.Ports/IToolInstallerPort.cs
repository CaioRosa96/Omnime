namespace Ace.Ports;

/// <summary>Contrato formal para provisionamento de executáveis externos na pasta bin/.</summary>
public interface IToolInstallerPort
{
    string WingetIdMpchc { get; }
    string WingetIdQBittorrent { get; }
    string WingetIdMkvToolNix { get; }

    Task<string> BaixarTradutorAsync(
        Action<double, string>? aoProgredir = null,
        CancellationToken ct = default);

    Task<string> BaixarMpchcPortatilAsync(
        Action<double, string>? aoProgredir = null,
        CancellationToken ct = default);

    Task<bool> InstalarViaWingetAsync(string pacoteId, CancellationToken ct = default);

    bool ConfigurarWebServerMpchcSistema();
}
