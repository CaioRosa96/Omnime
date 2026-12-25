using Ace.Desktop.Infra;
using Ace.Presentation;
using Avalonia.Controls;
using Avalonia.Input;
using Avalonia.Interactivity;
using Avalonia.Threading;

namespace Ace.Desktop.Views;

/// <summary>Cabeçalho, filtros com debounce e ações globais da Watchlist.</summary>
public sealed partial class FaixaResumoWatchlistView : UserControl
{
    private MainWindowViewModel? _vm;
    private readonly DispatcherTimer _debounceBusca;
    private bool _atualizando;
    private bool _restaurandoBusca;

    public FaixaResumoWatchlistView()
    {
        InitializeComponent();
        _debounceBusca = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(200) };
        _debounceBusca.Tick += (_, _) =>
        {
            _debounceBusca.Stop();
            var texto = TxtBuscaWatchlist.Text ?? string.Empty;
            if (EasterEggSearchDetector.EhGatilhoDoom(texto))
            {
                _ = AbrirEasterEggAsync(texto);
                return;
            }
            if (_vm is not null) { _vm.TextoBuscaWatchlist = texto; }
        };
    }

    public void Vincular(MainWindowViewModel vm)
    {
        _vm = vm;
        _atualizando = true;
        try
        {
            ComboOrdenacaoWatchlist.ItemsSource = WatchlistSummaryCalculator.OpcoesOrdenacaoWatchlist.Select(o => o.Rotulo).ToArray();
            ComboOrdenacaoWatchlist.SelectedIndex = 0;
        }
        finally
        {
            _atualizando = false;
        }
    }

    public void Sincronizar(MainWindowViewModel vm, IReadOnlyList<TrackedAnimeDto> itensVisiveis)
    {
        TxtTituloWatchlist.Text = vm.AbaAtiva switch
        {
            WatchlistState.ModoEmAndamento => "Prontos para Assistir",
            WatchlistState.ModoDownloads => "Downloads em Andamento",
            _ => "Minha Watchlist",
        };
        TxtResumoGlobal.Text = vm.Watchlist.ResumoGlobal.ResumoTexto;
        BtnLimparTodosAssistidos.IsVisible = vm.Watchlist.ResumoGlobal.BytesLiberaveisAssistidos > 0;
        BtnRecolherTodos.IsVisible = itensVisiveis.Count > 0;
        BtnRecolherTodos.Content = WatchlistResumoPresenter.TextoBotaoRecolherTodos(itensVisiveis);
        BtnLimparBuscaWatchlist.IsVisible = !string.IsNullOrEmpty(TxtBuscaWatchlist.Text);
    }

    public void SolicitarConfirmacao(string mensagem, Func<Task> aoConfirmar)
        => BarraConfirmacao.Solicitar(mensagem, aoConfirmar);

    public void FocarBusca() => TxtBuscaWatchlist.Focus();

    public void LimparBusca()
    {
        _debounceBusca.Stop();
        TxtBuscaWatchlist.Text = string.Empty;
        BtnLimparBuscaWatchlist.IsVisible = false;
        if (_vm is not null) { _vm.TextoBuscaWatchlist = string.Empty; }
    }

    private void OnOrdenacaoWatchlistChanged(object? sender, SelectionChangedEventArgs e)
    {
        if (_atualizando || _vm is null || ComboOrdenacaoWatchlist.SelectedIndex < 0) { return; }
        var opcoes = WatchlistSummaryCalculator.OpcoesOrdenacaoWatchlist;
        if (ComboOrdenacaoWatchlist.SelectedIndex < opcoes.Count)
        {
            _vm.Watchlist.Ordenacao = opcoes[ComboOrdenacaoWatchlist.SelectedIndex].Chave;
        }
    }

    private void OnBuscaWatchlistTextChanged(object? sender, TextChangedEventArgs e)
    {
        if (_restaurandoBusca) { return; }
        var texto = TxtBuscaWatchlist.Text ?? string.Empty;
        BtnLimparBuscaWatchlist.IsVisible = !string.IsNullOrEmpty(texto);
        _debounceBusca.Stop();
        _debounceBusca.Interval = TimeSpan.FromMilliseconds(
            EasterEggSearchDetector.EhGatilhoDoom(texto) ? EasterEggSearchDetector.AtrasoConfirmacaoDebounceMs : 200);
        _debounceBusca.Start();
    }

    private void OnBuscaWatchlistKeyDown(object? sender, KeyEventArgs e)
    {
        if (e.Key != Key.Enter || !EasterEggSearchDetector.EhGatilhoDoom(TxtBuscaWatchlist.Text)) { return; }
        e.Handled = true;
        _debounceBusca.Stop();
        _ = AbrirEasterEggAsync(TxtBuscaWatchlist.Text);
    }

    private Task AbrirEasterEggAsync(string? texto)
        => DoomEasterEggNavigator.TentarAbrirSeGatilhoAsync(texto, _vm, this, TxtBuscaWatchlist, RestaurarFiltroAnterior);

    private void RestaurarFiltroAnterior()
    {
        _restaurandoBusca = true;
        try
        {
            var anterior = _vm?.TextoBuscaWatchlist ?? string.Empty;
            TxtBuscaWatchlist.Text = anterior;
            BtnLimparBuscaWatchlist.IsVisible = !string.IsNullOrEmpty(anterior);
        }
        finally { _restaurandoBusca = false; }
    }

    private void OnLimparBuscaClick(object? sender, RoutedEventArgs e) => LimparBusca();

    private void OnExibirAssistidosChanged(object? sender, RoutedEventArgs e)
    {
        if (_vm is not null) { _vm.ExibirAssistidos = ChkExibirAssistidos.IsChecked == true; }
    }

    private void OnExecutarCicloClick(object? sender, RoutedEventArgs e)
    {
        if (_vm is not null) { _ = _vm.ExecutarCicloAsync(); }
    }

    private void OnRecolherTodosClick(object? sender, RoutedEventArgs e)
    {
        if (_vm is null) { return; }
        var visiveis = _vm.WatchlistFiltrada;
        var recolher = !WatchlistResumoPresenter.TodosRecolhidos(visiveis);
        _vm.DefinirRecolhimentoTodos(visiveis.Select(a => a.AnilistId), recolher);
    }

    private void OnLimparTodosAssistidosClick(object? sender, RoutedEventArgs e)
    {
        if (_vm is null) { return; }
        BarraConfirmacao.Solicitar(
            "Remover todos os vídeos assistidos da Biblioteca mantendo torrents em seed intactos?",
            () => _vm.LimparTodosAssistidosAsync());
    }
}
