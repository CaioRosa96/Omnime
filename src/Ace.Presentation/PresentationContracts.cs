using Ace.Domain;

namespace Ace.Presentation;

/// <summary>Contrato de despacho seguro entre threads de serviço e a thread da GUI.</summary>
public interface IInterfaceGraficaPort
{
    void Dispatch(Action callback);

    void Schedule(int delayMs, Action callback);

    void Run();

    void Close();
}

/// <summary>Subcontrato responsável pelo catálogo sazonal e itens da Watchlist.</summary>
public interface ICatalogoControllerPort
{
    Task<IReadOnlyList<AnimeSeasonCardDto>> CarregarTemporadaCacheAsync(CancellationToken ct = default);

    Task<IReadOnlyList<AnimeSeasonCardDto>> SincronizarTemporadaAsync(CancellationToken ct = default);

    Task<IReadOnlyList<AnimeSeasonCardDto>> SincronizarTemporadaAsync(
        string? season,
        int? year,
        CancellationToken ct = default);

    Task<IReadOnlyList<AnimeSeasonCardDto>> SincronizarTemporadaAsync(
        string? season,
        int? year,
        bool forcarRede,
        CancellationToken ct = default);

    Task<IReadOnlyList<AnimeSeasonCardDto>> BuscarAnimesGlobalAsync(
        string query,
        int page = 1,
        CancellationToken ct = default);

    Task<string?> TraduzirSinopseAsync(
        int anilistId,
        string sinopseOriginal,
        CancellationToken ct = default);

    Task<string?> BaixarCapaAsync(
        int anilistId,
        string? coverUrl,
        CancellationToken ct = default);

    IReadOnlyList<TrackedAnimeDto> ListarWatchlistSnapshot();

    Task AdicionarAWatchlistAsync(int anilistId, CancellationToken ct = default);

    Task AdicionarAWatchlistAsync(int anilistId, SearchProfile perfilInicial, CancellationToken ct = default);

    Task RemoverDaWatchlistAsync(int anilistId, CancellationToken ct = default);

    bool AtualizarPerfilBusca(int anilistId, SearchProfile novoPerfil);

    IReadOnlySet<int> ObterAnimesRecolhidos();

    void SalvarAnimesRecolhidos(IEnumerable<int> ids);

    Task<ResultadoReconciliacaoBatch> ReconciliarBatchObraAsync(
        int anilistId,
        string? pastaExtra = null,
        CancellationToken ct = default);
}

/// <summary>Subcontrato responsável pelo pipeline, reprodução e controle manual de episódios.</summary>
public interface IEpisodiosControllerPort
{
    Task ExecutarCicloAgoraAsync(CancellationToken ct = default);

    Task BuscarEpisodioManualAsync(string episodeId, CancellationToken ct = default);

    Task ReproduzirEpisodioAsync(string episodeId, CancellationToken ct = default);

    Task ReproduzirEpisodioAsync(string episodeId, bool fromBeginning, CancellationToken ct = default);

    Task AlternarAssistidoAsync(string episodeId, bool watched, CancellationToken ct = default);

    Task<(bool Concluido, bool Excluido, string Mensagem)> ConcluirEpisodioAsync(
        string episodeId,
        bool excluirVideo,
        bool sempreExcluir = false,
        CancellationToken ct = default);

    bool AbrirPastaEpisodio(string episodeId);

    Task ResetarErroEpisodioAsync(string episodeId, CancellationToken ct = default);

    Task<IReadOnlyList<ReleaseCandidateItemDto>> ListarCandidatosEpisodioAsync(
        string episodeId,
        CancellationToken ct = default);

    Task EnfileirarReleaseManualAsync(
        string episodeId,
        ReleaseCandidate candidato,
        CancellationToken ct = default);

    Task ForcarTraducaoEpisodioAsync(string episodeId, CancellationToken ct = default);

    Task<(ReleaseCandidate? Candidato, string? Erro)> BuscarCandidatoSubstituicaoPtAsync(
        string episodeId,
        CancellationToken ct = default);

    Task<(bool Iniciado, string Mensagem)> ConfirmarSubstituicaoPtAsync(
        string episodeId,
        ReleaseCandidate candidato,
        CancellationToken ct = default);

    Task<(bool Iniciado, string Mensagem)> BuscarEIniciarSubstituicaoPtAsync(
        string episodeId,
        CancellationToken ct = default);

    Task CancelarSubstituicaoPtAsync(string episodeId, CancellationToken ct = default);
}
