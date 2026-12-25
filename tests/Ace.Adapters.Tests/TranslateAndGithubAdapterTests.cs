using System.Net;
using System.Text;
using Ace.Adapters.Integrations;

namespace Ace.Adapters.Tests;

public sealed class TranslateAndGithubAdapterTests : IDisposable
{
    private readonly string _tempDir;

    public TranslateAndGithubAdapterTests()
    {
        _tempDir = Path.Combine(Path.GetTempPath(), $"ace_gh_test_{Guid.NewGuid():N}");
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
    public async Task GoogleTranslateAdapter_AbreDisjuntorEm429ERecuperaAposCooldown()
    {
        var agora = new DateTimeOffset(2025, 1, 1, 12, 0, 0, TimeSpan.Zero);
        var retornar429 = true;
        var handler = new StubHttpMessageHandler((_, _) =>
        {
            if (retornar429)
            {
                return new HttpResponseMessage(HttpStatusCode.TooManyRequests);
            }
            return new HttpResponseMessage(HttpStatusCode.OK)
            {
                Content = new StringContent("""[[["Olá mundo.", "Hello world."]]]""", Encoding.UTF8, "application/json"),
            };
        });

        using var httpClient = new HttpClient(handler);
        using var adapter = new GoogleTranslateAdapter(
            httpClient: httpClient,
            cooldown: TimeSpan.FromSeconds(60),
            nowProvider: () => agora,
            delayAsync: (_, _) => Task.CompletedTask);

        Assert.Null(await adapter.TraduzirTextoAsync("Hello world."));
        Assert.False(adapter.EstaDisponivel());

        // Avança relógio além do cooldown
        agora = agora.AddSeconds(61);
        retornar429 = false;
        Assert.True(adapter.EstaDisponivel());
        Assert.Equal("Olá mundo.", await adapter.TraduzirTextoAsync("Hello world."));
    }

    [Fact]
    public void GithubReleaseAdapter_ValidaHostsGithubEChecksumsSha256()
    {
        GithubReleaseAdapter.ValidarUrlGithubHttps("https://github.com/CaioRosa96/Omnime/releases/download/v1.9.0/ACE.zip");
        Assert.Throws<InvalidOperationException>(() =>
            GithubReleaseAdapter.ValidarUrlGithubHttps("http://github.com/CaioRosa96/Omnime"));
        Assert.Throws<InvalidOperationException>(() =>
            GithubReleaseAdapter.ValidarUrlGithubHttps("https://evil.example.com/ACE.zip"));

        var arquivo = Path.Combine(_tempDir, "ACE-v2.0.0-win64.zip");
        File.WriteAllBytes(arquivo, "conteudo-teste"u8.ToArray());
        var hash = GithubReleaseAdapter.CalcularSha256Arquivo(arquivo);

        var sums = $"{hash}  dist/ACE-v2.0.0-win64.zip\n";
        Assert.Equal(hash, GithubReleaseAdapter.ExtrairSha256DoChecksumFile(sums, "ACE-v2.0.0-win64.zip"));
        Assert.True(GithubReleaseAdapter.VerificarSha256(arquivo, $"sha256:{hash}"));
        Assert.False(GithubReleaseAdapter.VerificarSha256(arquivo, new string('0', 64)));
    }
}
