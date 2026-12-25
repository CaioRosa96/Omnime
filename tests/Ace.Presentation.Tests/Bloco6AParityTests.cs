using Ace.Domain;
using Ace.Presentation;
using Xunit;

namespace Ace.Presentation.Tests;

public sealed class Bloco6AParityTests
{
    private sealed class FakeGui : IInterfaceGraficaPort
    {
        public void Dispatch(Action callback) => callback();
        public void Schedule(int delayMs, Action callback) { }
        public void Run() { }
        public void Close() { }
    }

    [Fact]
    public void ProfileOptions_NormalizaTrimestresPtBrAnosECsv()
    {
        Assert.Equal("WINTER", ProfileOptions.NormalizarEstacao("Jan–Mar"));
        Assert.Equal("SPRING", ProfileOptions.NormalizarEstacao("Abr-Jun"));
        Assert.Equal("SUMMER", ProfileOptions.NormalizarEstacao("Jul–Set"));
        Assert.Equal("FALL", ProfileOptions.NormalizarEstacao("Out-Dez"));

        var anos = ProfileOptions.ObterAnosTemporada(2026);
        Assert.Equal(2027, anos[0]);
        Assert.Equal(1970, anos[^1]);

        Assert.Equal(["SubsPlease", "Erai-raws"], ProfileOptions.ParseListaCsv(" SubsPlease , , Erai-raws "));
        Assert.Equal(5, ProfileOptions.ParseInteiroOpcional("5", 1));
        Assert.Equal(1, ProfileOptions.ParseInteiroOpcional("0", 1));
        Assert.Null(ProfileOptions.ParseInteiroOpcional(""));
    }

    [Fact]
    public void GradeSemanalViewModel_PaginaEmBlocosDe24ECarregaMais()
    {
        var ctrl = new MockAppController();
        var vm = new MainWindowViewModel(ctrl, new FakeGui(), modoMock: true);

        var cards = Enumerable.Range(1, 30)
            .Select(i => new AnimeSeasonCardDto(1000 + i, $"Anime {i:D2}", "Studio", 12, "Sinopse", null, null, 1, "20:00", 4, false, false, 100 - i))
            .ToArray();

        vm.Grade.DefinirDadosBrutos(cards);
        vm.DiaSelecionado = SeasonGridState.DiaTodosIndex;

        Assert.Equal(24, vm.GradeFiltrada.Count);
        Assert.Equal(30, vm.Grade.TotalFiltrados);
        Assert.True(vm.Grade.TemMaisParaCarregar);
        Assert.Contains("6 restantes", vm.Grade.BotaoCarregarMaisTexto);

        vm.Grade.CarregarMais();
        Assert.Equal(30, vm.GradeFiltrada.Count);
        Assert.False(vm.Grade.TemMaisParaCarregar);
    }

    [Fact]
    public async Task MainWindowViewModel_ExpandeETraduzSinopseSobDemanda()
    {
        var ctrl = new MockAppController();
        var vm = new MainWindowViewModel(ctrl, new FakeGui(), modoMock: true);

        await vm.InicializarAsync();
        vm.DiaSelecionado = SeasonGridState.DiaTodosIndex;

        var antes = vm.Grade.ObterCardPorId(21519)!;
        Assert.False(antes.SynopsisExpanded);
        Assert.Null(antes.TranslatedSynopsis);

        await vm.ExpandirOuTraduzirSinopseAsync(21519);

        var depois = vm.Grade.ObterCardPorId(21519)!;
        Assert.True(depois.SynopsisExpanded);
        Assert.NotNull(depois.TranslatedSynopsis);
        Assert.StartsWith("[PT-BR]", depois.TranslatedSynopsis, StringComparison.Ordinal);
        Assert.Equal(30, depois.MaxLinhasSinopse);
    }

    [Fact]
    public async Task MainWindowViewModel_BuscaGlobalPerfilRecolhimentoELimpezaAssistidos()
    {
        var ctrl = new MockAppController();
        var vm = new MainWindowViewModel(ctrl, new FakeGui(), modoMock: true);
        await vm.InicializarAsync();

        var busca = await vm.BuscarAnimesGlobalAsync("Steins");
        Assert.Single(busca);
        Assert.Equal(9253, busca[0].AnilistId);

        vm.SalvarPerfilAnime(21519, new SearchProfile
        {
            Resolution = "2160p",
            ModoDownload = ModoDownload.OnDemand,
            OnDemandJanela = 4,
            PreferirBatch = true,
        });
        var frieren = vm.WatchlistFiltrada.First(a => a.AnilistId == 21519);
        Assert.Equal("2160p", frieren.Profile.Resolution);
        Assert.Equal("On-Demand (+4)", frieren.ModoDownloadLabel);

        vm.AlternarRecolhimentoAnime(21519);
        Assert.True(vm.WatchlistFiltrada.First(a => a.AnilistId == 21519).IsCollapsed);

        Assert.True(vm.Watchlist.ResumoGlobal.TotalBytesBiblioteca > 0);
        Assert.True(vm.Watchlist.ResumoGlobal.BytesLiberaveisAssistidos > 0);

        await vm.LimparAssistidosObraAsync(21519);
        Assert.Equal(0, vm.Watchlist.ResumoGlobal.BytesLiberaveisAssistidos);
    }
}
