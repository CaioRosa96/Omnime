using Ace.Desktop.Infra;
using Ace.Presentation;
using Ace.Presentation.ViewModels;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Input;
using Avalonia.Interactivity;
using Avalonia.Layout;
using Avalonia.Media;

namespace Ace.Desktop.Modals.ConfigTabs;

/// <summary>Aba Atalhos com agrupamento por categoria, captura completa e detecção de conflitos.</summary>
public sealed partial class AbaConfigAtalhosView : UserControl
{
    private ConfiguracoesViewModel? _vm;
    private readonly Dictionary<string, TextBox> _campos = new(StringComparer.Ordinal);
    private IReadOnlyDictionary<string, IReadOnlyList<string>> _conflitosAtuais =
        new Dictionary<string, IReadOnlyList<string>>();

    public AbaConfigAtalhosView()
    {
        InitializeComponent();
    }

    public bool PossuiConflitos => _conflitosAtuais.Count > 0;

    public string ResumoConflitos => string.Join(
        "; ",
        _conflitosAtuais.Select(kv => $"{kv.Key}: {string.Join(" e ", kv.Value)}"));

    public void Vincular(ConfiguracoesViewModel vm)
    {
        _vm = vm ?? throw new ArgumentNullException(nameof(vm));
        ReconstruirLista();
    }

    public void AplicarNoDraft()
    {
        if (_vm is null) { return; }
        foreach (var (chave, tb) in _campos)
        {
            _vm.DefinirAtalho(chave, tb.Text ?? string.Empty);
        }
        AtualizarConflitos();
    }

    private void ReconstruirLista()
    {
        if (_vm is null) { return; }
        ListaAtalhosPanel.Children.Clear();
        _campos.Clear();

        foreach (var grupo in ShortcutsCatalog.Todos.GroupBy(d => d.Categoria))
        {
            ListaAtalhosPanel.Children.Add(new TextBlock
            {
                Text = grupo.Key.ToUpperInvariant(),
                FontSize = 11,
                FontWeight = FontWeight.Bold,
                Margin = new Thickness(0, 6, 0, 2),
                Foreground = Application.Current?.Resources["AceTextSecondary"] as IBrush ?? Brushes.Gray,
            });

            foreach (var def in grupo)
            {
                var valor = _vm.Atalhos.GetValueOrDefault(def.Chave, def.Padrao);
                var grid = new Grid { ColumnDefinitions = ColumnDefinitions.Parse("*,170,Auto"), ColumnSpacing = 8 };
                var lbl = new TextBlock { Text = def.Rotulo, VerticalAlignment = VerticalAlignment.Center };
                var tb = new TextBox
                {
                    Text = valor,
                    PlaceholderText = "Desabilitado",
                    Tag = def.Chave,
                };
                tb.KeyDown += OnAtalhoKeyDown;
                tb.TextChanged += (_, _) => AtualizarConflitos();

                var btnLimpar = new Button { Content = "Limpar", Padding = new Thickness(10, 4), FontSize = 11 };
                btnLimpar.Click += (_, _) =>
                {
                    tb.Text = string.Empty;
                    AtualizarConflitos();
                };

                Grid.SetColumn(lbl, 0);
                Grid.SetColumn(tb, 1);
                Grid.SetColumn(btnLimpar, 2);
                grid.Children.Add(lbl);
                grid.Children.Add(tb);
                grid.Children.Add(btnLimpar);
                ListaAtalhosPanel.Children.Add(grid);
                _campos[def.Chave] = tb;
            }
        }

        AtualizarConflitos();
    }

    private void AtualizarConflitos()
    {
        var mapa = _campos.ToDictionary(kv => kv.Key, kv => kv.Value.Text ?? string.Empty, StringComparer.Ordinal);
        _conflitosAtuais = ShortcutsCatalog.DetectarConflitos(mapa);
        BannerConflito.IsVisible = _conflitosAtuais.Count > 0;
        TxtConflitoAtalhos.Text = _conflitosAtuais.Count > 0
            ? $"Conflito de atalhos detectado — ajuste antes de salvar: {ResumoConflitos}"
            : string.Empty;
    }

    private void OnAtalhoKeyDown(object? sender, KeyEventArgs e)
    {
        if (sender is not TextBox tb) { return; }
        if (e.Key == Key.Tab) { return; }
        var seq = GestorAtalhosWindow.NormalizarEventoTecla(e.Key, e.KeyModifiers);
        if (string.IsNullOrEmpty(seq)) { return; }
        tb.Text = seq;
        e.Handled = true;
        AtualizarConflitos();
    }

    private void OnRestaurarPadroesClick(object? sender, RoutedEventArgs e)
    {
        if (_vm is null) { return; }
        _vm.RestaurarAtalhosPadrao();
        ReconstruirLista();
    }
}
