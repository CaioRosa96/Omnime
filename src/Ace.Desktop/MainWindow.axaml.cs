using System.ComponentModel;
using Ace.Desktop.Infra;
using Ace.Desktop.Modals;
using Ace.Presentation;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Threading;

namespace Ace.Desktop;

/// <summary>Casca principal Avalonia coordenando tema dinâmico, onboarding e views modulares.</summary>
public sealed partial class MainWindow : Window
{
    private readonly MainWindowViewModel _vm;
    private bool _wizardVerificado;
    private bool _wizardAberto;

    public MainWindow() : this(new MainWindowViewModel(new MockAppController(), new AvaloniaUiDispatcher(null), true))
    {
    }

    public MainWindow(MainWindowViewModel viewModel)
    {
        _vm = viewModel ?? throw new ArgumentNullException(nameof(viewModel));
        CoverBitmapCache.Shared.ConfigurarBaixador((id, url, ct) => _vm.BaixarCapaAsync(id, url, ct));
        InitializeComponent();
        Title = _vm.TituloJanela;
        Icon = ThemeResourceApplier.CarregarIconeApp();

        Header.Vincular(_vm);
        BannerAtualizacao.Vincular(_vm);
        BannerOnboarding.Vincular(_vm);
        Sidebar.Vincular(_vm);
        GradeView.Vincular(_vm);
        WatchlistPanel.Vincular(_vm);
        SistemaView.Vincular(_vm);
        RodapeView.Vincular(_vm);

        GestorAtalhosWindow.Vincular(
            this,
            _vm,
            new AcoesAtalhosJanela(
                FocarFiltroAtual: () => { if (_vm.AbaAtiva == "grade") { GradeView.FocarBusca(); } else { WatchlistPanel.FocarBusca(); } },
                LimparFiltroAtual: () => { Header.LimparBusca(); GradeView.LimparBusca(); WatchlistPanel.LimparBusca(); },
                AbrirBuscaGlobal: () => _ = Header.AbrirBuscaGlobalAsync(),
                AbrirConfiguracoes: () => _ = new ModalConfiguracoes(_vm, this).ShowDialog(this),
                AbrirTemas: () => _ = new ModalTemas(_vm, this).ShowDialog(this),
                AlternarRecolherTodos: () =>
                {
                    var visiveis = _vm.WatchlistFiltrada;
                    if (visiveis.Count > 0)
                    {
                        _vm.DefinirRecolhimentoTodos(
                            visiveis.Select(a => a.AnilistId),
                            !WatchlistResumoPresenter.TodosRecolhidos(visiveis));
                    }
                }));

        _vm.PropertyChanged += OnViewModelPropertyChanged;
        Opened += OnWindowOpenedAsync;
        AplicarTema(_vm.PaletaAtual);
        SincronizarTudo();
    }

    private async void OnWindowOpenedAsync(object? sender, EventArgs e)
    {
        AplicarGeometriaInicial();
        await VerificarWizardInicialAsync().ConfigureAwait(true);
    }

    private void AplicarGeometriaInicial()
    {
        var screen = Screens.ScreenFromWindow(this) ?? Screens.Primary;
        if (screen is null) { return; }

        var area = screen.WorkingArea;
        var escala = screen.Scaling > 0 ? screen.Scaling : 1.0;
        var geo = GeometriaHelper.CalcularGeometriaJanelaPrincipal(area.Width, area.Height, escala);
        Width = geo.Largura;
        Height = geo.Altura;
        MinWidth = geo.LarguraMinima;
        MinHeight = geo.AlturaMinima;
        Position = new PixelPoint(
            area.X + (int)Math.Round(geo.PosicaoX * escala),
            area.Y + (int)Math.Round(geo.PosicaoY * escala));
    }

    private async Task VerificarWizardInicialAsync()
    {
        if (_wizardVerificado || _wizardAberto || !_vm.InicializacaoInicialConcluida) { return; }
        _wizardVerificado = true;
        var cfg = _vm.Controller.ObterConfiguracaoAtual();
        if (!WizardInicialPresenter.DeveExibirWizardBloqueante(_vm.StatusSistema, cfg, _vm.ModoMock)) { return; }

        _wizardAberto = true;
        try
        {
            var wizard = new WizardConfiguracaoInicial(_vm, this);
            await wizard.ShowDialog(this).ConfigureAwait(true);
        }
        finally
        {
            _wizardAberto = false;
        }
    }

    private void OnViewModelPropertyChanged(object? sender, PropertyChangedEventArgs e)
    {
        if (!Dispatcher.UIThread.CheckAccess())
        {
            Dispatcher.UIThread.Post(() => OnViewModelPropertyChanged(sender, e));
            return;
        }
        switch (e.PropertyName)
        {
            case nameof(MainWindowViewModel.PaletaAtual) or nameof(MainWindowViewModel.TemaAtual):
                AplicarTema(_vm.PaletaAtual);
                Sidebar.Sincronizar(_vm);
                GradeView.Sincronizar(_vm);
                WatchlistPanel.Sincronizar(_vm);
                break;
            case nameof(MainWindowViewModel.AbaAtiva):
                AtualizarVisibilidadeAbas();
                Sidebar.Sincronizar(_vm);
                WatchlistPanel.Sincronizar(_vm);
                break;
            case nameof(MainWindowViewModel.GradeFiltrada) or nameof(MainWindowViewModel.ContagemGradeTexto) or nameof(MainWindowViewModel.DiaSelecionado):
                GradeView.Sincronizar(_vm);
                break;
            case nameof(MainWindowViewModel.WatchlistFiltrada) or nameof(MainWindowViewModel.EstadoVazioWatchlist):
                WatchlistPanel.Sincronizar(_vm);
                break;
            case nameof(MainWindowViewModel.Logs) or nameof(MainWindowViewModel.MensagemStatus) or nameof(MainWindowViewModel.Ocupado):
                RodapeView.Sincronizar(_vm);
                if (_vm.DevMode) { SistemaView.Sincronizar(_vm); }
                break;
            case nameof(MainWindowViewModel.Contadores):
                Sidebar.Sincronizar(_vm);
                break;
            case nameof(MainWindowViewModel.StatusSistema):
                Sidebar.Sincronizar(_vm);
                BannerOnboarding.Sincronizar(_vm);
                _ = VerificarWizardInicialAsync();
                break;
            case nameof(MainWindowViewModel.InicializacaoInicialConcluida):
                _ = VerificarWizardInicialAsync();
                break;
            case nameof(MainWindowViewModel.AtualizacaoDisponivel):
                BannerAtualizacao.Sincronizar(_vm);
                break;
            case nameof(MainWindowViewModel.DevMode):
                AtualizarVisibilidadeAbas();
                Header.Sincronizar(_vm);
                Sidebar.Sincronizar(_vm);
                GradeView.Sincronizar(_vm);
                WatchlistPanel.Sincronizar(_vm);
                SistemaView.Sincronizar(_vm);
                RodapeView.Sincronizar(_vm);
                break;
            default:
                SincronizarTudo();
                break;
        }
    }

    private void SincronizarTudo()
    {
        AtualizarVisibilidadeAbas();
        Header.Sincronizar(_vm);
        BannerAtualizacao.Sincronizar(_vm);
        BannerOnboarding.Sincronizar(_vm);
        Sidebar.Sincronizar(_vm);
        GradeView.Sincronizar(_vm);
        WatchlistPanel.Sincronizar(_vm);
        SistemaView.Sincronizar(_vm);
        RodapeView.Sincronizar(_vm);
    }

    private void AtualizarVisibilidadeAbas()
    {
        GradeView.IsVisible = _vm.AbaAtiva == "grade";
        WatchlistPanel.IsVisible = _vm.AbaAtiva is "watchlist" or "em_andamento" or "downloads";
        SistemaView.IsVisible = _vm.AbaAtiva == "sistema" && _vm.DevMode;
    }

    private void AplicarTema(ThemePalette paleta)
        => ThemeResourceApplier.AplicarNoAplicativo(paleta, this);
}
