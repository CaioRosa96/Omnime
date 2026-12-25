using Ace.Domain;
using Ace.Services;
using Ace.Services.Tests.Fakes;
using Xunit;

namespace Ace.Services.Tests;

public sealed class Bloco6DBatchAndPtTests
{
    [Fact]
    public async Task ReconciliadorBatchLocalService_DeveMapearBatchLocalCriarHardlinkESemTocarNoSeed()
    {
        var repo = new InMemoryRepositoryFake();
        var dl = new FakeDownloader();
        var fs = new InMemoryFileSystemFake();
        var pp = new FakePostProcessor(fs) { SkipAsOriginalPt = true };

        const string bib = @"C:\Animes\Biblioteca";
        var pastaTemp = CaminhosPipeline.ObterPastaTempDownloads(bib, "Sousou no Frieren");
        var rawEp1 = Path.Combine(pastaTemp, "[SubsPlease] Sousou no Frieren - 01 (1080p).mkv");
        var rawEp2 = Path.Combine(pastaTemp, "[SubsPlease] Sousou no Frieren - 02 (1080p).mkv");
        var extraNcop = Path.Combine(pastaTemp, "[SubsPlease] Sousou no Frieren - NCOP1.mkv");
        var erradoOld = Path.Combine(bib, "Sousou no Frieren", "Ep_Errado_09.mkv");

        fs.AdicionarArquivo(rawEp1, tamanho: 600_000_000, hashConteudo: "hash1", inode: "ntfs:B1:1");
        fs.AdicionarArquivo(rawEp2, tamanho: 620_000_000, hashConteudo: "hash2", inode: "ntfs:B1:2");
        fs.AdicionarArquivo(extraNcop, tamanho: 90_000_000, hashConteudo: "ncop", inode: "ntfs:B1:3");
        fs.AdicionarArquivo(erradoOld, tamanho: 500_000_000, hashConteudo: "old9", inode: "ntfs:B1:9");

        repo.SalvarObra(10, "Sousou no Frieren", new SearchProfile());
        repo.SalvarEpisodio(new TrackedEpisode(
            "10:1", 10, 1, "2025-01-01T12:00:00Z", EpisodeStatus.ProntoParaAssistir,
            RawFilePath: Path.Combine(pastaTemp, "Ep09_Errado.mkv"), ProcessedFilePath: erradoOld, FonteLegenda: "ORIGINAL_PT"));
        repo.SalvarEpisodio(new TrackedEpisode(
            "10:2", 10, 2, "2025-01-08T12:00:00Z", EpisodeStatus.NaJanelaDeBusca));

        var reconciliador = new ReconciliadorBatchLocalService(repo, dl, pp, fs, bib);
        var res = await reconciliador.ReconciliarObraAsync(10);

        Assert.Equal(2, res.ArquivosMapeados);
        Assert.Equal(1, res.EpisodiosCorrigidos);
        Assert.Equal(1, res.EpisodiosVinculados);

        var ep1 = repo.ObterEpisodio("10:1")!;
        var ep2 = repo.ObterEpisodio("10:2")!;
        Assert.Equal(EpisodeStatus.ProntoParaAssistir, ep1.Status);
        Assert.Equal("ORIGINAL_PT", ep1.FonteLegenda);
        Assert.Equal(rawEp1, ep1.RawFilePath);
        Assert.True(fs.ArquivosCompartilhamInode(rawEp1, ep1.ProcessedFilePath!));
        Assert.False(fs.ArquivoExiste(erradoOld));

        Assert.Equal(EpisodeStatus.ProntoParaAssistir, ep2.Status);
        Assert.True(fs.ArquivoExiste(rawEp2));
        Assert.True(fs.ArquivosCompartilhamInode(rawEp2, ep2.ProcessedFilePath!));
    }

    [Fact]
    public async Task SubstituicaoPtService_DeveBuscarEnfileirarFinalizarAtomicamenteECancelarProtegendoBatch()
    {
        var repo = new InMemoryRepositoryFake();
        var indexer = new FakeIndexer();
        var dl = new FakeDownloader();
        var fs = new InMemoryFileSystemFake();

        const string bib = @"C:\Animes\Biblioteca";
        var arquivoTdlAntigo = Path.Combine(bib, "Dandadan", "Dandadan - 01 [TDL].mkv");
        var arquivoPtTemp = Path.Combine(CaminhosPipeline.ObterPastaTempDownloads(bib, "Dandadan"), "Dandadan - 01 [PT-BR].mkv");
        fs.AdicionarArquivo(arquivoTdlAntigo, tamanho: 450_000_000, hashConteudo: "tdl1", inode: "ntfs:S1:1");
        fs.AdicionarArquivo(arquivoPtTemp, tamanho: 520_000_000, hashConteudo: "pt1", inode: "ntfs:S1:2");

        repo.SalvarObra(20, "Dandadan", new SearchProfile(preferredGroups: [], resolution: "1080p", targetSubtitleLang: "pt-br"));
        repo.SalvarEpisodio(new TrackedEpisode(
            "20:1", 20, 1, "2025-01-01T12:00:00Z", EpisodeStatus.ProntoParaAssistir,
            TorrentHash: "hash_tdl_1", ProcessedFilePath: arquivoTdlAntigo, FonteLegenda: "TDL"));

        var candPt = new ReleaseCandidate(
            "[AceSub] Dandadan - 01 [1080p][PT-BR].mkv", "Dandadan", 1, false,
            "AceSub", "1080p", "x264", "magnet:?xt=urn:btih:hash_pt_1", "hash_pt_1", "2025-01-02T12:00:00Z", HasPtSub: true);
        indexer.PorTermo["Dandadan"] = [candPt];

        var srv = new SubstituicaoPtService(repo, indexer, dl, fs, bib);
        var (encontrado, erro) = await srv.BuscarReleasePtAsync("20:1");
        Assert.NotNull(encontrado);
        Assert.Null(erro);

        var iniciado = await srv.IniciarSubstituicaoAsync("20:1", encontrado!);
        Assert.True(iniciado!.EmSubstituicao);
        Assert.True(fs.ArquivoExiste(arquivoTdlAntigo));

        dl.Torrents["hash_pt_1"] = new TorrentStatus("hash_pt_1", "Dandadan PT", "uploading", 1.0, Path.GetDirectoryName(arquivoPtTemp)!);
        dl.Arquivos["hash_pt_1"] = [new(0, "Dandadan - 01 [PT-BR].mkv", arquivoPtTemp, 520_000_000, progress: 1.0)];

        var concluidos = await srv.ProcessarSubstituicoesAtivasAsync();
        Assert.Single(concluidos);
        var epFinal = repo.ObterEpisodio("20:1")!;
        Assert.False(epFinal.EmSubstituicao);
        Assert.Equal("ORIGINAL_PT", epFinal.FonteLegenda);
        Assert.False(fs.ArquivoExiste(arquivoTdlAntigo));
        Assert.True(fs.ArquivoExiste(epFinal.ProcessedFilePath!));

        // Cancelamento não pode remover torrent compartilhado em Batch por outro episódio.
        repo.SalvarEpisodio(new TrackedEpisode(
            "20:2", 20, 2, "2025-01-08T12:00:00Z", EpisodeStatus.ProntoParaAssistir,
            TorrentHash: "hash_shared", ProcessedFilePath: Path.Combine(bib, "Dandadan", "Dandadan - 02.mkv"), FonteLegenda: "TDL"));
        repo.SalvarEpisodio(new TrackedEpisode(
            "20:3", 20, 3, "2025-01-15T12:00:00Z", EpisodeStatus.Baixando, TorrentHash: "hash_batch_pt"));
        var candBatchPt = new ReleaseCandidate(
            "[AceSub] Dandadan 01-12 [Batch][1080p][PT-BR]", "Dandadan", 2, false,
            "AceSub", "1080p", "x264", "magnet:?xt=urn:btih:hash_batch_pt", "hash_batch_pt", "2025-01-20T12:00:00Z",
            IsBatch: true, EpisodeStart: 1, EpisodeEnd: 12, HasPtSub: true);

        await srv.IniciarSubstituicaoAsync("20:2", candBatchPt);
        await srv.CancelarSubstituicaoAsync("20:2");
        Assert.DoesNotContain("hash_batch_pt", dl.TorrentsRemovidos);
        Assert.Equal("hash_shared", repo.ObterEpisodio("20:2")!.TorrentHash);
    }
}
