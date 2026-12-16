using Ace.Desktop.Modals;
using Ace.Domain;
using Ace.Presentation;
using Avalonia;
using Avalonia.Automation;
using Avalonia.Controls;
using Avalonia.Interactivity;
using Avalonia.Media;
using Avalonia.VisualTree;

namespace Ace.Desktop.Views;

/// <summary>Card modular de episódio com badges semânticos, barra de progresso, menu Mais e preview PT-BR.</summary>
public sealed partial class CardEpisodioView : UserControl
{
    private EpisodeViewDto? _ep;
    private EpisodeCardVisualVm? _visual;
    private ReleaseCandidate? _candidatoPt;
    private string _acaoPrimariaAtual = "nenhuma";
    private bool _buscandoPt;

    public CardEpisodioView()
    {
        InitializeComponent();
        DataContextChanged += (_, _) => AtualizarVisual();
        AttachedToVisualTree += (_, _) => AtualizarVisual();
    }

    private MainWindowViewModel? ObterVm() => this.FindAncestorOfType<WatchlistView>()?.ViewModel;

    private void AtualizarVisual()
    {
        if (DataContext is not EpisodeViewDto ep) { return; }
        _ep = ep;
        var vm = ObterVm();
        var paleta = vm?.PaletaAtual ?? ThemeTokens.ObterPaleta(null);
        var v = EpisodeCardPresenter.Apresentar(ep, paleta);
        _visual = v;
        _acaoPrimariaAtual = v.PrimarioAcao;

        TxtTituloEp.Text = v.TituloFormatado;
        TxtAiringEp.Text = v.AiringDisplay;
        BadgeStatus.Background = Brush.Parse(v.BadgeFundoHex);
        TxtBadgeStatus.Foreground = Brush.Parse(v.BadgeTextoHex);
        TxtBadgeStatus.Text = v.BadgeRotulo;

        BadgeFonte.IsVisible = v.MostrarBadgeFonte;
        TxtBadgeFonte.Text = v.FonteLegendaTexto;
        TxtDevMeta.IsVisible = ep.ShowDevMetadata;
        TxtDevMeta.Text = v.MetadadosDevTexto;
        TxtErroEp.IsVisible = !string.IsNullOrWhiteSpace(v.ErroTexto);
        TxtErroEp.Text = v.ErroTexto ?? string.Empty;

        TxtBtnPrimario.Text = v.PrimarioTexto;
        AutomationProperties.SetName(BtnPrimario, v.PrimarioTexto);
        AtualizarIconePrimario(v);
        BtnPrimario.IsEnabled = v.PrimarioHabilitado;
        AplicarEstiloBotaoPrimario(v, paleta);

        TxtBtnAssistido.Text = ep.BotaoAssistidoTexto;
        AutomationProperties.SetName(BtnAssistido, ep.BotaoAssistidoTexto);
        BtnPtInline.IsVisible = v.ExibirBotaoPt && _candidatoPt is null;
        if (!_buscandoPt)
        {
            TxtBtnPtInline.Text = v.BotaoPtTexto;
            AutomationProperties.SetName(BtnPtInline, v.BotaoPtTexto);
            BtnPtInline.IsEnabled = v.BotaoPtHabilitado;
        }

        PainelProgresso.IsVisible = v.MostrarBarraProgresso;
        BarProgressoEp.IsIndeterminate = v.ProgressoIndeterminado;
        BarProgressoEp.Value = v.ProgressoPercent;
        BarProgressoEp.Foreground = Brush.Parse(v.ProgressoCorHex);
        TxtProgressoEp.Text = v.ProgressoTexto;
    }

    private void AtualizarIconePrimario(EpisodeCardVisualVm v)
    {
        var chave = v.MostrarPlay ? "AceIconPlay" : v.PrimarioAcao == "buscar" ? "AceIconSearch" : null;
        if (chave is not null && Application.Current?.TryFindResource(chave, out var res) == true && res is Geometry geo)
        {
            IconBtnPrimario.Data = geo;
            IconBtnPrimario.IsVisible = true;
            return;
        }
        IconBtnPrimario.IsVisible = false;
    }

    private void AplicarEstiloBotaoPrimario(EpisodeCardVisualVm v, ThemePalette paleta)
    {
        if (v.MostrarPlay && v.PrimarioHabilitado)
        {
            BtnPrimario.Background = Brush.Parse(paleta.DestaquePrimario);
            BtnPrimario.Foreground = Brush.Parse(paleta.TextoEmDestaque);
            BtnPrimario.FontWeight = FontWeight.SemiBold;
        }
        else
        {
            BtnPrimario.ClearValue(BackgroundProperty);
            BtnPrimario.ClearValue(ForegroundProperty);
            BtnPrimario.FontWeight = FontWeight.Normal;
        }
    }

    private void OnPrimarioClick(object? sender, RoutedEventArgs e)
    {
        var vm = ObterVm();
        if (vm is null || _ep is null) { return; }
        if (_acaoPrimariaAtual == "play") { _ = vm.ReproduzirEpisodioAsync(_ep.EpisodeId, fromBeginning: false); }
        else if (_acaoPrimariaAtual == "buscar") { _ = vm.BuscarEpisodioAsync(_ep.EpisodeId); }
    }

    private async void OnAlternarAssistidoClick(object? sender, RoutedEventArgs e)
    {
        var vm = ObterVm();
        if (vm is null || _ep is null) { return; }
        if (!_ep.IsWatched && _visual?.MostrarConcluirComConfirmacao == true)
        {
            await AbrirModalConclusaoAsync(vm, _ep).ConfigureAwait(true);
            return;
        }
        await vm.AlternarAssistidoAsync(_ep.EpisodeId, !_ep.IsWatched).ConfigureAwait(true);
    }

    private async Task AbrirModalConclusaoAsync(MainWindowViewModel vm, EpisodeViewDto ep)
    {
        var owner = TopLevel.GetTopLevel(this) as Window;
        var titulo = EpisodeCardPresenter.FormatarTituloEpisodio(ep.EpisodeNumber);
        var modal = new ModalConfirmacaoConclusao(vm, ep.EpisodeId, $"{ep.AnimeTitle} — {titulo}", owner);
        if (owner is not null) { await modal.ShowDialog(owner).ConfigureAwait(true); }
        else { modal.Show(); }
    }

    private async void OnBuscarOuCancelarPtClick(object? sender, RoutedEventArgs e)
    {
        var vm = ObterVm();
        if (vm is null || _ep is null || _buscandoPt) { return; }
        if (_ep.EmSubstituicao)
        {
            await vm.AlternarSubstituicaoPtAsync(_ep).ConfigureAwait(true);
            return;
        }

        _buscandoPt = true;
        BtnPtInline.IsEnabled = false;
        TxtBtnPtInline.Text = "Buscando PT...";
        AutomationProperties.SetName(BtnPtInline, "Buscando PT...");
        try
        {
            var (cand, erro) = await vm.BuscarCandidatoSubstituicaoPtAsync(_ep.EpisodeId).ConfigureAwait(true);
            if (cand is not null)
            {
                _candidatoPt = cand;
                TxtPreviewPtTitulo.Text = $"Candidato PT-BR ({Formatadores.FormatarTamanhoBytes(cand.SizeBytes)}): {cand.RawTitle}";
                PainelPreviewPt.IsVisible = true;
                BtnPtInline.IsVisible = false;
            }
            else
            {
                TxtErroEp.Text = string.IsNullOrWhiteSpace(erro) ? "Nenhum release PT-BR encontrado no momento." : erro;
                TxtErroEp.IsVisible = true;
            }
        }
        finally
        {
            _buscandoPt = false;
            BtnPtInline.IsEnabled = true;
            var textoPt = _visual?.BotaoPtTexto ?? "Buscar PT-BR";
            TxtBtnPtInline.Text = textoPt;
            AutomationProperties.SetName(BtnPtInline, textoPt);
        }
    }

    private async void OnConfirmarPtClick(object? sender, RoutedEventArgs e)
    {
        var vm = ObterVm();
        if (vm is null || _ep is null || _candidatoPt is null) { return; }
        BtnConfirmarPt.IsEnabled = false;
        try
        {
            await vm.ConfirmarSubstituicaoPtAsync(_ep.EpisodeId, _candidatoPt).ConfigureAwait(true);
            _candidatoPt = null;
            PainelPreviewPt.IsVisible = false;
        }
        finally
        {
            BtnConfirmarPt.IsEnabled = true;
        }
    }

    private void OnCancelarPreviewPtClick(object? sender, RoutedEventArgs e)
    {
        _candidatoPt = null;
        PainelPreviewPt.IsVisible = false;
        BtnPtInline.IsVisible = _visual?.ExibirBotaoPt == true;
    }

    private void OnAbrirMaisClick(object? sender, RoutedEventArgs e)
    {
        var vm = ObterVm();
        if (vm is null || _ep is null || _visual is null) { return; }
        var ep = _ep;
        var vis = _visual;
        var owner = TopLevel.GetTopLevel(this) as Window;
        var flyout = new MenuFlyout();

        if (vis.MostrarRecomecar) { flyout.Items.Add(CriarItem("Recomeçar do 00:00", () => _ = vm.ReproduzirEpisodioAsync(ep.EpisodeId, fromBeginning: true))); }
        if (vis.MostrarConcluirComConfirmacao) { flyout.Items.Add(CriarItem("Concluir e Limpar Vídeo...", () => _ = AbrirModalConclusaoAsync(vm, ep))); }
        if (vis.MostrarSelecaoManual) { flyout.Items.Add(CriarItem("Selecionar Release Manualmente...", () => AbrirModalReleases(vm, ep, owner))); }
        if (vis.MostrarRetraduzir) { flyout.Items.Add(CriarItem("Forçar Tradução PT-BR", () => _ = vm.ForcarTraducaoEpisodioAsync(ep.EpisodeId))); }
        if (vis.MostrarAbrirPasta) { flyout.Items.Add(CriarItem("Abrir Pasta", () => vm.AbrirPastaEpisodio(ep.EpisodeId))); }
        if (vis.MostrarResetarErro) { flyout.Items.Add(CriarItem("Resetar Erro (Dev)", () => _ = vm.ResetarErroEpisodioAsync(ep.EpisodeId))); }

        if (flyout.Items.Count > 0) { flyout.ShowAt(BtnMais); }
    }

    private static MenuItem CriarItem(string rotulo, Action acao)
    {
        var item = new MenuItem { Header = rotulo };
        item.Click += (_, _) => acao();
        return item;
    }

    private static void AbrirModalReleases(MainWindowViewModel vm, EpisodeViewDto ep, Window? owner)
    {
        var modal = new ModalSelecaoDownload(vm, ep, owner);
        if (owner is not null) { _ = modal.ShowDialog(owner); }
        else { modal.Show(); }
    }
}
