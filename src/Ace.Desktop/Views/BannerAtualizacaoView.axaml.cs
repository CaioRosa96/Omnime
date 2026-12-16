using Ace.Domain;
using Ace.Presentation;
using Avalonia.Controls;
using Avalonia.Interactivity;
using Avalonia.Threading;

namespace Ace.Desktop.Views;

/// <summary>Faixa discreta de nova release disponível com atualização SHA-256 e confirmação inline.</summary>
public sealed partial class BannerAtualizacaoView : UserControl
{
    private MainWindowViewModel? _vm;
    private UpdateBannerVm? _bannerAtual;
    private bool _ocupado;
    private bool _ocultoNestaSessao;

    public BannerAtualizacaoView()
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
        var cfg = vm.Controller.ObterConfiguracaoAtual();
        var banner = UpdatePresenter.ApresentarBanner(vm.AtualizacaoDisponivel, cfg.VersaoAtualizacaoIgnorada);
        _bannerAtual = banner;

        IsVisible = banner.Visivel && !_ocultoNestaSessao;
        if (!IsVisible) { return; }

        TxtTituloUpdate.Text = banner.Titulo;
        if (!_ocupado)
        {
            TxtSubtituloUpdate.Text = banner.Subtitulo;
        }
        BtnAcaoUpdate.Content = banner.RotuloAcao;
        BtnAcaoUpdate.IsEnabled = !_ocupado;
    }

    private async void OnAcaoPrincipalClick(object? sender, RoutedEventArgs e)
    {
        if (_vm is null || _bannerAtual is null || _ocupado) { return; }
        var info = _vm.AtualizacaoDisponivel;
        if (info is null) { return; }

        if (!_bannerAtual.PodeAutoAtualizar)
        {
            OnVerNotasClick(sender, e);
            return;
        }

        _ocupado = true;
        BtnAcaoUpdate.IsEnabled = false;
        BarProgressoUpdate.IsVisible = true;
        try
        {
            var plano = await _vm.Controller.PrepararAtualizacaoAceAsync(info, (p, txt) =>
                Dispatcher.UIThread.Post(() =>
                {
                    BarProgressoUpdate.Value = Math.Clamp(p * 100.0, 0, 100);
                    TxtSubtituloUpdate.Text = txt;
                })).ConfigureAwait(true);

            TxtSubtituloUpdate.Text = $"Pacote v{plano.VersaoDestino} validado por SHA-256.";
            ConfirmacaoBar.Solicitar(
                $"Substituir os arquivos do ACE para a versão v{plano.VersaoDestino} mantendo banco e biblioteca?",
                () =>
                {
                    var ok = _vm.Controller.AplicarAtualizacaoAce(plano);
                    TxtSubtituloUpdate.Text = ok
                        ? "Atualização aplicada! Feche e reabra o ACE para concluir."
                        : "Não foi possível aplicar automaticamente neste modo.";
                    return Task.CompletedTask;
                });
        }
        catch (Exception ex)
        {
            TxtSubtituloUpdate.Text = $"Falha ao baixar atualização: {ex.Message}";
        }
        finally
        {
            _ocupado = false;
            BarProgressoUpdate.IsVisible = false;
            BtnAcaoUpdate.IsEnabled = true;
        }
    }

    private void OnVerNotasClick(object? sender, RoutedEventArgs e)
    {
        var url = !string.IsNullOrWhiteSpace(_bannerAtual?.UrlRelease) ? _bannerAtual!.UrlRelease : InfoVersao.UrlReleases;
        _vm?.Controller.AbrirUrl(url);
    }

    private void OnAdiarSessaoClick(object? sender, RoutedEventArgs e)
    {
        _ocultoNestaSessao = true;
        IsVisible = false;
    }

    private void OnIgnorarVersaoClick(object? sender, RoutedEventArgs e)
    {
        if (_vm is not null && !string.IsNullOrWhiteSpace(_bannerAtual?.VersaoAlvo))
        {
            _vm.IgnorarVersaoAtualizacao(_bannerAtual.VersaoAlvo);
        }
    }
}
