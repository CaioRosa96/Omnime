using Ace.Desktop.Infra;
using Ace.Presentation;
using Avalonia.Controls;
using Avalonia.Input;
using Avalonia.Interactivity;

namespace Ace.Desktop.Modals;

/// <summary>Modal de busca global no AniList com debounce de 350ms, paginação e edição segura.</summary>
public sealed partial class ModalBuscaGlobal : Window
{
    private readonly MainWindowViewModel _vm;
    private readonly List<AnimeSeasonCardDto> _resultados = [];
    private CancellationTokenSource? _debounceCts;
    private int _paginaAtual = 1;
    private string _ultimoTermoValido = string.Empty;
    private bool _restaurandoTexto;

    public ModalBuscaGlobal() : this(new MainWindowViewModel(new MockAppController(), new AvaloniaUiDispatcher(null), true))
    {
    }

    public ModalBuscaGlobal(MainWindowViewModel vm, Window? owner = null, string? termoInicial = null)
    {
        _vm = vm ?? throw new ArgumentNullException(nameof(vm));
        InitializeComponent();
        HerdarRecursosTema(owner);
        AtualizarBotoesPagina();
        var termo = (termoInicial ?? string.Empty).Trim();
        if (termo.Length >= 2)
        {
            TxtBusca.Text = termo;
            _ = ExecutarBuscaAsync();
        }
    }

    private void HerdarRecursosTema(Window? owner)
    {
        if (owner is null) { return; }
        foreach (var (k, v) in owner.Resources) { Resources[k] = v; }
        FontFamily = owner.FontFamily;
    }

    private void OnBuscaTextChanged(object? sender, TextChangedEventArgs e)
    {
        if (_restaurandoTexto) { return; }
        _paginaAtual = 1;
        AgendarBuscaComDebounce();
    }

    private void OnBuscaKeyDown(object? sender, KeyEventArgs e)
    {
        if (e.Key != Key.Enter) { return; }
        e.Handled = true;
        _debounceCts?.Cancel();
        _paginaAtual = 1;
        _ = ExecutarBuscaAsync();
    }

    private void OnBuscarAgoraClick(object? sender, RoutedEventArgs e)
    {
        _paginaAtual = 1;
        _ = ExecutarBuscaAsync();
    }

    private void OnFecharClick(object? sender, RoutedEventArgs e) => Close();

    private void OnPaginaAnteriorClick(object? sender, RoutedEventArgs e)
    {
        if (_paginaAtual > 1)
        {
            _paginaAtual--;
            _ = ExecutarBuscaAsync();
        }
    }

    private void OnProximaPaginaClick(object? sender, RoutedEventArgs e)
    {
        _paginaAtual++;
        _ = ExecutarBuscaAsync();
    }

    private async void OnAlternarWatchlistClick(object? sender, RoutedEventArgs e)
    {
        if (sender is not Button { DataContext: AnimeSeasonCardDto card }) { return; }

        if (card.IsTracked)
        {
            var anime = _vm.Controller.ListarWatchlistSnapshot()
                .FirstOrDefault(w => w.AnilistId == card.AnilistId);
            if (anime is not null)
            {
                var modalPerfil = new ModalPerfilAnime(_vm, anime, this);
                await modalPerfil.ShowDialog(this).ConfigureAwait(true);
            }
            return;
        }

        var modal = new ModalConfigurarAcompanhamento(_vm, card, this);
        await modal.ShowDialog(this).ConfigureAwait(true);
        var adicionado = _vm.Grade.ObterCardPorId(card.AnilistId)?.IsTracked == true
            || _vm.Controller.ListarWatchlistSnapshot().Any(w => w.AnilistId == card.AnilistId);
        if (!adicionado) { return; }

        var idx = _resultados.FindIndex(r => r.AnilistId == card.AnilistId);
        if (idx >= 0)
        {
            _resultados[idx] = _resultados[idx] with { IsTracked = true };
            ListaResultados.ItemsSource = _resultados.ToArray();
        }
    }

    private async void OnToggleSinopseClick(object? sender, RoutedEventArgs e)
    {
        if (sender is not Button { DataContext: AnimeSeasonCardDto card }) { return; }
        var idx = _resultados.FindIndex(r => r.AnilistId == card.AnilistId);
        if (idx < 0) { return; }

        var expandido = !card.SynopsisExpanded;
        _resultados[idx] = _resultados[idx] with { SynopsisExpanded = expandido };
        ListaResultados.ItemsSource = _resultados.ToArray();

        if (!expandido || !string.IsNullOrWhiteSpace(card.TranslatedSynopsis) || string.IsNullOrWhiteSpace(card.SynopsisShort))
        {
            return;
        }
        var pt = await _vm.Controller.TraduzirSinopseAsync(card.AnilistId, card.SynopsisShort).ConfigureAwait(true);
        var idxAtual = _resultados.FindIndex(r => r.AnilistId == card.AnilistId);
        if (idxAtual >= 0 && !string.IsNullOrWhiteSpace(pt))
        {
            _resultados[idxAtual] = _resultados[idxAtual] with { TranslatedSynopsis = pt };
            ListaResultados.ItemsSource = _resultados.ToArray();
        }
    }

    private void AgendarBuscaComDebounce()
    {
        _debounceCts?.Cancel();
        _debounceCts?.Dispose();
        _debounceCts = new CancellationTokenSource();
        var token = _debounceCts.Token;
        var atrasoMs = EasterEggSearchDetector.EhGatilhoDoom(TxtBusca.Text)
            ? EasterEggSearchDetector.AtrasoConfirmacaoDebounceMs
            : 350;

        _ = Task.Run(async () =>
        {
            try
            {
                await Task.Delay(atrasoMs, token).ConfigureAwait(false);
                if (!token.IsCancellationRequested)
                {
                    await global::Avalonia.Threading.Dispatcher.UIThread.InvokeAsync(() => ExecutarBuscaAsync());
                }
            }
            catch (OperationCanceledException)
            {
                // Novo caractere digitado antes do fim do debounce.
            }
        }, token);
    }

    private async Task ExecutarBuscaAsync()
    {
        var termo = (TxtBusca.Text ?? string.Empty).Trim();
        if (EasterEggSearchDetector.EhGatilhoDoom(termo))
        {
            _debounceCts?.Cancel();
            await DoomEasterEggNavigator.TentarAbrirSeGatilhoAsync(termo, _vm, this, TxtBusca, RestaurarTextoBuscaAnterior).ConfigureAwait(true);
            return;
        }
        if (termo.Length < 2)
        {
            _ultimoTermoValido = string.Empty;
            _resultados.Clear();
            ListaResultados.ItemsSource = Array.Empty<AnimeSeasonCardDto>();
            TxtStatus.Text = "Digite ao menos 2 caracteres para buscar no AniList.";
            AtualizarBotoesPagina();
            return;
        }

        _ultimoTermoValido = termo;
        TxtStatus.Text = $"Buscando \"{termo}\" (página {_paginaAtual})...";
        try
        {
            var itens = await _vm.BuscarAnimesGlobalAsync(termo, _paginaAtual).ConfigureAwait(true);
            _resultados.Clear();
            _resultados.AddRange(itens);
            ListaResultados.ItemsSource = _resultados.ToArray();
            TxtStatus.Text = _resultados.Count == 0
                ? "Nenhum anime encontrado para este termo."
                : $"{_resultados.Count} resultado(s) encontrado(s).";
            _ = TraduzirPrimeirasSinopsesAsync();
        }
        catch (Exception ex)
        {
            TxtStatus.Text = $"Falha ao consultar AniList: {ex.Message}";
        }
        AtualizarBotoesPagina();
    }

    private async Task TraduzirPrimeirasSinopsesAsync()
    {
        if (!_vm.Controller.ObterConfiguracaoAtual().AutoTranslateSynopses) { return; }
        foreach (var card in _resultados.Take(10).ToArray())
        {
            if (!string.IsNullOrWhiteSpace(card.TranslatedSynopsis) || string.IsNullOrWhiteSpace(card.SynopsisShort)) { continue; }
            var pt = await _vm.Controller.TraduzirSinopseAsync(card.AnilistId, card.SynopsisShort).ConfigureAwait(true);
            var idx = _resultados.FindIndex(r => r.AnilistId == card.AnilistId);
            if (idx >= 0 && !string.IsNullOrWhiteSpace(pt))
            {
                _resultados[idx] = _resultados[idx] with { TranslatedSynopsis = pt };
                ListaResultados.ItemsSource = _resultados.ToArray();
            }
        }
    }

    private void AtualizarBotoesPagina()
    {
        TxtPagina.Text = $"Página {_paginaAtual}";
        BtnPaginaAnterior.IsEnabled = _paginaAtual > 1;
        BtnProximaPagina.IsEnabled = _resultados.Count >= 10;
    }

    private void RestaurarTextoBuscaAnterior()
    {
        _restaurandoTexto = true;
        try { TxtBusca.Text = _ultimoTermoValido; }
        finally { _restaurandoTexto = false; }
    }
}
