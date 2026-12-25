using Ace.Domain;
using Ace.Ports;
using Ace.Presentation;
using Xunit;

namespace Ace.Presentation.Tests;

public sealed class WizardInicialPresenterTests
{
    [Fact]
    public void AplicarPerfilInicial_ComModoAvancadoExplicito_DeveConfigurarInstanciaUnicaEForcarNaoEncerrar()
    {
        var baseCfg = new ConfiguracaoSistema
        {
            QbModo = ModoQBittorrent.Gerenciado,
            QbUrl = "http://127.0.0.1:18080",
            QbEncerrarAoSair = true,
        };

        var padrao8080 = WizardInicialPresenter.AplicarPerfilInicial(
            baseCfg,
            WizardInicialPresenter.PerfilRecomendado,
            @"D:\Animes",
            modoQbExplicito: ModoQBittorrent.Avancado,
            qbUrlManual: "",
            qbUsuarioManual: "admin",
            qbSenhaManual: "segredo");

        Assert.Equal(ModoQBittorrent.Avancado, padrao8080.QbModo);
        Assert.False(padrao8080.QbEncerrarAoSair);
        Assert.Equal("http://127.0.0.1:8080", padrao8080.QbUrl);
        Assert.Equal("admin", padrao8080.QbUsername);
        Assert.Equal("segredo", padrao8080.QbPassword);
        Assert.True(padrao8080.AutoDeleteWatchedVideo);
        Assert.True(padrao8080.AutoTranslateSynopses);

        var urlCustom = WizardInicialPresenter.AplicarPerfilInicial(
            baseCfg,
            WizardInicialPresenter.PerfilCompacto,
            @"D:\Animes",
            modoQbExplicito: ModoQBittorrent.Avancado,
            qbUrlManual: "http://127.0.0.1:8090",
            qbUsuarioManual: "caio",
            qbSenhaManual: "123");

        Assert.Equal(ModoQBittorrent.Avancado, urlCustom.QbModo);
        Assert.False(urlCustom.QbEncerrarAoSair);
        Assert.Equal("http://127.0.0.1:8090", urlCustom.QbUrl);
        Assert.Equal("caio", urlCustom.QbUsername);
    }

    [Fact]
    public void AplicarPerfilInicial_ComModoGerenciadoExplicito_DeveRestaurarPorta18080EEncerrarAoSair()
    {
        var baseCfg = new ConfiguracaoSistema
        {
            QbModo = ModoQBittorrent.Avancado,
            QbUrl = "http://127.0.0.1:8080",
            QbEncerrarAoSair = false,
        };

        var gerenciado = WizardInicialPresenter.AplicarPerfilInicial(
            baseCfg,
            WizardInicialPresenter.PerfilPersonalizado,
            @"D:\Animes",
            @"D:\Temp",
            modoQbExplicito: ModoQBittorrent.Gerenciado);

        Assert.Equal(ModoQBittorrent.Gerenciado, gerenciado.QbModo);
        Assert.True(gerenciado.QbEncerrarAoSair);
        Assert.Equal("http://127.0.0.1:18080", gerenciado.QbUrl);
        Assert.Equal(@"D:\Temp", gerenciado.TempDownloadsDir);
    }

    [Fact]
    public void AplicarPerfilInicial_SemModoExplicito_DeveManterRetrocompatibilidade()
    {
        var baseCfg = new ConfiguracaoSistema
        {
            QbModo = ModoQBittorrent.Avancado,
            QbUrl = "http://127.0.0.1:8080",
            QbEncerrarAoSair = false,
        };

        var rec = WizardInicialPresenter.AplicarPerfilInicial(baseCfg, WizardInicialPresenter.PerfilRecomendado, @"D:\Animes");
        Assert.Equal(ModoQBittorrent.Gerenciado, rec.QbModo);
        Assert.True(rec.QbEncerrarAoSair);

        var comp = WizardInicialPresenter.AplicarPerfilInicial(baseCfg, WizardInicialPresenter.PerfilCompacto, @"D:\Animes");
        Assert.Equal(ModoQBittorrent.Gerenciado, comp.QbModo);
        Assert.True(comp.QbEncerrarAoSair);

        var pers = WizardInicialPresenter.AplicarPerfilInicial(baseCfg, WizardInicialPresenter.PerfilPersonalizado, @"D:\Animes", @"D:\Temp");
        Assert.Equal(ModoQBittorrent.Avancado, pers.QbModo);
        Assert.False(pers.QbEncerrarAoSair);
        Assert.Equal(@"D:\Temp", pers.TempDownloadsDir);
    }

    [Fact]
    public void ListarPerfisIniciais_NaoDeveAssumirZeroConfigFixoNaDescricao()
    {
        var perfis = WizardInicialPresenter.ListarPerfisIniciais();
        Assert.Equal(3, perfis.Count);
        Assert.All(perfis, p => Assert.DoesNotContain("Zero-Config", p.Descricao, StringComparison.OrdinalIgnoreCase));
    }
}
