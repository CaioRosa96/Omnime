using Ace.Domain;
using Ace.Ports;

namespace Ace.Presentation;

/// <summary>Controlador em memória determinístico para modo --mock, inspeção visual e testes.</summary>
public sealed class MockAppController : IAppControllerPort
{
    private readonly List<AnimeSeasonCardDto> _grade = MockSeedData.CriarGradeInicial();
    private readonly List<AnimeSeasonCardDto> _extrasGlobal = MockSeedData.CriarCatalogoBuscaGlobalExtra();
    private readonly List<TrackedAnimeDto> _watchlist = MockSeedData.CriarWatchlistInicial();
    private readonly HashSet<int> _recolhidos = [];
    private readonly List<string> _logs = [];
    private readonly MockStorageAndToolsHelper _helper = new();
    private readonly MockCatalogAndEpisodeHelper _catHelper = new();
    private ConfiguracaoSistema _config = new() { DevMode = true, AutoTranslateSynopses = false, Tema = ThemeTokens.TemaEscuro };
    private string _nivelLog = "INFO";
    private bool _schedulerAtivo = true;

    public event Action<string>? LogEmitido;
    public event Action<(int Buscados, int Processados)>? CicloConcluido;
    public event Action? EstadoAtualizado;

    public bool InicializacaoInicialConcluida => true;

    public MockAppController() => RegistrarLog("[MOCK] Controlador ACE iniciado em modo de demonstração.");
    public void Iniciar() => RegistrarLog("[MOCK] Agendador de demonstração pronto.");
    public Task<IReadOnlyList<AnimeSeasonCardDto>> CarregarTemporadaCacheAsync(CancellationToken ct = default) => Task.FromResult<IReadOnlyList<AnimeSeasonCardDto>>(_grade.ToArray());
    public Task<IReadOnlyList<AnimeSeasonCardDto>> SincronizarTemporadaAsync(CancellationToken ct = default) => SincronizarTemporadaAsync(null, null, false, ct);
    public Task<IReadOnlyList<AnimeSeasonCardDto>> SincronizarTemporadaAsync(string? season, int? year, CancellationToken ct = default) => SincronizarTemporadaAsync(season, year, false, ct);
    public Task<IReadOnlyList<AnimeSeasonCardDto>> SincronizarTemporadaAsync(string? season, int? year, bool forcarRede, CancellationToken ct = default)
    {
        RegistrarLog($"[MOCK] Temporada {ProfileOptions.NormalizarEstacao(season)} {year ?? DateTime.Now.Year} sincronizada.");
        EstadoAtualizado?.Invoke();
        return Task.FromResult<IReadOnlyList<AnimeSeasonCardDto>>(_grade.ToArray());
    }

    public Task<IReadOnlyList<AnimeSeasonCardDto>> BuscarAnimesGlobalAsync(string query, int page = 1, CancellationToken ct = default)
    {
        var termo = (query ?? string.Empty).Trim();
        var idsSeguidos = _watchlist.Select(w => w.AnilistId).ToHashSet();
        var todos = _grade.Concat(_extrasGlobal)
            .Where(a => string.IsNullOrEmpty(termo) || a.Title.Contains(termo, StringComparison.OrdinalIgnoreCase))
            .Select(a => a with { IsTracked = idsSeguidos.Contains(a.AnilistId) }).ToArray();
        return Task.FromResult<IReadOnlyList<AnimeSeasonCardDto>>(todos);
    }

    public Task<string?> TraduzirSinopseAsync(int anilistId, string sinopseOriginal, CancellationToken ct = default)
        => Task.FromResult<string?>(string.IsNullOrWhiteSpace(sinopseOriginal) ? null : $"[PT-BR] {sinopseOriginal}");

    public Task<string?> BaixarCapaAsync(int anilistId, string? coverUrl, CancellationToken ct = default) => Task.FromResult<string?>(null);
    public IReadOnlyList<TrackedAnimeDto> ListarWatchlistSnapshot() => _watchlist.Select(w => w with { IsCollapsed = _recolhidos.Contains(w.AnilistId) }).ToArray();
    public Task AdicionarAWatchlistAsync(int anilistId, CancellationToken ct = default) => AdicionarAWatchlistAsync(anilistId, new SearchProfile(), ct);
    public Task AdicionarAWatchlistAsync(int anilistId, SearchProfile perfilInicial, CancellationToken ct = default)
    {
        _catHelper.Adicionar(_grade, _extrasGlobal, _watchlist, anilistId, perfilInicial, RegistrarLog);
        EstadoAtualizado?.Invoke();
        return Task.CompletedTask;
    }

    public Task RemoverDaWatchlistAsync(int anilistId, CancellationToken ct = default)
    {
        _catHelper.Remover(_grade, _watchlist, anilistId, RegistrarLog);
        EstadoAtualizado?.Invoke();
        return Task.CompletedTask;
    }

    public bool AtualizarPerfilBusca(int anilistId, SearchProfile novoPerfil)
    {
        var ok = _catHelper.AtualizarPerfil(_watchlist, anilistId, novoPerfil, RegistrarLog);
        if (ok) { EstadoAtualizado?.Invoke(); }
        return ok;
    }

    public IReadOnlySet<int> ObterAnimesRecolhidos() => _recolhidos.ToHashSet();
    public void SalvarAnimesRecolhidos(IEnumerable<int> ids) { _recolhidos.Clear(); foreach (var id in ids) { _recolhidos.Add(id); } }
    public Task<ResultadoReconciliacaoBatch> ReconciliarBatchObraAsync(int anilistId, string? pastaExtra = null, CancellationToken ct = default)
    {
        var res = _catHelper.ReconciliarBatchMock(_watchlist, anilistId, RegistrarLog);
        EstadoAtualizado?.Invoke();
        return Task.FromResult(res);
    }

    public Task ExecutarCicloAgoraAsync(CancellationToken ct = default) { RegistrarLog("[MOCK] Ciclo simulado concluído."); CicloConcluido?.Invoke((0, 0)); EstadoAtualizado?.Invoke(); return Task.CompletedTask; }
    public Task BuscarEpisodioManualAsync(string episodeId, CancellationToken ct = default) => EditarEpAsync(episodeId, ep => ep with { Status = EpisodeUiStatus.Baixando, ErrorMessage = null, DownloadProgressPercent = 15 });
    public Task ReproduzirEpisodioAsync(string episodeId, CancellationToken ct = default) => ReproduzirEpisodioAsync(episodeId, false, ct);
    public Task ReproduzirEpisodioAsync(string episodeId, bool fromBeginning, CancellationToken ct = default) => EditarEpAsync(episodeId, ep => ep with { Status = EpisodeUiStatus.EmAndamento, PlaybackPositionMs = fromBeginning ? 0 : ep.PlaybackPositionMs, ProgressRatio = fromBeginning ? 0.0 : Math.Max(0.25, ep.ProgressRatio) });
    public Task AlternarAssistidoAsync(string episodeId, bool watched, CancellationToken ct = default) => EditarEpAsync(episodeId, ep => ep with { IsWatched = watched, Status = watched ? EpisodeUiStatus.Assistido : EpisodeUiStatus.Pronto, ProgressRatio = watched ? 1.0 : 0.0 });
    public Task<(bool Concluido, bool Excluido, string Mensagem)> ConcluirEpisodioAsync(string episodeId, bool excluirVideo, bool sempreExcluir = false, CancellationToken ct = default)
    {
        if (sempreExcluir) { _config = _config with { AutoDeleteWatchedVideo = true }; }
        EditarEpAsync(episodeId, ep => ep with { IsWatched = true, Status = EpisodeUiStatus.Assistido, ProgressRatio = 1.0, ProcessedFilePath = excluirVideo ? null : ep.ProcessedFilePath });
        return Task.FromResult((true, excluirVideo, excluirVideo ? "Episódio concluído e arquivo removido (mock)." : "Episódio marcado como assistido (mock)."));
    }
    public bool AbrirPastaEpisodio(string episodeId) => true;
    public Task ResetarErroEpisodioAsync(string episodeId, CancellationToken ct = default) { EditarEpAsync(episodeId, ep => ep with { Status = EpisodeUiStatus.Buscando, ErrorMessage = null, RetryCount = 0 }); RegistrarLog($"[DEV] Erro resetado para {episodeId}."); return Task.CompletedTask; }
    public Task<IReadOnlyList<ReleaseCandidateItemDto>> ListarCandidatosEpisodioAsync(string episodeId, CancellationToken ct = default) => Task.FromResult(_helper.ListarCandidatosMock(episodeId));
    public Task EnfileirarReleaseManualAsync(string episodeId, ReleaseCandidate candidato, CancellationToken ct = default) { EditarEpAsync(episodeId, ep => ep with { Status = EpisodeUiStatus.Baixando, ErrorMessage = null, TorrentHash = candidato.TorrentHash, DownloadProgressPercent = 5 }); RegistrarLog($"[MOCK] Release manual enfileirado: {candidato.RawTitle}"); return Task.CompletedTask; }
    public Task ForcarTraducaoEpisodioAsync(string episodeId, CancellationToken ct = default) { _catHelper.ForcarTraducaoMock(_watchlist, episodeId, RegistrarLog); EstadoAtualizado?.Invoke(); return Task.CompletedTask; }
    public Task<(ReleaseCandidate? Candidato, string? Erro)> BuscarCandidatoSubstituicaoPtAsync(string episodeId, CancellationToken ct = default)
        => Task.FromResult<(ReleaseCandidate?, string?)>((new ReleaseCandidate("[Mock-PT] Ep 01 [PT-BR].mkv", "Ep", 1, false, "MockPT", "1080p", "x264", "magnet:?xt=urn:btih:ptmock1234567890", "ptmock1234567890", "", SizeBytes: 420_000_000, HasPtSub: true), null));
    public Task<(bool Iniciado, string Mensagem)> ConfirmarSubstituicaoPtAsync(string episodeId, ReleaseCandidate candidato, CancellationToken ct = default) { var r = _catHelper.IniciarSubstituicaoPtMock(_watchlist, episodeId, RegistrarLog); EstadoAtualizado?.Invoke(); return Task.FromResult(r); }
    public Task<(bool Iniciado, string Mensagem)> BuscarEIniciarSubstituicaoPtAsync(string episodeId, CancellationToken ct = default) { var r = _catHelper.IniciarSubstituicaoPtMock(_watchlist, episodeId, RegistrarLog); EstadoAtualizado?.Invoke(); return Task.FromResult(r); }
    public Task CancelarSubstituicaoPtAsync(string episodeId, CancellationToken ct = default) { _catHelper.CancelarSubstituicaoPtMock(_watchlist, episodeId, RegistrarLog); EstadoAtualizado?.Invoke(); return Task.CompletedTask; }

    public Task<ResultadoOtimizacaoBiblioteca> OtimizarHardlinksAsync(CancellationToken ct = default) => Task.FromResult(new ResultadoOtimizacaoBiblioteca(0, 0, 0, 0, 0, [], "Biblioteca verificada (0 arquivo(s))."));
    public Task<DiagnosticoArmazenamentoDisco> InspecionarArmazenamentoAsync(CancellationToken ct = default) => Task.FromResult(_helper.InspecionarArmazenamento(_config, _watchlist));
    public Task<ResultadoLimpezaSobrasDisco> LimparSobrasDiscoAsync(bool removerTorrentsOrfaos = true, CancellationToken ct = default) => LimparSobrasDiscoAsync(true, false, removerTorrentsOrfaos, ct);
    public Task<ResultadoLimpezaSobrasDisco> LimparSobrasDiscoAsync(bool incluirSobrasTemp, bool incluirOrfaosBiblioteca, bool removerTorrentsOrfaos = true, CancellationToken ct = default) { var res = _helper.LimparSobrasDisco(); RegistrarLog($"[MOCK] Sobras limpas: {res.ArquivosRemovidos} arquivo(s)."); EstadoAtualizado?.Invoke(); return Task.FromResult(res); }
    public bool PossuiArquivosParaMigrar(string pastaOrigem) => false;
    public Task<ResultadoMigracaoBiblioteca> MigrarTempDownloadsLegadoAsync(CancellationToken ct = default) => Task.FromResult(new ResultadoMigracaoBiblioteca(true, true, _config.LibraryDir, _config.LibraryDir, 0, 0, 1, _config.TempDownloadsDir, "Nenhuma pasta legada encontrada (mock)."));
    public ResultadoMigracaoBiblioteca AvaliarMigracaoBiblioteca(string novaPasta) => _helper.AvaliarMigracao(_config, novaPasta);
    public Task<ResultadoMigracaoBiblioteca> MigrarBibliotecaAsync(string novaPasta, CancellationToken ct = default) { var (res, novaCfg) = _helper.ExecutarMigracao(_config, novaPasta); _config = novaCfg; RegistrarLog($"[MOCK] {res.Message}"); EstadoAtualizado?.Invoke(); return Task.FromResult(res); }
    public Task<(int Removidos, long BytesLiberados, string Mensagem)> LimparAssistidosObraAsync(int anilistId, CancellationToken ct = default) { var r = _catHelper.LimparAssistidosObra(_watchlist, anilistId, RegistrarLog); if (r.Removidos > 0) { EstadoAtualizado?.Invoke(); } return Task.FromResult(r); }

    public async Task<(int Removidos, long BytesLiberados, string Mensagem)> LimparTodosAssistidosAsync(CancellationToken ct = default)
    {
        var totArqs = 0; long totBytes = 0;
        foreach (var id in _watchlist.Select(w => w.AnilistId).ToArray()) { var r = await LimparAssistidosObraAsync(id, ct).ConfigureAwait(false); totArqs += r.Removidos; totBytes += r.BytesLiberados; }
        return (totArqs, totBytes, $"Limpeza global mock: {totArqs} vídeo(s) removido(s) ({Formatadores.FormatarTamanhoBytes(totBytes)}).");
    }

    public bool AbrirPastaBiblioteca(int? anilistId = null) => true;
    public DiagnosticoFerramentasDto DetectarFerramentas() => _helper.DetectarFerramentas();
    public Task<ResultadoVerificacaoAtualizacao> VerificarAtualizacaoAceAsync(CancellationToken ct = default) => Task.FromResult(new ResultadoVerificacaoAtualizacao("ace", InfoVersao.Numero, ModoExecucao: "mock"));
    public Task<ResultadoVerificacaoAtualizacao> VerificarAtualizacaoTradutorAsync(CancellationToken ct = default) => _helper.VerificarAtualizacaoTradutorAsync();
    public Task<PlanoAplicacaoAtualizacao> PrepararAtualizacaoAceAsync(ResultadoVerificacaoAtualizacao resultado, Action<double, string>? aoProgredir = null, CancellationToken ct = default) => _helper.PrepararAtualizacaoAceAsync(resultado);
    public bool AplicarAtualizacaoAce(PlanoAplicacaoAtualizacao plano) => true;
    public Task<string> BaixarTradutorPortatilAsync(Action<double, string>? aoProgredir = null, CancellationToken ct = default) => Task.FromResult(@"C:\Mock\bin\TradutorLegendas\tdl-cli.exe");
    public Task<string> BaixarMpchcPortatilAsync(Action<double, string>? aoProgredir = null, CancellationToken ct = default) => Task.FromResult(@"C:\Mock\bin\mpc-hc\mpc-hc64.exe");
    public Task<bool> InstalarViaWingetAsync(string ferramenta, CancellationToken ct = default) => Task.FromResult(true);
    public Task<string> AtualizarTradutorAsync(Action<double, string>? aoProgredir = null, CancellationToken ct = default) => Task.FromResult(@"C:\Mock\bin\TradutorLegendas\tdl-cli.exe");
    public Task<(bool Sucesso, string Mensagem)> PrepararTudoAutomaticamenteAsync(Action<double, string>? aoProgredir = null, CancellationToken ct = default) { aoProgredir?.Invoke(1.0, "Ferramentas mock 4/4 prontas."); return Task.FromResult((true, "Todas as 4 ferramentas mock estão prontas.")); }

    public SystemStatusDto ObterStatusSistema()
    {
        var pendentes = _watchlist.SelectMany(w => w.Episodes).Count(e => e.Status is EpisodeUiStatus.Buscando or EpisodeUiStatus.Erro or EpisodeUiStatus.Aguardando);
        var baixando = _watchlist.SelectMany(w => w.Episodes).Count(e => e.Status is EpisodeUiStatus.Baixando or EpisodeUiStatus.Traduzindo);
        return new SystemStatusDto(true, true, true, true, _schedulerAtivo, pendentes, baixando, DevMode: _config.DevMode, ModoQb: _config.QbModo == ModoQBittorrent.Gerenciado ? "zero_config" : "manual", QbProcessoGerenciado: false);
    }

    public string ObterTemaAtual() => _config.Tema;
    public void SalvarTema(string tema) { _config = _config with { Tema = ThemeTokens.ResolverChaveTema(tema) }; EstadoAtualizado?.Invoke(); }
    public ConfiguracaoSistema ObterConfiguracaoAtual() => _config;
    public void SalvarConfiguracao(ConfiguracaoSistema novaConfig) { _config = novaConfig; EstadoAtualizado?.Invoke(); }
    public Task<DiagnosticoConexaoDownloader> TestarConexaoQbAsync(CancellationToken ct = default) => _helper.TestarConexaoQbAsync(_config);
    public Task<DiagnosticoConexaoDownloader> TestarConexaoQbAsync(ConfiguracaoSistema configTransitoria, CancellationToken ct = default) => _helper.TestarConexaoQbAsync(configTransitoria);
    public Task<(bool Iniciado, string Mensagem)> IniciarQbGerenciadoAsync(CancellationToken ct = default) => _helper.IniciarQbGerenciadoAsync(_config);
    public string ObterNivelLog() => _nivelLog;
    public void DefinirNivelLog(string nivel) { _nivelLog = string.Equals(nivel, "DEBUG", StringComparison.OrdinalIgnoreCase) ? "DEBUG" : "INFO"; }
    public bool AbrirUrl(string url) => !string.IsNullOrWhiteSpace(url);
    public bool AbrirPastaLogs() => true;
    public bool AbrirPastaBanco() => true;
    public bool AbrirPastaCache() => true;
    public DiagnosticoAmbienteDto ColetarDiagnosticoAmbiente() => _helper.ColetarDiagnosticoMock(_config, ObterStatusSistema(), _watchlist);
    public ResultadoLimpezaCacheDevDto LimparCachesTemporadaESinopses() { var res = _helper.LimparCacheDevMock(); RegistrarLog($"[DEV] {res.Mensagem}"); return res; }
    public void AlternarScheduler(bool ativo) { _schedulerAtivo = ativo; EstadoAtualizado?.Invoke(); }
    public IReadOnlyList<string> ObterLogsRecentes() => _logs.ToArray();

    private Task EditarEpAsync(string episodeId, Func<EpisodeViewDto, EpisodeViewDto> transformar)
    {
        if (_catHelper.AtualizarEpisodio(_watchlist, episodeId, transformar)) { EstadoAtualizado?.Invoke(); }
        return Task.CompletedTask;
    }

    private void RegistrarLog(string msg) { _logs.Add(msg); if (_logs.Count > 400) { _logs.RemoveAt(0); } LogEmitido?.Invoke(msg); }
}
