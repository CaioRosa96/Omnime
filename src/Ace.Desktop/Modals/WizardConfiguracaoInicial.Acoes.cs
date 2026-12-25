using Ace.Domain;
using Ace.Presentation;
using Avalonia.Controls;
using Avalonia.Interactivity;
using Avalonia.Platform.Storage;
using Avalonia.Threading;

namespace Ace.Desktop.Modals;

/// <summary>Manipuladores de eventos e ações assíncronas do Assistente Inicial.</summary>
public sealed partial class WizardConfiguracaoInicial
{
    private void OnPerfilWizardChanged(object? sender, RoutedEventArgs e)
    {
        var pers = RadioPersonalizado?.IsChecked == true;
        if (TxtPastaTemp is not null) { TxtPastaTemp.IsEnabled = pers; }
        if (BtnProcurarTemp is not null) { BtnProcurarTemp.IsEnabled = pers; }
    }

    private void OnModoQbWizardChanged(object? sender, RoutedEventArgs e)
        => AtualizarVisibilidadeModoQbWizard();

    private void AtualizarVisibilidadeModoQbWizard()
    {
        var unica = RadioQbInstanciaUnica?.IsChecked == true;
        if (PainelQbUnicaWizard is not null) { PainelQbUnicaWizard.IsVisible = unica; }
        if (!_inicializando && unica && TxtWizQbUrl is not null)
        {
            var url = (TxtWizQbUrl.Text ?? string.Empty).Trim();
            if (string.IsNullOrWhiteSpace(url) || url.Contains(":18080", StringComparison.Ordinal))
            {
                TxtWizQbUrl.Text = "http://127.0.0.1:8080";
            }
            Dispatcher.UIThread.Post(() => PainelQbUnicaWizard?.BringIntoView());
        }
    }

    private async void OnTestarQbWizardClick(object? sender, RoutedEventArgs e)
    {
        if (BtnTestarQbWizard is not null) { BtnTestarQbWizard.IsEnabled = false; }
        if (TxtWizQbStatus is not null) { TxtWizQbStatus.Text = "Testando conexão com a WebUI..."; }
        try
        {
            var cfgTemp = _vm.Controller.ObterConfiguracaoAtual() with
            {
                QbModo = ModoQBittorrent.Avancado,
                QbEncerrarAoSair = false,
                QbUrl = string.IsNullOrWhiteSpace(TxtWizQbUrl.Text) ? "http://127.0.0.1:8080" : TxtWizQbUrl.Text.Trim(),
                QbUsername = (TxtWizQbUsuario.Text ?? string.Empty).Trim(),
                QbPassword = TxtWizQbSenha.Text ?? string.Empty,
            };
            var diag = await _vm.Controller.TestarConexaoQbAsync(cfgTemp).ConfigureAwait(true);
            var visual = QBittorrentPresenter.ApresentarDiagnostico(diag);
            if (TxtWizQbStatus is not null) { TxtWizQbStatus.Text = $"{visual.TituloCurto}: {visual.DetalheAmigavel}"; }
        }
        finally
        {
            if (BtnTestarQbWizard is not null) { BtnTestarQbWizard.IsEnabled = true; }
        }
    }

    private void OnPastaBibChanged(object? sender, TextChangedEventArgs e) => AtualizarEspacoLivre();

    private async void OnEscolherBibClick(object? sender, RoutedEventArgs e)
    {
        var caminho = await SelecionarPastaAsync("Selecionar pasta da Biblioteca").ConfigureAwait(true);
        if (!string.IsNullOrWhiteSpace(caminho)) { TxtPastaBib.Text = caminho; }
    }

    private async void OnEscolherTempClick(object? sender, RoutedEventArgs e)
    {
        var caminho = await SelecionarPastaAsync("Selecionar pasta de downloads temporários").ConfigureAwait(true);
        if (!string.IsNullOrWhiteSpace(caminho)) { TxtPastaTemp.Text = caminho; }
    }

    private async Task<string?> SelecionarPastaAsync(string titulo)
    {
        var top = TopLevel.GetTopLevel(this);
        if (top?.StorageProvider is null) { return null; }
        var pastas = await top.StorageProvider.OpenFolderPickerAsync(new FolderPickerOpenOptions
        {
            Title = titulo,
            AllowMultiple = false,
        }).ConfigureAwait(true);
        return pastas.Count > 0 ? pastas[0].TryGetLocalPath() : null;
    }

    private void OnAvancarPasso2Click(object? sender, RoutedEventArgs e)
    {
        var perfil = ObterPerfilSelecionado();
        var cfgAtual = _vm.Controller.ObterConfiguracaoAtual();
        var modoQb = RadioQbInstanciaUnica.IsChecked == true
            ? ModoQBittorrent.Avancado
            : ModoQBittorrent.Gerenciado;
        var novaCfg = WizardInicialPresenter.AplicarPerfilInicial(
            cfgAtual,
            perfil,
            TxtPastaBib.Text ?? string.Empty,
            TxtPastaTemp.Text ?? string.Empty,
            modoQb,
            TxtWizQbUrl.Text,
            TxtWizQbUsuario.Text,
            TxtWizQbSenha.Text);
        _vm.Controller.SalvarConfiguracao(novaCfg);

        PainelPasso1.IsVisible = false;
        PainelPasso2.IsVisible = true;
        AtualizarChecklist();
    }

    private void OnVoltarPasso1Click(object? sender, RoutedEventArgs e)
    {
        PainelPasso2.IsVisible = false;
        PainelPasso1.IsVisible = true;
    }

    private void OnAvancarPasso3Click(object? sender, RoutedEventArgs e)
    {
        var cfg = _vm.Controller.ObterConfiguracaoAtual();
        var resumoQb = QBittorrentPresenter.ObterResumoModo(cfg.QbModo, cfg.QbUrl);
        TxtResumoPasso3.Text =
            $"Perfil aplicado: {ObterPerfilSelecionado()}\n" +
            $"Biblioteca: {cfg.LibraryDir}\n" +
            $"qBittorrent: {resumoQb.TituloCurto} — {resumoQb.DescricaoCurta}\n" +
            "Todas as 4 dependências essenciais (qBittorrent, MPC-HC, TradutorLegendas e MKVToolNix) estão verificadas e prontas.";
        PainelPasso2.IsVisible = false;
        PainelPasso3.IsVisible = true;
    }

    private void OnVoltarPasso2Click(object? sender, RoutedEventArgs e)
    {
        PainelPasso3.IsVisible = false;
        PainelPasso2.IsVisible = true;
    }

    private async Task ExecutarAcaoItemAsync(string chave)
    {
        if (_preparando) { return; }
        _preparando = true;
        BarProgresso.IsVisible = true;
        BarProgresso.IsIndeterminate = true;
        try
        {
            switch (chave)
            {
                case "qb" or "qbittorrent":
                    if (_vm.Controller.ObterConfiguracaoAtual().QbModo == ModoQBittorrent.Avancado)
                    {
                        var diag = await _vm.Controller.TestarConexaoQbAsync().ConfigureAwait(true);
                        var visual = QBittorrentPresenter.ApresentarDiagnostico(diag);
                        TxtStatusWizard.Text = diag.Ok
                            ? $"{visual.TituloCurto}: {visual.DetalheAmigavel}"
                            : $"{visual.TituloCurto}: {visual.DetalheAmigavel} Ative a Interface Web no seu qBittorrent (Ferramentas -> Opções -> Interface Web).";
                    }
                    else
                    {
                        var (_, qbMsg) = await _vm.Controller.IniciarQbGerenciadoAsync().ConfigureAwait(true);
                        TxtStatusWizard.Text = qbMsg;
                    }
                    break;
                case "tradutor":
                    TxtStatusWizard.Text = "Baixando TradutorLegendas portátil...";
                    await _vm.Controller.BaixarTradutorPortatilAsync((p, t) => PostarProgresso(p, t)).ConfigureAwait(true);
                    break;
                case "mpchc":
                    TxtStatusWizard.Text = "Baixando MPC-HC portátil...";
                    await _vm.Controller.BaixarMpchcPortatilAsync((p, t) => PostarProgresso(p, t)).ConfigureAwait(true);
                    break;
                case "mkvtoolnix":
                    TxtStatusWizard.Text = "Instalando MKVToolNix via Winget...";
                    var ok = await _vm.Controller.InstalarViaWingetAsync("mkvtoolnix").ConfigureAwait(true);
                    TxtStatusWizard.Text = ok ? "MKVToolNix instalado." : "Falha ao instalar MKVToolNix via Winget.";
                    break;
            }
            AtualizarChecklist();
        }
        finally
        {
            _preparando = false;
            BarProgresso.IsIndeterminate = false;
            BarProgresso.IsVisible = false;
        }
    }

    private async void OnPrepararTudoClick(object? sender, RoutedEventArgs e)
    {
        if (_preparando) { return; }
        _preparando = true;
        BtnPrepararTudo.IsEnabled = false;
        BarProgresso.IsVisible = true;
        BarProgresso.IsIndeterminate = false;
        try
        {
            var (_, msg) = await _vm.Controller.PrepararTudoAutomaticamenteAsync((p, txt) => PostarProgresso(p, txt)).ConfigureAwait(true);
            TxtStatusWizard.Text = msg;
            AtualizarChecklist();
        }
        finally
        {
            _preparando = false;
            BtnPrepararTudo.IsEnabled = true;
            BarProgresso.IsVisible = false;
        }
    }

    private void PostarProgresso(double progresso, string texto) =>
        Dispatcher.UIThread.Post(() =>
        {
            BarProgresso.IsIndeterminate = progresso <= 0;
            BarProgresso.Value = Math.Clamp(progresso * 100.0, 0, 100);
            TxtStatusWizard.Text = texto;
        });

    private void OnReverificarClick(object? sender, RoutedEventArgs e)
    {
        AtualizarChecklist();
        TxtStatusWizard.Text = "Checklist 4/4 reavaliado.";
    }

    private async void OnAbrirConfigClick(object? sender, RoutedEventArgs e)
    {
        var modal = new ModalConfiguracoes(_vm, this, abaInicial: 2);
        await modal.ShowDialog(this).ConfigureAwait(true);
        AtualizarChecklist();
    }

    private void OnSolicitarEncerramentoClick(object? sender, RoutedEventArgs e)
    {
        _encerramentoPermitido = true;
        Close();
        if (_modoBloqueante) { _vm.Gui.Close(); }
    }

    private void OnConcluirWizardClick(object? sender, RoutedEventArgs e)
    {
        _encerramentoPermitido = true;
        _vm.DispensarOnboarding();
        _vm.Controller.AlternarScheduler(true);
        _vm.RecarregarSnapshot();
        Close();
    }

    private string ObterPerfilSelecionado() => RadioCompacto.IsChecked == true
        ? WizardInicialPresenter.PerfilCompacto
        : (RadioPersonalizado.IsChecked == true ? WizardInicialPresenter.PerfilPersonalizado : WizardInicialPresenter.PerfilRecomendado);
}
