using System.Net;
using System.Text;
using Ace.Adapters.Integrations;
using Ace.Domain;

namespace Ace.Adapters.Tests;

public sealed class QBittorrentWebUiAdapterTests
{
    [Fact]
    public void ExtrairHashDeMagnet_SuportaHex40EBase32()
    {
        var hex = "0123456789ABCDEF0123456789ABCDEF01234567";
        Assert.Equal(hex.ToLowerInvariant(), QBittorrentWebUiAdapter.ExtrairHashDeMagnet($"magnet:?xt=urn:btih:{hex}&dn=Teste"));

        var base32 = "MFRGGZDFMZTWQ2LKNNWG23TPOBYXE43U";
        var extraido = QBittorrentWebUiAdapter.ExtrairHashDeMagnet($"magnet:?xt=urn:btih:{base32}");
        Assert.NotNull(extraido);
        Assert.Equal(40, extraido!.Length);
    }

    [Fact]
    public async Task FluxoWebUi_LoginLoteArquivosEPrioridadeSeletiva()
    {
        var handler = new StubHttpMessageHandler((req, _) =>
        {
            var url = req.RequestUri!.PathAndQuery;
            if (url == "/api/v2/auth/login")
            {
                return new HttpResponseMessage(HttpStatusCode.OK) { Content = new StringContent("Ok.") };
            }
            if (url == "/api/v2/app/version")
            {
                return new HttpResponseMessage(HttpStatusCode.OK) { Content = new StringContent("v5.0.0") };
            }
            if (url.StartsWith("/api/v2/torrents/info", StringComparison.Ordinal))
            {
                var json = """
                    [{"hash":"aaaa1111aaaa1111aaaa1111aaaa1111aaaa1111","name":"Anime Batch","state":"uploading","progress":1.0,"save_path":"D:\\Temp","content_path":"D:\\Temp\\Anime","amount_left":0}]
                    """;
                return new HttpResponseMessage(HttpStatusCode.OK) { Content = new StringContent(json, Encoding.UTF8, "application/json") };
            }
            if (url.StartsWith("/api/v2/torrents/files", StringComparison.Ordinal))
            {
                var json = """
                    [
                      {"index":0,"name":"Anime - 01.mkv","size":500000000,"progress":1.0,"priority":1},
                      {"index":1,"name":"Anime - 02.mkv","size":510000000,"progress":0.0,"priority":0}
                    ]
                    """;
                return new HttpResponseMessage(HttpStatusCode.OK) { Content = new StringContent(json, Encoding.UTF8, "application/json") };
            }
            if (url == "/api/v2/torrents/filePrio")
            {
                return new HttpResponseMessage(HttpStatusCode.OK);
            }
            return new HttpResponseMessage(HttpStatusCode.NotFound);
        });

        using var httpClient = new HttpClient(handler);
        using var qb = new QBittorrentWebUiAdapter(
            "http://127.0.0.1:18080",
            "ace",
            "secret",
            httpClient: httpClient,
            verificarPortaLocalTcp: false,
            obterTamanhoArquivoLocal: _ => 500_000_000L);

        var diag = await qb.DiagnosticarConexaoAsync();
        Assert.True(diag.Ok);
        Assert.Equal(StatusConexaoDownloader.Conectado, diag.Codigo);
        Assert.Equal("v5.0.0", diag.VersaoApp);

        var hash = "aaaa1111aaaa1111aaaa1111aaaa1111aaaa1111";
        var lote = await qb.ObterStatusTorrentsEmLoteAsync([hash]);
        Assert.True(lote.ContainsKey(hash));

        Assert.True(await qb.EstaConcluidoParaProcessamentoAsync(hash, 1.0));
        Assert.False(await qb.EstaConcluidoParaProcessamentoAsync(hash, 2.0));
        Assert.True(await qb.DefinirPrioridadeArquivosAsync(hash, [1], 1));
    }

    [Fact]
    public async Task DiagnosticarConexao_ClassificaAuthInvalidaIpBanidoETimeout()
    {
        var handlerAuth = new StubHttpMessageHandler((_, _) =>
            new HttpResponseMessage(HttpStatusCode.OK) { Content = new StringContent("Fails.") });
        using var httpAuth = new HttpClient(handlerAuth);
        using var qbAuth = new QBittorrentWebUiAdapter("http://127.0.0.1:18080", httpClient: httpAuth, verificarPortaLocalTcp: false);
        var dAuth = await qbAuth.DiagnosticarConexaoAsync();
        Assert.False(dAuth.Ok);
        Assert.Equal(StatusConexaoDownloader.AuthInvalida, dAuth.Codigo);

        var handlerBan = new StubHttpMessageHandler((_, _) =>
            new HttpResponseMessage(HttpStatusCode.Forbidden) { Content = new StringContent("Your IP address is banned") });
        using var httpBan = new HttpClient(handlerBan);
        using var qbBan = new QBittorrentWebUiAdapter("http://127.0.0.1:18080", httpClient: httpBan, verificarPortaLocalTcp: false);
        var dBan = await qbBan.DiagnosticarConexaoAsync();
        Assert.Equal(StatusConexaoDownloader.IpBanido, dBan.Codigo);

        var handlerTimeout = new StubHttpMessageHandler(
            new Func<HttpRequestMessage, int, HttpResponseMessage>((_, _) => throw new TaskCanceledException("timeout")));
        using var httpTimeout = new HttpClient(handlerTimeout);
        using var qbTimeout = new QBittorrentWebUiAdapter("http://127.0.0.1:18080", httpClient: httpTimeout, verificarPortaLocalTcp: false);
        var dTimeout = await qbTimeout.DiagnosticarConexaoAsync();
        Assert.Equal(StatusConexaoDownloader.Timeout, dTimeout.Codigo);
    }
}
