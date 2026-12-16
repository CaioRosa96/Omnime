using System.Text.Json;
using Ace.Adapters.Persistence;
using Ace.Adapters.System;
using Ace.Domain;
using Ace.Ports;

namespace Ace.Adapters.Tests;

public sealed class ConfigAndPathsTests : IDisposable
{
    private readonly string _tempDir;

    public ConfigAndPathsTests()
    {
        _tempDir = Path.Combine(Path.GetTempPath(), $"ace_cfg_test_{Guid.NewGuid():N}");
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
    public void ObterDbPathPadrao_FazFallbackParaOmnimeDbEPriorizaAceDb()
    {
        var envVazio = new Dictionary<string, string>();
        var legado = Path.Combine(_tempDir, "omnime.db");
        File.WriteAllBytes(legado, []);

        Assert.Equal(Path.GetFullPath(legado), AcePaths.ObterDbPathPadrao(_tempDir, envVazio));

        var ace = Path.Combine(_tempDir, "ace.db");
        File.WriteAllBytes(ace, []);
        Assert.Equal(Path.GetFullPath(ace), AcePaths.ObterDbPathPadrao(_tempDir, envVazio));
    }

    [Fact]
    public void EnvJsonConfigStore_SuportaFallbackOmnimeEPreservaChavesDesconhecidas()
    {
        File.WriteAllText(
            Path.Combine(_tempDir, ".env"),
            $"OMNIME_LIBRARY_DIR={Path.Combine(_tempDir, "LibLegada")}\n"
            + "OMNIME_DEV_MODE=true\n"
            + "ACE_DEV_MODE=false\n");

        File.WriteAllText(
            Path.Combine(_tempDir, "preferencias.json"),
            """{"chave_custom_legada":"preservada","ACE_TEMA":"dos"}""");

        var store = new EnvJsonConfigStore(
            diretorioExecucao: _tempDir,
            diretorioProjeto: _tempDir,
            processEnvOverride: new Dictionary<string, string>());

        var cfg = store.Carregar();
        Assert.Equal(Path.GetFullPath(Path.Combine(_tempDir, "LibLegada")), cfg.LibraryDir);
        Assert.False(cfg.DevMode);
        Assert.Equal("dos", cfg.Tema);

        store.SalvarAnimesRecolhidos([202, 101]);
        Assert.Equal(new[] { 101, 202 }, store.ObterAnimesRecolhidos().Order().ToArray());

        var doc = JsonDocument.Parse(File.ReadAllText(Path.Combine(_tempDir, "preferencias.json")));
        Assert.Equal("preservada", doc.RootElement.GetProperty("chave_custom_legada").GetString());
    }

    [Fact]
    public void SeasonAndSynopsisCaches_FazemRoundtripELimpeza()
    {
        var capasDir = Path.Combine(_tempDir, "cache_capas");
        var seasonCache = new SeasonCacheStore(capasDir: capasDir);
        seasonCache.Salvar(
            [new SeasonCatalogEntry(101, "Frieren")],
            season: "FALL",
            year: 2023);

        var carregados = seasonCache.Carregar(new HashSet<int> { 101 }, season: "FALL", year: 2023);
        Assert.Single(carregados);
        Assert.True(carregados[0].IsTracked);

        var synCache = new SynopsisCacheStore(capasDir: capasDir);
        synCache.Salvar(101, "An elf mage.", "Uma maga elfa.");
        Assert.Equal("Uma maga elfa.", synCache.Obter(101, "An elf mage."));
        Assert.Null(synCache.Obter(101, "Modified text"));

        Assert.True(synCache.LimparDisco() >= 1);
        Assert.True(seasonCache.LimparDisco()["cache_temporada_removido"] >= 1);
    }

    [Fact]
    public void EnvJsonConfigStore_NaoVazaSenhaEmPreferenciasJsonEPreservaEspacosELegadoTema()
    {
        var prefsPath = Path.Combine(_tempDir, "preferencias.json");
        File.WriteAllText(prefsPath, """{"tema":"claro","QBITTORRENT_PASSWORD":"vazamento_legado"}""");

        var store = new EnvJsonConfigStore(
            diretorioExecucao: _tempDir,
            diretorioProjeto: _tempDir,
            processEnvOverride: new Dictionary<string, string>());

        var inicial = store.Carregar();
        Assert.Equal("claro", inicial.Tema);
        Assert.Equal(string.Empty, inicial.QbPassword);

        var envPath = Path.Combine(_tempDir, ".env");
        store.Salvar(envPath, inicial with
        {
            QbPassword = " segredo123 ",
            AnimescheduleApiKey = "api_token_secreto",
            Tema = "ms_dos",
        });

        var prefsTexto = File.ReadAllText(prefsPath);
        Assert.DoesNotContain("QBITTORRENT_PASSWORD", prefsTexto, StringComparison.OrdinalIgnoreCase);
        Assert.DoesNotContain("ANIMESCHEDULE_API_KEY", prefsTexto, StringComparison.OrdinalIgnoreCase);
        Assert.DoesNotContain("segredo123", prefsTexto, StringComparison.Ordinal);
        Assert.DoesNotContain("api_token_secreto", prefsTexto, StringComparison.Ordinal);

        store.Resetar();
        var recarregado = store.Carregar();
        Assert.Equal(" segredo123 ", recarregado.QbPassword);
        Assert.Equal("api_token_secreto", recarregado.AnimescheduleApiKey);
        Assert.Equal("ms_dos", recarregado.Tema);
    }

    [Fact]
    public void AceFileLogger_GravaDiarioFiltraNivelEExpurgaLogsAntigos()
    {
        var logDir = Directory.CreateDirectory(Path.Combine(_tempDir, "logs_teste")).FullName;
        var antigo = Path.Combine(logDir, "ace_20200101.log");
        File.WriteAllText(antigo, "antigo");
        File.SetLastWriteTime(antigo, DateTime.Now.AddDays(-10));

        using var logger = new AceFileLogger(logDir, "INFO");
        Assert.False(File.Exists(antigo));

        logger.RegistrarLinha("10:00:00 [DEBUG] ignorado em INFO");
        logger.RegistrarLinha("10:00:01 [INFO] registrado em INFO");

        logger.DefinirNivel("DEBUG");
        logger.RegistrarLinha("10:00:02 [DEBUG] visivel em DEBUG");

        var hoje = Path.Combine(logDir, $"ace_{DateTime.Now:yyyyMMdd}.log");
        Assert.True(File.Exists(hoje));
        var conteudo = File.ReadAllText(hoje);
        Assert.DoesNotContain("ignorado em INFO", conteudo, StringComparison.Ordinal);
        Assert.Contains("registrado em INFO", conteudo, StringComparison.Ordinal);
        Assert.Contains("visivel em DEBUG", conteudo, StringComparison.Ordinal);
    }
}
