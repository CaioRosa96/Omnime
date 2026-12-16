namespace Ace.Services;

/// <summary>Agendador assíncrono em segundo plano baseado em PeriodicTimer e CancellationToken.</summary>
public sealed class AgendadorCiclos : IAsyncDisposable, IDisposable
{
    private readonly Func<CancellationToken, Task> _callback;
    private readonly Lock _sync = new();
    private CancellationTokenSource? _cts;
    private Task? _loopTask;
    private volatile bool _ativo;

    public AgendadorCiclos(Func<CancellationToken, Task> callbackCiclo)
    {
        _callback = callbackCiclo ?? throw new ArgumentNullException(nameof(callbackCiclo));
    }

    public bool Ativo => _ativo;

    /// <summary>Inicia o loop periódico sem duplicar execuções simultâneas.</summary>
    public void Iniciar(TimeSpan intervalo, TimeSpan? atrasoInicial = null)
    {
        lock (_sync)
        {
            _ativo = true;
            if (_loopTask is { IsCompleted: false })
            {
                return;
            }

            _cts?.Dispose();
            _cts = new CancellationTokenSource();
            var token = _cts.Token;
            var periodo = intervalo < TimeSpan.FromMilliseconds(10)
                ? TimeSpan.FromMilliseconds(10)
                : intervalo;

            _loopTask = Task.Run(() => ExecutarLoopAsync(periodo, atrasoInicial ?? TimeSpan.Zero, token), CancellationToken.None);
        }
    }

    public void Alternar(bool ativo)
    {
        _ativo = ativo;
        if (ativo)
        {
            lock (_sync)
            {
                if (_loopTask is null || _loopTask.IsCompleted)
                {
                    Iniciar(TimeSpan.FromSeconds(60), TimeSpan.FromSeconds(5));
                }
            }
        }
    }

    public async Task PararAsync()
    {
        CancellationTokenSource? cts;
        Task? loop;
        lock (_sync)
        {
            _ativo = false;
            cts = _cts;
            loop = _loopTask;
        }

        if (cts is not null)
        {
            await cts.CancelAsync().ConfigureAwait(false);
        }

        if (loop is not null)
        {
            try
            {
                await loop.ConfigureAwait(false);
            }
            catch (OperationCanceledException)
            {
                // Cancelamento esperado durante encerramento.
            }
        }
    }

    private async Task ExecutarLoopAsync(TimeSpan intervalo, TimeSpan atrasoInicial, CancellationToken ct)
    {
        try
        {
            if (atrasoInicial > TimeSpan.Zero)
            {
                await Task.Delay(atrasoInicial, ct).ConfigureAwait(false);
            }

            if (_ativo && !ct.IsCancellationRequested)
            {
                await ExecutarCicloSeguroAsync(ct).ConfigureAwait(false);
            }

            using var timer = new PeriodicTimer(intervalo);
            while (await timer.WaitForNextTickAsync(ct).ConfigureAwait(false))
            {
                if (_ativo)
                {
                    await ExecutarCicloSeguroAsync(ct).ConfigureAwait(false);
                }
            }
        }
        catch (OperationCanceledException)
        {
            // Encerramento limpo.
        }
    }

    private async Task ExecutarCicloSeguroAsync(CancellationToken ct)
    {
        try
        {
            await _callback(ct).ConfigureAwait(false);
        }
        catch (OperationCanceledException) when (ct.IsCancellationRequested)
        {
            throw;
        }
        catch
        {
            // Isola exceções transitórias para não interromper ciclos futuros do agendador.
        }
    }

    public async ValueTask DisposeAsync()
    {
        await PararAsync().ConfigureAwait(false);
        _cts?.Dispose();
        _cts = null;
    }

    public void Dispose()
    {
        PararAsync().GetAwaiter().GetResult();
        _cts?.Dispose();
        _cts = null;
    }
}
