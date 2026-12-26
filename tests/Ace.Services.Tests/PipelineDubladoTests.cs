using Ace.Domain;
using Ace.Ports;
using Ace.Services.Tests.Fakes;
using Xunit;

namespace Ace.Services.Tests;

public sealed class PipelineDubladoTests
{
    [Fact]
    public async Task PreferirDublado_AnimeFireMp4_VaiDiretoProntoParaAssistir()
    {
        var repo = new InMemoryRepositoryFake();
        var fs = new InMemoryFileSystemFake();
        var indexer = new FakeIndexer();
        var dl = new FakeDownloader();
        var post = new FakePostProcessor(fs) { SkipAsOriginalPt = true };
        var direto = new FakeDownloaderDireto();

        var agora = new DateTimeOffset(2025, 4, 15, 15, 0, 0, TimeSpan.Zero);
        repo.SalvarObra(102, "Anime X", new SearchProfile(preferirDublado: true));
        var ep = new TrackedEpisode(
            "102:ep01", 102, 1.0, agora.AddHours(-2).ToString("O"), EpisodeStatus.AguardandoExibicao);
        repo.SalvarEpisodio(ep);
        indexer.Dublados.Add(ReleaseParser.ParseRelease(
            "[AnimeFire] Anime X - 01 [Dublado] PT-BR 1080p",
            magnetUrl: "https://cdn.exemplo/ep1.mp4", fonte: FonteRelease.AnimeFire)!);

        var pipeline = new PipelineEpisodiosService(repo, indexer, dl, post, fs, @"D:\Biblioteca",
            downloaderDireto: direto);
        var resultado = await pipeline.BuscarEEnfileirarEpisodioAsync(ep, agoraUtc: agora);

        Assert.Equal(EpisodeStatus.ProntoParaAssistir, resultado.Status);
        Assert.Equal("https://cdn.exemplo/ep1.mp4", direto.UrlBaixada);
        Assert.Empty(dl.Torrents);
    }

    private sealed class FakeDownloaderDireto : IDownloaderDiretoPort
    {
        public string? UrlBaixada { get; private set; }
        public Task<bool> BaixarAsync(string url, string destino, CancellationToken ct = default)
        {
            UrlBaixada = url;
            return Task.FromResult(true);
        }
    }
}
