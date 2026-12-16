using Ace.Domain;
using Ace.Presentation.ViewModels;
using Avalonia.Controls;
using Avalonia.Interactivity;

namespace Ace.Desktop.Modals.ConfigTabs;

/// <summary>Aba Sobre e Atualizações do Modal de Configurações (SemVer, SHA-256 e notas de release).</summary>
public sealed partial class AbaConfigSobreView : UserControl
{
    private ConfiguracoesViewModel? _vm;

    public AbaConfigSobreView()
    {
        InitializeComponent();
    }

    public void Vincular(ConfiguracoesViewModel vm)
    {
        _vm = vm ?? throw new ArgumentNullException(nameof(vm));
        TxtVersaoApp.Text = vm.VersaoTexto;
        Sincronizar();
    }

    private void Sincronizar()
    {
        if (_vm is null) { return; }
        var ace = _vm.VerificacaoAce;
        var tdl = _vm.VerificacaoTradutor;

        TxtStatusSobre.Text = _vm.StatusAtualizacao;
        TxtNotasSobre.Text = ace?.NotasResumo ?? string.Empty;
        BtnBaixarUpdate.IsVisible = ace is { Disponivel: true, PodeAutoAtualizar: true } && _vm.PlanoAce is null;
        BtnAplicarUpdate.IsVisible = _vm.PlanoAce is not null;
        BtnAbrirReleases.IsVisible = ace is { Disponivel: true };
        BtnAtualizarTradutor.IsVisible = tdl is { Disponivel: true };
        BarProgressoUpdate.IsVisible = _vm.ProgressoAtualizacao > 0 && _vm.Ocupado;
        BarProgressoUpdate.Value = _vm.ProgressoAtualizacao;
    }

    private void OnAbrirRepoClick(object? sender, RoutedEventArgs e)
        => _vm?.AbrirUrl(InfoVersao.UrlRepositorio);

    private void OnAbrirReleasesClick(object? sender, RoutedEventArgs e)
        => _vm?.AbrirUrl(_vm.VerificacaoAce?.UrlRelease is { Length: > 0 } u ? u : InfoVersao.UrlReleases);

    private async void OnVerificarUpdatesClick(object? sender, RoutedEventArgs e)
    {
        if (_vm is null) { return; }
        await _vm.VerificarAtualizacoesAsync().ConfigureAwait(true);
        Sincronizar();
    }

    private async void OnBaixarUpdateClick(object? sender, RoutedEventArgs e)
    {
        if (_vm is null) { return; }
        BarProgressoUpdate.IsVisible = true;
        await _vm.PrepararAtualizacaoAceAsync().ConfigureAwait(true);
        Sincronizar();
    }

    private void OnSolicitarAplicarUpdateClick(object? sender, RoutedEventArgs e)
    {
        if (_vm?.PlanoAce is null) { return; }
        ConfirmacaoBar.Solicitar(
            $"Substituir arquivos da instalação atual pela versão v{_vm.PlanoAce.VersaoDestino} (com backup automático e preservação de dados)?",
            () =>
            {
                var ok = _vm.AplicarAtualizacaoAce();
                TxtStatusSobre.Text = ok
                    ? "Atualização aplicada! Feche e reabra o ACE para carregar a nova versão."
                    : "Não foi possível aplicar automaticamente neste modo de execução.";
                return Task.CompletedTask;
            });
    }

    private async void OnAtualizarTradutorClick(object? sender, RoutedEventArgs e)
    {
        if (_vm is null) { return; }
        BarProgressoUpdate.IsVisible = true;
        await _vm.AtualizarTradutorAsync().ConfigureAwait(true);
        await _vm.VerificarAtualizacoesAsync().ConfigureAwait(true);
        Sincronizar();
    }
}
