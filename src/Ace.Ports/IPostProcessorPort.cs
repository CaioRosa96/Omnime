using Ace.Domain;

namespace Ace.Ports;

/// <summary>Contrato formal para inspeção e tradução de legendas sob demanda (TradutorLegendas26).</summary>
public interface IPostProcessorPort
{
    bool EstaDisponivel();

    Task<PostProcessResult> ProcessarEpisodioAsync(
        PostProcessRequest req,
        CancellationToken ct = default);
}
