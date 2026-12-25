using Ace.Desktop.Infra;
using Ace.Desktop.Modals;
using Ace.Domain;
using Ace.Presentation;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Input;
using Avalonia.Interactivity;
using Avalonia.Media;
using Avalonia.Threading;

namespace Ace.Desktop.Views;

/// <summary>Painel da Grade Semanal em grade de 2 colunas com filtros, debounce, paginação e estado vazio.</summary>
public sealed partial class GradeSemanalView : UserControl
{
    private readonly List<Button> _botoesDias = [];
    private readonly IReadOnlyList<int> _anos = ProfileOptions.ObterAnosTemporada();
    private readonly DispatcherTimer _debounceBusca;
    private MainWindowViewModel? _vm;
    private bool _atualizando;
    private bool _restaurandoBusca;

    public GradeSemanalView()
    {
        InitializeComponent();
        _debounceBusca = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(200) };
        _debounceBusca.Tick += (_, _) =>
        {
            _debounceBusca.Stop();
            var texto = TxtBuscaGrade.Text ?? string.Empty;
            if (EasterEggSearchDetector.EhGatilhoDoom(texto))
            {
                _ = AbrirEasterEggAsync(texto);
                return;
            }
            if (_vm is not null) { _vm.TextoBuscaGrade = texto; }
        };
    }

    public void Vincular(MainWindowViewModel vm)
    {
        _vm = vm;
        _atualizando = true;
        try
        {
            ComboTrimestre.ItemsSource = ProfileOptions.EstacoesTrimestrePt.Select(e => e.Rotulo).ToArray();
            var idxEst = ProfileOptions.EstacoesTrimestrePt.ToList().FindIndex(e => e.Chave == vm.Grade.EstacaoSelecionada);
            ComboTrimestre.SelectedIndex = idxEst >= 0 ? idxEst : 0;

            ComboAno.ItemsSource = _anos;
            var idxAno = _anos.ToList().FindIndex(a => a == vm.Grade.AnoSelecionado);
            ComboAno.SelectedIndex = idxAno >= 0 ? idxAno : 0;

            var opcoesOrd = SeasonGridState.OpcoesOrdenacao.ToArray();
            ComboOrdenacaoGrade.ItemsSource = opcoesOrd.Select(o => o.Rotulo).ToArray();
            ComboOrdenacaoGrade.SelectedIndex = 0;

            PainelDias.Children.Clear();
            _botoesDias.Clear();
            for (var i = 0; i < SeasonGridState.OpcoesDiaSemana.Count; i++)
            {
                var indice = i;
                var btn = new Button
                {
                    Content = SeasonGridState.OpcoesDiaSemana[i],
                    Tag = indice,
                    Padding = new Thickness(9, 5),
                };
                btn.Click += (_, _) => { if (_vm is not null) { _vm.DiaSelecionado = indice; } };
                PainelDias.Children.Add(btn);
                _botoesDias.Add(btn);
            }
        }
        finally
        {
            _atualizando = false;
        }

        Sincronizar(vm);
    }

    public void Sincronizar(MainWindowViewModel vm)
    {
        TxtContagemGrade.Text = AnimeCardPresenter.FormatarEscopo(
            vm.GradeFiltrada.Count,
            vm.Grade.TotalFiltrados,
            vm.Grade.TotalBruto,
            vm.DiaSelecionado,
            vm.TextoBuscaGrade,
            vm.Grade.EstacaoSelecionada,
            vm.Grade.AnoSelecionado);

        var vazio = vm.GradeFiltrada.Count == 0 && !vm.Ocupado;
        PainelEstadoVazioGrade.IsVisible = vazio;
        ScrollGrade.IsVisible = !vazio;
        ListaGrade.ItemsSource = vm.GradeFiltrada;
        BtnCarregarMais.IsVisible = vm.Grade.TemMaisParaCarregar;
        BtnCarregarMais.Content = vm.Grade.BotaoCarregarMaisTexto;
        BtnLimparBuscaGrade.IsVisible = !string.IsNullOrEmpty(TxtBuscaGrade.Text);

        var destaque = Brush.Parse(vm.PaletaAtual.DestaquePrimario);
        var textoDestaque = Brush.Parse(vm.PaletaAtual.TextoEmDestaque);
        var textoNormal = Brush.Parse(vm.PaletaAtual.TextoPrimario);
        for (var i = 0; i < _botoesDias.Count; i++)
        {
            var ativo = i == vm.DiaSelecionado;
            _botoesDias[i].Background = ativo ? destaque : Brushes.Transparent;
            _botoesDias[i].Foreground = ativo ? textoDestaque : textoNormal;
            _botoesDias[i].FontWeight = ativo ? FontWeight.Bold : FontWeight.Normal;
        }
    }

    public void FocarBusca() => TxtBuscaGrade.Focus();

    public void LimparBusca()
    {
        _debounceBusca.Stop();
        TxtBuscaGrade.Text = string.Empty;
        BtnLimparBuscaGrade.IsVisible = false;
        if (_vm is not null) { _vm.TextoBuscaGrade = string.Empty; }
    }

    private void OnOrdenacaoGradeChanged(object? sender, SelectionChangedEventArgs e)
    {
        if (_atualizando || _vm is null || ComboOrdenacaoGrade.SelectedIndex < 0) { return; }
        var opcoes = SeasonGridState.OpcoesOrdenacao;
        if (ComboOrdenacaoGrade.SelectedIndex < opcoes.Count) { _vm.OrdenacaoGrade = opcoes[ComboOrdenacaoGrade.SelectedIndex].Chave; }
    }

    private void OnBuscaGradeTextChanged(object? sender, TextChangedEventArgs e)
    {
        if (_restaurandoBusca) { return; }
        var texto = TxtBuscaGrade.Text ?? string.Empty;
        BtnLimparBuscaGrade.IsVisible = !string.IsNullOrEmpty(texto);
        _debounceBusca.Stop();
        _debounceBusca.Interval = TimeSpan.FromMilliseconds(
            EasterEggSearchDetector.EhGatilhoDoom(texto) ? EasterEggSearchDetector.AtrasoConfirmacaoDebounceMs : 200);
        _debounceBusca.Start();
    }

    private void OnBuscaGradeKeyDown(object? sender, KeyEventArgs e)
    {
        if (e.Key != Key.Enter || !EasterEggSearchDetector.EhGatilhoDoom(TxtBuscaGrade.Text)) { return; }
        e.Handled = true;
        _debounceBusca.Stop();
        _ = AbrirEasterEggAsync(TxtBuscaGrade.Text);
    }

    private Task AbrirEasterEggAsync(string? texto)
        => DoomEasterEggNavigator.TentarAbrirSeGatilhoAsync(texto, _vm, this, TxtBuscaGrade, RestaurarFiltroAnterior);

    private void RestaurarFiltroAnterior()
    {
        _restaurandoBusca = true;
        try
        {
            var anterior = _vm?.TextoBuscaGrade ?? string.Empty;
            TxtBuscaGrade.Text = anterior;
            BtnLimparBuscaGrade.IsVisible = !string.IsNullOrEmpty(anterior);
        }
        finally { _restaurandoBusca = false; }
    }

    private void OnLimparBuscaGradeClick(object? sender, RoutedEventArgs e) => LimparBusca();

    private void OnLimparFiltrosGradeClick(object? sender, RoutedEventArgs e)
    {
        LimparBusca();
        if (_vm is not null)
        {
            ChkOcultarWatchlist.IsChecked = false;
            _vm.OcultarNaWatchlist = false;
            _vm.DiaSelecionado = SeasonGridState.DiaTodosIndex;
        }
    }

    private void OnOcultarWatchlistChanged(object? sender, RoutedEventArgs e)
    {
        if (_vm is not null) { _vm.OcultarNaWatchlist = ChkOcultarWatchlist.IsChecked == true; }
    }

    private void OnTemporadaComboChanged(object? sender, SelectionChangedEventArgs e)
    {
        if (_atualizando || _vm is null) { return; }
        DispararSelecaoTemporada(forcarRede: false);
    }

    private void OnAtualizarTemporadaClick(object? sender, RoutedEventArgs e)
        => DispararSelecaoTemporada(forcarRede: true);

    private void DispararSelecaoTemporada(bool forcarRede)
    {
        if (_vm is null) { return; }
        var idxEst = Math.Clamp(ComboTrimestre.SelectedIndex, 0, ProfileOptions.EstacoesTrimestrePt.Count - 1);
        var est = ProfileOptions.EstacoesTrimestrePt[idxEst].Chave;
        var ano = ComboAno.SelectedItem is int a ? a : _vm.Grade.AnoSelecionado;
        _ = _vm.SelecionarTemporadaAsync(est, ano, forcarRede);
    }

    private void OnCarregarMaisClick(object? sender, RoutedEventArgs e)
    {
        if (_vm is null) { return; }
        _vm.Grade.CarregarMais();
        if (_vm.Controller.ObterConfiguracaoAtual().AutoTranslateSynopses)
        {
            _ = _vm.TraduzirSinopsesVisiveisEmSegundoPlanoAsync();
        }
    }

    private void OnSinopseClick(object? sender, RoutedEventArgs e)
    {
        if (_vm is not null && sender is Button { DataContext: AnimeSeasonCardDto card }) { _ = _vm.ExpandirOuTraduzirSinopseAsync(card.AnilistId); }
    }

    private async void OnAcompanharClick(object? sender, RoutedEventArgs e)
    {
        if (_vm is null || sender is not Button { DataContext: AnimeSeasonCardDto card }) { return; }
        var owner = TopLevel.GetTopLevel(this) as Window;
        var modal = new ModalConfigurarAcompanhamento(_vm, card, owner);
        if (owner is not null) { await modal.ShowDialog(owner).ConfigureAwait(true); }
        else { modal.Show(); }
    }

    private async void OnEditarPerfilCardClick(object? sender, RoutedEventArgs e)
    {
        if (_vm is null || sender is not Button { DataContext: AnimeSeasonCardDto card }) { return; }
        var tracked = _vm.Controller.ListarWatchlistSnapshot().FirstOrDefault(w => w.AnilistId == card.AnilistId)
            ?? new TrackedAnimeDto(card.AnilistId, card.Title, new SearchProfile(), card.CoverLocalPath, [], 0, card.TotalEpisodes ?? 0, "Padrão", card.CoverUrl);
        var owner = TopLevel.GetTopLevel(this) as Window;
        var modal = new ModalPerfilAnime(_vm, tracked, owner);
        if (owner is not null) { await modal.ShowDialog(owner).ConfigureAwait(true); }
        else { modal.Show(); }
    }
}
