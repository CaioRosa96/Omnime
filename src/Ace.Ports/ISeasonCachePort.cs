using Ace.Domain;

namespace Ace.Ports;

/// <summary>Contrato para cache em memória e disco de entradas do catálogo por temporada.</summary>
public interface ISeasonCachePort
{
    void DefinirCapasDir(string capasDir);

    SeasonCatalogEntry? Obter(int anilistId);

    void Registrar(IEnumerable<SeasonCatalogEntry> itens);

    void Salvar(IEnumerable<SeasonCatalogEntry> itens, string? season = null, int? year = null);

    IReadOnlyList<SeasonCatalogEntry> Carregar(
        IReadOnlySet<int> idsSeguidos,
        string? season = null,
        int? year = null);

    IReadOnlyDictionary<string, int> LimparDisco();
}
