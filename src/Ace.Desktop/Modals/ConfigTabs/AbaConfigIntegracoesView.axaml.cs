using Ace.Adapters.System;
using Ace.Domain;
using Ace.Presentation;
using Ace.Presentation.ViewModels;
using Avalonia.Controls;
using Avalonia.Interactivity;
using Avalonia.Platform.Storage;
using Avalonia.Threading;

namespace Ace.Desktop.Modals.ConfigTabs;

/// <summary>Aba Integrações com Progressive Disclosure Zero-Config/Manual, seletores de arquivo e progresso.</summary>
public sealed partial class AbaConfigIntegracoesView : UserControl
{
    private ConfiguracoesViewModel? _vm;
    private bool _vinculando;

    public AbaConfigIntegracoesView()
    {
        InitializeComponent();
        ComboModoQb.ItemsSource = new[]
        {
            "Instância dedicada do ACE (2 instâncias — Zero-Config)",
            "Instância única — Usar meu qBittorrent atual (WebUI Manual)"
        };
    }

    public void Vincular(ConfiguracoesViewModel vm)
    {
        if (_vm is not null) { _vm.PropertyChanged -= OnVmPropertyChanged; }
        _vm = vm ?? throw new ArgumentNullException(nameof(vm));
        _vm.PropertyChanged += OnVmPropertyChanged;

        _vinculando = true;
        try
        {
            var cfg = vm.Draft;
            ComboModoQb.SelectedIndex = cfg.QbModo == ModoQBittorrent.Gerenciado ? 0 : 1;
            TxtQbUrl.Text = cfg.QbUrl;
            TxtQbUsuario.Text = cfg.QbUsername;
            TxtQbSenha.Text = cfg.QbPassword;
            TxtQbCategoria.Text = cfg.QbCategory;
            TxtQbExe.Text = cfg.QbExePath;
            TxtQbPerfil.Text = cfg.QbProfileDir;
            ChkQbEncerrar.IsChecked = cfg.QbEncerrarAoSair;
            TxtMpchcExe.Text = cfg.MpchcExePath;
            TxtTradutorExe.Text = cfg.TradutorExePath;
            TxtTradutorPython.Text = cfg.TradutorPythonPath ?? string.Empty;
            TxtAnimeScheduleKey.Text = cfg.AnimescheduleApiKey ?? string.Empty;
            AtualizarVisibilidadeModoQb(ajustarUrl: false);
        }
        finally
        {
            _vinculando = false;
        }
        SincronizarDiagnostico();
        VerificarAvisoTradutorLegado();
    }

    public void AplicarNoDraft()
    {
        if (_vm is null) { return; }
        var duasInstancias = ComboModoQb.SelectedIndex == 0;
        _vm.AtualizarDraft(cfg => cfg with
        {
            QbModo = duasInstancias ? ModoQBittorrent.Gerenciado : ModoQBittorrent.Avancado,
            QbUrl = (TxtQbUrl.Text ?? string.Empty).Trim(),
            QbUsername = (TxtQbUsuario.Text ?? string.Empty).Trim(),
            QbPassword = TxtQbSenha.Text ?? string.Empty,
            QbCategory = (TxtQbCategoria.Text ?? string.Empty).Trim(),
            QbExePath = (TxtQbExe.Text ?? string.Empty).Trim(),
            QbProfileDir = (TxtQbPerfil.Text ?? string.Empty).Trim(),
            QbEncerrarAoSair = duasInstancias && ChkQbEncerrar.IsChecked == true,
            MpchcExePath = (TxtMpchcExe.Text ?? string.Empty).Trim(),
            TradutorExePath = (TxtTradutorExe.Text ?? string.Empty).Trim(),
            TradutorPythonPath = string.IsNullOrWhiteSpace(TxtTradutorPython.Text) ? null : TxtTradutorPython.Text.Trim(),
            AnimescheduleApiKey = string.IsNullOrWhiteSpace(TxtAnimeScheduleKey.Text) ? null : TxtAnimeScheduleKey.Text.Trim()
        });
    }

    private void OnVmPropertyChanged(object? sender, System.ComponentModel.PropertyChangedEventArgs e)
    {
        if (_vm is null) { return; }
        Dispatcher.UIThread.Post(() =>
        {
            BarProgressoIntegracoes.IsVisible = _vm.Ocupado && _vm.ProgressoAtualizacao > 0;
            BarProgressoIntegracoes.Value = Math.Clamp(_vm.ProgressoAtualizacao, 0, 100);
            TxtStatusIntegracoes.Text = _vm.StatusIntegracoes;
        });
    }

    private void OnModoQbChanged(object? sender, SelectionChangedEventArgs e)
        => AtualizarVisibilidadeModoQb(ajustarUrl: !_vinculando);

    private void OnTrocarParaInstanciaUnicaClick(object? sender, RoutedEventArgs e)
    {
        ComboModoQb.SelectedIndex = 1;
        TxtStatusIntegracoes.Text = "Modo alterado para 1 instância única (WebUI Manual). Confira URL/credenciais e clique em 'Salvar e Fechar'.";
    }

    private void OnTrocarParaDuasInstanciasClick(object? sender, RoutedEventArgs e)
    {
        ComboModoQb.SelectedIndex = 0;
        TxtStatusIntegracoes.Text = "Modo alterado para 2 instâncias (dedicada do ACE na porta 18080). Clique em 'Salvar e Fechar' para aplicar.";
    }

    private void AtualizarVisibilidadeModoQb(bool ajustarUrl)
    {
        var duasInstancias = ComboModoQb.SelectedIndex == 0;
        CardModoDuasInstancias.IsVisible = duasInstancias;
        CardModoInstanciaUnica.IsVisible = !duasInstancias;
        PainelQbManual.IsVisible = !duasInstancias;
        ChkQbEncerrar.IsVisible = duasInstancias;
        BtnIniciarZeroConfig.IsVisible = duasInstancias;

        if (!ajustarUrl) { return; }
        var urlAtual = (TxtQbUrl.Text ?? string.Empty).Trim();
        if (!duasInstancias && (string.IsNullOrWhiteSpace(urlAtual) || urlAtual.Contains(":18080", StringComparison.Ordinal)))
        {
            TxtQbUrl.Text = "http://127.0.0.1:8080";
        }
        else if (duasInstancias && (string.IsNullOrWhiteSpace(urlAtual) || urlAtual.Contains(":8080", StringComparison.Ordinal)))
        {
            TxtQbUrl.Text = "http://127.0.0.1:18080";
        }
    }

    private void SincronizarDiagnostico()
    {
        if (_vm is null) { return; }
        var f = _vm.Ferramentas;
        TxtDiagQb.Text = FormatarLinha("qBittorrent", f.QbEncontrado, f.QbOrigem, f.QbCaminho);
        TxtDiagMpc.Text = FormatarLinha("MPC-HC", f.MpchcEncontrado, f.MpchcOrigem, f.MpchcCaminho);
        TxtDiagTdl.Text = FormatarLinha("TradutorLegendas", f.TradutorEncontrado, f.TradutorOrigem, f.TradutorCaminho);
        TxtDiagMkv.Text = FormatarLinha("MKVToolNix", f.MkvToolNixEncontrado, f.MkvToolNixOrigem, f.MkvToolNixCaminho);
        TxtStatusIntegracoes.Text = _vm.StatusIntegracoes;
    }

    private static string FormatarLinha(string nome, bool ok, string origem, string caminho)
        => ok ? $"{nome}: Pronto ({origem}) — {caminho}" : $"{nome}: Ausente";

    private async void OnTestarQbClick(object? sender, RoutedEventArgs e)
    {
        if (_vm is null) { return; }
        AplicarNoDraft();
        var diag = await _vm.TestarConexaoQbAsync(_vm.Draft).ConfigureAwait(true);
        var visual = QBittorrentPresenter.ApresentarDiagnostico(diag);
        TxtStatusIntegracoes.Text = $"{visual.TituloCurto}: {visual.DetalheAmigavel}";
    }

    private async void OnIniciarQbClick(object? sender, RoutedEventArgs e)
    {
        if (_vm is null) { return; }
        AplicarNoDraft();
        _vm.Salvar();
        await _vm.IniciarQbGerenciadoAsync().ConfigureAwait(true);
        _vm.RecarregarFerramentas();
        Vincular(_vm);
    }

    private void OnDetectarTudoClick(object? sender, RoutedEventArgs e)
    {
        if (_vm is null) { return; }
        _vm.RecarregarFerramentas();
        _vm.StatusIntegracoes = $"Ferramentas prontas: {_vm.Ferramentas.TotalProntas}/4.";
        SincronizarDiagnostico();
    }

    private async void OnBaixarMpchcClick(object? sender, RoutedEventArgs e) { if (_vm is not null) { await _vm.BaixarMpchcAsync().ConfigureAwait(true); SincronizarDiagnostico(); } }
    private async void OnBaixarTradutorClick(object? sender, RoutedEventArgs e) { if (_vm is not null) { await _vm.BaixarTradutorAsync().ConfigureAwait(true); SincronizarDiagnostico(); } }
    private async void OnWingetQbClick(object? sender, RoutedEventArgs e) => await InstalarWingetAsync("qbittorrent").ConfigureAwait(true);
    private async void OnWingetMpchcClick(object? sender, RoutedEventArgs e) => await InstalarWingetAsync("mpchc").ConfigureAwait(true);
    private async void OnWingetMkvClick(object? sender, RoutedEventArgs e) => await InstalarWingetAsync("mkvtoolnix").ConfigureAwait(true);

    private async Task InstalarWingetAsync(string ferramenta)
    {
        if (_vm is null) { return; }
        await _vm.InstalarViaWingetAsync(ferramenta).ConfigureAwait(true);
        SincronizarDiagnostico();
    }

    private async void OnProcurarQbExeClick(object? sender, RoutedEventArgs e) => await PreencherArquivoAsync(TxtQbExe, "Selecionar executável qBittorrent").ConfigureAwait(true);
    private async void OnProcurarMpchcClick(object? sender, RoutedEventArgs e) => await PreencherArquivoAsync(TxtMpchcExe, "Selecionar executável MPC-HC").ConfigureAwait(true);
    private async void OnProcurarTradutorClick(object? sender, RoutedEventArgs e)
    {
        await PreencherArquivoAsync(TxtTradutorExe, "Selecionar TradutorLegendas").ConfigureAwait(true);
        VerificarAvisoTradutorLegado();
    }

    private void VerificarAvisoTradutorLegado()
    {
        if (DetectorFerramentas.EhExecutavelTradutorLegadoSemHeadless(TxtTradutorExe.Text))
        {
            TxtStatusIntegracoes.Text = "Atenção: executáveis legados/clássicos abrem a interface gráfica e não suportam --headless. Use TradutorLegendas26.py (com Python do venv) ou a versão atual de TradutorLegendas.exe.";
        }
    }
    private async void OnProcurarPythonClick(object? sender, RoutedEventArgs e) => await PreencherArquivoAsync(TxtTradutorPython, "Selecionar python.exe").ConfigureAwait(true);

    private async void OnProcurarQbPerfilClick(object? sender, RoutedEventArgs e)
    {
        var top = TopLevel.GetTopLevel(this);
        if (top?.StorageProvider is null) { return; }
        var pastas = await top.StorageProvider.OpenFolderPickerAsync(new FolderPickerOpenOptions { Title = "Selecionar pasta de perfil", AllowMultiple = false }).ConfigureAwait(true);
        if (pastas.Count > 0 && pastas[0].TryGetLocalPath() is { } p) { TxtQbPerfil.Text = p; }
    }

    private async Task PreencherArquivoAsync(TextBox alvo, string titulo)
    {
        var top = TopLevel.GetTopLevel(this);
        if (top?.StorageProvider is null) { return; }
        var arqs = await top.StorageProvider.OpenFilePickerAsync(new FilePickerOpenOptions { Title = titulo, AllowMultiple = false }).ConfigureAwait(true);
        if (arqs.Count > 0 && arqs[0].TryGetLocalPath() is { } p) { alvo.Text = p; }
    }

    private void OnAbrirLinkClick(object? sender, RoutedEventArgs e)
    {
        if (_vm is not null && sender is Button { Tag: string url }) { _vm.AbrirUrl(url); }
    }
}
