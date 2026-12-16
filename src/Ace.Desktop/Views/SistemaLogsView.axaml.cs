using Ace.Desktop.Modals;
using Ace.Presentation;
using Avalonia.Controls;
using Avalonia.Interactivity;

namespace Ace.Desktop.Views;

/// <summary>Painel de diagnóstico de sistema, ações de manutenção e histórico completo de logs.</summary>
public sealed partial class SistemaLogsView : UserControl
{
    private MainWindowViewModel? _vm;

    public SistemaLogsView()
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
        var st = vm.StatusSistema;
        TxtResumoSistema.Text =
            $"Modo qBittorrent: {st.ModoQb} | Pendentes: {st.EpisodiosPendentes} | Baixando/Traduzindo: {st.EpisodiosBaixando} | DevMode: {(st.DevMode ? "Ativo" : "Desativado")}";
        BtnPastaLogs.IsVisible = vm.DevMode;
        BtnFerramentasDev.IsVisible = vm.DevMode;
        ListaLogs.ItemsSource = vm.Rodape.LogsVisiveis;
    }

    private void OnExecutarCicloClick(object? sender, RoutedEventArgs e)
    {
        if (_vm is not null) { _ = _vm.ExecutarCicloAsync(); }
    }

    private void OnOtimizarHardlinksClick(object? sender, RoutedEventArgs e)
    {
        if (_vm is not null) { _ = _vm.OtimizarHardlinksAsync(); }
    }

    private void OnAbrirPastaBibliotecaClick(object? sender, RoutedEventArgs e)
        => _vm?.AbrirPastaBiblioteca();

    private void OnSincronizarTemporadaClick(object? sender, RoutedEventArgs e)
    {
        if (_vm is not null) { _ = _vm.SincronizarTemporadaAsync(); }
    }

    private void OnAbrirPastaLogsClick(object? sender, RoutedEventArgs e)
        => _vm?.Controller.AbrirPastaLogs();

    private async void OnAbrirFerramentasDevClick(object? sender, RoutedEventArgs e)
    {
        if (_vm is null || !_vm.DevMode) { return; }
        var owner = TopLevel.GetTopLevel(this) as Window;
        var modal = new ModalFerramentasDev(_vm, owner);
        if (owner is not null) { await modal.ShowDialog(owner).ConfigureAwait(true); }
        else { modal.Show(); }
    }
}
