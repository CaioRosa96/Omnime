using Ace.Presentation;
using Avalonia.Automation;
using Avalonia.Controls;
using Avalonia.Interactivity;

namespace Ace.Desktop.Views;

/// <summary>Rodapé permanente com barra de progresso global, nível de log e console retrátil.</summary>
public sealed partial class RodapeConsoleView : UserControl
{
    private MainWindowViewModel? _vm;
    private bool _atualizandoNivel;

    public RodapeConsoleView()
    {
        InitializeComponent();
        ComboNivelLog.ItemsSource = new[] { "INFO", "DEBUG" };
    }

    public void Vincular(MainWindowViewModel vm)
    {
        _vm = vm;
        Sincronizar(vm);
    }

    public void Sincronizar(MainWindowViewModel vm)
    {
        var r = vm.Rodape;
        var alertaOnboarding = OnboardingPresenter.FormatarAlertaRodape(vm.StatusSistema);
        TxtStatusCiclo.Text = r.StatusCicloTexto;
        TxtMensagemRodape.Text = !r.Ocupado && !string.IsNullOrWhiteSpace(alertaOnboarding)
            ? alertaOnboarding
            : r.MensagemStatus;
        TxtEstadoOcupado.Text = r.Ocupado ? "Processando..." : string.Empty;
        BarProgressoRodape.IsVisible = r.Ocupado;

        BtnAlternarConsole.IsVisible = vm.DevMode;
        PainelConsole.IsVisible = vm.DevMode && r.ConsoleExpandido;
        ListaConsole.ItemsSource = r.LogsVisiveis;
        var textoConsole = r.LogsVisiveis.Count > 0 ? $"Console ({r.LogsVisiveis.Count})" : "Console";
        TxtAlternarConsole.Text = textoConsole;
        AutomationProperties.SetName(BtnAlternarConsole, textoConsole);

        if (vm.DevMode)
        {
            _atualizandoNivel = true;
            try
            {
                var nivel = vm.ObterNivelLog();
                ComboNivelLog.SelectedIndex = string.Equals(nivel, "DEBUG", StringComparison.OrdinalIgnoreCase) ? 1 : 0;
            }
            finally
            {
                _atualizandoNivel = false;
            }
        }
    }

    private void OnNivelLogChanged(object? sender, SelectionChangedEventArgs e)
    {
        if (_atualizandoNivel || _vm is null || ComboNivelLog.SelectedItem is not string nivel) { return; }
        _vm.DefinirNivelLog(nivel);
    }

    private void OnLimparConsoleClick(object? sender, RoutedEventArgs e) => _vm?.Rodape.LimparConsole();

    private void OnAlternarConsoleClick(object? sender, RoutedEventArgs e) => _vm?.Rodape.AlternarConsole();

    private void OnVerificarAgoraClick(object? sender, RoutedEventArgs e)
    {
        if (_vm is not null) { _ = _vm.ExecutarCicloAsync(); }
    }
}
