using Ace.Domain;
using Ace.Ports;

namespace Ace.Services;

/// <summary>Lógica de inicialização de episódios conforme modo de download e calendário.</summary>
public static class InicializacaoEpisodiosService
{
    public static Dictionary<double, DateTimeOffset> MontarMapaCalendario(
        IReadOnlyList<AiringScheduleSlot>? airingSchedule,
        int? nextEpisodeNumber,
        string? nextAiringAtUtc)
    {
        var mapa = new Dictionary<double, DateTimeOffset>();
        if (airingSchedule is not null)
        {
            foreach (var node in airingSchedule)
            {
                if (!node.Episode.HasValue)
                {
                    continue;
                }
                if (node.AiringAt.HasValue)
                {
                    mapa[node.Episode.Value] = DateTimeOffset.FromUnixTimeSeconds(node.AiringAt.Value);
                }
                else
                {
                    var dt = Formatadores.ParseIsoUtc(node.AiringAtUtc);
                    if (dt.HasValue)
                    {
                        mapa[node.Episode.Value] = dt.Value;
                    }
                }
            }
        }

        if (nextEpisodeNumber.HasValue && !string.IsNullOrWhiteSpace(nextAiringAtUtc))
        {
            var dtProx = Formatadores.ParseIsoUtc(nextAiringAtUtc);
            if (dtProx.HasValue && !mapa.ContainsKey(nextEpisodeNumber.Value))
            {
                mapa[nextEpisodeNumber.Value] = dtProx.Value;
            }
        }
        return mapa;
    }

    public static double? CalcularMenorEpNaoLiberado(
        IReadOnlyDictionary<double, DateTimeOffset> mapa,
        int? nextEpisodeNumber,
        string? mediaStatus,
        DateTimeOffset referencia)
    {
        var candidatos = mapa
            .Where(kv => !Formatadores.EpisodioLiberadoParaBusca(kv.Value, referencia))
            .Select(kv => kv.Key)
            .ToList();

        if (nextEpisodeNumber.HasValue && string.Equals(mediaStatus, "RELEASING", StringComparison.OrdinalIgnoreCase))
        {
            var numProx = (double)nextEpisodeNumber.Value;
            if (!mapa.TryGetValue(numProx, out var dtProx)
                || !Formatadores.EpisodioLiberadoParaBusca(dtProx, referencia))
            {
                candidatos.Add(numProx);
            }
        }
        return candidatos.Count > 0 ? candidatos.Min() : null;
    }

    public static bool EhModoOnDemand(SearchProfile profile) =>
        profile.ModoDownload == ModoDownload.OnDemand;

    /// <summary>Cria os episódios iniciais conforme modo escolhido, sem enfileirar episódios futuros.</summary>
    public static List<TrackedEpisode> InicializarEpisodiosObra(
        int anilistId,
        int? totalEpisodes,
        SearchProfile profile,
        IRepositoryPort repo,
        IReadOnlyList<AiringScheduleSlot>? airingSchedule = null,
        string? mediaStatus = null,
        int? nextEpisodeNumber = null,
        string? nextAiringAtUtc = null,
        DateTimeOffset? agoraUtc = null)
    {
        var refUtc = (agoraUtc ?? DateTimeOffset.UtcNow).ToUniversalTime();
        var liberadoIso = refUtc.AddMinutes(-Formatadores.CarenciaPosExibicaoMinutos).ToString("O");
        var mapa = MontarMapaCalendario(airingSchedule, nextEpisodeNumber, nextAiringAtUtc);
        var menorNaoLib = CalcularMenorEpNaoLiberado(mapa, nextEpisodeNumber, mediaStatus, refUtc);
        var ehReleasing = string.Equals(mediaStatus, "RELEASING", StringComparison.OrdinalIgnoreCase);

        return profile.ModoDownload switch
        {
            ModoDownload.OnDemand => InicializarOnDemand(
                anilistId, totalEpisodes, profile, repo, mapa, menorNaoLib, ehReleasing, refUtc, liberadoIso),
            ModoDownload.Faixa => InicializarFaixa(
                anilistId, totalEpisodes, profile, repo, mapa, menorNaoLib, ehReleasing, refUtc, liberadoIso),
            _ => InicializarPadrao(
                anilistId, totalEpisodes, profile, repo, mapa, menorNaoLib, ehReleasing, liberadoIso),
        };
    }

    private static TrackedEpisode CriarESalvarEpisodio(
        IRepositoryPort repo,
        int anilistId,
        double numero,
        string airingAtUtc,
        EpisodeStatus status)
    {
        var ep = new TrackedEpisode(
            EpisodeId: TrackedEpisode.GerarId(anilistId, numero),
            AnilistId: anilistId,
            EpisodeNumber: numero,
            AiringAtUtc: airingAtUtc,
            Status: status);
        repo.SalvarEpisodio(ep);
        return ep;
    }

    private static List<TrackedEpisode> InicializarOnDemand(
        int anilistId,
        int? totalEpisodes,
        SearchProfile profile,
        IRepositoryPort repo,
        Dictionary<double, DateTimeOffset> mapa,
        double? menorNaoLib,
        bool ehReleasing,
        DateTimeOffset refUtc,
        string liberadoIso)
    {
        var epIni = Math.Max(1, profile.StartFromEpisode);
        var janela = Math.Max(1, profile.OnDemandJanela);
        var limiteIni = Math.Min(janela, 2);

        if (mapa.Count > 0)
        {
            var pares = mapa
                .Where(kv => kv.Key >= epIni && !(Math.Abs((kv.Key % 1.0) - 0.5) < 1e-9 && profile.RecapPolicy == RecapPolicy.Ignorar))
                .OrderBy(kv => kv.Key)
                .ToList();

            var liberados = pares.Where(kv => Formatadores.EpisodioLiberadoParaBusca(kv.Value, refUtc)).Take(limiteIni);
            var futuros = pares.Where(kv => !Formatadores.EpisodioLiberadoParaBusca(kv.Value, refUtc));

            var criados = new List<TrackedEpisode>();
            foreach (var (num, dt) in liberados)
            {
                criados.Add(CriarESalvarEpisodio(repo, anilistId, num, dt.ToString("O"), EpisodeStatus.NaJanelaDeBusca));
            }
            foreach (var (num, dt) in futuros)
            {
                criados.Add(CriarESalvarEpisodio(repo, anilistId, num, dt.ToString("O"), EpisodeStatus.AguardandoExibicao));
            }
            return criados;
        }

        var maxInicial = totalEpisodes.HasValue
            ? Math.Min(epIni + limiteIni, totalEpisodes.Value + 1)
            : epIni + Math.Min(limiteIni, 2);
        if (ehReleasing && menorNaoLib.HasValue)
        {
            maxInicial = Math.Min(maxInicial, (int)menorNaoLib.Value);
        }

        var lista = new List<TrackedEpisode>();
        for (var num = epIni; num < Math.Max(epIni, maxInicial); num++)
        {
            lista.Add(CriarESalvarEpisodio(repo, anilistId, num, liberadoIso, EpisodeStatus.NaJanelaDeBusca));
        }
        return lista;
    }

    private static List<TrackedEpisode> InicializarFaixa(
        int anilistId,
        int? totalEpisodes,
        SearchProfile profile,
        IRepositoryPort repo,
        Dictionary<double, DateTimeOffset> mapa,
        double? menorNaoLib,
        bool ehReleasing,
        DateTimeOffset refUtc,
        string liberadoIso)
    {
        var ini = Math.Max(1, profile.FaixaInicio);
        var fim = Math.Max(ini, profile.FaixaFim ?? (totalEpisodes ?? ini));
        var criados = new List<TrackedEpisode>();

        for (var num = ini; num <= fim; num++)
        {
            if (mapa.TryGetValue(num, out var dt))
            {
                var st = Formatadores.EpisodioLiberadoParaBusca(dt, refUtc)
                    ? EpisodeStatus.NaJanelaDeBusca
                    : EpisodeStatus.AguardandoExibicao;
                criados.Add(CriarESalvarEpisodio(repo, anilistId, num, dt.ToString("O"), st));
            }
            else if ((menorNaoLib.HasValue && num >= menorNaoLib.Value) || ehReleasing)
            {
                continue;
            }
            else
            {
                criados.Add(CriarESalvarEpisodio(repo, anilistId, num, liberadoIso, EpisodeStatus.NaJanelaDeBusca));
            }
        }
        return criados;
    }

    private static List<TrackedEpisode> InicializarPadrao(
        int anilistId,
        int? totalEpisodes,
        SearchProfile profile,
        IRepositoryPort repo,
        Dictionary<double, DateTimeOffset> mapa,
        double? menorNaoLib,
        bool ehReleasing,
        string liberadoIso)
    {
        var epIni = Math.Max(1, profile.StartFromEpisode);
        var limite = totalEpisodes is > 0 and <= 30 ? totalEpisodes.Value + 1 : epIni + 1;
        if (ehReleasing && menorNaoLib.HasValue)
        {
            limite = Math.Min(limite, (int)menorNaoLib.Value);
        }
        else if (ehReleasing && mapa.Count == 0)
        {
            return [];
        }

        var criados = new List<TrackedEpisode>();
        for (var num = epIni; num < Math.Max(epIni, limite); num++)
        {
            criados.Add(CriarESalvarEpisodio(repo, anilistId, num, liberadoIso, EpisodeStatus.NaJanelaDeBusca));
        }
        return criados;
    }
}
