using System.Collections.Concurrent;
using Avalonia.Media.Imaging;

namespace Ace.Desktop.Infra;

/// <summary>Cache LRU em memória com decodificação assíncrona e deduplicação de capas em voo.</summary>
public sealed class CoverBitmapCache
{
    public const int MaxItensLru = 250;

    public static CoverBitmapCache Shared { get; } = new();

    private readonly SemaphoreSlim _semaforoDownload = new(4, 4);
    private readonly ConcurrentDictionary<int, Task<Bitmap?>> _emVoo = new();
    private readonly Lock _lruLock = new();
    private readonly Dictionary<int, (Bitmap Bitmap, LinkedListNode<int> No)> _cache = [];
    private readonly LinkedList<int> _ordem = [];
    private Func<int, string?, CancellationToken, Task<string?>>? _baixador;

    public void ConfigurarBaixador(Func<int, string?, CancellationToken, Task<string?>>? baixador)
        => _baixador = baixador;

    public void Limpar()
    {
        lock (_lruLock)
        {
            foreach (var item in _cache.Values)
            {
                try { item.Bitmap.Dispose(); } catch { }
            }
            _cache.Clear();
            _ordem.Clear();
        }
    }

    public Bitmap? TentarObterDoCache(int anilistId)
    {
        lock (_lruLock)
        {
            if (!_cache.TryGetValue(anilistId, out var entrada))
            {
                return null;
            }
            _ordem.Remove(entrada.No);
            _ordem.AddFirst(entrada.No);
            return entrada.Bitmap;
        }
    }

    public async Task<Bitmap?> ObterOuCarregarAsync(
        int anilistId,
        string? coverLocalPath,
        string? coverUrl,
        CancellationToken ct = default)
    {
        var existente = TentarObterDoCache(anilistId);
        if (existente is not null)
        {
            return existente;
        }

        var tarefa = _emVoo.GetOrAdd(
            anilistId,
            _ => CarregarSemDuplicarAsync(anilistId, coverLocalPath, coverUrl, ct));

        try
        {
            return await tarefa.ConfigureAwait(false);
        }
        finally
        {
            _emVoo.TryRemove(new KeyValuePair<int, Task<Bitmap?>>(anilistId, tarefa));
        }
    }

    private async Task<Bitmap?> CarregarSemDuplicarAsync(
        int anilistId,
        string? coverLocalPath,
        string? coverUrl,
        CancellationToken ct)
    {
        var caminho = coverLocalPath;
        if ((string.IsNullOrWhiteSpace(caminho) || !File.Exists(caminho))
            && !string.IsNullOrWhiteSpace(coverUrl)
            && _baixador is not null)
        {
            await _semaforoDownload.WaitAsync(ct).ConfigureAwait(false);
            try
            {
                caminho = await _baixador(anilistId, coverUrl, ct).ConfigureAwait(false);
            }
            catch
            {
                caminho = null;
            }
            finally
            {
                _semaforoDownload.Release();
            }
        }

        if (string.IsNullOrWhiteSpace(caminho) || !File.Exists(caminho))
        {
            return null;
        }

        try
        {
            var bmp = await Task.Run(() =>
            {
                using var fs = new FileStream(caminho, FileMode.Open, FileAccess.Read, FileShare.ReadWrite);
                return Bitmap.DecodeToWidth(fs, 160);
            }, ct).ConfigureAwait(false);

            ArmazenarNoLru(anilistId, bmp);
            return bmp;
        }
        catch
        {
            return null;
        }
    }

    private void ArmazenarNoLru(int anilistId, Bitmap bitmap)
    {
        lock (_lruLock)
        {
            if (_cache.TryGetValue(anilistId, out var atual))
            {
                _ordem.Remove(atual.No);
                _ordem.AddFirst(atual.No);
                _cache[anilistId] = (bitmap, atual.No);
                return;
            }

            if (_cache.Count >= MaxItensLru && _ordem.Last is { } maisAntigo)
            {
                var idRemovido = maisAntigo.Value;
                _ordem.RemoveLast();
                if (_cache.Remove(idRemovido, out var removido))
                {
                    try { removido.Bitmap.Dispose(); } catch { }
                }
            }

            var no = _ordem.AddFirst(anilistId);
            _cache[anilistId] = (bitmap, no);
        }
    }
}
