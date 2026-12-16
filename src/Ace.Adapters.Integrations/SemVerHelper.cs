using System.Text.Json;
using System.Text.RegularExpressions;

namespace Ace.Adapters.Integrations;

/// <summary>Utilitários SemVer, seleção de assets e manifesto local do TradutorDeLegendas.</summary>
public static class SemVerHelper
{
    public const string NomeManifestoTradutor = ".versao.json";

    private static readonly Regex ReSemVer = new(@"v?(\d+)\.(\d+)\.(\d+)", RegexOptions.Compiled);

    public static (int Major, int Minor, int Patch) ParsearSemVer(string? versao)
    {
        var texto = (versao ?? string.Empty).Trim();
        var m = ReSemVer.Match(texto);
        if (!m.Success)
        {
            return (0, 0, 0);
        }
        return (
            int.Parse(m.Groups[1].Value, global::System.Globalization.CultureInfo.InvariantCulture),
            int.Parse(m.Groups[2].Value, global::System.Globalization.CultureInfo.InvariantCulture),
            int.Parse(m.Groups[3].Value, global::System.Globalization.CultureInfo.InvariantCulture));
    }

    public static string FormatarSemVerLimpo(string? versao)
    {
        var texto = (versao ?? string.Empty).Trim();
        var m = ReSemVer.Match(texto);
        if (!m.Success)
        {
            return texto.TrimStart('v', 'V');
        }
        var semPrefixo = texto.TrimStart('v', 'V');
        var sufixoIdx = semPrefixo.IndexOf('-');
        var baseNum = $"{int.Parse(m.Groups[1].Value, global::System.Globalization.CultureInfo.InvariantCulture)}.{int.Parse(m.Groups[2].Value, global::System.Globalization.CultureInfo.InvariantCulture)}.{int.Parse(m.Groups[3].Value, global::System.Globalization.CultureInfo.InvariantCulture)}";
        return sufixoIdx > 0 ? $"{baseNum}{semPrefixo[sufixoIdx..]}" : baseNum;
    }

    public static bool VersaoMaisRecente(string? remota, string? atual)
    {
        var remTuple = ParsearSemVer(remota);
        if (remTuple == (0, 0, 0))
        {
            return false;
        }
        var atuTuple = ParsearSemVer(atual);
        if (remTuple != atuTuple)
        {
            return remTuple.CompareTo(atuTuple) > 0;
        }

        // Release estável (ex.: 2.0.0) supera pré-release da mesma base (ex.: 2.0.0-rc.1).
        var remEhPre = (remota ?? string.Empty).Contains('-');
        var atuEhPre = (atual ?? string.Empty).Contains('-');
        return atuEhPre && !remEhPre;
    }

    public static Dictionary<string, string> LerManifestoTradutor(string pastaTradutor)
    {
        var vazio = new Dictionary<string, string>(StringComparer.Ordinal);
        if (string.IsNullOrWhiteSpace(pastaTradutor))
        {
            return vazio;
        }
        var caminho = Path.Combine(pastaTradutor, NomeManifestoTradutor);
        if (!File.Exists(caminho))
        {
            return vazio;
        }
        try
        {
            var json = File.ReadAllText(caminho);
            var bruto = JsonSerializer.Deserialize<Dictionary<string, string>>(json);
            return bruto is null ? vazio : new Dictionary<string, string>(bruto, StringComparer.Ordinal);
        }
        catch
        {
            return vazio;
        }
    }

    public static void GravarManifestoTradutor(
        string pastaTradutor,
        string tag,
        string nomeAsset,
        string sha256)
    {
        Directory.CreateDirectory(pastaTradutor);
        var destino = Path.Combine(pastaTradutor, NomeManifestoTradutor);
        var temp = $"{destino}.tmp";
        var payload = new Dictionary<string, string>(StringComparer.Ordinal)
        {
            ["tag"] = FormatarSemVerLimpo(tag),
            ["asset"] = (nomeAsset ?? string.Empty).Trim(),
            ["sha256"] = (sha256 ?? string.Empty).Trim().ToLowerInvariant(),
        };
        var json = JsonSerializer.Serialize(payload, new JsonSerializerOptions { WriteIndented = true });
        File.WriteAllText(temp, json, global::System.Text.Encoding.UTF8);
        File.Move(temp, destino, overwrite: true);
    }

    public static GithubReleaseAsset? SelecionarAssetAce(IReadOnlyList<GithubReleaseAsset> assets)
        => SelecionarPorPrioridade(
            assets,
            n => n.Contains("ace", StringComparison.OrdinalIgnoreCase)
                 && n.Contains("win64", StringComparison.OrdinalIgnoreCase)
                 && n.EndsWith(".zip", StringComparison.OrdinalIgnoreCase),
            n => n.Contains("ace", StringComparison.OrdinalIgnoreCase)
                 && n.EndsWith(".zip", StringComparison.OrdinalIgnoreCase),
            n => n.EndsWith(".zip", StringComparison.OrdinalIgnoreCase));

    public static GithubReleaseAsset? SelecionarAssetTradutor(IReadOnlyList<GithubReleaseAsset> assets)
        => SelecionarPorPrioridade(
            assets,
            n => string.Equals(n, "tdl-cli.exe", StringComparison.OrdinalIgnoreCase),
            n => string.Equals(n, "tradutorlegendas.exe", StringComparison.OrdinalIgnoreCase),
            n => string.Equals(n, "tradutorlegendas_classico.exe", StringComparison.OrdinalIgnoreCase),
            n => n.EndsWith(".exe", StringComparison.OrdinalIgnoreCase),
            n => n.EndsWith(".zip", StringComparison.OrdinalIgnoreCase));

    public static GithubReleaseAsset? SelecionarAssetMpchc(IReadOnlyList<GithubReleaseAsset> assets)
        => SelecionarPorPrioridade(
            assets,
            n => n.Contains("x64", StringComparison.OrdinalIgnoreCase)
                 && n.EndsWith(".zip", StringComparison.OrdinalIgnoreCase),
            n => n.EndsWith(".zip", StringComparison.OrdinalIgnoreCase));

    private static GithubReleaseAsset? SelecionarPorPrioridade(
        IReadOnlyList<GithubReleaseAsset> assets,
        params Func<string, bool>[] filtros)
    {
        foreach (var filtro in filtros)
        {
            foreach (var asset in assets)
            {
                if (!string.IsNullOrWhiteSpace(asset.DownloadUrl) && filtro(asset.Name))
                {
                    return asset;
                }
            }
        }
        return null;
    }
}
