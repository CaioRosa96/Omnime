using Ace.Desktop.Modals;
using Ace.Presentation;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Interactivity;
using Avalonia.Media;
using Avalonia.Threading;

namespace Ace.Desktop.Views;

/// <summary>Faixa compacta no topo da janela para provisionar sidecars em 1 clique.</summary>
public sealed partial class BannerOnboardingView : UserControl
{
    private MainWindowViewModel? _vm;
    private bool _preparando;

    public BannerOnboardingView()
    {
        InitializeComponent();
    }

    public void Vincular(MainWindowViewModel vm)
    {
        _vm = vm;
        Sincronizar(vm);
    }

    public void Sincronizar(MainWindowViewModel vm)
    {
        var cfg = vm.Controller.ObterConfiguracaoAtual();
        var banner = vm.ModoMock
            ? OnboardingPresenter.ApresentarBanner(vm.StatusSistema, dispensado: true)
            : OnboardingPresenter.ApresentarBanner(vm.StatusSistema, cfg.OnboardingDispensado);

        IsVisible = banner.Visivel;
        if (!banner.Visivel) { return; }

        TxtTituloBanner.Text = banner.Titulo;
        if (!_preparando)
        {
            TxtSubtituloBanner.Text = banner.Subtitulo;
        }
        BtnPrepararTudo.Content = banner.TextoBotaoPrimario;
        BtnPrepararTudo.IsEnabled = !_preparando;
        BtnInstalarMpchcBanner.IsVisible = !vm.StatusSistema.MpchcDisponivel;
        BtnInstalarMpchcBanner.IsEnabled = !_preparando;

        PainelChipsBanner.Children.Clear();
        foreach (var item in banner.Itens)
        {
            var corTexto = Brush.Parse(item.Pronto ? vm.PaletaAtual.DestaqueVerde : vm.PaletaAtual.DestaqueAmbar);
            var chip = new Border
            {
                BorderBrush = corTexto,
                BorderThickness = new Thickness(1),
                CornerRadius = new CornerRadius(Math.Min(4, vm.PaletaAtual.RaioBotao)),
                Padding = new Thickness(8, 3),
                Margin = new Thickness(0, 0, 8, 4),
                Child = new TextBlock
                {
                    Text = $"{item.Titulo}: {item.Detalhe}",
                    FontSize = 11,
                    Foreground = corTexto
                }
            };
            PainelChipsBanner.Children.Add(chip);
        }
    }

    private async void OnPrepararTudoClick(object? sender, RoutedEventArgs e)
    {
        if (_vm is null || _preparando) { return; }
        _preparando = true;
        BarProgressoBanner.IsVisible = true;
        BtnPrepararTudo.IsEnabled = false;
        try
        {
            var (_, msg) = await _vm.Controller.PrepararTudoAutomaticamenteAsync((p, txt) =>
                Dispatcher.UIThread.Post(() =>
                {
                    BarProgressoBanner.Value = Math.Clamp(p * 100.0, 0, 100);
                    TxtSubtituloBanner.Text = txt;
                })).ConfigureAwait(true);
            TxtSubtituloBanner.Text = msg;
            _vm.RecarregarSnapshot();
        }
        finally
        {
            _preparando = false;
            BarProgressoBanner.IsVisible = false;
            Sincronizar(_vm);
        }
    }

    private async void OnInstalarMpchcBannerClick(object? sender, RoutedEventArgs e)
    {
        if (_vm is null || _preparando) { return; }
        _preparando = true;
        BarProgressoBanner.IsVisible = true;
        BtnInstalarMpchcBanner.IsEnabled = false;
        try
        {
            var caminho = await _vm.Controller.BaixarMpchcPortatilAsync((p, txt) =>
                Dispatcher.UIThread.Post(() =>
                {
                    BarProgressoBanner.Value = Math.Clamp(p * 100.0, 0, 100);
                    TxtSubtituloBanner.Text = txt;
                })).ConfigureAwait(true);
            TxtSubtituloBanner.Text = $"MPC-HC pronto em: {caminho}";
            _vm.RecarregarSnapshot();
        }
        finally
        {
            _preparando = false;
            BarProgressoBanner.IsVisible = false;
            Sincronizar(_vm);
        }
    }

    private async void OnConfigurarManualClick(object? sender, RoutedEventArgs e)
    {
        if (_vm is null) { return; }
        var owner = TopLevel.GetTopLevel(this) as Window;
        var modal = new ModalConfiguracoes(_vm, owner, abaInicial: 2);
        if (owner is not null) { await modal.ShowDialog(owner).ConfigureAwait(true); }
        else { modal.Show(); }
    }

    private async void OnAbrirAssistenteClick(object? sender, RoutedEventArgs e)
    {
        if (_vm is null) { return; }
        var owner = TopLevel.GetTopLevel(this) as Window;
        var wizard = new WizardConfiguracaoInicial(_vm, owner);
        if (owner is not null) { await wizard.ShowDialog(owner).ConfigureAwait(true); }
        else { wizard.Show(); }
    }

    private void OnDispensarClick(object? sender, RoutedEventArgs e) => _vm?.DispensarOnboarding();
}
