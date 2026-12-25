using Ace.Domain;

namespace Ace.Ports;

/// <summary>Contrato formal para consulta e enriquecimento de metadados (AniList / AnimeSchedule).</summary>
public interface IMetadataPort
{
    Task<IReadOnlyList<SeasonCatalogEntry>> BuscarTemporadaAsync(
        string? season = null,
        int? year = null,
        CancellationToken ct = default);

    Task<IReadOnlyList<SeasonCatalogEntry>> BuscarAnimesPorTextoAsync(
        string query,
        int page = 1,
        CancellationToken ct = default);

    Task<MediaIdentity?> ObterDetalhesObraAsync(string externalId, CancellationToken ct = default);

    Task<CalendarioObraAniList?> ObterCalendarioObraAsync(
        string externalId,
        CancellationToken ct = default);

    Task<IReadOnlyList<string>> BuscarPersonagensAsync(string externalId, CancellationToken ct = default);

    Task<string?> BaixarCapaAsync(int anilistId, string? coverUrl, CancellationToken ct = default);

    void Fechar();
}
