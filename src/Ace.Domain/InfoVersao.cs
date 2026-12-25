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
    public const string UrlChocolateDoomRepo = "https://github.com/chocolate-doom/chocolate-doom";
    public const string UrlChocolateDoomZip = "https://github.com/chocolate-doom/chocolate-doom/releases/download/chocolate-doom-3.1.1/chocolate-doom-3.1.1-win64.zip";
    public const string Sha256ChocolateDoomZip = "58c34c61ae954493fce5ff01fd553898240a0de25658aa97b43ac9510c49581f";
    public const string UrlFreedoomSite = "https://freedoom.github.io/";
    public const string UrlFreedoomZip = "https://github.com/freedoom/freedoom/releases/download/v0.13.0/freedoom-0.13.0.zip";
    public const string Sha256FreedoomZip = "3f9b264f3e3ce503b4fb7f6bdcb1f419d93c7b546f4df3e874dd878db9688f59";

    public static string Tag => $"v{Numero}";

    public static string TituloJanela => $"{NomeApp} — {DescricaoTitulo} {Tag}";

    public static string RotuloSobre => $"{NomeApp} {Tag}";
}
