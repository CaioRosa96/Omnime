using Ace.Domain;

namespace Ace.Ports;

/// <summary>Value object imutável contendo as configurações ativas do sistema.</summary>
public sealed record ConfiguracaoSistema
{
    public string LibraryDir { get; init; } = string.Empty;
    public string DbPath { get; init; } = string.Empty;
    public string LogDir { get; init; } = string.Empty;
    public string CapasDir { get; init; } = string.Empty;
    public string TradutorExePath { get; init; } = string.Empty;
    public string? TradutorPythonPath { get; init; }
    public string MpchcExePath { get; init; } = string.Empty;
    public string QbUrl { get; init; } = "http://127.0.0.1:18080";
    public string QbUsername { get; init; } = "ace";
    public string QbPassword { get; init; } = string.Empty;
    public string QbCategory { get; init; } = "ace";
    public string AnilistApiUrl { get; init; } = "https://graphql.anilist.co";
    public string NyaaRssUrl { get; init; } = "https://nyaa.si/?page=rss&c=1_2&f=0";
    public string AnimeFireUrl { get; init; } = "https://www.animefire.plus";
    public string LegendasBrUrl { get; init; } = "https://legendasbr.com";
    public string? AnimescheduleApiKey { get; init; }
    public bool AutoDeleteWatchedVideo { get; init; }
    public bool DevMode { get; init; }
    public string TempDownloadsDir { get; init; } = string.Empty;
    public bool AutoTranslateSynopses { get; init; } = true;
    public IReadOnlyDictionary<string, string> Shortcuts { get; init; } = new Dictionary<string, string>();
    public ModoQBittorrent QbModo { get; init; } = ModoQBittorrent.Gerenciado;
    public string QbExePath { get; init; } = string.Empty;
    public string QbProfileDir { get; init; } = string.Empty;
    public bool QbEncerrarAoSair { get; init; } = true;
    public bool OnboardingDispensado { get; init; }
    public bool VerificarAtualizacoesAuto { get; init; } = true;
    public string VersaoAtualizacaoIgnorada { get; init; } = string.Empty;
    public string Tema { get; init; } = "slate";
}

/// <summary>Contrato para leitura e persistência de configurações sem mutar variáveis do processo.</summary>
public interface IConfigStorePort
{
    ConfiguracaoSistema Carregar();
    void Salvar(string caminhoEnv, ConfiguracaoSistema config);
    void Resetar();
    string ObterDiretorioProjeto();
    string ObterDiretorioExecucao();
    string ObterDbPath();
    string ObterCapasDir();
    string ObterLogDir();
    IReadOnlySet<int> ObterAnimesRecolhidos();
    void SalvarAnimesRecolhidos(IEnumerable<int> ids);
    void SalvarTema(string tema);
}
