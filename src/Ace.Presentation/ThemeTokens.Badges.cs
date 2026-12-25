namespace Ace.Presentation;

/// <summary>Paleta semântica de 8 estados distintos por tema para badges de episódio.</summary>
public static partial class ThemeTokens
{
    public static StatusBadgeColors ObterBadgeStatus(EpisodeUiStatus status, ThemePalette paleta)
    {
        var rotulo = ObterRotuloStatus(status);
        var (textoHex, fundoHex) = paleta.Chave switch
        {
            TemaClaro => status switch
            {
                EpisodeUiStatus.Buscando => ("#3730A3", "#E0E7FF"),
                EpisodeUiStatus.Baixando => ("#1E40AF", "#DBEAFE"),
                EpisodeUiStatus.Traduzindo => ("#5B21B6", "#EDE9FE"),
                EpisodeUiStatus.Pronto => ("#065F46", "#D1FAE5"),
                EpisodeUiStatus.EmAndamento => ("#92400E", "#FEF3C7"),
                EpisodeUiStatus.Assistido => ("#166534", "#DCFCE7"),
                EpisodeUiStatus.Erro => ("#991B1B", "#FEE2E2"),
                _ => ("#475569", "#E2E8F0"),
            },
            TemaAltoContraste => status switch
            {
                EpisodeUiStatus.Buscando => ("#000000", "#00E5FF"),
                EpisodeUiStatus.Baixando => ("#000000", "#00B4D8"),
                EpisodeUiStatus.Traduzindo => ("#000000", "#FF66FF"),
                EpisodeUiStatus.Pronto => ("#000000", "#00FF66"),
                EpisodeUiStatus.EmAndamento => ("#000000", "#FFFF00"),
                EpisodeUiStatus.Assistido => ("#000000", "#FFFFFF"),
                EpisodeUiStatus.Erro => ("#000000", "#FF6666"),
                _ => ("#FFFFFF", "#1F1F1F"),
            },
            TemaMsDos => status switch
            {
                EpisodeUiStatus.Buscando => ("#33FF33", "#0A2A0A"),
                EpisodeUiStatus.Baixando => ("#26C426", "#020A02"),
                EpisodeUiStatus.Traduzindo => ("#000000", "#26C426"),
                EpisodeUiStatus.Pronto => ("#000000", "#33FF33"),
                EpisodeUiStatus.EmAndamento => ("#33FF33", "#0A2A0A"),
                EpisodeUiStatus.Assistido => ("#000000", "#26C426"),
                EpisodeUiStatus.Erro => ("#000000", "#FF6666"),
                _ => ("#26C426", "#041204"),
            },
            _ => status switch
            {
                EpisodeUiStatus.Buscando => ("#A5B4FC", "#312E81"),
                EpisodeUiStatus.Baixando => ("#93C5FD", "#1E3A8A"),
                EpisodeUiStatus.Traduzindo => ("#C4B5FD", "#4C1D95"),
                EpisodeUiStatus.Pronto => ("#34D399", "#064E3B"),
                EpisodeUiStatus.EmAndamento => ("#FBBF24", "#78350F"),
                EpisodeUiStatus.Assistido => ("#86EFAC", "#14532D"),
                EpisodeUiStatus.Erro => ("#FCA5A5", "#7F1D1D"),
                _ => ("#94A3B8", "#1E293B"),
            },
        };
        return new StatusBadgeColors(textoHex, fundoHex, rotulo);
    }

    private static string ObterRotuloStatus(EpisodeUiStatus status) => status switch
    {
        EpisodeUiStatus.Buscando => "Buscando",
        EpisodeUiStatus.Baixando => "Baixando",
        EpisodeUiStatus.Traduzindo => "Traduzindo",
        EpisodeUiStatus.Pronto => "Pronto",
        EpisodeUiStatus.EmAndamento => "Em Andamento",
        EpisodeUiStatus.Assistido => "Assistido",
        EpisodeUiStatus.Erro => "Erro",
        _ => "Aguardando",
    };
}
