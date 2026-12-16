namespace Ace.Domain;

/// <summary>Metadados centralizados de versão e URLs oficiais do ACE.</summary>
public static class InfoVersao
{
    public const string Numero = "2.0.0-rc.1";
    public const string NomeApp = "ACE";
    public const string DescricaoTitulo = "Acervo Central de Entretenimento";

    public const string UrlRepositorio = "https://github.com/CaioRosa96/Omnime";
    public const string UrlReleases = "https://github.com/CaioRosa96/Omnime/releases";
    public const string UrlApiReleases = "https://api.github.com/repos/CaioRosa96/Omnime/releases/latest";
    public const string UrlApiMpchcReleases = "https://api.github.com/repos/clsid2/mpc-hc/releases/latest";
    public const string UrlTradutorRepo = "https://github.com/CaioRosa96/TradutorDeLegendas";
    public const string UrlApiTradutorReleases = "https://api.github.com/repos/CaioRosa96/TradutorDeLegendas/releases/latest";
    public const string UrlQBittorrentDownload = "https://www.qbittorrent.org/download";

    public static string Tag => $"v{Numero}";

    public static string TituloJanela => $"{NomeApp} — {DescricaoTitulo} {Tag}";

    public static string RotuloSobre => $"{NomeApp} {Tag}";
}
