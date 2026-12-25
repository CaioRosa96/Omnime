using Ace.Ports;
using Ace.Presentation;

namespace Ace.Presentation.Tests;

public sealed class EasterEggSearchDetectorTests
{
    [Theory]
    [InlineData("doom")]
    [InlineData("DOOM")]
    [InlineData("Doom")]
    [InlineData("  doom  ")]
    [InlineData("\tDoOm\r\n")]
    public void EhGatilhoDoom_DeveRetornarTrueParaTermoExatoIgnorandoCaixaEEspacos(string entrada)
    {
        Assert.True(EasterEggSearchDetector.EhGatilhoDoom(entrada));
    }

    [Theory]
    [InlineData(null)]
    [InlineData("")]
    [InlineData("   ")]
    [InlineData("Kingdom")]
    [InlineData("Doomsday")]
    [InlineData("MF DOOM")]
    [InlineData("doom 2")]
    [InlineData("doom eternal")]
    [InlineData("Bungou Stray Dogs")]
    [InlineData("dooms")]
    [InlineData("doo")]
    public void EhGatilhoDoom_NaoDeveDispararParaFalsosPositivosOuSubstrings(string? entrada)
    {
        Assert.False(EasterEggSearchDetector.EhGatilhoDoom(entrada));
    }

    [Fact]
    public void DescreverEstadoETextoBotao_RefletemEstadosOfflineSobDemandaEMock()
    {
        var ausente = new StatusDoomSidecar(false, false, "bin/doom", "", "");
        var pronto = new StatusDoomSidecar(true, true, "bin/doom", "bin/doom/chocolate-doom.exe", "bin/doom/freedoom1.wad");
        var apenasEngine = new StatusDoomSidecar(true, false, "bin/doom", "bin/doom/chocolate-doom.exe", "");

        Assert.Contains("32,4 MB", EasterEggSearchDetector.DescreverEstado(ausente, modoMock: false), StringComparison.Ordinal);
        Assert.Equal("Baixar e Jogar (~32 MB)", EasterEggSearchDetector.TextoBotaoPrincipal(ausente, modoMock: false, ocupado: false));

        Assert.Contains("100% offline", EasterEggSearchDetector.DescreverEstado(pronto, modoMock: false), StringComparison.Ordinal);
        Assert.Equal("Jogar Freedoom", EasterEggSearchDetector.TextoBotaoPrincipal(pronto, modoMock: false, ocupado: false));

        Assert.Contains("Freedoom", EasterEggSearchDetector.DescreverEstado(apenasEngine, modoMock: false), StringComparison.Ordinal);
        Assert.Equal("Simular Partida (Mock)", EasterEggSearchDetector.TextoBotaoPrincipal(ausente, modoMock: true, ocupado: false));
        Assert.Equal("Aguarde...", EasterEggSearchDetector.TextoBotaoPrincipal(pronto, modoMock: false, ocupado: true));
    }
}
