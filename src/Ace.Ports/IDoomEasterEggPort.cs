namespace Ace.Ports;

/// <summary>Estado local dos arquivos sidecar do easter egg Freedoom + Chocolate Doom.</summary>
public sealed record StatusDoomSidecar(
    bool EngineInstalada,
    bool WadInstalado,
    string PastaCache,
    string CaminhoEngine,
    string CaminhoWad)
{
    public bool ProntoParaJogar => EngineInstalada && WadInstalado;
}

/// <summary>Porta hexagonal para provisionamento sob demanda e execução isolada do Chocolate Doom + Freedoom.</summary>
public interface IDoomEasterEggPort : IDisposable
{
    StatusDoomSidecar VerificarInstalacao();

    Task<StatusDoomSidecar> ProvisionarAsync(
        Action<double, string>? aoProgredir = null,
        CancellationToken ct = default);

    Task<int> ExecutarPartidaAsync(CancellationToken ct = default);

    void EncerrarPartida();
}
