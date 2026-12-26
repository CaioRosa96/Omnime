namespace Ace.Domain;

/// <summary>Tipo de mídia gerenciada pelo ACE.</summary>
public enum MediaType
{
    AnimeTv,
    AnimeMovie,
    Series,
    Movie,
}

/// <summary>Estados possíveis no ciclo de vida de um episódio.</summary>
public enum EpisodeStatus
{
    AguardandoExibicao,
    NaJanelaDeBusca,
    Baixando,
    TraduzindoLegenda,
    ProntoParaAssistir,
    EmAndamento,
    Assistido,
    AtrasadoOuErro,
}

/// <summary>Política de tratamento de episódios de recapitulação (.5).</summary>
public enum RecapPolicy
{
    Ignorar,
    BaixarSeparado,
}

/// <summary>Origem da legenda do episódio.</summary>
public enum FonteLegenda
{
    Pendente,
    Tdl,
    OriginalPt,
    SemLegendaPt,
}

/// <summary>Modo de ingestão de episódios de uma série.</summary>
public enum ModoDownload
{
    Padrao,
    OnDemand,
    Faixa,
}

/// <summary>Códigos de saída padronizados da CLI do TradutorLegendas26.</summary>
public enum CodigoSaidaCli
{
    Sucesso = 0,
    ErroFatalArquivo = 1,
    IgnoradoIdiomaExistente = 2,
    ErroRedeOuDisjuntor = 3,
    SemLegendaDisponivel = 4,
    DependenciaAusente = 5,
}

/// <summary>Origem do release, em ordem de prioridade para dublados PT-BR.</summary>
public enum FonteRelease
{
    Nyaa,
    AnimeFire,
    LegendasBr,
}

/// <summary>Modo de operação da integração com o cliente qBittorrent.</summary>
public enum ModoQBittorrent
{
    Gerenciado,
    Avancado,
}

/// <summary>Classificação granular do estado de conexão com o cliente de download.</summary>
public enum StatusConexaoDownloader
{
    Conectado,
    NaoInstalado,
    OfflineRecusado,
    AuthInvalida,
    IpBanido,
    Timeout,
    PortaOutroServico,
    ErroDesconhecido,
}

/// <summary>Conversores fiéis entre enums C# e valores string legados do SQLite/JSON.</summary>
public static class EnumWireExtensions
{
    public static string ToWire(this MediaType value) => value switch
    {
        MediaType.AnimeTv => "ANIME_TV",
        MediaType.AnimeMovie => "ANIME_MOVIE",
        MediaType.Series => "SERIES",
        MediaType.Movie => "MOVIE",
        _ => "ANIME_TV",
    };

    public static MediaType ParseMediaType(string? raw) => (raw ?? string.Empty).Trim().ToUpperInvariant() switch
    {
        "ANIME_MOVIE" => MediaType.AnimeMovie,
        "SERIES" => MediaType.Series,
        "MOVIE" => MediaType.Movie,
        _ => MediaType.AnimeTv,
    };

    public static string ToWire(this EpisodeStatus value) => value switch
    {
        EpisodeStatus.AguardandoExibicao => "AGUARDANDO_EXIBICAO",
        EpisodeStatus.NaJanelaDeBusca => "NA_JANELA_DE_BUSCA",
        EpisodeStatus.Baixando => "BAIXANDO",
        EpisodeStatus.TraduzindoLegenda => "TRADUZINDO_LEGENDA",
        EpisodeStatus.ProntoParaAssistir => "PRONTO_PARA_ASSISTIR",
        EpisodeStatus.EmAndamento => "EM_ANDAMENTO",
        EpisodeStatus.Assistido => "ASSISTIDO",
        EpisodeStatus.AtrasadoOuErro => "ATRASADO_OU_ERRO",
        _ => throw new ArgumentOutOfRangeException(nameof(value), value, "Status de episódio desconhecido."),
    };

    public static EpisodeStatus ParseEpisodeStatus(string? raw) => (raw ?? string.Empty).Trim().ToUpperInvariant() switch
    {
        "AGUARDANDO_EXIBICAO" => EpisodeStatus.AguardandoExibicao,
        "NA_JANELA_DE_BUSCA" => EpisodeStatus.NaJanelaDeBusca,
        "BAIXANDO" => EpisodeStatus.Baixando,
        "TRADUZINDO_LEGENDA" => EpisodeStatus.TraduzindoLegenda,
        "PRONTO_PARA_ASSISTIR" => EpisodeStatus.ProntoParaAssistir,
        "EM_ANDAMENTO" => EpisodeStatus.EmAndamento,
        "ASSISTIDO" => EpisodeStatus.Assistido,
        "ATRASADO_OU_ERRO" => EpisodeStatus.AtrasadoOuErro,
        _ => throw new ArgumentException($"EpisodeStatus inválido: '{raw}'.", nameof(raw)),
    };

    public static string ToWire(this RecapPolicy value) => value switch
    {
        RecapPolicy.Ignorar => "ignorar",
        RecapPolicy.BaixarSeparado => "baixar_separado",
        _ => "ignorar",
    };

    public static RecapPolicy ParseRecapPolicy(string? raw) => (raw ?? string.Empty).Trim().ToLowerInvariant() switch
    {
        "baixar_separado" => RecapPolicy.BaixarSeparado,
        _ => RecapPolicy.Ignorar,
    };

    public static string ToWire(this FonteLegenda value) => value switch
    {
        FonteLegenda.Pendente => "PENDENTE",
        FonteLegenda.Tdl => "TDL",
        FonteLegenda.OriginalPt => "ORIGINAL_PT",
        FonteLegenda.SemLegendaPt => "SEM_LEGENDA_PT",
        _ => "PENDENTE",
    };

    public static FonteLegenda ParseFonteLegenda(string? raw) => (raw ?? string.Empty).Trim().ToUpperInvariant() switch
    {
        "TDL" => FonteLegenda.Tdl,
        "ORIGINAL_PT" => FonteLegenda.OriginalPt,
        "SEM_LEGENDA_PT" => FonteLegenda.SemLegendaPt,
        _ => FonteLegenda.Pendente,
    };

    public static string ToWire(this ModoDownload value) => value switch
    {
        ModoDownload.Padrao => "PADRAO",
        ModoDownload.OnDemand => "ON_DEMAND",
        ModoDownload.Faixa => "FAIXA",
        _ => "PADRAO",
    };

    public static ModoDownload ParseModoDownload(string? raw) => (raw ?? string.Empty).Trim().ToUpperInvariant() switch
    {
        "ON_DEMAND" => ModoDownload.OnDemand,
        "FAIXA" => ModoDownload.Faixa,
        _ => ModoDownload.Padrao,
    };

    public static string ToWire(this ModoQBittorrent value) => value switch
    {
        ModoQBittorrent.Gerenciado => "gerenciado",
        ModoQBittorrent.Avancado => "avancado",
        _ => "gerenciado",
    };

    public static ModoQBittorrent ParseModoQBittorrent(string? raw) => (raw ?? string.Empty).Trim().ToLowerInvariant() switch
    {
        "avancado" => ModoQBittorrent.Avancado,
        _ => ModoQBittorrent.Gerenciado,
    };

    public static string ToWire(this StatusConexaoDownloader value) => value switch
    {
        StatusConexaoDownloader.Conectado => "conectado",
        StatusConexaoDownloader.NaoInstalado => "nao_instalado",
        StatusConexaoDownloader.OfflineRecusado => "offline_recusado",
        StatusConexaoDownloader.AuthInvalida => "auth_invalida",
        StatusConexaoDownloader.IpBanido => "ip_banido",
        StatusConexaoDownloader.Timeout => "timeout",
        StatusConexaoDownloader.PortaOutroServico => "porta_outro_servico",
        _ => "erro_desconhecido",
    };
}
