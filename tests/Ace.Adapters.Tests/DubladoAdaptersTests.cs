using System.Net;
using Ace.Adapters.Integrations;
using Ace.Domain;
using Ace.Ports;
using Xunit;

namespace Ace.Adapters.Tests;

public sealed class DubladoAdaptersTests
{
    private static HttpClient Cliente(Func<HttpRequestMessage, int, HttpResponseMessage> responder) =>
        new(new StubHttpMessageHandler(responder));

    private static HttpResponseMessage Ok(string corpo) =>
        new(HttpStatusCode.OK) { Content = new StringContent(corpo) };

    [Fact]
    public async Task AnimeFire_BuscarDubladoAsync_ExtraiMp4DoEpisodio()
    {
        var handler = new StubHttpMessageHandler((req, _) => req.RequestUri!.AbsolutePath.Contains("/pesquisar/")
            ? Ok("<a href=\"https://www.animefire.plus/animes/anime-x\">Anime X</a>")
            : Ok("<a href=\"https://cdn.exemplo/ep1.mp4\">Ep. 1 1080p Dublado</a>"));
        var adapter = new AnimeFireAdapter(httpClient: new HttpClient(handler));

        var achados = await adapter.BuscarDubladoAsync("Anime X", episodioNumero: 1);

        var unico = Assert.Single(achados);
        Assert.Equal(FonteRelease.AnimeFire, unico.Fonte);
        Assert.True(unico.IsDubladoPt);
        Assert.Equal("https://cdn.exemplo/ep1.mp4", unico.MagnetUrl);
        Assert.Equal(1, unico.EpisodeNumber);
    }

    [Fact]
    public async Task LegendasBr_BuscarDubladoAsync_ExtraiMagnet()
    {
        var adapter = new LegendasBrAdapter(httpClient: Cliente((_, _) =>
            Ok("<a href=\"magnet:?xt=urn:btih:abc\">[LegendasBR] Anime X - 01 [Dublado] PT-BR 1080p</a>")));

        var achados = await adapter.BuscarDubladoAsync("Anime X");

        var unico = Assert.Single(achados);
        Assert.Equal(FonteRelease.LegendasBr, unico.Fonte);
        Assert.True(unico.IsDubladoPt);
    }

    [Fact]
    public async Task Nyaa_BuscarDubladoAsync_ConsultaComDubladoEFiltraNaoDublados()
    {
        var handler = new StubHttpMessageHandler((_, _) => Ok(
            "<rss><channel>"
            + "<item><title>[SoulBR] Anime X - 01 [Dublado] PT-BR 1080p</title><link>magnet:?xt=urn:btih:a</link></item>"
            + "<item><title>[SubsPlease] Anime X - 01 (1080p) [English Sub]</title><link>magnet:?xt=urn:btih:b</link></item>"
            + "</channel></rss>"));
        var adapter = new NyaaRssAdapter(httpClient: new HttpClient(handler));

        var achados = await adapter.BuscarDubladoAsync("Anime X");

        Assert.Single(achados);
        Assert.True(handler.Requests[0].Url.Contains("%5BDublado%5D", StringComparison.OrdinalIgnoreCase)
            || handler.Requests[0].Url.Contains("[Dublado]"));
    }

    [Fact]
    public async Task Composto_UsaProximaFonteQuandoAnteriorVazia()
    {
        var vazio = new FakeFonteDublado([]);
        var animeFire = new FakeFonteDublado([ReleaseParser.ParseRelease(
            "[AnimeFire] Anime X - 01 [Dublado] PT-BR 1080p", magnetUrl: "https://cdn.exemplo/ep1.mp4",
            fonte: FonteRelease.AnimeFire)!]);
        var composto = new IndexerDubladoComposto(vazio, animeFire, new FakeFonteDublado([]));

        var achados = await composto.BuscarDubladoAsync("Anime X");

        Assert.Single(achados);
        Assert.Equal(FonteRelease.AnimeFire, achados[0].Fonte);
    }

    private sealed class FakeFonteDublado(IReadOnlyList<ReleaseCandidate> dublados) : IIndexerPort
    {
        public Task<IReadOnlyList<ReleaseCandidate>> ObterUltimosLancamentosAsync(int limit = 75, CancellationToken ct = default) =>
            Task.FromResult<IReadOnlyList<ReleaseCandidate>>([]);
        public Task<IReadOnlyList<ReleaseCandidate>> BuscarPorTermoAsync(string termo, int limit = 50, CancellationToken ct = default) =>
            Task.FromResult<IReadOnlyList<ReleaseCandidate>>([]);
        public Task<IReadOnlyList<ReleaseCandidate>> BuscarDubladoAsync(
            string termo, int limit = 50, CancellationToken ct = default, double? episodioNumero = null) =>
            Task.FromResult<IReadOnlyList<ReleaseCandidate>>(dublados);
    }
}
