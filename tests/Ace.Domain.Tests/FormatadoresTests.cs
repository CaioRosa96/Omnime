using Ace.Domain;

namespace Ace.Domain.Tests;

public sealed class FormatadoresTests
{
    [Theory]
    [InlineData(101, 1.0, "101:ep01")]
    [InlineData(101, 12.0, "101:ep12")]
    [InlineData(202, 4.5, "202:ep4.5")]
    public void GerarEpisodeId_FormataInteirosEDecimaisComoPython(int anilistId, double ep, string esperado)
    {
        Assert.Equal(esperado, Formatadores.GerarEpisodeId(anilistId, ep));
    }

    [Fact]
    public void CalcularPlaybackRatioEAtingiuLimiarAssistido_Respeitam85PorCento()
    {
        Assert.Equal(0.0, Formatadores.CalcularPlaybackRatio(500, 0));
        Assert.Equal(0.5, Formatadores.CalcularPlaybackRatio(500, 1000), precision: 4);
        Assert.False(Formatadores.AtingiuLimiarAssistido(849, 1000));
        Assert.True(Formatadores.AtingiuLimiarAssistido(850, 1000));
    }

    [Fact]
    public void EpisodioLiberadoParaBusca_AplicaCarenciaDe30Minutos()
    {
        var airing = "2025-04-01T14:00:00+00:00";
        var aos29Min = new DateTimeOffset(2025, 4, 1, 14, 29, 59, TimeSpan.Zero);
        var aos30Min = new DateTimeOffset(2025, 4, 1, 14, 30, 0, TimeSpan.Zero);

        Assert.False(Formatadores.EpisodioLiberadoParaBusca(airing, aos29Min));
        Assert.True(Formatadores.EpisodioLiberadoParaBusca(airing, aos30Min));
        Assert.True(Formatadores.EpisodioLiberadoParaBusca((string?)null, aos29Min));
    }

    [Theory]
    [InlineData(512, "512 B")]
    [InlineData(1536, "1.50 KB")]
    [InlineData(1048576, "1.00 MB")]
    public void FormatarTamanhoBytes_FormataUnidadesLegiveis(long bytes, string esperado)
    {
        Assert.Equal(esperado, Formatadores.FormatarTamanhoBytes(bytes));
    }
}
