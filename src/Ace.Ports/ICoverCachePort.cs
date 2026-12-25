namespace Ace.Ports;

/// <summary>Contrato para cache em disco e gravação atômica de capas de obras.</summary>
public interface ICoverCachePort
{
    string CapasDir { get; }

    string? ObterCaminhoCapa(int anilistId);

    string? ArmazenarCapa(int anilistId, byte[] conteudoBytes);
}
