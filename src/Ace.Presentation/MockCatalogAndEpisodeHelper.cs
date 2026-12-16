using Ace.Domain;

namespace Ace.Presentation;

/// <summary>Auxiliar em memória para operações de catálogo, watchlist e episódios no modo --mock.</summary>
internal sealed class MockCatalogAndEpisodeHelper
{
    public void Adicionar(
        List<AnimeSeasonCardDto> grade,
        List<AnimeSeasonCardDto> extrasGlobal,
        List<TrackedAnimeDto> watchlist,
        int anilistId,
        SearchProfile perfilInicial,
        Action<string> registrarLog)
    {
        var card = grade.Concat(extrasGlobal).FirstOrDefault(a => a.AnilistId == anilistId);
        if (card is null) { return; }
        var idx = grade.FindIndex(a => a.AnilistId == anilistId);
        if (idx >= 0) { grade[idx] = grade[idx] with { IsTracked = true }; }
        if (watchlist.All(w => w.AnilistId != anilistId))
        {
            watchlist.Add(new TrackedAnimeDto(anilistId, card.Title, perfilInicial, null,
                [new($"ep-{anilistId}-1", anilistId, card.Title, 1, EpisodeUiStatus.Buscando, 0.0, 0, 0, false, "Hoje 20:00", "PENDENTE")],
                0, 1, FormatarModoLabel(perfilInicial)));
        }
        registrarLog($"[MOCK] Anime '{card.Title}' adicionado à Watchlist.");
    }

    public void Remover(List<AnimeSeasonCardDto> grade, List<TrackedAnimeDto> watchlist, int anilistId, Action<string> registrarLog)
    {
        watchlist.RemoveAll(w => w.AnilistId == anilistId);
        var idx = grade.FindIndex(a => a.AnilistId == anilistId);
        if (idx >= 0) { grade[idx] = grade[idx] with { IsTracked = false }; }
        registrarLog($"[MOCK] Anime {anilistId} removido da Watchlist.");
    }

    public bool AtualizarPerfil(List<TrackedAnimeDto> watchlist, int anilistId, SearchProfile novoPerfil, Action<string> registrarLog)
    {
        var idx = watchlist.FindIndex(w => w.AnilistId == anilistId);
        if (idx < 0) { return false; }
        watchlist[idx] = watchlist[idx] with { Profile = novoPerfil, ModoDownloadLabel = FormatarModoLabel(novoPerfil) };
        registrarLog($"[MOCK] Perfil atualizado para obra {anilistId}.");
        return true;
    }

    public (int Removidos, long BytesLiberados, string Mensagem) LimparAssistidosObra(
        List<TrackedAnimeDto> watchlist, int anilistId, Action<string> registrarLog)
    {
        var idx = watchlist.FindIndex(w => w.AnilistId == anilistId);
        if (idx < 0 || watchlist[idx].WatchedDiskBytes <= 0) { return (0, 0L, "Nenhum vídeo assistido para remover."); }
        var liberados = watchlist[idx].WatchedDiskBytes;
        watchlist[idx] = watchlist[idx] with
        {
            DiskUsageBytes = Math.Max(0, watchlist[idx].DiskUsageBytes - liberados),
            WatchedDiskBytes = 0,
            Episodes = watchlist[idx].Episodes.Select(e => e.IsWatched ? e with { ProcessedFilePath = null } : e).ToArray(),
        };
        var msg = $"Limpeza mock: 1 vídeo(s) assistido(s) removido(s) ({Formatadores.FormatarTamanhoBytes(liberados)} liberados).";
        registrarLog($"[MOCK] {msg}");
        return (1, liberados, msg);
    }

    public ResultadoReconciliacaoBatch ReconciliarBatchMock(
        List<TrackedAnimeDto> watchlist, int anilistId, Action<string> registrarLog)
    {
        var obra = watchlist.FirstOrDefault(w => w.AnilistId == anilistId);
        if (obra is null) { return new ResultadoReconciliacaoBatch(anilistId, Mensagem: "Obra não encontrada."); }
        var msg = $"Batch mock reconciliado para '{obra.CanonicalTitle}': 1 TDL->PT, 0 corrigido(s).";
        registrarLog($"[RECONCILIACAO] {msg}");
        return new ResultadoReconciliacaoBatch(anilistId, ArquivosMapeados: obra.Episodes.Count, EpisodiosAtualizadosPt: 1, Mensagem: msg);
    }

    public void ForcarTraducaoMock(List<TrackedAnimeDto> watchlist, string episodeId, Action<string> registrarLog)
    {
        AtualizarEpisodio(watchlist, episodeId, ep => ep with
        {
            Status = ep.IsWatched ? EpisodeUiStatus.Assistido : EpisodeUiStatus.Pronto,
            FonteLegenda = "TDL",
            ErrorMessage = null
        });
        registrarLog($"[MOCK] Tradução forçada concluída para {episodeId}.");
    }

    public (bool Iniciado, string Mensagem) IniciarSubstituicaoPtMock(
        List<TrackedAnimeDto> watchlist, string episodeId, Action<string> registrarLog)
    {
        AtualizarEpisodio(watchlist, episodeId, ep => ep with { EmSubstituicao = true, ErrorMessage = null });
        var msg = $"Busca PT-BR mock iniciada para {episodeId}.";
        registrarLog($"[SUBSTITUICAO_PT] {msg}");
        return (true, msg);
    }

    public void CancelarSubstituicaoPtMock(List<TrackedAnimeDto> watchlist, string episodeId, Action<string> registrarLog)
    {
        AtualizarEpisodio(watchlist, episodeId, ep => ep with { EmSubstituicao = false });
        registrarLog($"[SUBSTITUICAO_PT] Substituição PT-BR cancelada para {episodeId}.");
    }

    public bool AtualizarEpisodio(
        List<TrackedAnimeDto> watchlist, string episodeId, Func<EpisodeViewDto, EpisodeViewDto> transformar)
    {
        for (var i = 0; i < watchlist.Count; i++)
        {
            var anime = watchlist[i];
            var eps = anime.Episodes.ToArray();
            var idx = Array.FindIndex(eps, e => string.Equals(e.EpisodeId, episodeId, StringComparison.Ordinal));
            if (idx >= 0)
            {
                eps[idx] = transformar(eps[idx]);
                watchlist[i] = anime with { Episodes = eps, WatchedCount = eps.Count(e => e.IsWatched) };
                return true;
            }
        }
        return false;
    }

    private static string FormatarModoLabel(SearchProfile p) => p.ModoDownload switch
    {
        ModoDownload.OnDemand => $"On-Demand (+{p.OnDemandJanela})",
        ModoDownload.Faixa => $"Faixa ({p.FaixaInicio}-{p.FaixaFim?.ToString() ?? "fim"})",
        _ => "Padrão",
    };
}
