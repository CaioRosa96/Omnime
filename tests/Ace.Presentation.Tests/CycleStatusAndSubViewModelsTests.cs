using Ace.Presentation;
using Ace.Presentation.ViewModels;
using Xunit;

namespace Ace.Presentation.Tests;

public sealed class CycleStatusAndSubViewModelsTests
{
    private sealed class FakeGui : IInterfaceGraficaPort
    {
        public void Dispatch(Action callback) => callback();
        public void Schedule(int delayMs, Action callback) { }
        public void Run() { }
        public void Close() { }
    }

    [Theory]
    [InlineData(0, 0, "14:20", "Última verificação às 14:20 • Nenhuma novidade")]
    [InlineData(1, 0, "14:21", "Última verificação às 14:21 • 1 busca")]
    [InlineData(2, 1, "14:22", "Última verificação às 14:22 • 2 buscas, 1 episódio preparado")]
    [InlineData(0, 3, "14:23", "Última verificação às 14:23 • 3 episódios preparados")]
    public void CycleStatusFormatter_FormataSingularPluralENenhumaNovidade(
        int buscados,
        int processados,
        string hora,
        string esperado)
    {
        Assert.Equal(esperado, CycleStatusFormatter.FormatarStatusCiclo(buscados, processados, hora));
    }

    [Fact]
    public void RodapeConsoleViewModel_LimitaBufferEm400LinhasEAlternaConsole()
    {
        var rodape = new RodapeConsoleViewModel();
        for (var i = 1; i <= 420; i++)
        {
            rodape.RegistrarLinha($"linha-{i}");
        }

        Assert.Equal(400, rodape.Logs.Count);
        Assert.Equal("linha-21", rodape.Logs[0]);
        Assert.Equal("linha-420", rodape.Logs[^1]);
        Assert.Equal("linha-420", rodape.MensagemStatus);

        Assert.False(rodape.ConsoleExpandido);
        rodape.AlternarConsole();
        Assert.True(rodape.ConsoleExpandido);
    }

    [Fact]
    public async Task MainWindowViewModel_SincronizaSubViewModelsEAbrePasta()
    {
        var ctrl = new MockAppController();
        var vm = new MainWindowViewModel(ctrl, new FakeGui(), modoMock: true);

        await vm.InicializarAsync();
        vm.DiaSelecionado = SeasonGridState.DiaTodosIndex;
        Assert.Equal(vm.Grade.Filtrada.Count, vm.GradeFiltrada.Count);

        vm.AbaAtiva = WatchlistState.ModoEmAndamento;
        Assert.Equal(WatchlistState.ModoEmAndamento, vm.Watchlist.ModoAtivo);

        await vm.ExecutarCicloAsync();
        Assert.Contains("Nenhuma novidade", vm.Rodape.StatusCicloTexto);
        Assert.True(vm.AbrirPastaBiblioteca(21519));
    }
}
