using Ace.Desktop.Modals;
using Ace.Presentation;
using Avalonia.Automation;
using Avalonia.Controls;
using Avalonia.Interactivity;
using Avalonia.VisualTree;

namespace Ace.Desktop.Views;

/// <summary>Bloco de um anime na Watchlist com capa, chips compactos, resumo e compactação inteligente.</summary>
public sealed partial class BlocoAnimeWatchlistView : UserControl
{
    private TrackedAnimeDto? _anime;

    public BlocoAnimeWatchlistView()
    {
        InitializeComponent();
        DataContextChanged += (_, _) => AtualizarBloco();
        AttachedToVisualTree += (_, _) => AtualizarBloco();
    }

    private WatchlistView? ObterWatchlistView() => this.FindAncestorOfType<WatchlistView>();

    private void AtualizarBloco()
    {
        if (DataContext is not TrackedAnimeDto anime) { return; }
        _anime = anime;
        var host = ObterWatchlistView();
        var vm = host?.ViewModel;

        TxtTituloAnime.Text = anime.CanonicalTitle;
        TxtDevId.IsVisible = anime.ShowDevMetadata;
        TxtDevId.Text = anime.SubtituloDevTexto;
        TxtChipsPerfil.Text = WatchlistResumoPresenter.FormatarChipsPerfil(anime.Profile, anime.ModoDownloadLabel);
        TxtResumoAnime.Text = WatchlistResumoPresenter.FormatarResumoBloco(anime)
            .Replace(" GB", "\u00A0GB")
            .Replace(" MB", "\u00A0MB")
            .Replace(" KB", "\u00A0KB");
        BtnRecolher.Content = anime.BotaoRecolherTexto;
        BtnLimparAssistidosObra.IsVisible = anime.TemAssistidosParaLimpar;
        TxtLimparAssistidosObra.Text = anime.BotaoLimparAssistidosTexto;
        AutomationProperties.SetName(BtnLimparAssistidosObra, anime.BotaoLimparAssistidosTexto);

        if (anime.IsCollapsed)
        {
            ListaEpisodios.IsVisible = false;
            ListaEpisodios.ItemsSource = Array.Empty<EpisodeViewDto>();
            BtnAlternarVerTodos.IsVisible = false;
            return;
        }

        var modo = vm?.AbaAtiva ?? WatchlistState.ModoTodos;
        var exibirAssistidos = vm?.ExibirAssistidos == true;
        var expandido = host?.EhBlocoExpandido(anime.AnilistId) == true;
        var plano = WatchlistState.CompactarEpisodios(anime.Episodes, exibirAssistidos, modo, expandido);

        ListaEpisodios.IsVisible = true;
        ListaEpisodios.ItemsSource = plano.EpisodiosVisiveis;

        var totalBase = anime.Episodes.Count(e =>
            WatchlistState.EpisodioPertenceAoModo(e, modo) && (exibirAssistidos || modo != WatchlistState.ModoTodos || !e.IsWatched));
        var mostrarBotao = modo == WatchlistState.ModoTodos && totalBase > 4;
        BtnAlternarVerTodos.IsVisible = mostrarBotao;
        if (mostrarBotao)
        {
            BtnAlternarVerTodos.Content = expandido ? "Compactar lista" : $"Ver todos ({totalBase})";
        }
    }

    private void OnAlternarVerTodosClick(object? sender, RoutedEventArgs e)
    {
        if (_anime is null) { return; }
        ObterWatchlistView()?.AlternarBlocoExpandido(_anime.AnilistId);
        AtualizarBloco();
    }

    private void OnAbrirPastaAnimeClick(object? sender, RoutedEventArgs e)
    {
        var vm = ObterWatchlistView()?.ViewModel;
        if (vm is not null && _anime is not null) { vm.AbrirPastaBiblioteca(_anime.AnilistId); }
    }

    private void OnReconciliarBatchClick(object? sender, RoutedEventArgs e)
    {
        var vm = ObterWatchlistView()?.ViewModel;
        if (vm is not null && _anime is not null) { _ = vm.ReconciliarBatchObraAsync(_anime.AnilistId); }
    }

    private void OnAlternarRecolhimentoClick(object? sender, RoutedEventArgs e)
    {
        var vm = ObterWatchlistView()?.ViewModel;
        if (vm is not null && _anime is not null) { vm.AlternarRecolhimentoAnime(_anime.AnilistId); }
    }

    private async void OnEditarPerfilClick(object? sender, RoutedEventArgs e)
    {
        var vm = ObterWatchlistView()?.ViewModel;
        if (vm is null || _anime is null) { return; }
        var owner = TopLevel.GetTopLevel(this) as Window;
        var modal = new ModalPerfilAnime(vm, _anime, owner);
        if (owner is not null) { await modal.ShowDialog(owner).ConfigureAwait(true); }
        else { modal.Show(); }
    }

    private void OnLimparAssistidosObraClick(object? sender, RoutedEventArgs e)
    {
        var host = ObterWatchlistView();
        var vm = host?.ViewModel;
        if (host is null || vm is null || _anime is null) { return; }
        var id = _anime.AnilistId;
        host.SolicitarConfirmacao(
            $"Remover vídeos assistidos de \"{_anime.CanonicalTitle}\" na Biblioteca? Torrents em seed serão protegidos.",
            () => vm.LimparAssistidosObraAsync(id));
    }

    private void OnRemoverWatchlistClick(object? sender, RoutedEventArgs e)
    {
        var host = ObterWatchlistView();
        var vm = host?.ViewModel;
        if (host is null || vm is null || _anime is null) { return; }
        var id = _anime.AnilistId;
        host.SolicitarConfirmacao(
            $"Remover \"{_anime.CanonicalTitle}\" da Watchlist? (Arquivos da Biblioteca serão preservados)",
            () => vm.RemoverAnimeAsync(id));
    }
}
