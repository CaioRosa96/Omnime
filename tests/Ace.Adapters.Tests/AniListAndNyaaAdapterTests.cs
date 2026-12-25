using System.Net;
using System.Text;
using Ace.Adapters.Integrations;
using Ace.Adapters.Persistence;

namespace Ace.Adapters.Tests;

public sealed class AniListAndNyaaAdapterTests : IDisposable
{
    private readonly string _tempDir;

    public AniListAndNyaaAdapterTests()
    {
        _tempDir = Path.Combine(Path.GetTempPath(), $"ace_net_test_{Guid.NewGuid():N}");
        Directory.CreateDirectory(_tempDir);
    }

    public void Dispose()
    {
        if (Directory.Exists(_tempDir))
        {
            Directory.Delete(_tempDir, recursive: true);
        }
    }

    [Fact]
    public async Task AniListAdapter_PaginaTemporadaLimpaHtmlEBaixaCapaComCache()
    {
        var handler = new StubHttpMessageHandler((req, _) =>
        {
            if (req.Method == HttpMethod.Get && req.RequestUri!.AbsoluteUri.Contains("cover.jpg"))
            {
                return new HttpResponseMessage(HttpStatusCode.OK)
                {
                    Content = new ByteArrayContent([1, 2, 3, 4]),
                };
            }

            var body = req.Content!.ReadAsStringAsync().GetAwaiter().GetResult();
            var page2 = body.Contains("\"page\":2");
            var payload = page2
                ? """
                  {"data":{"Page":{"pageInfo":{"hasNextPage":false},"media":[
                    {"id":202,"idMal":2002,"episodes":24,"status":"FINISHED","synonyms":["Delicious in Dungeon"],"description":"<b>Cooking</b> adventure.","title":{"romaji":"Dungeon Meshi","english":"Delicious in Dungeon","native":"ダンジョン飯"},"coverImage":{"large":"https://img.invalid/cover.jpg"},"studios":{"nodes":[{"name":"Trigger"}]},"nextAiringEpisode":null,"airingSchedule":{"nodes":[{"episode":1,"airingAt":1704375000}]}}
                  ]}}}
                  """
                : """
                  {"data":{"Page":{"pageInfo":{"hasNextPage":true},"media":[
                    {"id":101,"idMal":1001,"episodes":28,"status":"RELEASING","synonyms":["Frieren S1"],"description":"An <i>elf</i> mage.","title":{"romaji":"Sousou no Frieren","english":"Frieren: Beyond Journey's End","native":"葬送のフリーレン"},"coverImage":{"large":"https://img.invalid/cover.jpg"},"studios":{"nodes":[{"name":"Madhouse"}]},"nextAiringEpisode":{"episode":2,"airingAt":1704375000},"airingSchedule":{"nodes":[{"episode":1,"airingAt":1703770200}]}}
                  ]}}}
                  """;
            return new HttpResponseMessage(HttpStatusCode.OK)
            {
                Content = new StringContent(payload, Encoding.UTF8, "application/json"),
            };
        });

        using var httpClient = new HttpClient(handler);
        var coverCache = new LocalCoverCacheAdapter(Path.Combine(_tempDir, "capas"));
        using var adapter = new AniListGraphQlAdapter(coverCache, httpClient: httpClient, delayAsync: (_, _) => Task.CompletedTask);

        var itens = await adapter.BuscarTemporadaAsync("WINTER", 2024);
        Assert.Equal(2, itens.Count);
        Assert.Equal("Sousou no Frieren", itens[0].CanonicalTitle);
        Assert.Equal("An elf mage.", itens[0].SynopsisShort);
        Assert.Equal("Madhouse", itens[0].Studio);
        Assert.Contains("Frieren S1", itens[0].Aliases);

        var caminhoCapa = await adapter.BaixarCapaAsync(101, "https://img.invalid/cover.jpg");
        Assert.NotNull(caminhoCapa);
        Assert.True(File.Exists(caminhoCapa));
    }

    [Fact]
    public async Task NyaaRssAdapter_ParseiaTamanhoMagnetERespeitaRetry500SemRetry404()
    {
        var rssXml = """
            <?xml version="1.0" encoding="UTF-8"?>
            <rss version="2.0" xmlns:nyaa="https://nyaa.si/xmlns/nyaa">
              <channel>
                <item>
                  <title>[SubsPlease] Dandadan - 05 (1080p) [PT-BR]</title>
                  <link>https://nyaa.si/view/123</link>
                  <pubDate>Thu, 31 Oct 2024 15:00:00 -0000</pubDate>
                  <nyaa:infoHash>0123456789abcdef0123456789abcdef01234567</nyaa:infoHash>
                  <nyaa:size>1.5 GiB</nyaa:size>
                </item>
                <item>
                  <title>[Judas] Dandadan - 01-12 (1080p) [Batch]</title>
                  <link>https://nyaa.si/view/124</link>
                  <pubDate>Thu, 26 Dec 2024 15:00:00 -0000</pubDate>
                  <nyaa:infoHash>abcdef0123456789abcdef0123456789abcdef01</nyaa:infoHash>
                  <nyaa:size>4.0 GiB</nyaa:size>
                </item>
              </channel>
            </rss>
            """;

        var tentativas = 0;
        var handlerRetry = new StubHttpMessageHandler((_, _) =>
        {
            tentativas++;
            return tentativas == 1
                ? new HttpResponseMessage(HttpStatusCode.InternalServerError)
                : new HttpResponseMessage(HttpStatusCode.OK)
                {
                    Content = new StringContent(rssXml, Encoding.UTF8, "application/xml"),
                };
        });

        using var http1 = new HttpClient(handlerRetry);
        using var nyaa1 = new NyaaRssAdapter(httpClient: http1, maxRetries: 3, delayAsync: (_, _) => Task.CompletedTask);
        var cands = await nyaa1.BuscarPorTermoAsync("Dandadan");

        Assert.Equal(2, tentativas);
        Assert.Equal(2, cands.Count);
        Assert.False(cands[0].IsBatch);
        Assert.Equal(5.0, cands[0].EpisodeNumber);
        Assert.True(cands[0].HasPtSub);
        Assert.Equal((long)Math.Round(1.5 * 1024 * 1024 * 1024), cands[0].SizeBytes);
        Assert.StartsWith("magnet:?xt=urn:btih:0123456789abcdef", cands[0].MagnetUrl);
        Assert.True(cands[1].IsBatch);

        var handler404 = new StubHttpMessageHandler((_, _) => new HttpResponseMessage(HttpStatusCode.NotFound));
        using var http2 = new HttpClient(handler404);
        using var nyaa2 = new NyaaRssAdapter(httpClient: http2, maxRetries: 3, delayAsync: (_, _) => Task.CompletedTask);
        var vazio = await nyaa2.ObterUltimosLancamentosAsync();

        Assert.Empty(vazio);
        Assert.Single(handler404.Requests);
    }

    [Fact]
    public async Task AniListAdapter_ObterCalendarioObra_RetornaMetadados2Cours()
    {
        var handler = new StubHttpMessageHandler((_, _) =>
        {
            const string json = """
                {"data":{"Media":{
                  "id":154587,
                  "episodes":28,
                  "status":"RELEASING",
                  "nextAiringEpisode":{"episode":15,"airingAt":1705000000},
                  "airingSchedule":{"nodes":[{"episode":1,"airingAt":1703000000}]}
                }}}
                """;
            return new HttpResponseMessage(HttpStatusCode.OK)
            {
                Content = new StringContent(json, Encoding.UTF8, "application/json"),
            };
        });

        using var http = new HttpClient(handler);
        var coverCache = new LocalCoverCacheAdapter(Path.Combine(_tempDir, "capas_cal"));
        using var adapter = new AniListGraphQlAdapter(coverCache, httpClient: http, delayAsync: (_, _) => Task.CompletedTask);

        var cal = await adapter.ObterCalendarioObraAsync("154587");
        Assert.NotNull(cal);
        Assert.Equal(28, cal!.Episodes);
        Assert.Equal("RELEASING", cal.Status);
        Assert.Equal(15, cal.NextEpisodeNumber);
        Assert.True(cal.AiringSchedule.ContainsKey(1));
        Assert.True(cal.AiringSchedule.ContainsKey(15));
    }
}
