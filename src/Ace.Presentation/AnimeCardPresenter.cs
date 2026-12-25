namespace Ace.Presentation;

/// <summary>Projeção pura (Zero-GUI) de cards de anime e textos de escopo na Grade Semanal.</summary>
public static class AnimeCardPresenter
{
    public static string FormatarChipExibicao(
        int weekdayIndex,
        string? airingTimeLocal,
        DateTimeOffset? referenciaLocal = null)
    {
        if (weekdayIndex < 0 || weekdayIndex > 6)
        {
            return "Encerrado";
        }

        var hora = string.IsNullOrWhiteSpace(airingTimeLocal) ? "--:--" : airingTimeLocal.Trim();
        var agora = referenciaLocal ?? DateTimeOffset.Now;
        var hojeIdx = ((int)agora.DayOfWeek + 6) % 7;
        if (weekdayIndex == hojeIdx)
        {
            return $"Hoje • {hora}";
        }

        var dia = SeasonGridState.OpcoesDiaSemana.ElementAtOrDefault(weekdayIndex) ?? "Dia";
        return $"{dia} • {hora}";
    }

    public static bool ExibirBotaoSinopse(string? sinopseOriginal, string? sinopseTraduzida)
    {
        var texto = (!string.IsNullOrWhiteSpace(sinopseTraduzida) ? sinopseTraduzida : sinopseOriginal ?? string.Empty).Trim();
        if (texto.Length == 0)
        {
            return false;
        }
        return texto.Length > 105 || texto.Contains('\n');
    }

    public static string FormatarEscopo(
        int visiveis,
        int filtradosTotal,
        int totalBruto,
        int diaSelecionado,
        string? busca,
        string estacao,
        int ano)
    {
        var estRotulo = ProfileOptions.ObterRotuloEstacao(estacao);
        var escopoDia = !string.IsNullOrWhiteSpace(busca)
            ? "Todos os dias (busca)"
            : (SeasonGridState.OpcoesDiaSemana.ElementAtOrDefault(diaSelecionado) ?? "Todos");
        var baseTexto = visiveis == filtradosTotal
            ? $"Exibindo {filtradosTotal} de {totalBruto} anime(s)"
            : $"Exibindo {visiveis} de {filtradosTotal} ({totalBruto} no total)";
        return $"{baseTexto} — {estRotulo} {ano} ({escopoDia})";
    }
}
