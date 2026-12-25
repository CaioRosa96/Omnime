using Ace.Domain;
using Ace.Ports;
using Ace.Services;
using Ace.Services.Tests.Fakes;
using Xunit;

namespace Ace.Services.Tests;

public sealed class Bloco6BStorageAndQbTests
{
    private sealed class FakeConfigStore(ConfiguracaoSistema inicial, string? dirBase = null) : IConfigStorePort
    {
        private readonly string _dir = dirBase ?? @"C:\AceProj";
        public ConfiguracaoSistema Config { get; private set; } = inicial;
        public int SalvarChamadas { get; private set; }
        public ConfiguracaoSistema Carregar() => Config;
        public void Salvar(string caminhoEnv, ConfiguracaoSistema config) { SalvarChamadas++; Config = config; }
        public void Resetar() { }
        public string ObterDiretorioProjeto() => _dir;
        public string ObterDiretorioExecucao() => _dir;
        public string ObterDbPath() => Path.Combine(_dir, "ace.db");
        public string ObterCapasDir() => Path.Combine(_dir, "capas");
        public string ObterLogDir() => Path.Combine(_dir, "logs");
        public IReadOnlySet<int> ObterAnimesRecolhidos() => new HashSet<int>();
        public void SalvarAnimesRecolhidos(IEnumerable<int> ids) { }
        public void SalvarTema(string tema) => Config = Config with { Tema = tema };
    }

    private sealed class FakeManagedQb : IManagedQBittorrentPort
    {
        public string ExeDetectado { get; set; } = @"C:\Bin\qbittorrent.exe";
        public bool AlterarCredenciais { get; set; } = true;
        public int ChamadasIniciar { get; private set; }
        public int ChamadasEncerrar { get; private set; }
        public string DetectarExecutavel(string caminhoCustomizado = "") => ExeDetectado;

        public ResultadoPreparacaoQB GarantirPerfilECredenciais(string profileDir, string urlAtual, string usuarioAtual, string senhaAtual)
            => new(urlAtual, "ace", AlterarCredenciais ? "senha_gerada" : senhaAtual, 18080, Path.Combine(profileDir, "qBittorrent.ini"), AlterarCredenciais);

        public (bool Sucesso, string Mensagem) GarantirEmExecucao(string exePath, string profileDir, string url, Func<bool> testarOnline, bool forcar = false)
        {
            ChamadasIniciar++;
            return (true, $"Iniciado em {url}");
        }

        public bool EncerrarSeGerenciado(Func<bool> encerrarApiCallback)
        {
            ChamadasEncerrar++;
            return true;
        }
    }

    [Fact]
    public async Task LimpezaOrfaosService_DeveDeduplicarHardlinksEProtegerEpisodiosAtivos()
    {
        var repo = new InMemoryRepositoryFake();
        var fs = new InMemoryFileSystemFake();
        var dl = new FakeDownloader();
        const string bib = @"C:\Animes\Biblioteca";
        var temp = CaminhosPipeline.ObterPastaTempDownloads(bib);

        var ativoRaw = Path.Combine(temp, "Frieren_01.mkv");
        var ativoProc = Path.Combine(bib, "Frieren", "Frieren - 01.mkv");
        var sobraArq = Path.Combine(temp, "Antigo", "Sobra_99.mkv");

        fs.AdicionarArquivo(ativoRaw, tamanho: 500_000_000, inode: "ntfs:VOL1:001");
        fs.AdicionarArquivo(ativoProc, tamanho: 500_000_000, inode: "ntfs:VOL1:001");
        fs.AdicionarArquivo(sobraArq, tamanho: 300_000_000, inode: "ntfs:VOL1:002");
        fs.GarantirDiretorio(Path.Combine(temp, "Antigo"));

        repo.SalvarEpisodio(new TrackedEpisode(
            "100:1", 100, 1, "2026-01-01T12:00:00Z", EpisodeStatus.ProntoParaAssistir,
            TorrentHash: "hash_ativo", RawFilePath: ativoRaw, ProcessedFilePath: ativoProc, IsWatched: false));
        repo.SalvarEpisodio(new TrackedEpisode(
            "200:1", 200, 1, "2026-01-01T12:00:00Z", EpisodeStatus.Assistido,
            TorrentHash: "hash_orfao", RawFilePath: sobraArq, ProcessedFilePath: null, IsWatched: true));

        dl.Torrents["hash_ativo"] = new TorrentStatus("hash_ativo", "Frieren 01", "uploading", 1.0, temp);
        dl.Torrents["hash_orfao"] = new TorrentStatus("hash_orfao", "Antigo 99", "stalledUP", 1.0, temp);

        var srv = new LimpezaOrfaosService(repo, fs, bib, dl);
        var diag = await srv.InspecionarDiscoAsync();

        Assert.Equal(500_000_000, diag.BytesBiblioteca);
        Assert.Equal(800_000_000, diag.BytesDownloads);
        Assert.Equal(500_000_000, diag.BytesHardlinksCompartilhados);
        Assert.Equal(1, diag.QtdSobras);
        Assert.Equal(300_000_000, diag.BytesSobras);
        Assert.Equal(1, diag.QtdTorrentsOrfaos);

        var res = await srv.LimparSobrasAsync(removerTorrentsOrfaos: true);
        Assert.Equal(1, res.ArquivosRemovidos);
        Assert.Equal(1, res.TorrentsRemovidos);
        Assert.True(fs.ArquivoExiste(ativoRaw));
        Assert.True(fs.ArquivoExiste(ativoProc));
        Assert.False(fs.ArquivoExiste(sobraArq));
        Assert.Contains("hash_orfao", dl.TorrentsRemovidos);
        Assert.DoesNotContain("hash_ativo", dl.TorrentsRemovidos);
    }

    [Fact]
    public void MigradorBibliotecaService_DeveBloquearQuandoEspacoInsuficienteEmOutroVolume()
    {
        var repo = new InMemoryRepositoryFake();
        var fs = new InMemoryFileSystemFake { EspacoLivreSimuladoBytes = 200_000_000 };
        const string orig = @"C:\Biblioteca";
        const string dest = @"D:\BibliotecaNova";

        var epPath = Path.Combine(orig, "Obra", "Ep01.mkv");
        fs.AdicionarArquivo(epPath, tamanho: 500_000_000, inode: "ntfs:VOL1:10");

        var migrador = new MigradorBibliotecaService(fs, repo);
        var res = migrador.MigrarBiblioteca(orig, dest);

        Assert.False(res.Success);
        Assert.False(res.HasEnoughSpace);
        Assert.Equal(0, res.MovedFilesCount);
        Assert.True(fs.ArquivoExiste(epPath));
    }

    [Fact]
    public void MigradorBibliotecaService_DeveMoverArquivosEAtualizarProcessedFilePathNoRepositorio()
    {
        var repo = new InMemoryRepositoryFake();
        var fs = new InMemoryFileSystemFake { EspacoLivreSimuladoBytes = 10L * 1024 * 1024 * 1024 };
        const string orig = @"C:\Biblioteca";
        const string dest = @"D:\BibliotecaNova";

        var epPath = Path.Combine(orig, "Dandadan", "Dandadan - 01.mkv");
        fs.AdicionarArquivo(epPath, tamanho: 450_000_000, inode: "ntfs:VOL1:20");
        repo.SalvarEpisodio(new TrackedEpisode(
            "300:1", 300, 1, "2026-01-01T12:00:00Z", EpisodeStatus.ProntoParaAssistir, ProcessedFilePath: epPath));

        var migrador = new MigradorBibliotecaService(fs, repo);
        var res = migrador.MigrarBiblioteca(orig, dest);
        var novoEpPath = Path.Combine(dest, "Dandadan", "Dandadan - 01.mkv");

        Assert.True(res.Success);
        Assert.Equal(1, res.MovedFilesCount);
        Assert.False(fs.ArquivoExiste(epPath));
        Assert.True(fs.ArquivoExiste(novoEpPath));
        Assert.Equal(novoEpPath, repo.ObterEpisodio("300:1")!.ProcessedFilePath);
    }

    [Fact]
    public async Task GerenciadorQBittorrentService_DeveGerenciarCicloZeroConfigERespeitarModoAvancado()
    {
        var dl = new FakeDownloader();
        var store = new FakeConfigStore(new ConfiguracaoSistema { QbModo = ModoQBittorrent.Gerenciado, QbEncerrarAoSair = true });
        var managed = new FakeManagedQb();
        var srv = new GerenciadorQBittorrentService(managed, store);

        var (ok, prep, _) = await srv.GarantirGerenciadoEmExecucaoAsync(dl);
        Assert.True(ok);
        Assert.NotNull(prep);
        Assert.Equal(1, managed.ChamadasIniciar);
        Assert.Equal(1, store.SalvarChamadas);
        Assert.Equal("senha_gerada", store.Config.QbPassword);

        Assert.True(srv.EncerrarSeGerenciado());
        Assert.Equal(1, managed.ChamadasEncerrar);

        var storeAvancado = new FakeConfigStore(new ConfiguracaoSistema { QbModo = ModoQBittorrent.Avancado });
        var srvAvancado = new GerenciadorQBittorrentService(managed, storeAvancado);
        var (okAvancado, _, _) = await srvAvancado.GarantirGerenciadoEmExecucaoAsync(dl);
        Assert.False(okAvancado);
        Assert.False(srvAvancado.EncerrarSeGerenciado());
    }

    [Fact]
    public async Task LimpezaOrfaosService_ProtegeIncompletosBatchesEPastaCustomizadaEAtualizaSqlite()
    {
        var repo = new InMemoryRepositoryFake();
        var fs = new InMemoryFileSystemFake();
        var dl = new FakeDownloader();
        const string bib = @"C:\Animes\Biblioteca";
        const string tempCustom = @"D:\DownloadsTemp";

        var tempIncompleto = Path.Combine(tempCustom, "AnimeA", "ep03.mkv.!qb");
        var tempBatchWatched = Path.Combine(tempCustom, "AnimeBatch", "ep01.mkv");
        var tempBatchAtivo = Path.Combine(tempCustom, "AnimeBatch", "ep02.mkv");
        var tempAssistidoLimpo = Path.Combine(tempCustom, "AnimeC", "ep01.mkv");
        var bibProcC = Path.Combine(bib, "AnimeC", "ep01.mkv");
        var bibOrfao = Path.Combine(bib, "Removido", "ep99.mkv");

        fs.AdicionarArquivo(tempIncompleto, tamanho: 100_000_000);
        fs.AdicionarArquivo(tempBatchWatched, tamanho: 200_000_000);
        fs.AdicionarArquivo(tempBatchAtivo, tamanho: 200_000_000);
        fs.AdicionarArquivo(tempAssistidoLimpo, tamanho: 150_000_000);
        fs.AdicionarArquivo(bibProcC, tamanho: 150_000_000);
        fs.AdicionarArquivo(bibOrfao, tamanho: 250_000_000);

        repo.SalvarObra(10, "AnimeA", new SearchProfile());
        repo.SalvarObra(20, "AnimeBatch", new SearchProfile());
        repo.SalvarObra(30, "AnimeC", new SearchProfile());

        repo.SalvarEpisodio(new TrackedEpisode(
            "10:3", 10, 3, "2026-01-01T12:00:00Z", EpisodeStatus.Baixando, TorrentHash: "h_a3"));
        repo.SalvarEpisodio(new TrackedEpisode(
            "20:1", 20, 1, "2026-01-01T12:00:00Z", EpisodeStatus.Assistido,
            TorrentHash: "h_batch", RawFilePath: tempBatchWatched, IsWatched: true));
        repo.SalvarEpisodio(new TrackedEpisode(
            "20:2", 20, 2, "2026-01-01T12:00:00Z", EpisodeStatus.Baixando,
            TorrentHash: "h_batch", RawFilePath: tempBatchAtivo, IsWatched: false));
        repo.SalvarEpisodio(new TrackedEpisode(
            "30:1", 30, 1, "2026-01-01T12:00:00Z", EpisodeStatus.Assistido,
            TorrentHash: "h_c1", RawFilePath: tempAssistidoLimpo, ProcessedFilePath: bibProcC, IsWatched: true));

        var srv = new LimpezaOrfaosService(repo, fs, bib, dl, tempCustom);
        var diag = await srv.InspecionarDiscoAsync();

        Assert.Equal(Path.GetFullPath(tempCustom), diag.PastaTempDownloads);
        Assert.Equal(1, diag.QtdSobras);
        Assert.Equal(1, diag.QuantidadeSobrasTempAssistidos);
        Assert.Equal(1, diag.QuantidadeOrfaosBiblioteca);

        var res = await srv.LimparSobrasAsync(incluirSobrasTemp: true, incluirOrfaosBiblioteca: true, removerTorrentsOrfaos: false);
        Assert.Equal(2, res.ArquivosRemovidos);
        Assert.Equal(1, res.ArquivosBibliotecaRemovidos);
        Assert.Equal(1, res.EpisodiosAtualizados);

        Assert.True(fs.ArquivoExiste(tempIncompleto));
        Assert.True(fs.ArquivoExiste(tempBatchWatched));
        Assert.True(fs.ArquivoExiste(tempBatchAtivo));
        Assert.False(fs.ArquivoExiste(tempAssistidoLimpo));
        Assert.False(fs.ArquivoExiste(bibOrfao));
        Assert.Null(repo.ObterEpisodio("30:1")!.RawFilePath);
        Assert.Equal(bibProcC, repo.ObterEpisodio("30:1")!.ProcessedFilePath);
    }

    [Fact]
    public async Task GerenciadorQBittorrentService_RecarregaCredenciaisAntesDeSondarEAsseguraPipeline()
    {
        var dlAntigo = new FakeDownloader { Online = false };
        var dlNovo = new FakeDownloader { Online = false };
        var store = new FakeConfigStore(new ConfiguracaoSistema { QbModo = ModoQBittorrent.Gerenciado, QbPassword = "" });
        var managed = new FakeManagedQb { AlterarCredenciais = true };
        var recarregadoChamado = false;

        var srv = new GerenciadorQBittorrentService(
            managed,
            store,
            recarregarDownloader: _ =>
            {
                recarregadoChamado = true;
                dlNovo.Online = true;
                return dlNovo;
            },
            obterDownloaderAtual: () => recarregadoChamado ? dlNovo : dlAntigo);

        Assert.True(await srv.AssegurarDownloaderParaPipelineAsync(dlAntigo));
        Assert.True(recarregadoChamado);
        Assert.Equal(1, managed.ChamadasIniciar);
    }

    [Fact]
    public async Task MigradorBibliotecaService_MigraTempDownloadsMoveTorrentsEAtualizaRawFilePath()
    {
        var repo = new InMemoryRepositoryFake();
        var fs = new InMemoryFileSystemFake { EspacoLivreSimuladoBytes = 10L * 1024 * 1024 * 1024 };
        var dl = new FakeDownloader();
        const string origBib = @"C:\Orig\Biblioteca";
        const string destBib = @"D:\Novo\Biblioteca";
        var origTemp = CaminhosPipeline.ObterPastaTempDownloads(origBib);
        var destTemp = CaminhosPipeline.ObterPastaTempDownloads(destBib);

        var epProc = Path.Combine(origBib, "Frieren", "Frieren - 01.mkv");
        var epRaw = Path.Combine(origTemp, "Frieren", "Frieren_01.mkv");
        fs.AdicionarArquivo(epProc, tamanho: 300_000_000);
        fs.AdicionarArquivo(epRaw, tamanho: 300_000_000);
        dl.Torrents["h_mig"] = new TorrentStatus("h_mig", "Frieren 01", "stalledUP", 1.0, Path.Combine(origTemp, "Frieren"));
        repo.SalvarEpisodio(new TrackedEpisode(
            "101:1", 101, 1, "2026-01-01T12:00:00Z", EpisodeStatus.ProntoParaAssistir,
            TorrentHash: "h_mig", RawFilePath: epRaw, ProcessedFilePath: epProc));

        var migrador = new MigradorBibliotecaService(fs, repo, dl);
        Assert.True(migrador.PossuiArquivosParaMigrar(origBib));

        var res = await migrador.MigrarBibliotecaAsync(origBib, destBib);
        Assert.True(res.Success);
        Assert.Equal(2, res.MovedFilesCount);
        Assert.Equal(Path.Combine(destBib, "Frieren", "Frieren - 01.mkv"), repo.ObterEpisodio("101:1")!.ProcessedFilePath);
        Assert.Equal(Path.Combine(destTemp, "Frieren", "Frieren_01.mkv"), repo.ObterEpisodio("101:1")!.RawFilePath);
    }

    [Fact]
    public async Task GerenciadorQBittorrentService_NaoIniciaNemGravaPerfilNoBootEmInstalacaoVirgem()
    {
        var dirVirgem = Path.Combine(Path.GetTempPath(), "ace_qb_virgem_" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(dirVirgem);
        try
        {
            var dl = new FakeDownloader();
            var cfg = new ConfiguracaoSistema { QbModo = ModoQBittorrent.Gerenciado, OnboardingDispensado = false };
            var store = new FakeConfigStore(cfg, dirVirgem);
            var managed = new FakeManagedQb();
            var srv = new GerenciadorQBittorrentService(managed, store);

            var (iniciadoVirgem, _, _) = await srv.GarantirGerenciadoNoBootAsync(dl, cfg);
            Assert.False(iniciadoVirgem);
            Assert.Equal(0, managed.ChamadasIniciar);
            Assert.Equal(0, store.SalvarChamadas);

            // Após existir preferencias.json (instalação já configurada), o boot gerenciado deve operar normalmente.
            await File.WriteAllTextAsync(Path.Combine(dirVirgem, "preferencias.json"), "{}");
            var (iniciadoConfigurado, _, _) = await srv.GarantirGerenciadoNoBootAsync(dl, cfg);
            Assert.True(iniciadoConfigurado);
            Assert.Equal(1, managed.ChamadasIniciar);
        }
        finally
        {
            try { if (Directory.Exists(dirVirgem)) { Directory.Delete(dirVirgem, recursive: true); } }
            catch { /* Ignora limpeza transitória. */ }
        }
    }
}
