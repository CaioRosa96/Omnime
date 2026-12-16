using Ace.Desktop.Infra;
using Ace.Presentation;
using Ace.Presentation.ViewModels;
using Avalonia.Controls;
using Avalonia.Interactivity;

namespace Ace.Desktop.Modals;

/// <summary>Modal central de Configurações em 5 abas modulares com guarda de conflitos e migração.</summary>
public sealed partial class ModalConfiguracoes : Window
{
    private readonly MainWindowViewModel _mainVm;
    private readonly ConfiguracoesViewModel _vm;
    private readonly string _bibliotecaInicial;

    public ModalConfiguracoes() : this(
        new MainWindowViewModel(new MockAppController(), new AvaloniaUiDispatcher(null), true))
    {
    }

    public ModalConfiguracoes(MainWindowViewModel mainVm, Window? owner = null, int abaInicial = 0)
    {
        _mainVm = mainVm ?? throw new ArgumentNullException(nameof(mainVm));
        _vm = new ConfiguracoesViewModel(mainVm.Controller);
        _bibliotecaInicial = _vm.Draft.LibraryDir;
        InitializeComponent();
        Icon = owner?.Icon ?? ThemeResourceApplier.CarregarIconeApp();
        if (owner is not null)
        {
            ThemeResourceApplier.AplicarNoDicionario(Resources, _mainVm.PaletaAtual);
        }

        AbaGeral.Vincular(_vm);
        AbaArmazenamento.Vincular(_vm);
        AbaIntegracoes.Vincular(_vm);
        AbaAtalhos.Vincular(_vm);
        AbaSobre.Vincular(_vm);

        TabsConfig.SelectedIndex = Math.Clamp(abaInicial, 0, Math.Max(0, TabsConfig.ItemCount - 1));
    }

    private void OnCancelarClick(object? sender, RoutedEventArgs e) => Close();

    private async void OnSalvarClick(object? sender, RoutedEventArgs e)
    {
        AbaGeral.AplicarNoDraft();
        AbaArmazenamento.AplicarNoDraft();
        AbaIntegracoes.AplicarNoDraft();
        AbaAtalhos.AplicarNoDraft();

        if (AbaAtalhos.PossuiConflitos)
        {
            TxtErroConfig.Text = $"Ajuste os conflitos de atalho antes de salvar: {AbaAtalhos.ResumoConflitos}";
            TxtErroConfig.IsVisible = true;
            TabsConfig.SelectedIndex = 3;
            return;
        }
        TxtErroConfig.IsVisible = false;

        var novaBib = _vm.Draft.LibraryDir;
        if (!string.Equals(_bibliotecaInicial, novaBib, StringComparison.OrdinalIgnoreCase)
            && !string.IsNullOrWhiteSpace(novaBib)
            && _mainVm.Controller.PossuiArquivosParaMigrar(_bibliotecaInicial))
        {
            var aviso = new ModalAvisoMigracao(_vm, _bibliotecaInicial, novaBib, this);
            var prosseguir = await aviso.ShowDialog<bool>(this).ConfigureAwait(true);
            if (!prosseguir)
            {
                return;
            }
        }

        _vm.Salvar();
        _mainVm.AlterarTema(_vm.Draft.Tema);
        _mainVm.RecarregarSnapshot();
        Close();
    }
}
