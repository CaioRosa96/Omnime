using Ace.Presentation;
using Xunit;

namespace Ace.Presentation.Tests;

public sealed class MainWindowViewModelTests
{
    private sealed class FakeGuiPort : IInterfaceGraficaPort
    {
        public int DispatchChamadas { get; private set; }
        public void Dispatch(Action callback)
        {
            DispatchChamadas++;
            callback();
        }
        public void Schedule(int delayMs, Action callback) { }
        public void Run() { }
        public void Close() { }
    }

    [Fact]
    public async Task InicializarAsync_CarregaMockComTodosOsOitoEstadosEContadores()
    {
        var controller = new MockAppController();
        var vm = new MainWindowViewModel(controller, new FakeGuiPort(), modoMock: true);

        await vm.InicializarAsync();
        vm.DiaSelecionado = SeasonGridState.DiaTodosIndex;

        Assert.Equal(6, vm.GradeFiltrada.Count);
        Assert.Equal(3, vm.WatchlistFiltrada.Count);
        Assert.Equal(6, vm.Contadores.TotalGrade);
        Assert.Equal(3, vm.Contadores.TotalWatchlist);
        Assert.Equal(2, vm.Contadores.EmAndamento);
        Assert.Equal(3, vm.Contadores.Downloads);

        var estados = vm.WatchlistFiltrada.SelectMany(w => w.Episodes).Select(e => e.Status).ToHashSet();
        Assert.Equal(8, estados.Count);
    }

    [Fact]
    public async Task AcoesWatchlistETema_AtualizamEstadoEProjecoes()
    {
        var controller = new MockAppController();
        var vm = new MainWindowViewModel(controller, new FakeGuiPort(), modoMock: true);

        await vm.InicializarAsync();
        vm.DiaSelecionado = SeasonGridState.DiaTodosIndex;

        // Dandadan (172463) começa fora da watchlist no MockAppController
        await vm.AdicionarAnimeAsync(172463);
        Assert.Equal(4, vm.Contadores.TotalWatchlist);
        Assert.True(vm.GradeFiltrada.First(a => a.AnilistId == 172463).IsTracked);

        await vm.RemoverAnimeAsync(172463);
        Assert.Equal(3, vm.Contadores.TotalWatchlist);
        Assert.False(vm.GradeFiltrada.First(a => a.AnilistId == 172463).IsTracked);

        vm.AlterarTema("dos");
        Assert.Equal(ThemeTokens.TemaMsDos, vm.TemaAtual);
        Assert.Equal("Consolas", vm.PaletaAtual.FontePadrao);

        vm.AlternarScheduler();
        Assert.False(vm.StatusSistema.SchedulerAtivo);
    }

    [Fact]
    public async Task InicializarEExecutarCiclo_DespachamMutacoesDeEstadoViaInterfaceGraficaPort()
    {
        var controller = new MockAppController();
        var gui = new FakeGuiPort();
        var vm = new MainWindowViewModel(controller, gui, modoMock: true);

        await vm.InicializarAsync();
        var aposInit = gui.DispatchChamadas;
        Assert.True(aposInit >= 3);

        await vm.ExecutarCicloAsync();
        Assert.True(gui.DispatchChamadas >= aposInit + 3);
    }
}
