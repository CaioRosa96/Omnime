using Ace.Domain;

namespace Ace.Ports;

/// <summary>Contrato formal para disparo de vídeo e controle de progresso assistido (MPC-HC).</summary>
public interface IPlayerPort
{
    bool EstaDisponivel();

    Task<bool> ReproduzirAsync(string filePath, long startMs = 0, CancellationToken ct = default);

    Task<PlayerSessionStatus> ObterStatusReproducaoAsync(CancellationToken ct = default);

    void Parar();
}
