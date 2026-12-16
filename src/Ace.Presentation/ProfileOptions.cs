using Ace.Domain;

namespace Ace.Presentation;

/// <summary>Opções padrão, parsers e normalizadores puros de perfil de busca e temporada (Zero-GUI).</summary>
public static class ProfileOptions
{
    public const int AnoMinimoTemporada = 1970;

    public static IReadOnlyList<string> ResolucoesPerfil { get; } = ["1080p", "720p", "2160p"];

    public static IReadOnlyList<string> CodecsPerfil { get; } = ["Qualquer", "H.264", "H.265", "x264", "x265"];

    public static IReadOnlyList<string> IdiomasLegenda { get; } = ["pt-br", "en", "es"];

    public static IReadOnlyList<(RecapPolicy Valor, string Rotulo)> PoliticasRecap { get; } =
    [
        (RecapPolicy.Ignorar, "Ignorar recaps (.5)"),
        (RecapPolicy.BaixarSeparado, "Baixar recaps (.5)"),
    ];

    public static IReadOnlyList<(ModoDownload Valor, string Rotulo)> ModosDownload { get; } =
    [
        (ModoDownload.Padrao, "Padrão (Todos)"),
        (ModoDownload.OnDemand, "Sob Demanda (Janela)"),
        (ModoDownload.Faixa, "Faixa de Episódios"),
    ];

    public static IReadOnlyList<(bool? Valor, string Rotulo)> OpcoesPreferirBatch { get; } =
    [
        (null, "Automático por modo"),
        (true, "Sempre preferir Batch"),
        (false, "Evitar Batch"),
    ];

    public static IReadOnlyList<(string Chave, string Rotulo)> EstacoesTrimestrePt { get; } =
    [
        ("WINTER", "Jan–Mar"),
        ("SPRING", "Abr–Jun"),
        ("SUMMER", "Jul–Set"),
        ("FALL", "Out–Dez"),
    ];

    private static readonly Dictionary<string, string> MapaNormalizacaoEstacao = new(StringComparer.OrdinalIgnoreCase)
    {
        ["WINTER"] = "WINTER",
        ["JAN–MAR"] = "WINTER",
        ["JAN-MAR"] = "WINTER",
        ["SPRING"] = "SPRING",
        ["ABR–JUN"] = "SPRING",
        ["ABR-JUN"] = "SPRING",
        ["SUMMER"] = "SUMMER",
        ["JUL–SET"] = "SUMMER",
        ["JUL-SET"] = "SUMMER",
        ["FALL"] = "FALL",
        ["OUT–DEZ"] = "FALL",
        ["OUT-DEZ"] = "FALL",
    };

    public static IReadOnlyList<int> ObterAnosTemporada(int? anoReferencia = null)
    {
        var maxAno = (anoReferencia ?? DateTime.Now.Year) + 1;
        if (maxAno < AnoMinimoTemporada)
        {
            return [AnoMinimoTemporada];
        }
        var lista = new List<int>(maxAno - AnoMinimoTemporada + 1);
        for (var a = maxAno; a >= AnoMinimoTemporada; a--)
        {
            lista.Add(a);
        }
        return lista;
    }

    public static bool TemporadaEhAtual(string? season, int? year, DateTime? referencia = null)
    {
        var (estAtual, anoAtual) = Formatadores.ObterEstacaoEAnoAtuais(referencia, uppercase: true);
        var est = string.IsNullOrWhiteSpace(season) ? estAtual : NormalizarEstacao(season);
        var ano = year ?? anoAtual;
        return string.Equals(est, estAtual, StringComparison.OrdinalIgnoreCase) && ano == anoAtual;
    }

    public static string NormalizarEstacao(string? valor)
    {
        var limpo = (valor ?? string.Empty).Trim();
        if (MapaNormalizacaoEstacao.TryGetValue(limpo, out var est))
        {
            return est;
        }
        return Formatadores.ObterEstacaoEAnoAtuais(uppercase: true).Estacao;
    }

    public static string ObterRotuloEstacao(string? estacao)
    {
        var norm = NormalizarEstacao(estacao);
        return EstacoesTrimestrePt.FirstOrDefault(e => string.Equals(e.Chave, norm, StringComparison.OrdinalIgnoreCase)).Rotulo ?? norm;
    }

    public static string[] ParseListaCsv(string? texto)
    {
        if (string.IsNullOrWhiteSpace(texto))
        {
            return [];
        }
        return texto
            .Split(',', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries)
            .Where(s => !string.IsNullOrWhiteSpace(s))
            .ToArray();
    }

    public static int? ParseInteiroOpcional(string? texto, int? minimo = null)
    {
        var limpo = (texto ?? string.Empty).Trim();
        if (string.IsNullOrEmpty(limpo) || !int.TryParse(limpo, out var valor))
        {
            return null;
        }
        return minimo.HasValue ? Math.Max(minimo.Value, valor) : valor;
    }
}
