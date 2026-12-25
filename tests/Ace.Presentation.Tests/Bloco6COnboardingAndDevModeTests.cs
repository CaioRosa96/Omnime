using Ace.Domain;
using Ace.Ports;
using Ace.Presentation;
using Ace.Presentation.ViewModels;
using Xunit;

namespace Ace.Presentation.Tests;

public sealed class Bloco6COnboardingAndDevModeTests
{
    private sealed class FakeGui : IInterfaceGraficaPort
    {
        public void Dispatch(Action callback) => callback();
        public void Schedule(int delayMs, Action callback) { }
        public void Run() { }
        public void Close() { }
    }

    [Fact]
    public void OnboardingEWizardPresenters_DevemBloquearAte4De4EAplicarPerfisIniciais()
    {
        var incompleto = new SystemStatusDto(true, false, true, true, false, 0, 0);
        var completo = new SystemStatusDto(true, true, true, true, true, 0, 0);

        var banner = OnboardingPresenter.ApresentarBanner(incompleto, dispensado: false);
        Assert.True(banner.Visivel);
        Assert.Equal(3, banner.ProntosCount);
        Assert.Equal(4, banner.TotalCount);
        Assert.Contains("TradutorLegendas", OnboardingPresenter.FormatarAlertaRodape(incompleto)!);

        Assert.False(OnboardingPresenter.ApresentarBanner(incompleto, dispensado: true).Visivel);
        Assert.False(OnboardingPresenter.ApresentarBanner(completo, dispensado: false).Visivel);
        Assert.Null(OnboardingPresenter.FormatarAlertaRodape(completo));

        var wizInc = WizardInicialPresenter.AvaliarWizard(incompleto);
        Assert.True(wizInc.Bloqueado);
        Assert.True(WizardInicialPresenter.DeveExibirWizardBloqueante(incompleto, new ConfiguracaoSistema(), modoMock: false));
        Assert.False(WizardInicialPresenter.DeveExibirWizardBloqueante(incompleto, new ConfiguracaoSistema { OnboardingDispensado = true }, modoMock: false));
        Assert.False(WizardInicialPresenter.DeveExibirWizardBloqueante(completo, new ConfiguracaoSistema(), modoMock: false));

        Assert.Equal(3, WizardInicialPresenter.ListarPerfisIniciais().Count);
        var cfg = WizardInicialPresenter.AplicarPerfilInicial(new ConfiguracaoSistema(), WizardInicialPresenter.PerfilPersonalizado, @"D:\Bib", @"D:\Temp");
        Assert.Equal(@"D:\Bib", cfg.LibraryDir);
        Assert.Equal(@"D:\Temp", cfg.TempDownloadsDir);
    }

    [Fact]
    public void DiagnosticFormatter_DeveSanitizarSenhasTokensEChavesDeApi()
    {
        var dto = new DiagnosticoAmbienteDto(
            "v2.0.0-rc.1", ".NET 10", "Windows", true,
            new SystemStatusDto(true, true, true, true, true, 1, 0, DevMode: true),
            2, 10, new Dictionary<string, int> { ["PRONTO"] = 2 }, true, 4096, 3, 2048,
            new Dictionary<string, string>
            {
                ["Biblioteca"] = @"D:\Animes",
                ["QbUrl"] = "http://admin:segredoSuper123@127.0.0.1:18080",
                ["QbPassword"] = "senhaUltraSecreta",
                ["AnimescheduleToken"] = "tok_9999"
            });

        var relatorio = DiagnosticFormatter.FormatarRelatorio(dto);
        Assert.DoesNotContain("segredoSuper123", relatorio);
        Assert.DoesNotContain("senhaUltraSecreta", relatorio);
        Assert.DoesNotContain("tok_9999", relatorio);
        Assert.DoesNotContain("QbPassword", relatorio);
        Assert.Contains("http://***:***@127.0.0.1:18080", relatorio);
        Assert.Contains(@"D:\Animes", relatorio);
    }

    [Fact]
    public async Task DevMode_DeveOcultarLogsInfoDebugMetadadosEAcoesTecnicasAoVivo()
    {
        var ctrl = new MockAppController();
        var vm = new MainWindowViewModel(ctrl, new FakeGui(), modoMock: true);
        await vm.InicializarAsync();

        Assert.True(vm.DevMode);
        await ctrl.ResetarErroEpisodioAsync("ep-182587-6");
        vm.Rodape.AlternarConsole();
        Assert.True(vm.Rodape.ConsoleExpandido);
        Assert.Contains(vm.Rodape.LogsVisiveis, l => l.Contains("[DEV]"));

        var epFuturoDev = vm.WatchlistFiltrada.SelectMany(w => w.Episodes).First(e => e.EpisodeId == "ep-21519-4");
        Assert.True(epFuturoDev.PodeBuscarManual);
        Assert.Equal("Forçar Busca (Dev)", epFuturoDev.BotaoBuscarTexto);

        vm.AbaAtiva = "sistema";
        var cfgVm = new ConfiguracoesViewModel(ctrl);
        cfgVm.AtualizarDraft(c => c with { DevMode = false });
        cfgVm.Salvar();
        vm.RecarregarSnapshot();

        Assert.False(vm.DevMode);
        Assert.Equal("grade", vm.AbaAtiva);
        Assert.False(vm.Rodape.ConsoleExpandido);
        Assert.DoesNotContain(vm.Rodape.LogsVisiveis, l => l.Contains("[DEV]") || l.Contains("[INFO]"));
        Assert.Contains(vm.Rodape.LogsVisiveis, l => l.Contains("[MOCK]"));

        var epFuturoProd = vm.WatchlistFiltrada.SelectMany(w => w.Episodes).First(e => e.EpisodeId == "ep-21519-4");
        Assert.False(epFuturoProd.PodeBuscarManual);
        Assert.Equal("Aguardando Exibição", epFuturoProd.BotaoBuscarTexto);
        Assert.All(vm.GradeFiltrada, c => Assert.False(c.ShowDevMetadata));
    }

    [Fact]
    public async Task MockSelecaoManualEDiagnosticoDev_DevemFuncionarPontaAPonta()
    {
        var ctrl = new MockAppController();
        var vm = new MainWindowViewModel(ctrl, new FakeGui(), modoMock: true);
        await vm.InicializarAsync();

        var cands = await ctrl.ListarCandidatosEpisodioAsync("ep-182587-6");
        Assert.True(cands.Count >= 2);
        Assert.True(cands[0].Recomendado);

        await ctrl.EnfileirarReleaseManualAsync("ep-182587-6", cands[0].Candidato);
        var epAtualizado = vm.WatchlistFiltrada.SelectMany(w => w.Episodes).First(e => e.EpisodeId == "ep-182587-6");
        Assert.Equal(EpisodeUiStatus.Baixando, epAtualizado.Status);

        var perfilCustom = new SearchProfile { ModoDownload = ModoDownload.Faixa, FaixaInicio = 2, FaixaFim = 6 };
        await vm.AdicionarAnimeComPerfilAsync(172463, perfilCustom);
        Assert.Contains(ctrl.ListarWatchlistSnapshot(), w => w.AnilistId == 172463 && w.ModoDownloadLabel.Contains("2-6"));

        var (prepOk, _) = await ctrl.PrepararTudoAutomaticamenteAsync();
        Assert.True(prepOk);
        var limpeza = ctrl.LimparCachesTemporadaESinopses();
        Assert.True(limpeza.ArquivosTemporadaRemovidos > 0);
    }
}
