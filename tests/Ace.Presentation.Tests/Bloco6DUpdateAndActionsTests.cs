using Ace.Domain;
using Ace.Ports;
using Ace.Presentation;
using Xunit;

namespace Ace.Presentation.Tests;

public sealed class Bloco6DUpdateAndActionsTests
{
    private sealed class FakeGui : IInterfaceGraficaPort
    {
        public void Dispatch(Action callback) => callback();
        public void Schedule(int delayMs, Action callback) { }
        public void Run() { }
        public void Close() { }
    }

    [Fact]
    public void UpdatePresenter_DeveRespeitarVersaoIgnoradaEMostrarAcaoCorretaPorModo()
    {
        var infoCompilado = new ResultadoVerificacaoAtualizacao(
            "ace", "2.0.0-rc.1", "2.1.0", Disponivel: true, PodeAutoAtualizar: true,
            UrlRelease: "https://github.com/CaioRosa96/Omnime/releases/tag/v2.1.0", ModoExecucao: "compiled");

        var vmAuto = UpdatePresenter.ApresentarBanner(infoCompilado, versaoIgnorada: "2.0.0");
        Assert.True(vmAuto.Visivel);
        Assert.True(vmAuto.PodeAutoAtualizar);
        Assert.Equal("Atualizar e Reiniciar", vmAuto.RotuloAcao);
        Assert.Contains("v2.1.0", vmAuto.Titulo);

        var vmIgnorado = UpdatePresenter.ApresentarBanner(infoCompilado, versaoIgnorada: "v2.1.0");
        Assert.False(vmIgnorado.Visivel);

        var infoSource = infoCompilado with { PodeAutoAtualizar = false, ModoExecucao = "source" };
        var vmSource = UpdatePresenter.ApresentarBanner(infoSource);
        Assert.True(vmSource.Visivel);
        Assert.False(vmSource.PodeAutoAtualizar);
        Assert.Equal("Ver no GitHub", vmSource.RotuloAcao);
    }

    [Fact]
    public async Task MockWatchlistActions_ReconciliarBatchForcarTraducaoESubstituirPt_DevemFuncionar()
    {
        var ctrl = new MockAppController();
        var vm = new MainWindowViewModel(ctrl, new FakeGui(), modoMock: true);
        await vm.InicializarAsync();

        var epTdl = vm.WatchlistFiltrada.SelectMany(w => w.Episodes).First(e => e.EpisodeId == "ep-21519-3");
        Assert.True(epTdl.PodeBuscarSubstituicaoPt);
        Assert.Equal("Buscar PT-BR", epTdl.BotaoSubstituicaoPtTexto);

        await vm.AlternarSubstituicaoPtAsync(epTdl);
        var epEmSub = vm.WatchlistFiltrada.SelectMany(w => w.Episodes).First(e => e.EpisodeId == "ep-21519-3");
        Assert.True(epEmSub.EmSubstituicao);
        Assert.Equal("Cancelar PT-BR", epEmSub.BotaoSubstituicaoPtTexto);

        await vm.AlternarSubstituicaoPtAsync(epEmSub);
        var epCancelado = vm.WatchlistFiltrada.SelectMany(w => w.Episodes).First(e => e.EpisodeId == "ep-21519-3");
        Assert.False(epCancelado.EmSubstituicao);

        await vm.ForcarTraducaoEpisodioAsync("ep-182587-6");
        var epRetrad = vm.WatchlistFiltrada.SelectMany(w => w.Episodes).First(e => e.EpisodeId == "ep-182587-6");
        Assert.Equal(EpisodeUiStatus.Pronto, epRetrad.Status);
        Assert.Equal("TDL", epRetrad.FonteLegenda);

        await vm.ReconciliarBatchObraAsync(21519);
        Assert.Contains("Batch mock reconciliado", vm.MensagemStatus);

        vm.IgnorarVersaoAtualizacao("2.9.9");
        Assert.Equal("2.9.9", ctrl.ObterConfiguracaoAtual().VersaoAtualizacaoIgnorada);
    }
}
