using Ace.Domain;

namespace Ace.Ports;

/// <summary>Contrato formal para busca de releases via RSS ou API (Nyaa / Prowlarr).</summary>
public interface IIndexerPort
{
    Task<IReadOnlyList<ReleaseCandidate>> ObterUltimosLancamentosAsync(
        int limit = 75,
        CancellationToken ct = default);

    Task<IReadOnlyList<ReleaseCandidate>> BuscarPorTermoAsync(
        string termo,
        int limit = 50,
        CancellationToken ct = default);

    /// <summary>Busca dublados PT-BR na fonte (Nyaa filtrada, AnimeFire ou LegendasBR).</summary>
    Task<IReadOnlyList<ReleaseCandidate>> BuscarDubladoAsync(
        string termo,
        int limit = 50,
        CancellationToken ct = default,
        double? episodioNumero = null);
}
