using System.Net;
using System.Text.Json;
using Ace.Adapters.Integrations;
using Ace.Domain;
using Ace.Ports;
using Xunit;

namespace Ace.Adapters.Tests;

public sealed class DubladoAdaptersTests
{
    // Fixtures capturadas ao vivo de https://api.animefire.one (busca Naruto, audio=dublado).
    private static string Fixture(string nome) =>
        File.ReadAllText(Path.Combine(AppContext.BaseDirectory, "Fixtures", "animefire", nome));

    private static HttpClient Cliente(Func<HttpRequestMessage, int, HttpResponseMessage> responder) =>
        new(new StubHttpMessageHandler(responder));

    private static HttpResponseMessage Ok(string corpo) =>
        new(HttpStatusCode.OK) { Content = new StringContent(corpo) };

    private static HttpClient ClienteAnimeFireReal() =>
        Cliente((req, _) => req.RequestUri!.AbsolutePath switch
        {
            var p when p.Contains("/animes/pesquisar") => Ok(Fixture("search-naruto.json")),
            var p when p.Contains("/anime/") => Ok(Fixture("anime-naruto.json")),
            var p when p.Contains("/episode/") => Ok(Fixture("episodio-1.json")),
            _ => new HttpResponseMessage(HttpStatusCode.NotFound),
        });

    [Fact]
    public async Task AnimeFire_BuscarDubladoAsync_ExtraiStreamDubladoDaApiReal()
    {
        var adapter = new AnimeFireAdapter(httpClient: ClienteAnimeFireReal());

        var achados = await adapter.BuscarDubladoAsync("Naruto", episodioNumero: 1);

        var unico = Assert.Single(achados);
        Assert.Equal(FonteRelease.AnimeFire, unico.Fonte);
        Assert.True(unico.IsDubladoPt);
        Assert.Equal(1, unico.EpisodeNumber);
        // Stream dublado real: HLS em URL .jpg do akumast.net, não MP4.
        Assert.Equal("https://akumast.net/i/mqkkYJoeiFt51sJd_EHf7WKer_cMMgvzRNKbIyr1hxdQSNMgqB5i0jmpqSw94JvgiD7-G_7cxCk/h.jpg",
            unico.MagnetUrl);
        Assert.Equal("480p", unico.Resolution);
    }

    [Fact]
    public async Task AnimeFire_BuscarDubladoAsync_ConsultaPesquisarComAudioDublado()
    {
        var handler = new StubHttpMessageHandler((req, _) => req.RequestUri!.AbsolutePath switch
        {
            var p when p.Contains("/animes/pesquisar") => Ok(Fixture("search-naruto.json")),
            var p when p.Contains("/anime/") => Ok(Fixture("anime-naruto.json")),
            var p when p.Contains("/episode/") => Ok(Fixture("episodio-1.json")),
            _ => new HttpResponseMessage(HttpStatusCode.NotFound),
        });
        var adapter = new AnimeFireAdapter(httpClient: new HttpClient(handler));

        await adapter.BuscarDubladoAsync("Naruto", episodioNumero: 1);

        Assert.Contains("/animes/pesquisar?q=Naruto&audio=dublado", handler.Requests[0].Url);
    }

    [Fact]
    public async Task AnimeFire_BuscarDubladoAsync_SemEpisodioNumeroRetornaPrimeiroEpisodio()
    {
        var adapter = new AnimeFireAdapter(httpClient: ClienteAnimeFireReal());

        var achados = await adapter.BuscarDubladoAsync("Naruto");

        Assert.Single(achados);
        Assert.Equal(1, achados[0].EpisodeNumber);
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
        var composto = new IndexerDubladoComposto(vazio, animeFire);

        var achados = await composto.BuscarDubladoAsync("Anime X");

        Assert.Single(achados);
        Assert.Equal(FonteRelease.AnimeFire, achados[0].Fonte);
    }

    [Fact]
    public async Task AnimeFire_Http404_LancaHttpRequestException()
    {
        var adapter = new AnimeFireAdapter(httpClient: Cliente((_, _) =>
            new HttpResponseMessage(HttpStatusCode.NotFound)));

        await Assert.ThrowsAsync<HttpRequestException>(() => adapter.BuscarDubladoAsync("Naruto"));
    }

    [Fact]
    public async Task AnimeFire_JsonInvalido_LancaJsonException()
    {
        var adapter = new AnimeFireAdapter(httpClient: Cliente((_, _) => Ok("<html>ops</html>")));

        await Assert.ThrowsAnyAsync<JsonException>(() => adapter.BuscarDubladoAsync("Naruto"));
    }

    [Fact]
    public async Task Composto_RegistraUltimosErrosQuandoFonteFalha()
    {
        var falho = new FakeFonteDubladoQueFalha("DNS falhou");
        var animeFire = new FakeFonteDublado([ReleaseParser.ParseRelease(
            "[AnimeFire] Anime X - 01 [Dublado] PT-BR 480p", magnetUrl: "https://akumast.net/i/x/h.jpg",
            fonte: FonteRelease.AnimeFire)!]);
        var composto = new IndexerDubladoComposto(falho, animeFire);

        var achados = await composto.BuscarDubladoAsync("Anime X");

        Assert.Single(achados);
        Assert.Single(composto.UltimosErros);
        Assert.Contains("DNS falhou", composto.UltimosErros[0], StringComparison.Ordinal);
    }

    [Fact]
    public async Task Composto_AvisaNoLogQuandoFonteFalhaESegueParaAProxima()
    {
        var avisos = new List<string>();
        var falho = new FakeFonteDubladoQueFalha("DNS falhou");
        var animeFire = new FakeFonteDublado([ReleaseParser.ParseRelease(
            "[AnimeFire] Anime X - 01 [Dublado] PT-BR 480p", magnetUrl: "https://akumast.net/i/x/h.jpg",
            fonte: FonteRelease.AnimeFire)!]);
        var composto = new IndexerDubladoComposto(falho, animeFire, avisos.Add);

        var achados = await composto.BuscarDubladoAsync("Anime X");

        Assert.Single(achados);
        var aviso = Assert.Single(avisos);
        Assert.StartsWith("[AVISO]", aviso, StringComparison.Ordinal);
        Assert.Contains("Anime X", aviso, StringComparison.Ordinal);
        Assert.Contains("DNS falhou", aviso, StringComparison.Ordinal);
    }

    [Fact]
    public async Task Composto_NaoAvisaNoLogQuandoNenhumaFonteFalha()
    {
        var avisos = new List<string>();
        var composto = new IndexerDubladoComposto(new FakeFonteDublado([]), new FakeFonteDublado([]), avisos.Add);

        var achados = await composto.BuscarDubladoAsync("Anime X");

        Assert.Empty(achados);
        Assert.Empty(avisos);
    }

    private sealed class FakeFonteDubladoQueFalha(string mensagem) : IIndexerPort
    {
        public Task<IReadOnlyList<ReleaseCandidate>> ObterUltimosLancamentosAsync(int limit = 75, CancellationToken ct = default) =>
            Task.FromResult<IReadOnlyList<ReleaseCandidate>>([]);
        public Task<IReadOnlyList<ReleaseCandidate>> BuscarPorTermoAsync(string termo, int limit = 50, CancellationToken ct = default) =>
            Task.FromResult<IReadOnlyList<ReleaseCandidate>>([]);
        public Task<IReadOnlyList<ReleaseCandidate>> BuscarDubladoAsync(
            string termo, int limit = 50, CancellationToken ct = default, double? episodioNumero = null) =>
            throw new InvalidOperationException(mensagem);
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
