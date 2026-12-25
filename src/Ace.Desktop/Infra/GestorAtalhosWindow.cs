using Ace.Presentation;
using Avalonia.Controls;
using Avalonia.Input;

namespace Ace.Desktop.Infra;

/// <summary>Ações da MainWindow acionáveis pelos 13 atalhos configuráveis.</summary>
public sealed record AcoesAtalhosJanela(
    Action FocarFiltroAtual,
    Action LimparFiltroAtual,
    Action AbrirBuscaGlobal,
    Action AbrirConfiguracoes,
    Action AbrirTemas,
    Action AlternarRecolherTodos);

/// <summary>Vincula atalhos configuráveis do ShortcutsCatalog à MainWindow ao vivo.</summary>
public static class GestorAtalhosWindow
{
    private static readonly HashSet<Key> TeclasEdicaoTexto = [Key.C, Key.V, Key.X, Key.A, Key.Z, Key.Y];

    public static string? NormalizarEventoTecla(Key key, KeyModifiers modifiers)
    {
        if (key is Key.LeftCtrl or Key.RightCtrl or Key.LeftShift or Key.RightShift
            or Key.LeftAlt or Key.RightAlt or Key.LWin or Key.RWin or Key.None)
        {
            return null;
        }

        var partes = new List<string>();
        if (modifiers.HasFlag(KeyModifiers.Control)) { partes.Add("Ctrl"); }
        if (modifiers.HasFlag(KeyModifiers.Alt)) { partes.Add("Alt"); }
        if (modifiers.HasFlag(KeyModifiers.Shift)) { partes.Add("Shift"); }

        var tecla = MapearNomeTecla(key);
        if (string.IsNullOrEmpty(tecla)) { return null; }

        var semModificadorPermitido = key == Key.Escape || (key >= Key.F1 && key <= Key.F12);
        if (partes.Count == 0 && !semModificadorPermitido) { return null; }

        partes.Add(tecla);
        return string.Join("+", partes);
    }

    public static void Vincular(Window window, MainWindowViewModel vm, AcoesAtalhosJanela acoes)
    {
        window.KeyDown += (_, e) =>
        {
            if (DeveIgnorarFocoEmTextBox(e)) { return; }

            var seq = NormalizarEventoTecla(e.Key, e.KeyModifiers);
            if (string.IsNullOrEmpty(seq)) { return; }

            var mapa = ShortcutsCatalog.Normalizar(vm.Controller.ObterConfiguracaoAtual().Shortcuts);
            var acao = mapa.FirstOrDefault(kv => string.Equals(kv.Value, seq, StringComparison.OrdinalIgnoreCase)).Key;
            if (string.IsNullOrEmpty(acao)) { return; }

            e.Handled = true;
            ExecutarAcao(acao, vm, acoes);
        };
    }

    private static bool DeveIgnorarFocoEmTextBox(KeyEventArgs e)
    {
        if (e.Source is not TextBox) { return false; }
        if (e.Key == Key.Escape || (e.Key >= Key.F1 && e.Key <= Key.F12)) { return false; }
        if (e.KeyModifiers == KeyModifiers.Control && TeclasEdicaoTexto.Contains(e.Key)) { return true; }
        return e.KeyModifiers is KeyModifiers.None or KeyModifiers.Shift;
    }

    private static void ExecutarAcao(string acao, MainWindowViewModel vm, AcoesAtalhosJanela acoes)
    {
        switch (acao)
        {
            case ShortcutsCatalog.Sync:
                _ = vm.SincronizarTemporadaAsync(forcarRede: true);
                break;
            case ShortcutsCatalog.Cycle:
                _ = vm.ExecutarCicloAsync();
                break;
            case ShortcutsCatalog.Search:
                acoes.FocarFiltroAtual();
                break;
            case ShortcutsCatalog.GlobalSearch:
                acoes.AbrirBuscaGlobal();
                break;
            case ShortcutsCatalog.ClearSearch:
                acoes.LimparFiltroAtual();
                break;
            case ShortcutsCatalog.CollapseAll:
                acoes.AlternarRecolherTodos();
                break;
            case ShortcutsCatalog.Settings:
                acoes.AbrirConfiguracoes();
                break;
            case ShortcutsCatalog.Themes:
                acoes.AbrirTemas();
                break;
            case ShortcutsCatalog.ToggleLogs:
                if (vm.DevMode) { vm.Rodape.AlternarConsole(); }
                break;
            case ShortcutsCatalog.TabGrade:
                vm.AbaAtiva = "grade";
                break;
            case ShortcutsCatalog.TabAndamento:
                vm.AbaAtiva = WatchlistState.ModoEmAndamento;
                break;
            case ShortcutsCatalog.TabDownloads:
                vm.AbaAtiva = WatchlistState.ModoDownloads;
                break;
            case ShortcutsCatalog.TabTodas:
                vm.AbaAtiva = WatchlistState.ModoTodos;
                break;
        }
    }

    private static string MapearNomeTecla(Key key) => key switch
    {
        Key.Escape => "Escape",
        Key.OemComma => ",",
        Key.OemPeriod => ".",
        >= Key.D0 and <= Key.D9 => ((int)(key - Key.D0)).ToString(),
        >= Key.NumPad0 and <= Key.NumPad9 => ((int)(key - Key.NumPad0)).ToString(),
        _ => key.ToString(),
    };
}
