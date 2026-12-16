using Ace.Domain;
using Ace.Services;
using Ace.Services.Tests.Fakes;
using Xunit;

namespace Ace.Services.Tests;

public sealed class Bloco6CManualReleaseTests
{
    [Fact]
    public async Task SelecaoManualReleaseService_DeveListarEPontuarCandidatosDestacandoRecomendado()
    {
        var repo = new InMemoryRepositoryFake();
        var indexer = new FakeIndexer();
        var dl = new FakeDownloader();
        var fs = new InMemoryFileSystemFake();

        repo.SalvarObra(10, "Sousou no Frieren", new SearchProfile(preferredGroups: [], resolution: "1080p", targetSubtitleLang: "pt-br"));
        repo.SalvarEpisodio(new TrackedEpisode("10:5", 10, 5, "2026-01-01T12:00:00Z", EpisodeStatus.NaJanelaDeBusca));

        var ptCand = new ReleaseCandidate(
            "[AceSub] Sousou no Frieren - 05 [1080p][HEVC][PT-BR].mkv", "Sousou no Frieren", 5, false,
            "AceSub", "1080p", "x265", "magnet:?xt=urn:btih:pt05", "pt05", "2026-01-01T13:00:00Z",
            SizeBytes: 500_000_000, HasPtSub: true);
        var multiCand = new ReleaseCandidate(
            "[SubsPlease] Sousou no Frieren - 05 (1080p) [Multi-Sub].mkv", "Sousou no Frieren", 5, false,
            "SubsPlease", "1080p", "x264", "magnet:?xt=urn:btih:multi05", "multi05", "2026-01-01T13:00:00Z",
            SizeBytes: 900_000_000, HasMultiSub: true);
        var epErrado = new ReleaseCandidate(
            "[SubsPlease] Sousou no Frieren - 09 (1080p).mkv", "Sousou no Frieren", 9, false,
            "SubsPlease", "1080p", "x264", "magnet:?xt=urn:btih:ep09", "ep09", "2026-01-01T13:00:00Z");
        var outroAnime = new ReleaseCandidate(
            "[SubsPlease] Dandadan - 05 (1080p).mkv", "Dandadan", 5, false,
            "SubsPlease", "1080p", "x264", "magnet:?xt=urn:btih:other05", "other05", "2026-01-01T13:00:00Z");

        indexer.UltimosLancamentos.AddRange([epErrado, outroAnime, multiCand, ptCand]);

        var srv = new SelecaoManualReleaseService(repo, indexer, dl, fs, @"C:\Bib");
        var lista = await srv.ListarCandidatosEpisodioAsync("10:5");

        Assert.Equal(2, lista.Count);
        Assert.Equal("pt05", lista[0].Candidato.TorrentHash);
        Assert.True(lista[0].Recomendado);
        Assert.False(lista[1].Recomendado);
        Assert.True(lista[0].Pontuacao > lista[1].Pontuacao);
    }

    [Fact]
    public async Task SelecaoManualReleaseService_DeveEnfileirarReleaseManualEFazerFanOutQuandoBatch()
    {
        var repo = new InMemoryRepositoryFake();
        var indexer = new FakeIndexer();
        var dl = new FakeDownloader();
        var fs = new InMemoryFileSystemFake();

        var perfil = new SearchProfile { ModoDownload = ModoDownload.OnDemand, OnDemandJanela = 3, Resolution = "1080p" };
        repo.SalvarObra(20, "Dandadan", perfil);
        repo.SalvarEpisodio(new TrackedEpisode("20:1", 20, 1, "2025-01-01T10:00:00Z", EpisodeStatus.NaJanelaDeBusca));
        repo.SalvarEpisodio(new TrackedEpisode("20:2", 20, 2, "2025-01-08T10:00:00Z", EpisodeStatus.AtrasadoOuErro, RetryCount: 3, ErrorMessage: "Timeout"));
        repo.SalvarEpisodio(new TrackedEpisode("20:3", 20, 3, "2099-01-15T10:00:00Z", EpisodeStatus.NaJanelaDeBusca));

        const string hashEsperado = "batch20hash";
        dl.Arquivos[hashEsperado] =
        [
            new(0, "Dandadan - 01.mkv", @"D:\Temp\Dandadan - 01.mkv", 400_000_000),
            new(1, "Dandadan - 02.mkv", @"D:\Temp\Dandadan - 02.mkv", 400_000_000),
            new(2, "Dandadan - 03.mkv", @"D:\Temp\Dandadan - 03.mkv", 400_000_000),
        ];

        var batch = new ReleaseCandidate(
            "[Erai-raws] Dandadan 01-12 [Batch][1080p].mkv", "Dandadan", 1, false,
            "Erai-raws", "1080p", "x264", $"magnet:?xt=urn:btih:{hashEsperado}", hashEsperado, "2025-02-01T12:00:00Z",
            IsBatch: true, EpisodeStart: 1, EpisodeEnd: 12);

        var srv = new SelecaoManualReleaseService(repo, indexer, dl, fs, @"C:\Bib");
        var ep1 = await srv.EnfileirarCandidatoManualAsync("20:1", batch);

        Assert.NotNull(ep1);
        Assert.Equal(EpisodeStatus.Baixando, ep1!.Status);
        Assert.Equal(hashEsperado, ep1.TorrentHash);

        var ep2 = repo.ObterEpisodio("20:2")!;
        Assert.Equal(EpisodeStatus.Baixando, ep2.Status);
        Assert.Equal(hashEsperado, ep2.TorrentHash);
        Assert.Equal(0, ep2.RetryCount);
        Assert.Null(ep2.ErrorMessage);

        // Episódio futuro não liberado permanece protegido contra fan-out prematuro.
        var ep3 = repo.ObterEpisodio("20:3")!;
        Assert.Equal(EpisodeStatus.NaJanelaDeBusca, ep3.Status);
        Assert.Null(ep3.TorrentHash);
    }
}
