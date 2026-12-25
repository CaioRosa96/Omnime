using Ace.Desktop.Infra;
using Ace.Ports;
using Ace.Presentation;
using Avalonia.Controls;
using Avalonia.Input;
using Avalonia.Interactivity;
using Avalonia.Threading;

namespace Ace.Desktop.Modals;

/// <summary>Modal lançador do easter egg Freedoom com download sob demanda SHA-256 e feedback inline.</summary>
public sealed partial class ModalDoomEasterEgg : Window
{
    private readonly MainWindowViewModel _vm;
    private readonly IDoomEasterEggPort _port;
    private CancellationTokenSource? _opCts;
    private bool _ocupado;
    private bool _emPartida;

    public ModalDoomEasterEgg() : this(
        new MainWindowViewModel(new MockAppController(), new AvaloniaUiDispatcher(null), true),
        new DummyDesignPort())
    {
    }

    public ModalDoomEasterEgg(MainWindowViewModel vm, IDoomEasterEggPort port, Window? owner = null)
    {
        _vm = vm ?? throw new ArgumentNullException(nameof(vm));
        _port = port ?? throw new ArgumentNullException(nameof(port));
        InitializeComponent();
        Icon = owner?.Icon ?? ThemeResourceApplier.CarregarIconeApp();
        ThemeResourceApplier.AplicarNoDicionario(Resources, _vm.PaletaAtual);
        Closing += OnModalClosing;
        AtualizarInterface();
    }

    private void AtualizarInterface(string? statusPersonalizado = null)
    {
        var status = _port.VerificarInstalacao();
        TxtStatus.Text = statusPersonalizado ?? EasterEggSearchDetector.DescreverEstado(status, _vm.ModoMock);
        BtnAcaoPrincipal.Content = EasterEggSearchDetector.TextoBotaoPrincipal(status, _vm.ModoMock, _ocupado);
        BtnAcaoPrincipal.IsEnabled = !_ocupado;
        BtnCancelarOperacao.IsVisible = _ocupado;
        BtnCancelarOperacao.Content = _emPartida ? "Encerrar Jogo" : "Cancelar";
    }

    private async void OnAcaoPrincipalClick(object? sender, RoutedEventArgs e)
    {
        if (_ocupado)
        {
            return;
        }

        _ocupado = true;
        _emPartida = false;
        _opCts?.Dispose();
        _opCts = new CancellationTokenSource();
        var ct = _opCts.Token;

        try
        {
            var status = _port.VerificarInstalacao();
            if (!status.ProntoParaJogar && !_vm.ModoMock)
            {
                BarraProgresso.IsVisible = true;
                BarraProgresso.Value = 0;
                AtualizarInterface("Iniciando download seguro via GitHub oficial...");

                await _port.ProvisionarAsync((frac, msg) =>
                {
                    Dispatcher.UIThread.Post(() =>
                    {
                        BarraProgresso.Value = Math.Clamp(frac * 100.0, 0.0, 100.0);
                        TxtStatus.Text = msg;
                    });
                }, ct).ConfigureAwait(true);

                BarraProgresso.IsVisible = false;
            }

            _emPartida = true;
            AtualizarInterface(_vm.ModoMock
                ? "Simulando execução isolada do Chocolate Doom 3.1.1 (Modo Mock)..."
                : "Chocolate Doom 3.1.1 em execução — feche a janela do jogo para voltar ao ACE.");

            var exitCode = await _port.ExecutarPartidaAsync(ct).ConfigureAwait(true);
            _ocupado = false;
            _emPartida = false;
            AtualizarInterface(_vm.ModoMock
                ? "Simulação concluída com sucesso (Modo Mock). Você pode testar novamente ou fechar esta janela."
                : exitCode == 0
                    ? "Partida encerrada. Você pode jogar novamente (100% offline) ou fechar esta janela."
                    : $"Chocolate Doom finalizado (código {exitCode}).");
        }
        catch (OperationCanceledException)
        {
            BarraProgresso.IsVisible = false;
            _ocupado = false;
            _emPartida = false;
            AtualizarInterface("Operação cancelada pelo usuário.");
        }
        catch (Exception ex)
        {
            BarraProgresso.IsVisible = false;
            _ocupado = false;
            _emPartida = false;
            AtualizarInterface($"Falha ao preparar ou iniciar Freedoom: {ex.Message}");
        }
    }

    private void OnCancelarOperacaoClick(object? sender, RoutedEventArgs e)
    {
        _opCts?.Cancel();
        if (_emPartida)
        {
            _port.EncerrarPartida();
        }
    }

    private void OnFecharClick(object? sender, RoutedEventArgs e) => Close();

    private void OnWindowKeyDown(object? sender, KeyEventArgs e)
    {
        if (e.Key == Key.Escape)
        {
            e.Handled = true;
            Close();
        }
    }

    private void OnModalClosing(object? sender, WindowClosingEventArgs e)
    {
        _opCts?.Cancel();
        _port.EncerrarPartida();
        _opCts?.Dispose();
        _opCts = null;
    }

    private sealed class DummyDesignPort : IDoomEasterEggPort
    {
        public StatusDoomSidecar VerificarInstalacao() => new(false, false, "bin/doom", "", "");
        public Task<StatusDoomSidecar> ProvisionarAsync(Action<double, string>? aoProgredir = null, CancellationToken ct = default)
            => Task.FromResult(VerificarInstalacao());
        public Task<int> ExecutarPartidaAsync(CancellationToken ct = default) => Task.FromResult(0);
        public void EncerrarPartida() { }
        public void Dispose() { }
    }
}
