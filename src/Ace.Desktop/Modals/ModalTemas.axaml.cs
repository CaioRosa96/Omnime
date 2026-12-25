using Ace.Desktop.Infra;
using Ace.Presentation;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Interactivity;
using Avalonia.Layout;
using Avalonia.Media;

namespace Ace.Desktop.Modals;

/// <summary>Seletor visual de temas com amostra de paleta, descrição e badge Ativo.</summary>
public sealed partial class ModalTemas : Window
{
    private readonly MainWindowViewModel _vm;

    public ModalTemas() : this(new MainWindowViewModel(new MockAppController(), new AvaloniaUiDispatcher(null), true))
    {
    }

    public ModalTemas(MainWindowViewModel vm, Window? owner = null)
    {
        _vm = vm ?? throw new ArgumentNullException(nameof(vm));
        InitializeComponent();
        Icon = owner?.Icon ?? ThemeResourceApplier.CarregarIconeApp();
        if (owner is not null)
        {
            ThemeResourceApplier.AplicarNoDicionario(Resources, _vm.PaletaAtual);
        }
        RenderizarTemas();
    }

    private void RenderizarTemas()
    {
        PainelCartoesTemas.Children.Clear();
        TxtTemaSelecionado.Text = $"Ativo: {_vm.PaletaAtual.Rotulo}";

        foreach (var (chave, _) in ThemeTokens.ObterOpcoesTemas())
        {
            var paleta = ThemeTokens.ObterPaleta(chave);
            var ativo = string.Equals(chave, _vm.TemaAtual, StringComparison.OrdinalIgnoreCase);

            var card = CriarCartaoTema(paleta, ativo);
            var botao = new Button
            {
                HorizontalAlignment = HorizontalAlignment.Stretch,
                HorizontalContentAlignment = HorizontalAlignment.Stretch,
                Padding = new Thickness(0),
                Background = Brushes.Transparent,
                BorderThickness = new Thickness(0),
                Content = card,
            };
            Avalonia.Automation.AutomationProperties.SetName(botao, paleta.Rotulo);
            botao.Click += (_, _) =>
            {
                _vm.AlterarTema(paleta.Chave);
                ThemeResourceApplier.AplicarNoDicionario(Resources, _vm.PaletaAtual);
                RenderizarTemas();
            };
            PainelCartoesTemas.Children.Add(botao);
        }
    }

    private static Border CriarCartaoTema(ThemePalette paleta, bool ativo)
    {
        var swatches = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 4, VerticalAlignment = VerticalAlignment.Center };
        foreach (var hex in new[] { paleta.FundoJanela, paleta.FundoCard, paleta.DestaquePrimario, paleta.DestaqueVerde, paleta.DestaqueAmbar })
        {
            swatches.Children.Add(new Border
            {
                Width = 16,
                Height = 16,
                CornerRadius = new CornerRadius(3),
                BorderThickness = new Thickness(1),
                BorderBrush = Brush.Parse(paleta.BordaSutil),
                Background = Brush.Parse(hex),
            });
        }

        var topo = new DockPanel { LastChildFill = true };
        if (ativo)
        {
            var badge = new Border
            {
                Background = Brush.Parse(paleta.DestaquePrimario),
                CornerRadius = new CornerRadius(Math.Min(4, paleta.RaioBotao)),
                Padding = new Thickness(8, 2),
                VerticalAlignment = VerticalAlignment.Center,
                Child = new TextBlock
                {
                    Text = "Ativo",
                    FontSize = 11,
                    FontWeight = FontWeight.Bold,
                    Foreground = Brush.Parse(paleta.TextoEmDestaque),
                },
            };
            DockPanel.SetDock(badge, Dock.Right);
            topo.Children.Add(badge);
        }

        var rotulo = new TextBlock
        {
            Text = paleta.Rotulo,
            FontSize = 14,
            FontWeight = FontWeight.SemiBold,
            Foreground = Brush.Parse(paleta.TextoPrimario),
            VerticalAlignment = VerticalAlignment.Center,
        };
        topo.Children.Add(rotulo);

        var descricao = new TextBlock
        {
            Text = paleta.Descricao,
            FontSize = 12,
            Foreground = Brush.Parse(paleta.TextoSecundario),
            TextWrapping = TextWrapping.Wrap,
        };

        var corpo = new StackPanel { Spacing = 6 };
        corpo.Children.Add(topo);
        corpo.Children.Add(descricao);
        corpo.Children.Add(swatches);

        return new Border
        {
            Background = Brush.Parse(paleta.FundoCard),
            BorderBrush = Brush.Parse(ativo ? paleta.DestaquePrimario : paleta.BordaSutil),
            BorderThickness = new Thickness(ativo ? 2 : 1),
            CornerRadius = new CornerRadius(paleta.RaioCard),
            Padding = new Thickness(14, 10),
            Child = corpo,
        };
    }

    private void OnFecharClick(object? sender, RoutedEventArgs e) => Close();
}
