using Ace.Desktop.Views.Controls;

namespace Ace.Desktop.Tests;

public sealed class AceLogoFlameEngineTests
{
    [Fact]
    public void EmRepouso_NaoDeformaNenhumVerticeENaoMantemLoopAtivo()
    {
        var engine = new AceLogoFlameEngine();

        Assert.False(engine.Ativo);
        Assert.Equal(0.0, engine.Heat);
        Assert.Empty(engine.FagulhasVisiveis);

        foreach (var ponto in AceLogoGeometry.ChamaExternaBase)
        {
            Assert.Equal(ponto, engine.DeformarPonto(ponto, 1.0, 0.0));
        }

        Assert.False(engine.Avancar(0.016, ponteiroSobre: false));
    }

    [Fact]
    public void DuranteHover_AqueceChamaOndulaPontasEMantemBaseAncorada()
    {
        var engine = new AceLogoFlameEngine();

        for (var i = 0; i < 30; i++)
        {
            Assert.True(engine.Avancar(1.0 / 60.0, ponteiroSobre: true));
        }

        Assert.Equal(1.0, engine.Heat, precision: 3);
        Assert.True(engine.Ativo);
        Assert.InRange(engine.PulsoBrilho, 0.0, 1.0);
        Assert.NotEmpty(engine.FagulhasVisiveis);

        // Ponta superior deve deformar de forma perceptivel e respeitar o teto do squircle
        var pontaBase = new Ponto2D(231, 77);
        var pontaAnimada = engine.DeformarPonto(pontaBase, 1.0, 0.0);
        Assert.NotEqual(pontaBase, pontaAnimada);
        Assert.True(pontaAnimada.Y >= AceLogoFlameEngine.TetoSegurancaY);

        // Vertices na base (Y >= AncoraBaseY) devem permanecer rigorosamente ancorados
        var baseChama = new Ponto2D(256, 435);
        Assert.Equal(baseChama, engine.DeformarPonto(baseChama, 1.0, 0.0));
    }

    [Fact]
    public void AoSairDoHover_ResfriaSuavementeEDesligaLoopAutomaticamente()
    {
        var engine = new AceLogoFlameEngine();
        for (var i = 0; i < 40; i++)
        {
            engine.Avancar(1.0 / 60.0, ponteiroSobre: true);
        }

        Assert.True(engine.Heat > 0.9);

        var aindaAtivo = true;
        for (var i = 0; i < 180; i++)
        {
            aindaAtivo = engine.Avancar(1.0 / 60.0, ponteiroSobre: false);
            if (!aindaAtivo)
            {
                break;
            }
        }

        Assert.False(aindaAtivo);
        Assert.False(engine.Ativo);
        Assert.Equal(0.0, engine.Heat);
        Assert.Empty(engine.FagulhasVisiveis);
    }

    [Fact]
    public void Resetar_RetornaImediatamenteParaEstadoDeRepouso()
    {
        var engine = new AceLogoFlameEngine();
        for (var i = 0; i < 30; i++)
        {
            engine.Avancar(1.0 / 60.0, ponteiroSobre: true);
        }

        engine.Resetar();

        Assert.False(engine.Ativo);
        Assert.Equal(0.0, engine.Heat);
        Assert.Equal(0.0, engine.PulsoBrilho);
        Assert.Empty(engine.FagulhasVisiveis);
    }
}
