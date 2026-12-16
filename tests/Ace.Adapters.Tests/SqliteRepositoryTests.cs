using Ace.Adapters.Persistence;
using Ace.Domain;

namespace Ace.Adapters.Tests;

public sealed class SqliteRepositoryTests : IDisposable
{
    private readonly string _tempDir;

    public SqliteRepositoryTests()
    {
        _tempDir = Path.Combine(Path.GetTempPath(), $"ace_repo_test_{Guid.NewGuid():N}");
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
    public void GoldenFixtureV19_CarregaObrasAliasesEEpisodiosSemPerdas()
    {
        var fixtureOrigem = Path.Combine(AppContext.BaseDirectory, "ace_v1_9_fixture.db");
        Assert.True(File.Exists(fixtureOrigem), $"Fixture ausente em {fixtureOrigem}");

        var copiaDb = Path.Combine(_tempDir, "fixture_copia.db");
        File.Copy(fixtureOrigem, copiaDb, overwrite: true);

        using var repo = new SqliteRepository(copiaDb);
        Assert.Equal(1, repo.ObterVersaoSchema());
        Assert.Equal("wal", repo.ObterJournalMode(), ignoreCase: true);

        var obras = repo.ListarObras();
        Assert.Equal(3, obras.Count);

        var frieren = repo.ObterObra(101);
        Assert.NotNull(frieren);
        Assert.Equal("Sousou no Frieren", frieren!.CanonicalTitle);
        Assert.Equal("x265", frieren.Profile.Codec);
        Assert.True(frieren.Profile.PreferirBatch);

        var aliases = repo.ObterAliases(101);
        Assert.Contains("Frieren S1", aliases);
        Assert.Contains("Frieren: Beyond Journey's End", aliases);

        var agrupados = repo.ListarEpisodiosAgrupados();
        Assert.Equal(3, agrupados[101].Count);
        Assert.Equal(2, agrupados[202].Count);
        Assert.Equal(2, agrupados[303].Count);

        var epRecap = repo.ObterEpisodioPorNumero(202, 4.5);
        Assert.NotNull(epRecap);
        Assert.Equal("202:ep4.5", epRecap!.EpisodeId);
        Assert.Equal(EpisodeStatus.NaJanelaDeBusca, epRecap.Status);

        var epEmAndamento = repo.ObterEpisodio("101:ep02");
        Assert.NotNull(epEmAndamento);
        Assert.Equal(EpisodeStatus.EmAndamento, epEmAndamento!.Status);
        Assert.Equal(600_000, epEmAndamento.PlaybackPositionMs);
        Assert.Equal("TDL", epEmAndamento.FonteLegenda);

        // Atualiza reprodução atomicamente acima do limiar de 85%
        Assert.True(repo.AtualizarReproducao("101:ep02", 1_300_000, 1_440_000));
        var atualizado = repo.ObterEpisodio("101:ep02")!;
        Assert.True(atualizado.IsWatched);
        Assert.Equal(EpisodeStatus.Assistido, atualizado.Status);
    }

    [Fact]
    public void CrudCompleto_EmBancoNovo_PersisteObrasAliasesEEpisodios()
    {
        var dbPath = Path.Combine(_tempDir, "ace.db");
        using var repo = new SqliteRepository(dbPath);

        repo.SalvarObra(
            501,
            "Dandadan",
            new SearchProfile(modoDownload: ModoDownload.OnDemand, onDemandJanela: 3));

        var ep = new TrackedEpisode(
            TrackedEpisode.GerarId(501, 1),
            501,
            1.0,
            "2024-10-03T15:00:00Z",
            EpisodeStatus.ProntoParaAssistir,
            ProcessedFilePath: @"D:\Biblioteca\Dandadan\01.mkv");
        repo.SalvarEpisodio(ep);

        Assert.Single(repo.ListarEpisodios(501, EpisodeStatus.ProntoParaAssistir));
        Assert.True(repo.LimparArquivoProcessado(ep.EpisodeId, limparRaw: true));
        Assert.Null(repo.ObterEpisodio(ep.EpisodeId)!.ProcessedFilePath);

        Assert.True(repo.RemoverObra(501));
        Assert.Null(repo.ObterObra(501));
        Assert.Empty(repo.ListarEpisodios(501));
    }
}
