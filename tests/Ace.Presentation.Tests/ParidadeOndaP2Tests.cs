using Ace.Domain;
using Ace.Ports;
using Ace.Presentation;
using Xunit;

namespace Ace.Presentation.Tests;

public sealed class ParidadeOndaP2Tests
{
    [Fact]
    public void EpisodeCardPresenter_ExibePlaySomenteQuandoReproduzivelEAguardandoBloqueado()
    {
        var paleta = ThemeTokens.ObterPaleta("escuro");

        var pronto = new EpisodeViewDto("e1", 1, "Frieren", 1, EpisodeUiStatus.Pronto, 0.0, 0, 1_440_000, false, "Hoje", "TDL", ProcessedFilePath: @"C:\lib\ep1.mkv");
        var vPronto = EpisodeCardPresenter.Apresentar(pronto, paleta);
        Assert.True(vPronto.MostrarPlay);
        Assert.True(vPronto.PrimarioHabilitado);
        Assert.Equal("Assistir", vPronto.PrimarioTexto);
        Assert.Equal("TDL PT", vPronto.FonteLegendaTexto);

        var emAndamento = pronto with { Status = EpisodeUiStatus.EmAndamento, PlaybackPositionMs = 125_000, ProgressRatio = 0.25 };
        var vAndamento = EpisodeCardPresenter.Apresentar(emAndamento, paleta);
        Assert.Equal("Continuar (02:05)", vAndamento.PrimarioTexto);
        Assert.True(vAndamento.MostrarBarraProgresso);
        Assert.True(vAndamento.MostrarRecomecar);

        var aguardando = new EpisodeViewDto("e2", 1, "Frieren", 2, EpisodeUiStatus.Aguardando, 0, 0, 0, false, "Amanhã", "INDEFINIDA", LiberadoParaBusca: false);
        var vAguardando = EpisodeCardPresenter.Apresentar(aguardando, paleta);
        Assert.False(vAguardando.MostrarPlay);
        Assert.False(vAguardando.PrimarioHabilitado);
        Assert.Equal("Aguardando Exibição", vAguardando.PrimarioTexto);

        var baixandoBatch = new EpisodeViewDto("e3", 1, "Frieren", 3, EpisodeUiStatus.Baixando, 0, 0, 0, false, "Hoje", "INDEFINIDA", DownloadProgressPercent: 45, EmBatch: true);
        var vBaixando = EpisodeCardPresenter.Apresentar(baixandoBatch, paleta);
        Assert.True(vBaixando.MostrarBarraProgresso);
        Assert.Equal("Baixando pacote (Batch) 45%", vBaixando.ProgressoTexto);
    }

    [Fact]
    public void WatchlistResumoPresenter_OmiteQualquerECalculaResumo()
    {
        var perfilLivre = new SearchProfile(resolution: "1080p", codec: "Qualquer", modoDownload: ModoDownload.Padrao);
        Assert.Equal("1080p • Padrão", WatchlistResumoPresenter.FormatarChipsPerfil(perfilLivre, "Padrão"));

        var perfilBatch = new SearchProfile(resolution: "720p", codec: "H.265", modoDownload: ModoDownload.OnDemand, preferirBatch: true);
        Assert.Equal("720p • H.265 • On-Demand • Batch preferencial", WatchlistResumoPresenter.FormatarChipsPerfil(perfilBatch, "On-Demand"));

        var anime1 = new TrackedAnimeDto(1, "Alpha", perfilLivre, null, [], 1, 12, "Padrão", DiskUsageBytes: 2_048, IsCollapsed: true);
        var anime2 = new TrackedAnimeDto(2, "Beta", perfilLivre, null, [], 0, 12, "Padrão", IsCollapsed: true);
        Assert.True(WatchlistResumoPresenter.TodosRecolhidos([anime1, anime2]));
        Assert.Equal("Expandir todos", WatchlistResumoPresenter.TextoBotaoRecolherTodos([anime1, anime2]));
    }

    [Fact]
    public void QBittorrentPresenter_MapeiaTodosOsCodigosESidebar()
    {
        foreach (var codigo in Enum.GetValues<StatusConexaoDownloader>())
        {
            var diag = new DiagnosticoConexaoDownloader(codigo == StatusConexaoDownloader.Conectado, codigo, "teste", "v5.0", "http://127.0.0.1:18080");
            var vm = QBittorrentPresenter.ApresentarDiagnostico(diag);
            Assert.False(string.IsNullOrWhiteSpace(vm.TituloCurto));
            Assert.False(string.IsNullOrWhiteSpace(vm.DetalheAmigavel));
        }

        var cfg = new ConfiguracaoSistema { QbModo = ModoQBittorrent.Gerenciado, QbUrl = "http://127.0.0.1:18080" };
        var sb = QBittorrentPresenter.ApresentarStatusSidebar(new SystemStatusDto(false, true, true, true, false, 0, 0), cfg);
        Assert.Equal("Offline", sb.TituloCurto);
        Assert.Contains("Zero-Config", sb.DetalheAmigavel);
    }

    [Fact]
    public void AnimeCardPresenter_FormataHojeEncerradoESinopseCondicional()
    {
        var terca = new DateTimeOffset(2026, 12, 8, 12, 0, 0, TimeSpan.FromHours(-3)); // DayOfWeek.Tuesday => idx 1
        Assert.Equal("Hoje • 21:30", AnimeCardPresenter.FormatarChipExibicao(1, "21:30", terca));
        Assert.Equal("Qui • 22:00", AnimeCardPresenter.FormatarChipExibicao(3, "22:00", terca));
        Assert.Equal("Encerrado", AnimeCardPresenter.FormatarChipExibicao(-1, "--:--", terca));

        Assert.False(AnimeCardPresenter.ExibirBotaoSinopse("Sinopse curta.", null));
        Assert.True(AnimeCardPresenter.ExibirBotaoSinopse(new string('A', 130), null));
    }

    [Fact]
    public void ShortcutsCatalog_Tem13AtalhosSemConflitoEDetectaDuplicidades()
    {
        Assert.Equal(13, ShortcutsCatalog.Todos.Count);
        var padrao = ShortcutsCatalog.CriarMapaPadrao();
        Assert.Empty(ShortcutsCatalog.DetectarConflitos(padrao));

        var conflito = new Dictionary<string, string>(padrao)
        {
            [ShortcutsCatalog.Themes] = "ctrl+r",
        };
        var mapaConflitos = ShortcutsCatalog.DetectarConflitos(conflito);
        Assert.True(mapaConflitos.ContainsKey("Ctrl+R"));
        Assert.Equal(2, mapaConflitos["Ctrl+R"].Count);
    }

    [Fact]
    public void WatchlistState_SuportaEstadoVazioBuscaCompactacaoEOrdenacaoRecente()
    {
        var vazioBusca = WatchlistState.ObterEstadoVazio(WatchlistState.ModoTodos, temBusca: true, totalAnimes: 3);
        Assert.Equal("Nenhum resultado para a busca", vazioBusca.Titulo);
        Assert.False(vazioBusca.ExibirAcaoGrade);

        var eps = Enumerable.Range(1, 7)
            .Select(i => new EpisodeViewDto($"e{i}", 1, "Anime", i, i <= 2 ? EpisodeUiStatus.Assistido : EpisodeUiStatus.Aguardando, 0, 0, 0, i <= 2, $"0{i}/10", "INDEFINIDA"))
            .ToArray();
        var compacto = WatchlistState.CompactarEpisodios(eps, exibirAssistidos: true, WatchlistState.ModoTodos, expandido: false);
        Assert.True(compacto.EpisodiosVisiveis.Count < 7);

        var expandido = WatchlistState.CompactarEpisodios(eps, exibirAssistidos: true, WatchlistState.ModoTodos, expandido: true);
        Assert.Equal(7, expandido.EpisodiosVisiveis.Count);

        var a1 = new TrackedAnimeDto(1, "A", new SearchProfile(), null, [eps[6]], 0, 7, "Padrão");
        var a2 = new TrackedAnimeDto(2, "Z", new SearchProfile(), null, [eps[0] with { Status = EpisodeUiStatus.Baixando, IsWatched = false }], 0, 7, "Padrão");
        var ord = WatchlistSummaryCalculator.OrdenarAnimes([a1, a2], "recente");
        Assert.Equal(2, ord[0].AnilistId);
    }
}
