using Ace.Domain;
using Ace.Ports;

namespace Ace.Services;

/// <summary>Controla a ingestão em janela deslizante (On Demand) respeitando exibições e carência.</summary>
public static class GerenciadorOnDemandService
{
    private static readonly HashSet<EpisodeStatus> StatusAtivosJanela =
    [
        EpisodeStatus.NaJanelaDeBusca,
        EpisodeStatus.Baixando,
        EpisodeStatus.TraduzindoLegenda,
        EpisodeStatus.ProntoParaAssistir,
        EpisodeStatus.EmAndamento,
    ];

    public static bool EhModoOnDemand(SearchProfile profile) =>
        InicializacaoEpisodiosService.EhModoOnDemand(profile);

    public static int ContarAtivos(IEnumerable<TrackedEpisode> episodios) =>
        episodios.Count(e => !e.IsWatched && StatusAtivosJanela.Contains(e.Status));

    public static List<TrackedEpisode> InicializarEpisodiosObra(
        int anilistId,
        int? totalEpisodes,
        SearchProfile profile,
        IRepositoryPort repo,
        IReadOnlyList<AiringScheduleSlot>? airingSchedule = null,
        string? mediaStatus = null,
        int? nextEpisodeNumber = null,
        string? nextAiringAtUtc = null,
        DateTimeOffset? agoraUtc = null) =>
        InicializacaoEpisodiosService.InicializarEpisodiosObra(
            anilistId,
            totalEpisodes,
            profile,
            repo,
            airingSchedule,
            mediaStatus,
            nextEpisodeNumber,
            nextAiringAtUtc,
            agoraUtc);

    /// <summary>Avança a janela On Demand até o limite, sem promover nem fabricar episódios futuros.</summary>
    public static async Task<List<TrackedEpisode>> VerificarEAvancarJanelaAsync(
        int anilistId,
        IRepositoryPort repo,
        DateTimeOffset? agoraUtc = null,
        IDownloaderPort? downloader = null,
        CancellationToken ct = default)
    {
        var obra = repo.ObterObra(anilistId);
        if (obra is null || !EhModoOnDemand(obra.Profile))
        {
            return [];
        }

        var eps = repo.ListarEpisodios(anilistId);
        if (eps.Count == 0)
        {
            return [];
        }

        var janela = Math.Max(1, obra.Profile.OnDemandJanela);
        var deficit = janela - ContarAtivos(eps);
        if (deficit <= 0)
        {
            return [];
        }

        var refUtc = (agoraUtc ?? DateTimeOffset.UtcNow).ToUniversalTime();
        var novos = PromoverAguardandoLiberados(eps, deficit, refUtc, repo);
        var deficitRestante = deficit - novos.Count;
        if (deficitRestante > 0)
        {
            var liberadoIso = refUtc.AddMinutes(-Formatadores.CarenciaPosExibicaoMinutos).ToString("O");
            novos.AddRange(EnfileirarNovosEpisodiosJanela(
                anilistId, eps, obra.TotalEpisodes, deficitRestante, liberadoIso, refUtc, repo));
        }

        if (downloader is not null && novos.Count > 0)
        {
            return await CoordenadorBatchesService.VincularNovosOnDemandAoBatchAsync(
                repo, downloader, anilistId, novos, ct).ConfigureAwait(false);
        }
        return novos;
    }

    private static List<TrackedEpisode> PromoverAguardandoLiberados(
        IReadOnlyList<TrackedEpisode> eps,
        int deficit,
        DateTimeOffset refUtc,
        IRepositoryPort repo)
    {
        var aguardandoLiberados = eps
            .Where(e => e.Status == EpisodeStatus.AguardandoExibicao
                && Formatadores.EpisodioLiberadoParaBusca(e.AiringAtUtc, refUtc))
            .OrderBy(e => e.EpisodeNumber)
            .Take(deficit);

        var promovidos = new List<TrackedEpisode>();
        foreach (var ep in aguardandoLiberados)
        {
            var promovido = ep with
            {
                Status = EpisodeStatus.NaJanelaDeBusca,
                ErrorMessage = null,
            };
            repo.SalvarEpisodio(promovido);
            promovidos.Add(promovido);
        }
        return promovidos;
    }

    private static List<TrackedEpisode> EnfileirarNovosEpisodiosJanela(
        int anilistId,
        IReadOnlyList<TrackedEpisode> eps,
        int? total,
        int deficit,
        string liberadoIso,
        DateTimeOffset refUtc,
        IRepositoryPort repo)
    {
        var futuros = eps
            .Where(e => e.Status == EpisodeStatus.AguardandoExibicao
                && !Formatadores.EpisodioLiberadoParaBusca(e.AiringAtUtc, refUtc))
            .ToHashSet();

        var naoFuturos = eps.Where(e => !futuros.Contains(e)).ToList();
        if (naoFuturos.Count == 0)
        {
            return [];
        }

        var maxNaoFuturo = naoFuturos.Max(e => (int)e.EpisodeNumber);
        int? menorFuturo = futuros.Count > 0 ? futuros.Min(e => (int)e.EpisodeNumber) : null;
        var criados = new List<TrackedEpisode>();

        for (var offset = 1; offset <= deficit; offset++)
        {
            var proxNum = maxNaoFuturo + offset;
            if ((total.HasValue && proxNum > total.Value)
                || (menorFuturo.HasValue && proxNum >= menorFuturo.Value))
            {
                break;
            }

            var epId = TrackedEpisode.GerarId(anilistId, proxNum);
            if (repo.ObterEpisodio(epId) is not null)
            {
                continue;
            }

            var novoEp = new TrackedEpisode(
                EpisodeId: epId,
                AnilistId: anilistId,
                EpisodeNumber: proxNum,
                AiringAtUtc: liberadoIso,
                Status: EpisodeStatus.NaJanelaDeBusca);
            repo.SalvarEpisodio(novoEp);
            criados.Add(novoEp);
        }
        return criados;
    }
}
