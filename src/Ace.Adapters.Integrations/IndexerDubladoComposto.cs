using Ace.Domain;
using Ace.Ports;

namespace Ace.Adapters.Integrations;

/// <summary>Fallback em ordem: Nyaa filtrada (packs) → AnimeFire (HLS).</summary>
public sealed class IndexerDubladoComposto : IIndexerPort, IDisposable
{
    private readonly IReadOnlyList<IIndexerPort> _fontes;
    private readonly IIndexerPort _nyaa;

    /// <summary>Erros da última busca (fonte: mensagem), para a UI não esconder falhas.</summary>
    public IReadOnlyList<string> UltimosErros { get; private set; } = [];

    public IndexerDubladoComposto(IIndexerPort nyaa, IIndexerPort animeFire, IIndexerPort legendasBr)
    {
        _nyaa = nyaa ?? throw new ArgumentNullException(nameof(nyaa));
        _fontes = [nyaa, animeFire ?? throw new ArgumentNullException(nameof(animeFire)),
            legendasBr ?? throw new ArgumentNullException(nameof(legendasBr))];
    }

    public Task<IReadOnlyList<ReleaseCandidate>> ObterUltimosLancamentosAsync(
        int limit = 75, CancellationToken ct = default) =>
        _nyaa.ObterUltimosLancamentosAsync(limit, ct);

    public Task<IReadOnlyList<ReleaseCandidate>> BuscarPorTermoAsync(
        string termo, int limit = 50, CancellationToken ct = default) =>
        _nyaa.BuscarPorTermoAsync(termo, limit, ct);

    public async Task<IReadOnlyList<ReleaseCandidate>> BuscarDubladoAsync(
        string termo, int limit = 50, CancellationToken ct = default, double? episodioNumero = null)
    {
        var erros = new List<string>();
        foreach (var fonte in _fontes)
        {
            try
            {
                var achados = await fonte.BuscarDubladoAsync(termo, limit, ct, episodioNumero).ConfigureAwait(false);
                var dublados = achados.Where(c => c.IsDubladoPt).ToList();
                if (dublados.Count > 0)
                {
                    UltimosErros = erros;
                    return dublados;
                }
            }
            catch (Exception ex)
            {
                erros.Add($"{fonte.GetType().Name}: {ex.Message}");
            }
        }
        UltimosErros = erros;
        return [];
    }

    public void Dispose()
    {
        foreach (var fonte in _fontes.Distinct())
        {
            (fonte as IDisposable)?.Dispose();
        }
    }
}
