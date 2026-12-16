using Ace.Domain;

namespace Ace.Ports;

/// <summary>Contrato formal para repositórios de persistência do domínio do ACE.</summary>
public interface IRepositoryPort
{
    void SalvarObra(
        int anilistId,
        string canonicalTitle,
        SearchProfile profile,
        string? titleRomaji = null,
        string? titleEnglish = null,
        string? titleNative = null,
        int? totalEpisodes = null,
        string? studio = null,
        string? coverUrl = null,
        string? coverLocalPath = null);

    bool RemoverObra(int anilistId);

    TrackedMedia? ObterObra(int anilistId);

    IReadOnlyList<TrackedMedia> ListarObras();

    void AdicionarAliases(int anilistId, IEnumerable<string> aliases);

    IReadOnlyList<string> ObterAliases(int anilistId);

    void SalvarEpisodio(TrackedEpisode ep);

    TrackedEpisode? ObterEpisodio(string episodeId);

    TrackedEpisode? ObterEpisodioPorNumero(int anilistId, double episodeNumber);

    IReadOnlyList<TrackedEpisode> ListarEpisodios(int? anilistId = null, EpisodeStatus? status = null);

    IReadOnlyDictionary<int, IReadOnlyList<TrackedEpisode>> ListarEpisodiosAgrupados();

    bool AtualizarReproducao(string episodeId, long positionMs, long durationMs, bool? isWatched = null);

    bool LimparArquivoProcessado(string episodeId, bool limparRaw = false);

    void CheckpointWal();

    void Encerrar();
}
