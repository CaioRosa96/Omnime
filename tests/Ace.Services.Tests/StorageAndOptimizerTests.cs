using Ace.Domain;
using Ace.Services.Tests.Fakes;

namespace Ace.Services.Tests;

public sealed class StorageAndOptimizerTests
{
    [Fact]
    public void OtimizadorBiblioteca_ConverteCopiasIdenticasEmHardlinkEIgnoraDiferentes()
    {
        var repo = new InMemoryRepositoryFake();
        var fs = new InMemoryFileSystemFake();
        var libDir = @"D:\Biblioteca";

        var raw1 = @"D:\Biblioteca_temp_downloads\Frieren\01.mkv";
        var proc1 = @"D:\Biblioteca\Frieren\01.mkv";
        fs.AdicionarArquivo(raw1, 800_000_000, hashConteudo: "sha_igual", inode: "ino_raw_1");
        fs.AdicionarArquivo(proc1, 800_000_000, hashConteudo: "sha_igual", inode: "ino_copia_1");

        var raw2 = @"D:\Biblioteca_temp_downloads\Frieren\02.mkv";
        var proc2 = @"D:\Biblioteca\Frieren\02.mkv";
        fs.AdicionarArquivo(raw2, 800_000_000, hashConteudo: "sha_raw_2", inode: "ino_raw_2");
        fs.AdicionarArquivo(proc2, 800_000_000, hashConteudo: "sha_remux_tdl", inode: "ino_proc_2");

        repo.SalvarObra(101, "Frieren", new SearchProfile());
        repo.SalvarEpisodio(new TrackedEpisode(
            "101:ep01", 101, 1.0, "2024-01-01T00:00:00Z", EpisodeStatus.ProntoParaAssistir,
            RawFilePath: raw1, ProcessedFilePath: proc1));
        repo.SalvarEpisodio(new TrackedEpisode(
            "101:ep02", 101, 2.0, "2024-01-08T00:00:00Z", EpisodeStatus.ProntoParaAssistir,
            RawFilePath: raw2, ProcessedFilePath: proc2));

        var otimizador = new OtimizadorBibliotecaService(repo, fs, libDir);
        var res = otimizador.DeduplicarHardlinks();

        Assert.Equal(2, res.ArquivosVerificados);
        Assert.Equal(1, res.HardlinksCriados);
        Assert.Equal(800_000_000, res.BytesEconomizados);
        Assert.Equal(1, res.IgnoradosDiferentes);
        Assert.True(fs.ArquivosCompartilhamInode(raw1, proc1));
    }

    [Fact]
    public async Task StorageStatsService_DeduplicaPorInodeELimpaAssistidosProtegendoBatch()
    {
        var repo = new InMemoryRepositoryFake();
        var fs = new InMemoryFileSystemFake();
        var dl = new FakeDownloader();
        var libDir = @"D:\Biblioteca";
        var hashBatch = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb";

        var proc1 = @"D:\Biblioteca\Dungeon Meshi\01.mkv";
        var proc2 = @"D:\Biblioteca\Dungeon Meshi\02.mkv";
        var raw1 = @"D:\Biblioteca_temp_downloads\Dungeon Meshi\01.mkv";
        fs.AdicionarArquivo(raw1, 500_000_000, inode: "ino_shared");
        fs.AdicionarArquivo(proc1, 500_000_000, inode: "ino_shared");
        fs.AdicionarArquivo(proc2, 600_000_000, inode: "ino_ep2");

        repo.SalvarObra(202, "Dungeon Meshi", new SearchProfile());
        repo.SalvarEpisodio(new TrackedEpisode(
            "202:ep01", 202, 1.0, "2024-01-01T00:00:00Z", EpisodeStatus.Assistido,
            TorrentHash: hashBatch, RawFilePath: raw1, ProcessedFilePath: proc1, IsWatched: true));
        repo.SalvarEpisodio(new TrackedEpisode(
            "202:ep02", 202, 2.0, "2024-01-08T00:00:00Z", EpisodeStatus.ProntoParaAssistir,
            TorrentHash: hashBatch, ProcessedFilePath: proc2, IsWatched: false));

        dl.Torrents[hashBatch] = new TorrentStatus(hashBatch, "Batch", "uploading", 1.0);

        var stats = new StorageStatsService(repo, dl, fs, libDir);
        var snap = stats.CalcularEspacoObras(repo.ListarEpisodiosAgrupados());

        Assert.Equal(1_100_000_000, snap.BytesPorObra[202]);
        Assert.Equal(500_000_000, snap.BytesAssistidosPorObra[202]);

        var limpeza = await stats.LimparAssistidosObraAsync(202);
        Assert.Equal(1, limpeza.ArquivosRemovidos);
        Assert.Equal(500_000_000, limpeza.BytesLiberados);
        Assert.False(fs.ArquivoExiste(proc1));
        Assert.True(fs.ArquivoExiste(raw1)); // Torrent compartilhado com ep02 não foi removido!
        Assert.Empty(dl.TorrentsRemovidos);
    }
}
