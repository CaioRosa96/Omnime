using System.Collections.Concurrent;
using Ace.Ports;

namespace Ace.Services;

/// <summary>Coordena cache persistente local e ISynopsisTranslatorPort sem chamadas duplicadas em voo.</summary>
public sealed class TradutorSinopsesService
{
    private readonly ConcurrentDictionary<int, Task<string?>> _emVoo = new();
    private ISynopsisTranslatorPort _translator;
    private ISynopsisCachePort _cache;

    public TradutorSinopsesService(
        ISynopsisTranslatorPort translator,
        ISynopsisCachePort? cacheStore = null)
    {
        _translator = translator ?? throw new ArgumentNullException(nameof(translator));
        _cache = cacheStore ?? new SynopsisCacheEmMemoria();
    }

    public void DefinirCapasDir(string capasDir) => _cache.DefinirCapasDir(capasDir);

    public void DefinirTranslator(ISynopsisTranslatorPort translator) =>
        _translator = translator ?? throw new ArgumentNullException(nameof(translator));

    /// <summary>Consulta apenas o cache local sem acionar rede.</summary>
    public string? ObterTraducaoCache(int anilistId, string textoOriginal) =>
        _cache.Obter(anilistId, textoOriginal);

    /// <summary>Retorna tradução do cache ou traduz via porta deduplicando requisições concorrentes.</summary>
    public async Task<string?> TraduzirSinopseAsync(
        int anilistId,
        string textoOriginal,
        string idiomaDestino = "pt",
        CancellationToken ct = default)
    {
        var limpo = (textoOriginal ?? string.Empty).Trim();
        if (string.IsNullOrEmpty(limpo))
        {
            return null;
        }

        var emCache = _cache.Obter(anilistId, limpo);
        if (emCache is not null)
        {
            return emCache;
        }

        var tarefa = _emVoo.GetOrAdd(
            anilistId,
            _ => ExecutarTraducaoECacheAsync(anilistId, limpo, idiomaDestino, ct));

        try
        {
            return await tarefa.ConfigureAwait(false);
        }
        finally
        {
            _emVoo.TryRemove(new KeyValuePair<int, Task<string?>>(anilistId, tarefa));
        }
    }

    public int LimparCacheDisco() => _cache.LimparDisco();

    private async Task<string?> ExecutarTraducaoECacheAsync(
        int anilistId,
        string limpo,
        string idiomaDestino,
        CancellationToken ct)
    {
        var emCache = _cache.Obter(anilistId, limpo);
        if (emCache is not null)
        {
            return emCache;
        }
        var traduzido = await _translator.TraduzirTextoAsync(limpo, idiomaDestino, ct).ConfigureAwait(false);
        if (!string.IsNullOrWhiteSpace(traduzido))
        {
            _cache.Salvar(anilistId, limpo, traduzido);
        }
        return traduzido;
    }

    private sealed class SynopsisCacheEmMemoria : ISynopsisCachePort
    {
        private readonly Lock _lock = new();
        private readonly Dictionary<(int Id, string Texto), string> _dados = [];

        public void DefinirCapasDir(string capasDir) { }

        public string? Obter(int anilistId, string textoOriginal)
        {
            var key = (anilistId, (textoOriginal ?? string.Empty).Trim());
            lock (_lock)
            {
                return _dados.GetValueOrDefault(key);
            }
        }

        public void Salvar(int anilistId, string textoOriginal, string textoPt)
        {
            var orig = (textoOriginal ?? string.Empty).Trim();
            var pt = (textoPt ?? string.Empty).Trim();
            if (string.IsNullOrEmpty(orig) || string.IsNullOrEmpty(pt))
            {
                return;
            }
            lock (_lock)
            {
                _dados[(anilistId, orig)] = pt;
            }
        }

        public int LimparDisco()
        {
            lock (_lock)
            {
                var qtd = _dados.Count;
                _dados.Clear();
                return qtd;
            }
        }
    }
}
