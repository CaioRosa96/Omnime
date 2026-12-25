namespace Ace.Presentation;

/// <summary>Paleta completa de cores e tipografia de um tema visual do ACE.</summary>
public sealed record ThemePalette(
    string Chave,
    string Rotulo,
    bool EhEscuro,
    string FundoJanela,
    string FundoSuperficie,
    string FundoCard,
    string FundoCardHover,
    string BordaSutil,
    string BordaForte,
    string TextoPrimario,
    string TextoSecundario,
    string TextoInvertido,
    string DestaquePrimario,
    string DestaquePrimarioHover,
    string DestaqueVerde,
    string DestaqueAmbar,
    string DestaqueVermelho,
    string BadgeBg,
    string FontePadrao,
    string FonteMono,
    int TamanhoBase,
    int RaioCard,
    int RaioBotao,
    string Descricao = "",
    string TextoEmDestaque = "#FFFFFF");

/// <summary>Cores e rótulo associados a um estado visual de episódio.</summary>
public sealed record StatusBadgeColors(string TextoHex, string FundoHex, string Rotulo);

/// <summary>Catálogo puro de tokens visuais para os quatro temas oficiais do ACE.</summary>
public static partial class ThemeTokens
{
    public const string TemaEscuro = "escuro";
    public const string TemaClaro = "claro";
    public const string TemaAltoContraste = "alto_contraste";
    public const string TemaMsDos = "ms_dos";

    private static readonly ThemePalette Escuro = new(
        Chave: TemaEscuro,
        Rotulo: "Slate Escuro",
        EhEscuro: true,
        FundoJanela: "#0F1419",
        FundoSuperficie: "#171D26",
        FundoCard: "#1E2631",
        FundoCardHover: "#252E3C",
        BordaSutil: "#2C3646",
        BordaForte: "#3E4C61",
        TextoPrimario: "#F1F5F9",
        TextoSecundario: "#94A3B8",
        TextoInvertido: "#0F1419",
        DestaquePrimario: "#3B82F6",
        DestaquePrimarioHover: "#2563EB",
        DestaqueVerde: "#10B981",
        DestaqueAmbar: "#F59E0B",
        DestaqueVermelho: "#EF4444",
        BadgeBg: "#1F2937",
        FontePadrao: "Segoe UI",
        FonteMono: "Consolas",
        TamanhoBase: 13,
        RaioCard: 8,
        RaioBotao: 6,
        Descricao: "Fundo ardósia escuro para uso prolongado.",
        TextoEmDestaque: "#FFFFFF");

    private static readonly ThemePalette Claro = new(
        Chave: TemaClaro,
        Rotulo: "Claro Clean",
        EhEscuro: false,
        FundoJanela: "#F8FAFC",
        FundoSuperficie: "#FFFFFF",
        FundoCard: "#FFFFFF",
        FundoCardHover: "#F1F5F9",
        BordaSutil: "#E2E8F0",
        BordaForte: "#CBD5E1",
        TextoPrimario: "#0F172A",
        TextoSecundario: "#475569",
        TextoInvertido: "#0F172A",
        DestaquePrimario: "#2563EB",
        DestaquePrimarioHover: "#1D4ED8",
        DestaqueVerde: "#059669",
        DestaqueAmbar: "#D97706",
        DestaqueVermelho: "#DC2626",
        BadgeBg: "#E2E8F0",
        FontePadrao: "Segoe UI",
        FonteMono: "Consolas",
        TamanhoBase: 13,
        RaioCard: 8,
        RaioBotao: 6,
        Descricao: "Interface clara de alto brilho diurno.",
        TextoEmDestaque: "#FFFFFF");

    private static readonly ThemePalette AltoContraste = new(
        Chave: TemaAltoContraste,
        Rotulo: "Alto Contraste",
        EhEscuro: true,
        FundoJanela: "#000000",
        FundoSuperficie: "#0A0A0A",
        FundoCard: "#121212",
        FundoCardHover: "#1C1C1C",
        BordaSutil: "#525252",
        BordaForte: "#FFFFFF",
        TextoPrimario: "#FFFFFF",
        TextoSecundario: "#FFFF00",
        TextoInvertido: "#000000",
        DestaquePrimario: "#00E5FF",
        DestaquePrimarioHover: "#00B8D4",
        DestaqueVerde: "#00FF66",
        DestaqueAmbar: "#FFD600",
        DestaqueVermelho: "#FF3B30",
        BadgeBg: "#262626",
        FontePadrao: "Segoe UI",
        FonteMono: "Consolas",
        TamanhoBase: 14,
        RaioCard: 4,
        RaioBotao: 4,
        Descricao: "Contraste máximo preto, ciano e amarelo.",
        TextoEmDestaque: "#000000");

    private static readonly ThemePalette MsDos = new(
        Chave: TemaMsDos,
        Rotulo: "MS-DOS Terminal",
        EhEscuro: true,
        FundoJanela: "#000000",
        FundoSuperficie: "#020A02",
        FundoCard: "#041204",
        FundoCardHover: "#0A2A0A",
        BordaSutil: "#1C7A1C",
        BordaForte: "#33FF33",
        TextoPrimario: "#33FF33",
        TextoSecundario: "#22AA22",
        TextoInvertido: "#000000",
        DestaquePrimario: "#26C426",
        DestaquePrimarioHover: "#1C9A1C",
        DestaqueVerde: "#33FF33",
        DestaqueAmbar: "#FFB000",
        DestaqueVermelho: "#FF5555",
        BadgeBg: "#041204",
        FontePadrao: "Consolas",
        FonteMono: "Consolas",
        TamanhoBase: 13,
        RaioCard: 0,
        RaioBotao: 0,
        Descricao: "Terminal clássico fósforo verde monoespaçado.",
        TextoEmDestaque: "#000000");

    private static readonly Dictionary<string, string> Aliases = new(StringComparer.OrdinalIgnoreCase)
    {
        ["escuro"] = TemaEscuro,
        ["slate"] = TemaEscuro,
        ["dark"] = TemaEscuro,
        ["claro"] = TemaClaro,
        ["clean"] = TemaClaro,
        ["light"] = TemaClaro,
        ["alto_contraste"] = TemaAltoContraste,
        ["high_contrast"] = TemaAltoContraste,
        ["ms_dos"] = TemaMsDos,
        ["dos"] = TemaMsDos,
    };

    private static readonly IReadOnlyList<(string Chave, string Rotulo)> Opcoes =
    [
        (TemaEscuro, Escuro.Rotulo),
        (TemaClaro, Claro.Rotulo),
        (TemaAltoContraste, AltoContraste.Rotulo),
        (TemaMsDos, MsDos.Rotulo),
    ];

    public static IReadOnlyList<(string Chave, string Rotulo)> ObterOpcoesTemas() => Opcoes;

    public static string ResolverChaveTema(string? nome)
    {
        if (string.IsNullOrWhiteSpace(nome))
        {
            return TemaEscuro;
        }
        return Aliases.TryGetValue(nome.Trim(), out var chave) ? chave : TemaEscuro;
    }

    public static ThemePalette ObterPaleta(string? nome) => ResolverChaveTema(nome) switch
    {
        TemaClaro => Claro,
        TemaAltoContraste => AltoContraste,
        TemaMsDos => MsDos,
        _ => Escuro,
    };
}
