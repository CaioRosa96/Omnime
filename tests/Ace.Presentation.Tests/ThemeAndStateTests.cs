using Ace.Domain;
using Ace.Presentation;
using Xunit;

namespace Ace.Presentation.Tests;

public sealed class ThemeAndStateTests
{
    [Fact]
    public void ThemeTokens_ResolveQuatroTemasEAliasesLegados()
    {
        Assert.Equal(4, ThemeTokens.ObterOpcoesTemas().Count);
        Assert.Equal(ThemeTokens.TemaEscuro, ThemeTokens.ResolverChaveTema("slate"));
        Assert.Equal(ThemeTokens.TemaClaro, ThemeTokens.ResolverChaveTema("clean"));
        Assert.Equal(ThemeTokens.TemaAltoContraste, ThemeTokens.ResolverChaveTema("high_contrast"));
        Assert.Equal(ThemeTokens.TemaMsDos, ThemeTokens.ResolverChaveTema("dos"));
        Assert.Equal(ThemeTokens.TemaEscuro, ThemeTokens.ResolverChaveTema("desconhecido"));

        var paletaDos = ThemeTokens.ObterPaleta("ms_dos");
        Assert.Equal("Consolas", paletaDos.FontePadrao);
        Assert.Equal(0, paletaDos.RaioCard);

        var badgePronto = ThemeTokens.ObterBadgeStatus(EpisodeUiStatus.Pronto, paletaDos);
        Assert.Equal("Pronto", badgePronto.Rotulo);
    }

    [Fact]
    public void SeasonGridState_FiltraOrdenaEEscolheDiaInicial()
    {
        IReadOnlyList<AnimeSeasonCardDto> animes =
        [
            new(1, "Beta", "Studio B", 12, "", null, null, 2, "20:00", 1, false, false, 500),
            new(2, "Alpha", "Studio A", 24, "", null, null, 5, "18:00", 1, true, false, 900),
            new(3, "Gamma", "Studio C", 12, "", null, null, 1, "22:00", 4, false, false, 100),
        ];

        Assert.Equal(1, SeasonGridState.EscolherDiaInicial(animes, 1));
        Assert.Equal(SeasonGridState.DiaTodosIndex, SeasonGridState.EscolherDiaInicial(animes, 2));

        var diaUmSemWatchlist = SeasonGridState.FiltrarEOrdenar(animes, 1, "", ocultarNaWatchlist: true, "popularidade");
        Assert.Single(diaUmSemWatchlist);
        Assert.Equal("Beta", diaUmSemWatchlist[0].Title);

        var alfabeticaTodos = SeasonGridState.FiltrarEOrdenar(animes, SeasonGridState.DiaTodosIndex, "", false, "alfabetica");
        Assert.Equal("Alpha", alfabeticaTodos[0].Title);
        Assert.Equal("Beta", alfabeticaTodos[1].Title);
        Assert.Equal("Gamma", alfabeticaTodos[2].Title);
    }

    [Fact]
    public void WatchlistState_CompactaAssistidosEFiltraModos()
    {
        var epAssistido = new EpisodeViewDto("e1", 1, "Frieren", 1, EpisodeUiStatus.Assistido, 1.0, 1000, 1000, true, "01/10", "PT_BR_NATIVA");
        var epPronto = new EpisodeViewDto("e2", 1, "Frieren", 2, EpisodeUiStatus.Pronto, 0.0, 0, 1000, false, "08/10", "TDL_TRADUZIDA");
        var epBaixando = new EpisodeViewDto("e3", 1, "Frieren", 3, EpisodeUiStatus.Baixando, 0.0, 0, 0, false, "15/10", "INDEFINIDA", DownloadProgressPercent: 50);

        var blocoOculto = WatchlistState.CompactarEpisodios([epAssistido, epPronto, epBaixando], exibirAssistidos: false);
        Assert.Equal(2, blocoOculto.EpisodiosVisiveis.Count);
        Assert.Equal(1, blocoOculto.QuantidadeAssistidosOcultos);
        Assert.True(blocoOculto.TemAssistidos);

        var blocoProntos = WatchlistState.CompactarEpisodios([epAssistido, epPronto, epBaixando], exibirAssistidos: false, WatchlistState.ModoEmAndamento);
        Assert.Single(blocoProntos.EpisodiosVisiveis);
        Assert.Equal("e2", blocoProntos.EpisodiosVisiveis[0].EpisodeId);

        var blocoDownloads = WatchlistState.CompactarEpisodios([epAssistido, epPronto, epBaixando], exibirAssistidos: false, WatchlistState.ModoDownloads);
        Assert.Single(blocoDownloads.EpisodiosVisiveis);
        Assert.Equal("e3", blocoDownloads.EpisodiosVisiveis[0].EpisodeId);
    }

    [Fact]
    public void PresentationMappers_MapeiaTodosOsOitoEstadosEDto()
    {
        foreach (var status in Enum.GetValues<EpisodeStatus>())
        {
            var ui = PresentationMappers.ConverterStatusDominioParaUi(status);
            Assert.True(Enum.IsDefined(ui));
        }
    }

    [Fact]
    public void SeasonGridState_BuscaIgnoraDiaSelecionadoETemporadaPassadaUsaTodos()
    {
        IReadOnlyList<AnimeSeasonCardDto> animes =
        [
            new(1, "Frieren", "Madhouse", 28, "", null, null, null, "23:00", 4, false, false, 999, SubtitleRomaji: "Sousou no Frieren"),
            new(2, "Encerrado", "Trigger", 12, "", null, null, null, "--:--", -1, false, false, 100),
        ];

        var buscaComDiaDiferente = SeasonGridState.FiltrarEOrdenar(animes, diaIndex: 0, busca: "Sousou", ocultarNaWatchlist: false, "popularidade");
        Assert.Single(buscaComDiaDiferente);
        Assert.Equal("Frieren", buscaComDiaDiferente[0].Title);

        Assert.Equal(SeasonGridState.DiaTodosIndex, SeasonGridState.EscolherDiaInicial(animes, 4, "FALL", 2023));
        Assert.False(ProfileOptions.TemporadaEhAtual("FALL", 2023));
    }

    [Fact]
    public void ThemeTokens_BadgesDistintosPorEstadoEGeometriaResponsiva()
    {
        foreach (var (chave, _) in ThemeTokens.ObterOpcoesTemas())
        {
            var paleta = ThemeTokens.ObterPaleta(chave);
            Assert.False(string.IsNullOrWhiteSpace(paleta.Descricao));
            var bPronto = ThemeTokens.ObterBadgeStatus(EpisodeUiStatus.Pronto, paleta);
            var bErro = ThemeTokens.ObterBadgeStatus(EpisodeUiStatus.Erro, paleta);
            var bBaixando = ThemeTokens.ObterBadgeStatus(EpisodeUiStatus.Baixando, paleta);
            Assert.NotEqual(bPronto.FundoHex, bErro.FundoHex);
            Assert.NotEqual(bPronto.FundoHex, bBaixando.FundoHex);
        }

        var geoNotebook = GeometriaHelper.CalcularGeometriaJanelaPrincipal(1366, 768, 1.0);
        Assert.InRange(geoNotebook.Largura, 920, 1260);
        Assert.InRange(geoNotebook.Altura, 540, 672);
    }
}
