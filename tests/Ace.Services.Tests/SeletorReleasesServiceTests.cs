using Ace.Domain;

namespace Ace.Services.Tests;

public sealed class SeletorReleasesServiceTests
{
    [Fact]
    public void RanquearMelhorRelease_IgnoraBatchesESelecionaMelhorEpisodioUnico()
    {
        var profile = new SearchProfile(preferredGroups: ["SubsPlease", "Erai-raws"], resolution: "1080p");
        var candidatos = new[]
        {
            ReleaseParser.ParseRelease("[SubsPlease] Dungeon Meshi - 01-24 (1080p) [Batch]", "magnet:?xt=urn:btih:batch1")!,
            ReleaseParser.ParseRelease("[Erai-raws] Dungeon Meshi - 03 (1080p) [English Sub]", "magnet:?xt=urn:btih:ep3b")!,
            ReleaseParser.ParseRelease("[SubsPlease] Dungeon Meshi - 03 (1080p) [Multi-Sub]", "magnet:?xt=urn:btih:ep3a")!,
        };

        var (melhor, score) = SeletorReleasesService.RanquearMelhorRelease(
            candidatos, "Dungeon Meshi", ["Delicious in Dungeon"], 3.0, profile);

        Assert.NotNull(melhor);
        Assert.False(melhor!.IsBatch);
        Assert.Equal("SubsPlease", melhor.Group);
        Assert.True(score > 100);
        Assert.True(SeletorReleasesService.EhReleaseIdeal(melhor, profile));
    }

    [Fact]
    public void RanquearMelhorBatch_PremiaBatchQueCobreTodosEpisodiosDesejados()
    {
        var profile = new SearchProfile(preferredGroups: ["Judas"], resolution: "1080p");
        var parcial = ReleaseParser.ParseRelease("[Judas] Frieren - 01-12 (1080p) [Batch]", "magnet:?xt=urn:btih:b1")!;
        var completo = ReleaseParser.ParseRelease("[Judas] Frieren - 01-28 (1080p) [Batch]", "magnet:?xt=urn:btih:b2")!;

        var (melhor, _) = SeletorReleasesService.RanquearMelhorBatch(
            [parcial, completo],
            "Frieren",
            [],
            profile,
            [1.0, 12.0, 20.0]);

        Assert.NotNull(melhor);
        Assert.Equal("magnet:?xt=urn:btih:b2", melhor!.MagnetUrl);
    }
}
