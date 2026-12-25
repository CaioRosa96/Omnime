using Ace.Desktop.Infra;
using Ace.Presentation;
using Avalonia.Controls;
using Avalonia.Input.Platform;
using Avalonia.Interactivity;

namespace Ace.Desktop.Modals;

/// <summary>Modal exclusivo do DevMode com relatório técnico sanitizado e ações de manutenção.</summary>
public sealed partial class ModalFerramentasDev : Window
{
    private readonly MainWindowViewModel _vm;

    public ModalFerramentasDev() : this(new MainWindowViewModel(new MockAppController(), new AvaloniaUiDispatcher(null), true))
    {
    }

    public ModalFerramentasDev(MainWindowViewModel vm, Window? owner = null)
    {
        _vm = vm ?? throw new ArgumentNullException(nameof(vm));
        InitializeComponent();
        if (owner is not null)
        {
            foreach (var (k, v) in owner.Resources) { Resources[k] = v; }
            FontFamily = owner.FontFamily;
        }
        AtualizarRelatorio();
    }

    private void AtualizarRelatorio()
    {
        var dto = _vm.Controller.ColetarDiagnosticoAmbiente();
        TxtRelatorio.Text = DiagnosticFormatter.FormatarRelatorio(dto);
        TxtStatusDev.Text = "Relatório atualizado com credenciais sanitizadas.";
    }

    private void OnAtualizarClick(object? sender, RoutedEventArgs e) => AtualizarRelatorio();

    private async void OnCopiarClick(object? sender, RoutedEventArgs e)
    {
        var clipboard = TopLevel.GetTopLevel(this)?.Clipboard;
        if (clipboard is not null && !string.IsNullOrEmpty(TxtRelatorio.Text))
        {
            await clipboard.SetTextAsync(TxtRelatorio.Text).ConfigureAwait(true);
            TxtStatusDev.Text = "Relatório copiado para a área de transferência.";
        }
    }

    private void OnAbrirBancoClick(object? sender, RoutedEventArgs e) => _vm.Controller.AbrirPastaBanco();
    private void OnAbrirCacheClick(object? sender, RoutedEventArgs e) => _vm.Controller.AbrirPastaCache();
    private void OnAbrirLogsClick(object? sender, RoutedEventArgs e) => _vm.Controller.AbrirPastaLogs();

    private async void OnExecutarCicloClick(object? sender, RoutedEventArgs e)
    {
        TxtStatusDev.Text = "Executando ciclo do pipeline...";
        await _vm.ExecutarCicloAsync().ConfigureAwait(true);
        AtualizarRelatorio();
    }

    private void OnSolicitarLimparCacheClick(object? sender, RoutedEventArgs e)
    {
        ConfirmacaoBar.Solicitar(
            "Limpar cache de temporada em disco, cache de sinopses traduzidas e cache LRU de miniaturas?",
            () =>
            {
                var res = _vm.Controller.LimparCachesTemporadaESinopses();
                CoverBitmapCache.Shared.Limpar();
                AtualizarRelatorio();
                TxtStatusDev.Text = res.Mensagem;
                return Task.CompletedTask;
            });
    }

    private void OnFecharClick(object? sender, RoutedEventArgs e) => Close();
}
