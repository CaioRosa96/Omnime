using Ace.Desktop.Infra;
using Ace.Presentation;
using Avalonia.Controls;
using Avalonia.Interactivity;

namespace Ace.Desktop.Modals;

/// <summary>Confirmação ao concluir episódio oferecendo exclusão segura do vídeo local.</summary>
public sealed partial class ModalConfirmacaoConclusao : Window
{
    private readonly MainWindowViewModel _vm;
    private readonly string _episodeId;

    public ModalConfirmacaoConclusao()
        : this(new MainWindowViewModel(new MockAppController(), new AvaloniaUiDispatcher(null), true), string.Empty, "Episódio")
    {
    }

    public ModalConfirmacaoConclusao(MainWindowViewModel vm, string episodeId, string tituloEpisodio, Window? owner = null)
    {
        _vm = vm ?? throw new ArgumentNullException(nameof(vm));
        _episodeId = episodeId;
        InitializeComponent();
        Icon = owner?.Icon ?? ThemeResourceApplier.CarregarIconeApp();
        if (owner is not null)
        {
            ThemeResourceApplier.AplicarNoDicionario(Resources, _vm.PaletaAtual);
        }
        TxtTituloModal.Text = $"Concluir {tituloEpisodio}";
        ChkLembrarEscolha.IsChecked = _vm.Controller.ObterConfiguracaoAtual().AutoDeleteWatchedVideo;
    }

    private void OnCancelarClick(object? sender, RoutedEventArgs e) => Close(false);

    private async void OnApenasAssistidoClick(object? sender, RoutedEventArgs e)
    {
        SetBotoesHabilitados(false);
        await _vm.ConcluirEpisodioAsync(_episodeId, excluirVideo: false, sempreExcluir: false).ConfigureAwait(true);
        Close(true);
    }

    private async void OnConcluirExcluirClick(object? sender, RoutedEventArgs e)
    {
        SetBotoesHabilitados(false);
        var lembrar = ChkLembrarEscolha.IsChecked == true;
        await _vm.ConcluirEpisodioAsync(_episodeId, excluirVideo: true, sempreExcluir: lembrar).ConfigureAwait(true);
        Close(true);
    }

    private void SetBotoesHabilitados(bool enabled)
    {
        BtnApenasAssistido.IsEnabled = enabled;
        BtnConcluirExcluir.IsEnabled = enabled;
    }
}
