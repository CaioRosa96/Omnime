using Ace.Desktop.Modals;
using Ace.Presentation;
using Avalonia;
using Avalonia.Automation;
using Avalonia.Controls;
using Avalonia.Interactivity;
using Avalonia.Media;

namespace Ace.Desktop.Views;

/// <summary>Barra lateral limpa de navegação e cartão de status dos serviços do sistema.</summary>
public sealed partial class SidebarView : UserControl
{
    private MainWindowViewModel? _vm;

    public SidebarView()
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
        var c = vm.Contadores;
        AtualizarRotuloAba(BtnAbaGrade, TxtAbaGrade, c.TotalGrade > 0 ? $"Grade Semanal ({c.TotalGrade})" : "Grade Semanal");
        AtualizarRotuloAba(BtnAbaWatchlist, TxtAbaWatchlist, c.TotalWatchlist > 0 ? $"Minha Watchlist ({c.TotalWatchlist})" : "Minha Watchlist");
        AtualizarRotuloAba(BtnAbaEmAndamento, TxtAbaEmAndamento, c.EmAndamento > 0 ? $"Prontos para Assistir ({c.EmAndamento})" : "Prontos para Assistir");
        AtualizarRotuloAba(BtnAbaDownloads, TxtAbaDownloads, c.Downloads > 0 ? $"Downloads ({c.Downloads})" : "Downloads em Andamento");
        BtnAbaSistema.IsVisible = vm.DevMode;
        AutomationProperties.SetName(BtnAbaSistema, "Sistema e Logs");

        EstilizarBotaoAba(BtnAbaGrade, vm.AbaAtiva == "grade", vm);
        EstilizarBotaoAba(BtnAbaWatchlist, vm.AbaAtiva == "watchlist", vm);
        EstilizarBotaoAba(BtnAbaEmAndamento, vm.AbaAtiva == "em_andamento", vm);
        EstilizarBotaoAba(BtnAbaDownloads, vm.AbaAtiva == "downloads", vm);
        EstilizarBotaoAba(BtnAbaSistema, vm.AbaAtiva == "sistema", vm);

        var st = vm.StatusSistema;
        var cfg = vm.Controller.ObterConfiguracaoAtual();
        var qbVisual = QBittorrentPresenter.ApresentarStatusSidebar(st, cfg);
        var corOk = Brush.Parse(vm.PaletaAtual.DestaqueVerde);
        var corPendente = Brush.Parse(vm.PaletaAtual.DestaqueAmbar);
        AplicarIndicador(TxtValQb, st.QbittorrentOnline, qbVisual.TituloCurto, qbVisual.TituloCurto, corOk, corPendente);
        ToolTip.SetTip(TxtValQb, qbVisual.DetalheAmigavel);
        AplicarIndicador(TxtValTdl, st.TradutorDisponivel, "Pronto", "Ausente", corOk, corPendente);
        AplicarIndicador(TxtValMkv, st.MkvtoolnixDisponivel, "Pronto", "Ausente", corOk, corPendente);
        AplicarIndicador(TxtValMpc, st.MpchcDisponivel, "Pronto", "Ausente", corOk, corPendente);
        AplicarIndicador(TxtValScheduler, st.SchedulerAtivo, "Ativa", "Pausada", corOk, corPendente);

        var textoScheduler = st.SchedulerAtivo ? "Pausar Automação" : "Retomar Automação";
        TxtAlternarScheduler.Text = textoScheduler;
        AutomationProperties.SetName(BtnAlternarScheduler, textoScheduler);
        var chaveIcone = st.SchedulerAtivo ? "AceIconPause" : "AceIconPlay";
        if (Application.Current?.TryFindResource(chaveIcone, out var res) == true && res is Geometry geo)
        {
            IconAlternarScheduler.Data = geo;
        }
    }

    private static void AtualizarRotuloAba(Button btn, TextBlock txt, string rotulo)
    {
        txt.Text = rotulo;
        AutomationProperties.SetName(btn, rotulo);
    }

    private void EstilizarBotaoAba(Button btn, bool ativo, MainWindowViewModel vm)
    {
        if (ativo)
        {
            btn.Background = Brush.Parse(vm.PaletaAtual.DestaquePrimario);
            btn.Foreground = Brush.Parse(vm.PaletaAtual.TextoEmDestaque);
            btn.FontWeight = FontWeight.SemiBold;
        }
        else
        {
            btn.Background = Brushes.Transparent;
            btn.Foreground = Brush.Parse(vm.PaletaAtual.TextoPrimario);
            btn.FontWeight = FontWeight.Normal;
        }
    }

    private static void AplicarIndicador(TextBlock lbl, bool ok, string txtOk, string txtPendente, IBrush corOk, IBrush corPendente)
    {
        lbl.Text = ok ? $"● {txtOk}" : $"● {txtPendente}";
        lbl.Foreground = ok ? corOk : corPendente;
    }

    private void OnSelecionarAbaClick(object? sender, RoutedEventArgs e)
    {
        if (_vm is not null && sender is Button { Tag: string aba })
        {
            _vm.AbaAtiva = aba;
        }
    }

    private void OnAlternarSchedulerClick(object? sender, RoutedEventArgs e)
        => _vm?.AlternarScheduler();

    private async void OnConfigurarServicosClick(object? sender, RoutedEventArgs e)
    {
        if (_vm is null) { return; }
        var owner = TopLevel.GetTopLevel(this) as Window;
        var modal = new ModalConfiguracoes(_vm, owner, abaInicial: 2);
        if (owner is not null) { await modal.ShowDialog(owner).ConfigureAwait(true); }
        else { modal.Show(); }
    }
}
