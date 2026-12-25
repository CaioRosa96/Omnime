using Ace.Domain;
using Ace.Presentation;
using Avalonia.Controls;
using Avalonia.Interactivity;

namespace Ace.Desktop.Modals;

/// <summary>Lista e pontua releases do Nyaa para um episódio e permite enfileirar manualmente.</summary>
public sealed partial class ModalSelecaoDownload : Window
{
    private readonly MainWindowViewModel _vm;
    private readonly EpisodeViewDto _ep;

    public ModalSelecaoDownload() : this(
        new MainWindowViewModel(new MockAppController(), new AvaloniaUiDispatcher(null), true),
        new EpisodeViewDto("ep-0-1", 0, "Preview", 1, EpisodeUiStatus.Buscando, 0, 0, 0, false, "--", "INDEFINIDA"))
    {
    }

    public ModalSelecaoDownload(MainWindowViewModel vm, EpisodeViewDto ep, Window? owner = null)
    {
        _vm = vm ?? throw new ArgumentNullException(nameof(vm));
        _ep = ep ?? throw new ArgumentNullException(nameof(ep));
        InitializeComponent();
        if (owner is not null)
        {
            foreach (var (k, v) in owner.Resources) { Resources[k] = v; }
            FontFamily = owner.FontFamily;
        }

        TxtTituloEpisodio.Text = $"{ep.AnimeTitle} — Episódio {ep.EpisodeNumber}";
        _ = CarregarCandidatosAsync();
    }

    private async Task CarregarCandidatosAsync()
    {
        BtnRecarregar.IsEnabled = false;
        TxtStatusBusca.Text = "Buscando releases candidatos no indexador...";
        try
        {
            var itens = await _vm.Controller.ListarCandidatosEpisodioAsync(_ep.EpisodeId).ConfigureAwait(true);
            ListaCandidatos.ItemsSource = itens;
            TxtStatusBusca.Text = itens.Count == 0
                ? "Nenhum release compatível encontrado no momento."
                : $"{itens.Count} release(s) encontrado(s) e ordenados por compatibilidade.";
        }
        catch (Exception ex)
        {
            TxtStatusBusca.Text = $"Falha ao listar releases: {ex.Message}";
        }
        finally
        {
            BtnRecarregar.IsEnabled = true;
        }
    }

    private async void OnRecarregarClick(object? sender, RoutedEventArgs e)
        => await CarregarCandidatosAsync().ConfigureAwait(true);

    private async void OnBaixarCandidatoClick(object? sender, RoutedEventArgs e)
    {
        if (sender is not Button btn || btn.DataContext is not ReleaseCandidateItemDto item) { return; }
        btn.IsEnabled = false;
        try
        {
            await _vm.Controller.EnfileirarReleaseManualAsync(_ep.EpisodeId, item.Candidato).ConfigureAwait(true);
            _vm.RecarregarSnapshot();
            Close();
        }
        catch (Exception ex)
        {
            TxtStatusBusca.Text = $"Erro ao enfileirar: {ex.Message}";
            btn.IsEnabled = true;
        }
    }

    private void OnFecharClick(object? sender, RoutedEventArgs e) => Close();
}
