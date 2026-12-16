using Ace.Presentation;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Interactivity;

namespace Ace.Desktop.Views;

/// <summary>Painel da Watchlist com containers independentes por filtro, rolagem preservada e cards modulares.</summary>
public sealed partial class WatchlistView : UserControl
{
    private readonly HashSet<int> _animesExpandidos = [];
    private string _assinaturaUltimaLista = string.Empty;
    private MainWindowViewModel? _vm;

    public WatchlistView()
    {
        InitializeComponent();
    }

    public MainWindowViewModel? ViewModel => _vm;

    public void Vincular(MainWindowViewModel vm)
    {
        _vm = vm;
        FaixaResumo.Vincular(vm);
        Sincronizar(vm);
    }

    public void Sincronizar(MainWindowViewModel vm)
    {
        var itens = vm.WatchlistFiltrada.ToArray();
        FaixaResumo.Sincronizar(vm, itens);

        var vazio = itens.Length == 0;
        PainelEstadoVazioWatchlist.IsVisible = vazio;
        PainelAbasWatchlist.IsVisible = !vazio;

        if (vazio)
        {
            TxtVazioTitulo.Text = vm.EstadoVazioWatchlist.Titulo;
            TxtVazioDesc.Text = vm.EstadoVazioWatchlist.Descricao;
            BtnIrParaGrade.IsVisible = vm.EstadoVazioWatchlist.ExibirAcaoGrade;
            return;
        }

        var modo = vm.AbaAtiva;
        ScrollTodos.IsVisible = modo is not WatchlistState.ModoEmAndamento and not WatchlistState.ModoDownloads;
        ScrollEmAndamento.IsVisible = modo == WatchlistState.ModoEmAndamento;
        ScrollDownloads.IsVisible = modo == WatchlistState.ModoDownloads;

        var assinatura = GerarAssinaturaLista(modo, vm.ExibirAssistidos, vm.TemaAtual, vm.DevMode, itens);
        if (string.Equals(assinatura, _assinaturaUltimaLista, StringComparison.Ordinal))
        {
            return;
        }
        _assinaturaUltimaLista = assinatura;

        var (scroll, lista) = modo switch
        {
            WatchlistState.ModoEmAndamento => (ScrollEmAndamento, ListaEmAndamento),
            WatchlistState.ModoDownloads => (ScrollDownloads, ListaDownloads),
            _ => (ScrollTodos, ListaTodos),
        };
        var offset = scroll.Offset;
        lista.ItemsSource = itens;
        scroll.Offset = new Vector(offset.X, offset.Y);
    }

    public bool EhBlocoExpandido(int anilistId) => _animesExpandidos.Contains(anilistId);

    public void AlternarBlocoExpandido(int anilistId)
    {
        if (!_animesExpandidos.Add(anilistId)) { _animesExpandidos.Remove(anilistId); }
    }

    public void SolicitarConfirmacao(string mensagem, Func<Task> aoConfirmar)
        => FaixaResumo.SolicitarConfirmacao(mensagem, aoConfirmar);

    public void FocarBusca() => FaixaResumo.FocarBusca();

    public void LimparBusca() => FaixaResumo.LimparBusca();

    private void OnIrParaGradeClick(object? sender, RoutedEventArgs e)
    {
        if (_vm is not null) { _vm.AbaAtiva = "grade"; }
    }

    private static string GerarAssinaturaLista(
        string modo,
        bool exibirAssistidos,
        string tema,
        bool devMode,
        IReadOnlyList<TrackedAnimeDto> itens)
    {
        var partes = itens.Select(a =>
        {
            var eps = string.Join(',', a.Episodes.Select(e =>
                $"{e.EpisodeId}:{(int)e.Status}:{e.DownloadProgressPercent}:{e.PlaybackPositionMs}:{(e.IsWatched ? 1 : 0)}:{(e.EmSubstituicao ? 1 : 0)}:{e.FonteLegenda}:{e.RetryCount}:{e.ProcessedFilePath?.Length ?? 0}"));
            return $"{a.AnilistId}:{(a.IsCollapsed ? 1 : 0)}:{a.DiskUsageBytes}:{a.WatchedCount}:{eps}";
        });
        return $"{modo}|{exibirAssistidos}|{tema}|{devMode}|{string.Join('|', partes)}";
    }
}
