namespace Ace.Presentation;

/// <summary>Formatador puro (Zero-GUI) de status humano do ciclo de automação para o rodapé.</summary>
public static class CycleStatusFormatter
{
    public static string FormatarStatusCiclo(int buscados, int processados, string? horarioLocal = null)
    {
        var hora = string.IsNullOrWhiteSpace(horarioLocal)
            ? DateTime.Now.ToString("HH:mm")
            : horarioLocal.Trim();
        var qtdBuscados = Math.Max(0, buscados);
        var qtdProcessados = Math.Max(0, processados);

        if (qtdBuscados == 0 && qtdProcessados == 0)
        {
            return $"Última verificação às {hora} • Nenhuma novidade";
        }

        var partes = new List<string>(2);
        if (qtdBuscados > 0)
        {
            var rotuloB = qtdBuscados == 1 ? "busca" : "buscas";
            partes.Add($"{qtdBuscados} {rotuloB}");
        }
        if (qtdProcessados > 0)
        {
            var rotuloP = qtdProcessados == 1 ? "episódio preparado" : "episódios preparados";
            partes.Add($"{qtdProcessados} {rotuloP}");
        }
        return $"Última verificação às {hora} • {string.Join(", ", partes)}";
    }
}
