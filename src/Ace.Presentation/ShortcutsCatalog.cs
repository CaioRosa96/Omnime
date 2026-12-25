namespace Ace.Presentation;

/// <summary>Definição imutável de um atalho configurável da interface.</summary>
public sealed record AtalhoDefinicao(string Chave, string Rotulo, string Padrao, string Categoria = "Geral");

/// <summary>Catálogo canônico dos 13 atalhos, normalização e detecção de conflitos do ACE.</summary>
public static class ShortcutsCatalog
{
    public const string Sync = "sync";
    public const string Cycle = "cycle";
    public const string Search = "search";
    public const string GlobalSearch = "busca_global";
    public const string ClearSearch = "limpar_busca";
    public const string CollapseAll = "alternar_recolher_todos";
    public const string Settings = "settings";
    public const string Themes = "abrir_temas";
    public const string ToggleLogs = "toggle_logs";
    public const string TabGrade = "tab_grade";
    public const string TabAndamento = "tab_andamento";
    public const string TabDownloads = "tab_downloads";
    public const string TabTodas = "tab_todas";

    public static IReadOnlyList<AtalhoDefinicao> Todos { get; } =
    [
        new(TabGrade, "Ir para Grade Semanal", "Ctrl+1", "Navegação"),
        new(TabAndamento, "Ir para Prontos para Assistir", "Ctrl+2", "Navegação"),
        new(TabDownloads, "Ir para Downloads", "Ctrl+3", "Navegação"),
        new(TabTodas, "Ir para Minha Watchlist", "Ctrl+4", "Navegação"),
        new(Search, "Focar filtro da tela atual", "Ctrl+F", "Busca e Catálogo"),
        new(GlobalSearch, "Abrir Busca Global AniList", "Ctrl+K", "Busca e Catálogo"),
        new(Sync, "Sincronizar Temporada", "Ctrl+R", "Busca e Catálogo"),
        new(ClearSearch, "Limpar filtro da tela atual", "Escape", "Busca e Catálogo"),
        new(Cycle, "Executar Ciclo Agora", "Ctrl+Shift+R", "Watchlist e Automação"),
        new(CollapseAll, "Recolher / Expandir todos na Watchlist", "Ctrl+Shift+C", "Watchlist e Automação"),
        new(Settings, "Abrir Configurações", "Ctrl+,", "Sistema"),
        new(Themes, "Abrir seletor de Temas", "Ctrl+T", "Sistema"),
        new(ToggleLogs, "Alternar Console de Logs", "Ctrl+L", "Sistema"),
    ];

    public static Dictionary<string, string> CriarMapaPadrao() =>
        Todos.ToDictionary(d => d.Chave, d => d.Padrao, StringComparer.Ordinal);

    public static string NormalizarSequencia(string? seq)
    {
        if (string.IsNullOrWhiteSpace(seq)) { return string.Empty; }
        var partes = seq.Split('+', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries);
        if (partes.Length == 0) { return string.Empty; }

        var resultado = new List<string>(partes.Length);
        foreach (var parte in partes)
        {
            var lower = parte.ToLowerInvariant();
            if (lower is "ctrl" or "control") { resultado.Add("Ctrl"); }
            else if (lower == "shift") { resultado.Add("Shift"); }
            else if (lower == "alt") { resultado.Add("Alt"); }
            else if (lower is "esc" or "escape") { resultado.Add("Escape"); }
            else if (parte.Length == 1) { resultado.Add(parte.ToUpperInvariant()); }
            else if (lower.StartsWith('f') && int.TryParse(lower[1..], out _)) { resultado.Add("F" + lower[1..]); }
            else { resultado.Add(parte); }
        }
        return string.Join('+', resultado);
    }

    public static Dictionary<string, string> Normalizar(IReadOnlyDictionary<string, string>? atuais)
    {
        var mapa = CriarMapaPadrao();
        if (atuais is null) { return mapa; }
        foreach (var def in Todos)
        {
            if (atuais.TryGetValue(def.Chave, out var valor) && valor is not null)
            {
                mapa[def.Chave] = NormalizarSequencia(valor);
            }
        }
        return mapa;
    }

    public static IReadOnlyDictionary<string, IReadOnlyList<string>> DetectarConflitos(
        IReadOnlyDictionary<string, string> mapa)
    {
        var agrupado = new Dictionary<string, List<string>>(StringComparer.OrdinalIgnoreCase);
        foreach (var def in Todos)
        {
            var raw = mapa.GetValueOrDefault(def.Chave, def.Padrao);
            var norm = NormalizarSequencia(raw);
            if (string.IsNullOrEmpty(norm)) { continue; }
            if (!agrupado.TryGetValue(norm, out var lista))
            {
                lista = [];
                agrupado[norm] = lista;
            }
            lista.Add(def.Rotulo);
        }

        return agrupado
            .Where(kv => kv.Value.Count > 1)
            .ToDictionary(kv => kv.Key, kv => (IReadOnlyList<string>)kv.Value.AsReadOnly(), StringComparer.OrdinalIgnoreCase);
    }
}
