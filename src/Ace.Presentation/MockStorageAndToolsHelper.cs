using Ace.Domain;
using Ace.Ports;

namespace Ace.Presentation;

/// <summary>Auxiliar em memória para operações de armazenamento, ferramentas e atualização no modo mock.</summary>
internal sealed class MockStorageAndToolsHelper
{
    private long _bytesSobras = 1_450_000_000;
    private int _qtdSobras = 2;
    private int _qtdTorrentsOrfaos = 1;

    public Task<DiagnosticoConexaoDownloader> TestarConexaoQbAsync(ConfiguracaoSistema cfg) =>
        Task.FromResult(new DiagnosticoConexaoDownloader(
            true,
            StatusConexaoDownloader.Conectado,
            $"Conexão mock validada em {cfg.QbUrl}",
            "5.0.0-mock",
            cfg.QbUrl));

    public Task<(bool Iniciado, string Mensagem)> IniciarQbGerenciadoAsync(ConfiguracaoSistema cfg) =>
        Task.FromResult((true, $"qBittorrent mock ativo em {cfg.QbUrl}."));

    public DiagnosticoArmazenamentoDisco InspecionarArmazenamento(ConfiguracaoSistema cfg, IEnumerable<TrackedAnimeDto> watchlist)
    {
        var bib = string.IsNullOrWhiteSpace(cfg.LibraryDir) ? @"C:\AceMock\Biblioteca" : cfg.LibraryDir;
        var tmp = string.IsNullOrWhiteSpace(cfg.TempDownloadsDir) ? @"C:\AceMock\Biblioteca_temp_downloads" : cfg.TempDownloadsDir;
        var totalBib = watchlist.Sum(w => Math.Max(0, w.DiskUsageBytes));
        return new DiagnosticoArmazenamentoDisco(
            BytesBiblioteca: totalBib,
            BytesDownloads: _bytesSobras + 420_000_000,
            BytesLivresVolume: 120L * 1024 * 1024 * 1024,
            QtdSobras: _qtdSobras,
            BytesSobras: _bytesSobras,
            QtdTorrentsOrfaos: _qtdTorrentsOrfaos,
            BytesHardlinksCompartilhados: 420_000_000,
            PastaBiblioteca: bib,
            PastaTempDownloads: tmp);
    }

    public ResultadoLimpezaSobrasDisco LimparSobrasDisco()
    {
        var arqs = _qtdSobras;
        var tors = _qtdTorrentsOrfaos;
        var bytes = _bytesSobras;
        _qtdSobras = 0;
        _qtdTorrentsOrfaos = 0;
        _bytesSobras = 0;
        return new ResultadoLimpezaSobrasDisco(arqs, tors, bytes, arqs > 0 ? 1 : 0);
    }

    public ResultadoMigracaoBiblioteca AvaliarMigracao(ConfiguracaoSistema cfg, string novaPasta)
    {
        var atual = string.IsNullOrWhiteSpace(cfg.LibraryDir) ? @"C:\AceMock\Biblioteca" : cfg.LibraryDir;
        if (string.IsNullOrWhiteSpace(novaPasta))
        {
            return new ResultadoMigracaoBiblioteca(false, false, atual, novaPasta, 0, 0, 0, "", "Informe a pasta de destino.");
        }
        return new ResultadoMigracaoBiblioteca(
            true, true, atual, novaPasta.Trim(), 0, 2_000_000_000, 120L * 1024 * 1024 * 1024,
            $"{novaPasta.Trim()}_temp_downloads",
            "Espaço suficiente disponível no destino (simulação mock).");
    }

    public (ResultadoMigracaoBiblioteca Resultado, ConfiguracaoSistema NovaConfig) ExecutarMigracao(
        ConfiguracaoSistema cfg, string novaPasta)
    {
        var av = AvaliarMigracao(cfg, novaPasta);
        if (!av.Success)
        {
            return (av, cfg);
        }
        var atualizada = cfg with { LibraryDir = av.NewLibraryDir, TempDownloadsDir = av.TempDownloadsDir };
        return (av with { MovedFilesCount = 4, Message = $"Migração mock concluída para {av.NewLibraryDir}." }, atualizada);
    }

    public DiagnosticoFerramentasDto DetectarFerramentas() =>
        new(true, @"C:\Mock\bin\qbittorrent\qbittorrent.exe", "portatil",
            true, @"C:\Mock\bin\mpc-hc\mpc-hc64.exe", "portatil",
            true, @"C:\Mock\bin\TradutorLegendas\tdl-cli.exe", "portatil",
            true, @"C:\Mock\bin\mkvtoolnix\mkvmerge.exe", "portatil");

    public Task<ResultadoVerificacaoAtualizacao> VerificarAtualizacaoTradutorAsync() =>
        Task.FromResult(new ResultadoVerificacaoAtualizacao("tradutor", "2.6.0", "2.6.0", false, ModoExecucao: "mock"));

    public Task<PlanoAplicacaoAtualizacao> PrepararAtualizacaoAceAsync(ResultadoVerificacaoAtualizacao r) =>
        Task.FromResult(new PlanoAplicacaoAtualizacao(r.VersaoDisponivel, @"C:\Mock", @"C:\Mock\.staging", @"C:\Mock\.staging\ext", @"C:\Mock\ace.zip", "mock-sha256"));

    public IReadOnlyList<ReleaseCandidateItemDto> ListarCandidatosMock(string episodeId)
    {
        var candPt = new ReleaseCandidate(
            "[AceFansub] Episodio Exemplo - 06 [1080p][HEVC][PT-BR].mkv", "Episodio Exemplo", 6, false,
            "AceFansub", "1080p", "x265", "magnet:?xt=urn:btih:mockpt001", "mockpt001", "2026-10-25T12:00:00Z",
            SizeBytes: 640_000_000, HasPtSub: true);
        var candMulti = new ReleaseCandidate(
            "[SubsPlease] Episodio Exemplo - 06 (1080p) [Multi-Sub].mkv", "Episodio Exemplo", 6, false,
            "SubsPlease", "1080p", "x264", "magnet:?xt=urn:btih:mockmulti002", "mockmulti002", "2026-10-25T11:30:00Z",
            SizeBytes: 1_120_000_000, HasMultiSub: true);
        var candBatch = new ReleaseCandidate(
            "[Erai-raws] Episodio Exemplo 01-12 [Batch][1080p][Multi-Sub]", "Episodio Exemplo", 1, false,
            "Erai-raws", "1080p", "x264", "magnet:?xt=urn:btih:mockbatch003", "mockbatch003", "2026-10-20T10:00:00Z",
            SizeBytes: 8_400_000_000, IsBatch: true, EpisodeStart: 1, EpisodeEnd: 12, HasMultiSub: true);

        return
        [
            ReleaseCandidateItemDto.Criar(candPt, 95, true),
            ReleaseCandidateItemDto.Criar(candMulti, 75, false),
            ReleaseCandidateItemDto.Criar(candBatch, 65, false),
        ];
    }

    public DiagnosticoAmbienteDto ColetarDiagnosticoMock(
        ConfiguracaoSistema cfg,
        SystemStatusDto status,
        IEnumerable<TrackedAnimeDto> watchlist)
    {
        var eps = watchlist.SelectMany(w => w.Episodes).ToArray();
        var porStatus = eps.GroupBy(e => e.Status.ToString())
            .ToDictionary(g => g.Key, g => g.Count(), StringComparer.Ordinal);
        var caminhos = new Dictionary<string, string>(StringComparer.Ordinal)
        {
            ["Biblioteca"] = string.IsNullOrWhiteSpace(cfg.LibraryDir) ? @"C:\AceMock\Biblioteca" : cfg.LibraryDir,
            ["BancoDados"] = string.IsNullOrWhiteSpace(cfg.DbPath) ? @"C:\AceMock\ace.db" : cfg.DbPath,
            ["QbUrl"] = cfg.QbUrl,
            ["QbPassword"] = cfg.QbPassword,
        };
        return new DiagnosticoAmbienteDto(
            InfoVersao.Tag,
            Environment.Version.ToString(),
            Environment.OSVersion.ToString(),
            cfg.DevMode,
            status,
            watchlist.Count(),
            eps.Length,
            porStatus,
            true,
            1_048_576,
            6,
            2_500_000,
            caminhos);
    }

    public ResultadoLimpezaCacheDevDto LimparCacheDevMock() =>
        new(1, 4, "Caches mock de temporada (1 arquivo) e sinopses (4 entradas) limpos.");
}
