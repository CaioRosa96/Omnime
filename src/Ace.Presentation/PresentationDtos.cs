using Ace.Domain;

namespace Ace.Presentation;

/// <summary>Estados visuais normalizados dos episódios na camada de apresentação.</summary>
public enum EpisodeUiStatus
{
    Aguardando,
    Buscando,
    Baixando,
    Traduzindo,
    Pronto,
    EmAndamento,
    Assistido,
    Erro,
}

/// <summary>DTO imutável de card da grade da temporada para a camada visual.</summary>
public sealed record AnimeSeasonCardDto(
    int AnilistId,
    string Title,
    string? Studio,
    int? TotalEpisodes,
    string SynopsisShort,
    string? CoverUrl,
    string? CoverLocalPath,
    int? NextEpisodeNumber,
    string AiringTimeLocal,
    int WeekdayIndex,
    bool IsTracked,
    bool IsDelayed = false,
    int Popularity = 0,
    long? NextAiringTimestamp = null,
    string? TranslatedSynopsis = null,
    bool SynopsisExpanded = false,
    string? Season = null,
    int? SeasonYear = null,
    bool ShowDevMetadata = false,
    string? SubtitleRomaji = null)
{
    public string BotaoWatchlistTexto => IsTracked ? "Remover" : "Adicionar";

    public string BotaoGradeTexto => IsTracked ? "Editar Perfil" : "Acompanhar";

    public string SubtituloDevTexto => $"AniList ID: {AnilistId}";

    public string ProximoEpTexto => NextEpisodeNumber is > 0
        ? $"Próx.: Ep. {NextEpisodeNumber}{(TotalEpisodes is > 0 ? $" / {TotalEpisodes}" : string.Empty)}"
        : (TotalEpisodes is > 0 ? $"Episódios: {TotalEpisodes}" : "Em aberto");

    public string SinopseExibida => !string.IsNullOrWhiteSpace(TranslatedSynopsis)
        ? TranslatedSynopsis
        : SynopsisShort;

    public string ChipHorarioTexto => AnimeCardPresenter.FormatarChipExibicao(WeekdayIndex, AiringTimeLocal);

    public bool ExibirBotaoSinopse => AnimeCardPresenter.ExibirBotaoSinopse(SynopsisShort, TranslatedSynopsis);

    public int MaxLinhasSinopse => SynopsisExpanded ? 30 : 2;

    public string BotaoSinopseTexto => SynopsisExpanded
        ? "Recolher sinopse"
        : "Clique para ler sinopse completa";
}

/// <summary>DTO imutável de exibição de episódio na watchlist e em downloads.</summary>
public sealed record EpisodeViewDto(
    string EpisodeId,
    int AnimeId,
    string AnimeTitle,
    double EpisodeNumber,
    EpisodeUiStatus Status,
    double ProgressRatio,
    long PlaybackPositionMs,
    long DurationMs,
    bool IsWatched,
    string AiringAtDisplay,
    string FonteLegenda,
    string? ErrorMessage = null,
    string? ProcessedFilePath = null,
    bool EmSubstituicao = false,
    long DownloadProgressPercent = 0,
    string? TorrentHash = null,
    int RetryCount = 0,
    string AiringAtUtc = "",
    bool LiberadoParaBusca = true,
    bool ShowDevMetadata = false,
    bool EmBatch = false,
    string? RawFilePath = null,
    long FileSizeBytes = 0)
{
    public string BotaoAssistidoTexto => IsWatched ? "Desmarcar" : "Assistido";

    public bool PodeBuscarManual => LiberadoParaBusca || ShowDevMetadata;

    public string BotaoBuscarTexto => !LiberadoParaBusca && !ShowDevMetadata
        ? "Aguardando Exibição"
        : (!LiberadoParaBusca && ShowDevMetadata ? "Forçar Busca (Dev)" : "Buscar Agora");

    public bool ExibirResetarErro => ShowDevMetadata && (Status == EpisodeUiStatus.Erro || RetryCount > 0);

    public bool PodeForcarTraducao =>
        !string.IsNullOrWhiteSpace(ProcessedFilePath)
        || Status is EpisodeUiStatus.Pronto or EpisodeUiStatus.EmAndamento or EpisodeUiStatus.Erro;

    public bool PodeBuscarSubstituicaoPt =>
        !EmSubstituicao
        && (FonteLegenda.StartsWith("TDL", StringComparison.OrdinalIgnoreCase)
            || string.Equals(FonteLegenda, "SEM_LEGENDA_PT", StringComparison.OrdinalIgnoreCase)
            || string.Equals(FonteLegenda, "PENDENTE", StringComparison.OrdinalIgnoreCase)
            || string.Equals(FonteLegenda, "INDEFINIDA", StringComparison.OrdinalIgnoreCase))
        && Status is EpisodeUiStatus.Pronto or EpisodeUiStatus.EmAndamento or EpisodeUiStatus.Assistido;

    public bool ExibirBotaoSubstituicaoPt => EmSubstituicao || PodeBuscarSubstituicaoPt;

    public string BotaoSubstituicaoPtTexto => EmSubstituicao ? "Cancelar PT-BR" : "Buscar PT-BR";

    public string MetadadosDevTexto =>
        $"ID: {EpisodeId} | Retries: {RetryCount} | UTC: {(string.IsNullOrWhiteSpace(AiringAtUtc) ? "--" : AiringAtUtc)} | Hash: {(string.IsNullOrWhiteSpace(TorrentHash) ? "--" : TorrentHash[..Math.Min(8, TorrentHash.Length)])}";
}

/// <summary>DTO consolidado de um anime acompanhado na watchlist.</summary>
public sealed record TrackedAnimeDto(
    int AnilistId,
    string CanonicalTitle,
    SearchProfile Profile,
    string? CoverLocalPath,
    IReadOnlyList<EpisodeViewDto> Episodes,
    int WatchedCount,
    int TotalEpisodesTracked,
    string ModoDownloadLabel,
    string? CoverUrl = null,
    long DiskUsageBytes = 0,
    long WatchedDiskBytes = 0,
    bool IsCollapsed = false,
    bool ShowDevMetadata = false)
{
    public bool VisibilidadeEpisodios => !IsCollapsed;

    public string SubtituloDevTexto => $"AniList ID: {AnilistId}";

    public string BotaoRecolherTexto => IsCollapsed ? "Expandir" : "Recolher";

    public string ChipsPerfilTexto => $"{Profile.Resolution} • {Profile.Codec} • {ModoDownloadLabel}";

    public string ResumoEspacoTexto => DiskUsageBytes > 0
        ? $"Disco: {Formatadores.FormatarTamanhoBytes(DiskUsageBytes)}"
        : "Disco: 0 B";

    public bool TemAssistidosParaLimpar => WatchedDiskBytes > 0;

    public string BotaoLimparAssistidosTexto =>
        $"Limpar assistidos ({Formatadores.FormatarTamanhoBytes(WatchedDiskBytes)})";
}

/// <summary>Resumo consolidado de armazenamento da Watchlist na Biblioteca.</summary>
public sealed record WatchlistStorageSummaryDto(
    int TotalObras,
    int EpisodiosBaixados,
    long TotalBytesBiblioteca,
    long BytesLiberaveisAssistidos,
    string ResumoTexto);

/// <summary>Resumo de disponibilidade dos serviços externos e fila do pipeline.</summary>
public sealed record SystemStatusDto(
    bool QbittorrentOnline,
    bool TradutorDisponivel,
    bool MkvtoolnixDisponivel,
    bool MpchcDisponivel,
    bool SchedulerAtivo,
    int EpisodiosPendentes,
    int EpisodiosBaixando,
    bool DevMode = false,
    string ModoQb = "zero_config",
    bool QbProcessoGerenciado = false,
    StatusConexaoDownloader QbittorrentStatusCodigo = StatusConexaoDownloader.OfflineRecusado,
    string QbittorrentStatusDetalhe = "",
    string? ActivePlayerEpisodeId = null);

/// <summary>Contadores exibidos nos botões de navegação lateral.</summary>
public sealed record SidebarCountersDto(
    int TotalGrade,
    int TotalWatchlist,
    int EmAndamento,
    int Downloads);

/// <summary>Modelo de exibição para estado vazio orientativo da Watchlist.</summary>
public sealed record EstadoVazioWatchlistVm(
    string Titulo,
    string Descricao,
    bool ExibirAcaoGrade);

/// <summary>Projeção plana de episódios de um anime na Watchlist respeitando o filtro de assistidos.</summary>
public sealed record WatchlistBlocoPlano(
    IReadOnlyList<EpisodeViewDto> EpisodiosVisiveis,
    int QuantidadeAssistidosOcultos,
    bool TemAssistidos,
    int TotalOriginal);

/// <summary>Diagnóstico detalhado das ferramentas externas sidecar detectadas pelo ACE.</summary>
public sealed record DiagnosticoFerramentasDto(
    bool QbEncontrado,
    string QbCaminho,
    string QbOrigem,
    bool MpchcEncontrado,
    string MpchcCaminho,
    string MpchcOrigem,
    bool TradutorEncontrado,
    string TradutorCaminho,
    string TradutorOrigem,
    bool MkvToolNixEncontrado,
    string MkvToolNixCaminho,
    string MkvToolNixOrigem)
{
    public int TotalProntas =>
        (QbEncontrado ? 1 : 0)
        + (MpchcEncontrado ? 1 : 0)
        + (TradutorEncontrado ? 1 : 0)
        + (MkvToolNixEncontrado ? 1 : 0);
}
