using Ace.Domain;
using Ace.Presentation;
using Ace.Presentation.ViewModels;
using Xunit;

namespace Ace.Presentation.Tests;

public sealed class Bloco6BConfigAndStorageVmTests
{
    private sealed class FakeGui : IInterfaceGraficaPort
    {
        public void Dispatch(Action callback) => callback();
        public void Schedule(int delayMs, Action callback) { }
        public void Run() { }
        public void Close() { }
    }

    [Fact]
    public void ShortcutsCatalog_DeveNormalizarEPreservarCustomizacoes()
    {
        var padrao = ShortcutsCatalog.CriarMapaPadrao();
        Assert.Equal("Ctrl+R", padrao[ShortcutsCatalog.Sync]);
        Assert.Equal("Ctrl+,", padrao[ShortcutsCatalog.Settings]);

        var custom = ShortcutsCatalog.Normalizar(new Dictionary<string, string>
        {
            [ShortcutsCatalog.Sync] = "F5",
            ["desconhecido"] = "Ctrl+X"
        });

        Assert.Equal("F5", custom[ShortcutsCatalog.Sync]);
        Assert.Equal("Ctrl+,", custom[ShortcutsCatalog.Settings]);
        Assert.False(custom.ContainsKey("desconhecido"));
    }

    [Fact]
    public void ConfiguracoesViewModel_DeveEditarDraftAtalhosDevModeESalvarNoControlador()
    {
        var ctrl = new MockAppController();
        var mainVm = new MainWindowViewModel(ctrl, new FakeGui(), modoMock: true);
        var cfgVm = new ConfiguracoesViewModel(ctrl);

        cfgVm.AtualizarDraft(c => c with { DevMode = false, AutoTranslateSynopses = true, Tema = ThemeTokens.TemaAltoContraste });
        cfgVm.DefinirAtalho(ShortcutsCatalog.Sync, "F5");
        cfgVm.Salvar();
        mainVm.RecarregarSnapshot();

        Assert.False(mainVm.DevMode);
        Assert.True(ctrl.ObterConfiguracaoAtual().AutoTranslateSynopses);
        Assert.Equal(ThemeTokens.TemaAltoContraste, ctrl.ObterConfiguracaoAtual().Tema);
        Assert.Equal("F5", ctrl.ObterConfiguracaoAtual().Shortcuts[ShortcutsCatalog.Sync]);
    }

    [Fact]
    public async Task ConfiguracoesViewModel_DeveTestarConexaoQbEDetectarFerramentas4De4()
    {
        var ctrl = new MockAppController();
        var cfgVm = new ConfiguracoesViewModel(ctrl);

        var diag = await cfgVm.TestarConexaoQbAsync();
        var diagTrans = await cfgVm.TestarConexaoQbAsync(cfgVm.Draft with { QbUrl = "http://127.0.0.1:19999" });
        await cfgVm.VerificarAtualizacoesAsync();

        Assert.True(diag.Ok);
        Assert.True(diagTrans.Ok);
        Assert.Equal("http://127.0.0.1:19999", diagTrans.UrlTestada);
        Assert.Equal("http://127.0.0.1:18080", ctrl.ObterConfiguracaoAtual().QbUrl);
        Assert.Equal(4, cfgVm.Ferramentas.TotalProntas);
        Assert.NotNull(cfgVm.VerificacaoAce);
        Assert.NotNull(cfgVm.VerificacaoTradutor);
    }

    [Fact]
    public async Task ArmazenamentoViewModel_DeveInspecionarLimparSobrasEMigrarBiblioteca()
    {
        var ctrl = new MockAppController();
        var stVm = new ArmazenamentoViewModel(ctrl);

        await stVm.AtualizarDiagnosticoAsync();
        Assert.True(stVm.Diagnostico.QtdSobras > 0);

        var limpeza = await stVm.LimparSobrasAsync();
        Assert.True(limpeza.ArquivosRemovidos > 0);
        Assert.Equal(0, stVm.Diagnostico.QtdSobras);

        var av = stVm.AvaliarMigracao(@"D:\Animes\AceBiblioteca");
        Assert.True(av.Success);
        Assert.True(av.HasEnoughSpace);

        var migracao = await stVm.ExecutarMigracaoAsync();
        Assert.True(migracao.Success);
        Assert.Equal(@"D:\Animes\AceBiblioteca", ctrl.ObterConfiguracaoAtual().LibraryDir);
    }
}
