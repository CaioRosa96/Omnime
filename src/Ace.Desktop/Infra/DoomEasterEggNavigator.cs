using Ace.Adapters.Integrations;
using Ace.Adapters.Persistence;
using Ace.Adapters.System;
using Ace.Desktop.Modals;
using Ace.Ports;
using Ace.Presentation;
using Avalonia.Controls;
using Avalonia.Threading;

namespace Ace.Desktop.Infra;

/// <summary>
/// Coordenador lazy e single-instance para abrir o easter egg Doom a partir de qualquer barra de pesquisa,
/// garantindo 0% de custo em repouso e restauração limpa de foco ao fechar.
/// </summary>
public static class DoomEasterEggNavigator
{
    private static bool _aberto;

    public static async Task<bool> TentarAbrirSeGatilhoAsync(
        string? texto,
        MainWindowViewModel? vm,
        Control? origemVisual,
        Control? controleFocoRestaurar,
        Action? aoInterceptarAntesDeAbrir = null)
    {
        if (vm is null || !EasterEggSearchDetector.EhGatilhoDoom(texto))
        {
            return false;
        }

        aoInterceptarAntesDeAbrir?.Invoke();
        if (_aberto)
        {
            return true;
        }

        _aberto = true;
        try
        {
            using var recurso = CriarPortaSobDemanda(vm.ModoMock);
            var owner = origemVisual as Window ?? (origemVisual is not null ? TopLevel.GetTopLevel(origemVisual) as Window : null);
            var modal = new ModalDoomEasterEgg(vm, recurso.Port, owner);
            if (owner is not null)
            {
                await modal.ShowDialog(owner).ConfigureAwait(true);
            }
            else
            {
                modal.Show();
            }
            return true;
        }
        finally
        {
            _aberto = false;
            if (controleFocoRestaurar is not null)
            {
                Dispatcher.UIThread.Post(() => controleFocoRestaurar.Focus());
            }
        }
    }

    private static RecursoDoomLazy CriarPortaSobDemanda(bool modoMock)
    {
        if (modoMock)
        {
            return new RecursoDoomLazy(new MockDoomEasterEggPort(), null);
        }

        var github = new GithubReleaseAdapter(timeout: TimeSpan.FromMinutes(5));
        var adapter = new DoomSidecarAdapter(
            AcePaths.ObterDiretorioProjeto(),
            (url, destino, prog, ct) => github.BaixarArquivoSeguroAsync(url, destino, prog, ct));
        return new RecursoDoomLazy(adapter, github);
    }

    private sealed class RecursoDoomLazy(IDoomEasterEggPort port, IDisposable? auxiliar) : IDisposable
    {
        public IDoomEasterEggPort Port { get; } = port;

        public void Dispose()
        {
            Port.Dispose();
            auxiliar?.Dispose();
        }
    }

    private sealed class MockDoomEasterEggPort : IDoomEasterEggPort
    {
        public StatusDoomSidecar VerificarInstalacao() => new(
            EngineInstalada: true,
            WadInstalado: true,
            PastaCache: Path.Combine("bin", DoomSidecarAdapter.PastaDoom),
            CaminhoEngine: Path.Combine("bin", DoomSidecarAdapter.PastaDoom, DoomSidecarAdapter.ExeChocolateDoom),
            CaminhoWad: Path.Combine("bin", DoomSidecarAdapter.PastaDoom, DoomSidecarAdapter.NomeWadFreedoom));

        public Task<StatusDoomSidecar> ProvisionarAsync(
            Action<double, string>? aoProgredir = null,
            CancellationToken ct = default)
        {
            aoProgredir?.Invoke(1.0, "Pacote Freedoom simulado em modo mock.");
            return Task.FromResult(VerificarInstalacao());
        }

        public async Task<int> ExecutarPartidaAsync(CancellationToken ct = default)
        {
            await Task.Delay(250, ct).ConfigureAwait(false);
            return 0;
        }

        public void EncerrarPartida() { }

        public void Dispose() { }
    }
}
