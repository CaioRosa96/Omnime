namespace Ace.Presentation;

/// <summary>Projeções puras da Watchlist e filtragem por modo de visualização.</summary>
public static class WatchlistState
{
    public const string ModoTodos = "watchlist";
    public const string ModoEmAndamento = "em_andamento";
    public const string ModoDownloads = "downloads";

    public static EstadoVazioWatchlistVm ObterEstadoVazio(string modo, bool temBusca = false, int totalAnimes = 0)
    {
        if (temBusca)
        {
            return new(
                "Nenhum resultado para a busca",
                "Tente outro título ou limpe o campo de filtro para ver todos os itens.",
                ExibirAcaoGrade: false);
        }

        return modo switch
        {
            ModoEmAndamento => new(
                "Nenhum episódio pronto para assistir",
                "Episódios baixados e legendados aparecem aqui prontos para reprodução no player.",
                ExibirAcaoGrade: false),
            ModoDownloads => new(
                "Nenhum download ativo no momento",
                "Quando o pipeline iniciar buscas, downloads ou traduções, o progresso aparecerá aqui.",
                ExibirAcaoGrade: false),
            _ when totalAnimes == 0 => new(
                "Sua Watchlist ainda está vazia",
                "Adicione animes pela Grade Semanal para automatizar a busca, download e legendagem.",
                ExibirAcaoGrade: true),
            _ => new(
                "Nenhum anime encontrado nesta visão",
                "Ajuste os filtros ou acompanhe novos títulos pela Grade Semanal.",
                ExibirAcaoGrade: false),
        };
    }

    public static bool EpisodioPertenceAoModo(EpisodeViewDto ep, string modo) => modo switch
    {
        ModoEmAndamento => ep.Status is EpisodeUiStatus.Pronto or EpisodeUiStatus.EmAndamento
                           || (ep.PlaybackPositionMs > 0 && !ep.IsWatched),
        ModoDownloads => ep.Status is EpisodeUiStatus.Buscando or EpisodeUiStatus.Baixando or EpisodeUiStatus.Traduzindo,
        _ => true,
    };

    public static WatchlistBlocoPlano CompactarEpisodios(
        IReadOnlyList<EpisodeViewDto> episodios,
        bool exibirAssistidos,
        string modo = ModoTodos,
        bool expandido = false)
    {
        var doModo = episodios.Where(e => EpisodioPertenceAoModo(e, modo)).ToArray();
        var temAssistidos = doModo.Any(e => e.IsWatched);
        var baseLista = (exibirAssistidos || modo != ModoTodos)
            ? doModo
            : doModo.Where(e => !e.IsWatched).ToArray();

        if (modo != ModoTodos || expandido || baseLista.Length <= 4)
        {
            return new WatchlistBlocoPlano(baseLista, doModo.Length - baseLista.Length, temAssistidos, doModo.Length);
        }

        var ultimoAssistido = baseLista.LastOrDefault(e => e.IsWatched || e.Status == EpisodeUiStatus.Assistido);
        var proximoAguardando = baseLista.FirstOrDefault(e => !e.IsWatched && e.Status == EpisodeUiStatus.Aguardando);
        var ids = baseLista
            .Where(e => (e.Status is not EpisodeUiStatus.Aguardando and not EpisodeUiStatus.Assistido)
                        || (e.PlaybackPositionMs > 0 && !e.IsWatched))
            .Select(e => e.EpisodeId)
            .ToHashSet(StringComparer.Ordinal);
        if (ultimoAssistido is not null) { ids.Add(ultimoAssistido.EpisodeId); }
        if (proximoAguardando is not null) { ids.Add(proximoAguardando.EpisodeId); }

        var visiveis = baseLista.Where(e => ids.Contains(e.EpisodeId)).ToArray();
        if (visiveis.Length == 0) { visiveis = baseLista.Take(4).ToArray(); }
        return new WatchlistBlocoPlano(visiveis, baseLista.Length - visiveis.Length, temAssistidos, doModo.Length);
    }

    public static IReadOnlyList<TrackedAnimeDto> FiltrarAnimesPorModo(
        IReadOnlyList<TrackedAnimeDto> animes,
        string modo,
        string? busca)
    {
        var termo = (busca ?? string.Empty).Trim();
        var resultado = new List<TrackedAnimeDto>();

        foreach (var anime in animes)
        {
            if (!string.IsNullOrEmpty(termo)
                && !anime.CanonicalTitle.Contains(termo, StringComparison.OrdinalIgnoreCase))
            {
                continue;
            }

            if (modo == ModoTodos)
            {
                resultado.Add(anime);
                continue;
            }

            var filtrados = anime.Episodes.Where(e => EpisodioPertenceAoModo(e, modo)).ToArray();
            if (filtrados.Length > 0)
            {
                resultado.Add(anime with { Episodes = filtrados });
            }
        }

        return resultado;
    }
}
