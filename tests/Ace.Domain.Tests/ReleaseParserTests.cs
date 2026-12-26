using Ace.Domain;

namespace Ace.Domain.Tests;

public sealed class ReleaseParserTests
{
    [Fact]
    public void ParseRelease_IgnoraNumerosTecnicosComoDdp20EH264()
    {
        var raw = "[SubsPlease] Dungeon Meshi - 07 (1080p) [DDP 2.0 H.264 10bit 2024] [ABCD1234].mkv";
        var cand = ReleaseParser.ParseRelease(raw);

        Assert.NotNull(cand);
        Assert.False(cand!.IsBatch);
        Assert.Equal(7.0, cand.EpisodeNumber);
        Assert.Equal("SubsPlease", cand.Group);
        Assert.Equal("1080p", cand.Resolution);
        Assert.Equal("x264", cand.Codec);
    }

    [Theory]
    [InlineData("[Erai-raws] Sousou no Frieren - 01-28 (1080p) [Batch]", 1.0, 28.0)]
    [InlineData("[SubsPlease] Jujutsu Kaisen S02E01-E23 (1080p) [HEVC]", 1.0, 23.0)]
    public void ParseRelease_DetectaBatchENaoCasaComoEpisodioUnico(string raw, double iniEsperado, double fimEsperado)
    {
        Assert.Null(ReleaseParser.ExtrairNumeroEpisodio(raw));

        var cand = ReleaseParser.ParseRelease(raw);
        Assert.NotNull(cand);
        Assert.True(cand!.IsBatch);
        Assert.Equal(iniEsperado, cand.EpisodeStart);
        Assert.Equal(fimEsperado, cand.EpisodeEnd);
    }

    [Fact]
    public void CorrespondeAoAnime_ValidaTemporadaEstritamenteEMultiTemporada()
    {
        Assert.False(ReleaseParser.CorrespondeAoAnime(
            "Oshi no Ko",
            "Oshi no Ko",
            rawTitle: "[SubsPlease] Oshi no Ko S02E03 (1080p)"));

        Assert.True(ReleaseParser.CorrespondeAoAnime(
            "Oshi no Ko",
            "Oshi no Ko 2nd Season",
            rawTitle: "[SubsPlease] Oshi no Ko S02E03 (1080p)"));

        Assert.True(ReleaseParser.CorrespondeAoAnime(
            "Re Zero",
            "Re Zero II",
            rawTitle: "[Judas] Re Zero S01-S02 Complete"));
    }

    [Fact]
    public void CalcularPontuacaoPerfil_PriorizaPtBrEMultiSubSobreEngSubEEngDub()
    {
        var profile = new SearchProfile(preferredGroups: ["SubsPlease"], resolution: "1080p");

        var ptBr = ReleaseParser.ParseRelease("[SubsPlease] Anime X - 01 (1080p) [PT-BR]")!;
        var multi = ReleaseParser.ParseRelease("[SubsPlease] Anime X - 01 (1080p) [Multi-Sub]")!;
        var engSub = ReleaseParser.ParseRelease("[SubsPlease] Anime X - 01 (1080p) [English Sub]")!;
        var engDub = ReleaseParser.ParseRelease("[SubsPlease] Anime X - 01 (1080p) [English Dub]")!;

        var sPt = ReleaseParser.CalcularPontuacaoPerfil(ptBr, profile);
        var sMulti = ReleaseParser.CalcularPontuacaoPerfil(multi, profile);
        var sEngSub = ReleaseParser.CalcularPontuacaoPerfil(engSub, profile);
        var sEngDub = ReleaseParser.CalcularPontuacaoPerfil(engDub, profile);

        Assert.True(sPt > sMulti);
        Assert.True(sMulti > sEngSub);
        Assert.True(sEngSub > sEngDub);
    }

    [Theory]
    [InlineData("[SoulBR] Anime X - 01 [Dublado] PT-BR 1080p")]
    [InlineData("[AniDub] Anime X - 01 PT-BR Dub 720p")]
    [InlineData("[LegendasBR] Anime X - 01 (Dublado) 1080p")]
    [InlineData("[JudasBR] Anime X - 01 1080p")]
    public void ParseRelease_DetectaDubladoPt(string raw)
    {
        var cand = ReleaseParser.ParseRelease(raw)!;
        Assert.True(cand.IsDubladoPt);
        Assert.True(cand.HasPtSub);
        Assert.False(cand.IsEnglishDubOnly);
    }

    [Fact]
    public void CalcularPontuacaoPerfil_PreferirDubladoElevaDubladoAcimaDeFansub()
    {
        var profile = new SearchProfile(preferredGroups: ["SubsPlease"], resolution: "1080p", preferirDublado: true);
        var dublado = ReleaseParser.ParseRelease("[SoulBR] Anime X - 01 [Dublado] PT-BR 1080p")!;
        var fansub = ReleaseParser.ParseRelease("[SubsPlease] Anime X - 01 (1080p) [PT-BR]")!;
        Assert.True(ReleaseParser.CalcularPontuacaoPerfil(dublado, profile)
            > ReleaseParser.CalcularPontuacaoPerfil(fansub, profile));
    }

    [Fact]
    public void AtendePerfil_IgnoraRecapQuandoRecapPolicyIgnorar()
    {
        var profileIgnorar = new SearchProfile(recapPolicy: RecapPolicy.Ignorar);
        var profileBaixar = new SearchProfile(recapPolicy: RecapPolicy.BaixarSeparado);
        var recap = ReleaseParser.ParseRelease("[SubsPlease] Anime X - 04.5 (1080p)")!;

        Assert.True(recap.IsRecap);
        Assert.False(ReleaseParser.AtendePerfil(recap, profileIgnorar, estrito: false));
        Assert.True(ReleaseParser.AtendePerfil(recap, profileBaixar, estrito: false));
    }
}
