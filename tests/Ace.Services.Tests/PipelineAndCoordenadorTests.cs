using Ace.Domain;
using Ace.Services.Tests.Fakes;

namespace Ace.Services.Tests;

public sealed class PipelineAndCoordenadorTests
{
    [Fact]
    public async Task CicloCompleto_PromoverBuscarProcessarEReproduzir_EmiteEventosEAvancaJanela()
    {
        var repo = new InMemoryRepositoryFake();
        var fs = new InMemoryFileSystemFake();
        var indexer = new FakeIndexer();
        var dl = new FakeDownloader();
        var post = new FakePostProcessor(fs) { SkipAsOriginalPt = true };
        var player = new FakePlayer();
        var eventos = new List<AppEvent>();

        var libDir = @"D:\Biblioteca";
        var agora = new DateTimeOffset(2025, 4, 15, 15, 0, 0, TimeSpan.Zero);

        repo.SalvarObra(101, "Dandadan", new SearchProfile(preferredGroups: ["SubsPlease"], resolution: "1080p"));
        repo.SalvarEpisodio(new TrackedEpisode(
            "101:ep01", 101, 1.0, agora.AddHours(-2).ToString("O"), EpisodeStatus.AguardandoExibicao));

        var hash = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
        indexer.UltimosLancamentos.Add(
            ReleaseParser.ParseRelease("[SubsPlease] Dandadan - 01 (1080p) [PT-BR]", $"magnet:?xt=urn:btih:{hash}", hash)!);

        var pipeline = new PipelineEpisodiosService(repo, indexer, dl, post, fs, libDir);
        var playerMgr = new GerenciadorPlayerService(repo, player, fs, libDir, e => eventos.Add(e), downloader: dl);
        using var coord = new CoordenadorCicloPipelineService(repo, pipeline, playerMgr, e => eventos.Add(e));

        // Ciclo 1: promove ep01 -> busca -> inicia download
        var resumo1 = await coord.ExecutarCicloSchedulerAsync(agora);
        Assert.Equal(1, resumo1["promovidos"]);
        Assert.Equal(1, resumo1["buscados"]);
        Assert.Equal(EpisodeStatus.Baixando, repo.ObterEpisodio("101:ep01")!.Status);

        // Simula conclusão do torrent em seed
        var rawFile = @"D:\Biblioteca_temp_downloads\Dandadan\Dandadan - 01.mkv";
        fs.AdicionarArquivo(rawFile, 900_000_000);
        dl.Torrents[hash] = new TorrentStatus(hash, "Dandadan - 01", "uploading", 1.0, @"D:\Biblioteca_temp_downloads\Dandadan");
        dl.Arquivos[hash] = [new(0, "Dandadan - 01.mkv", rawFile, 900_000_000, 1.0, 1)];

        // Ciclo 2: detecta seed -> hardlink ORIGINAL_PT na biblioteca -> PRONTO_PARA_ASSISTIR
        var resumo2 = await coord.ExecutarCicloSchedulerAsync(agora);
        Assert.Equal(1, resumo2["processados"]);
        var epPronto = repo.ObterEpisodio("101:ep01")!;
        Assert.Equal(EpisodeStatus.ProntoParaAssistir, epPronto.Status);
        Assert.Equal("ORIGINAL_PT", epPronto.FonteLegenda);
        Assert.True(fs.ArquivoExiste(epPronto.ProcessedFilePath!));

        // Reproduz e atinge >= 85% -> ASSISTIDO
        Assert.True(await playerMgr.ReproduzirEpisodioAsync("101:ep01"));
        player.Session = new PlayerSessionStatus(true, epPronto.ProcessedFilePath, 900_000, 1_000_000, 2);
        var monitorado = await playerMgr.MonitorarSessaoPlayerAtivaAsync();
        Assert.NotNull(monitorado);
        Assert.True(monitorado!.IsWatched);
        Assert.Equal(EpisodeStatus.Assistido, monitorado.Status);
        Assert.Contains(eventos, e => e is CicloConcluido);
    }

    [Fact]
    public async Task TradutorSinopsesService_DeduplicaChamadasConcorrentes()
    {
        var translator = new FakeSynopsisTranslator();
        var svc = new TradutorSinopsesService(translator);

        var t1 = svc.TraduzirSinopseAsync(777, "Original synopsis");
        var t2 = svc.TraduzirSinopseAsync(777, "Original synopsis");
        var resultados = await Task.WhenAll(t1, t2);

        Assert.Equal("Sinopse traduzida.", resultados[0]);
        Assert.Equal("Sinopse traduzida.", resultados[1]);
        Assert.Equal(1, translator.Chamadas);
        Assert.Equal("Sinopse traduzida.", svc.ObterTraducaoCache(777, "Original synopsis"));
    }

    [Fact]
    public async Task AgendadorCiclos_ExecutaComPeriodicTimerECancelaSemExcecoes()
    {
        var execucoes = 0;
        var atingiuDois = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);

        await using var agendador = new AgendadorCiclos(_ =>
        {
            if (Interlocked.Increment(ref execucoes) >= 2)
            {
                atingiuDois.TrySetResult();
            }
            return Task.CompletedTask;
        });

        agendador.Iniciar(TimeSpan.FromMilliseconds(25), TimeSpan.Zero);
        var concluido = await Task.WhenAny(atingiuDois.Task, Task.Delay(TimeSpan.FromSeconds(5)));
        await agendador.PararAsync();

        Assert.Same(atingiuDois.Task, concluido);
        Assert.False(agendador.Ativo);
    }
}
