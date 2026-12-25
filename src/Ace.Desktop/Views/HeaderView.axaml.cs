using Ace.Desktop.Infra;
using Ace.Desktop.Modals;
using Ace.Domain;
using Ace.Presentation;
using Avalonia.Controls;
using Avalonia.Input;
using Avalonia.Interactivity;

namespace Ace.Desktop.Views;

/// <summary>Barra superior fixa com identidade ACE, busca global AniList, Tema e Config.</summary>
public sealed partial class HeaderView : UserControl
{
    private MainWindowViewModel? _vm;

    public HeaderView()
    {
        InitializeComponent();
        TxtVersaoTag.Text = InfoVersao.Tag;
    }

    public void Vincular(MainWindowViewModel vm)
    {
        _vm = vm;
        Sincronizar(vm);
    }

    public void Sincronizar(MainWindowViewModel vm)
    {
        BadgeMockHeader.IsVisible = vm.ModoMock;
        BtnFerramentasDevHeader.IsVisible = vm.DevMode;
    }

    public void FocarBuscaGlobal() => TxtBuscaGlobalHeader.Focus();

    public void LimparBusca()
    {
        TxtBuscaGlobalHeader.Text = string.Empty;
        BtnLimparBuscaHeader.IsVisible = false;
    }

    public async Task AbrirBuscaGlobalAsync()
    {
        if (_vm is null) { return; }
        var termo = (TxtBuscaGlobalHeader.Text ?? string.Empty).Trim();
        if (await DoomEasterEggNavigator.TentarAbrirSeGatilhoAsync(termo, _vm, this, TxtBuscaGlobalHeader, LimparBusca).ConfigureAwait(true))
        {
            return;
        }
        var owner = TopLevel.GetTopLevel(this) as Window;
        var modal = new ModalBuscaGlobal(_vm, owner, termo);
        if (owner is not null) { await modal.ShowDialog(owner).ConfigureAwait(true); }
        else { modal.Show(); }
    }

    private async void OnTemaClick(object? sender, RoutedEventArgs e)
    {
        if (_vm is null) { return; }
        var owner = TopLevel.GetTopLevel(this) as Window;
        var modal = new ModalTemas(_vm, owner);
        if (owner is not null) { await modal.ShowDialog(owner).ConfigureAwait(true); }
        else { modal.Show(); }
    }

    private void OnBuscaHeaderTextChanged(object? sender, TextChangedEventArgs e)
        => BtnLimparBuscaHeader.IsVisible = !string.IsNullOrEmpty(TxtBuscaGlobalHeader.Text);

    private void OnLimparBuscaHeaderClick(object? sender, RoutedEventArgs e) => LimparBusca();

    private void OnBuscaHeaderKeyDown(object? sender, KeyEventArgs e)
    {
        if (e.Key == Key.Enter)
        {
            e.Handled = true;
            _ = AbrirBuscaGlobalAsync();
        }
    }

    private void OnBuscarHeaderClick(object? sender, RoutedEventArgs e)
        => _ = AbrirBuscaGlobalAsync();

    private async void OnConfigClick(object? sender, RoutedEventArgs e)
    {
        if (_vm is null) { return; }
        var owner = TopLevel.GetTopLevel(this) as Window;
        var modal = new ModalConfiguracoes(_vm, owner);
        if (owner is not null) { await modal.ShowDialog(owner).ConfigureAwait(true); }
        else { modal.Show(); }
    }

    private async void OnFerramentasDevClick(object? sender, RoutedEventArgs e)
    {
        if (_vm is null || !_vm.DevMode) { return; }
        var owner = TopLevel.GetTopLevel(this) as Window;
        var modal = new ModalFerramentasDev(_vm, owner);
        if (owner is not null) { await modal.ShowDialog(owner).ConfigureAwait(true); }
        else { modal.Show(); }
    }
}
