using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using Ace.Ports;

namespace Ace.Adapters.Persistence;

/// <summary>Cache persistente em disco de sinopses traduzidas indexado por anilist_id e hash SHA-1.</summary>
public sealed class SynopsisCacheStore : ISynopsisCachePort
{
    private const string NomeArquivoCache = "sinopses_pt_cache.json";

    private sealed class EntradaCache
    {
        public string Hash { get; set; } = string.Empty;
        public string Pt { get; set; } = string.Empty;
    }

    private static readonly JsonSerializerOptions JsonOptions = new()
    {
        PropertyNamingPolicy = JsonNamingPolicy.CamelCase,
    };

    private readonly string? _cacheFilePath;
    private readonly Lock _lock = new();
    private readonly Dictionary<string, EntradaCache> _entradas = new(StringComparer.Ordinal);
    private string _capasDir;
    private bool _carregado;

    public SynopsisCacheStore(string? capasDir = null, string? cacheFilePath = null)
    {
        _capasDir = capasDir ?? AcePaths.ObterCapasDirPadrao();
        _cacheFilePath = cacheFilePath;
    }

    public void DefinirCapasDir(string capasDir)
    {
        lock (_lock)
        {
            if (_capasDir == capasDir)
            {
                return;
            }
            _capasDir = capasDir;
            _carregado = false;
            _entradas.Clear();
        }
    }

    public string? ResolverCaminhoCache()
    {
        if (!string.IsNullOrEmpty(_cacheFilePath))
        {
            return _cacheFilePath;
        }
        return !string.IsNullOrEmpty(_capasDir) ? Path.Combine(_capasDir, NomeArquivoCache) : null;
    }

    public string? Obter(int anilistId, string textoOriginal)
    {
        var limpo = (textoOriginal ?? string.Empty).Trim();
        if (string.IsNullOrEmpty(limpo))
        {
            return null;
        }

        var hashEsperado = HashTexto(limpo);
        lock (_lock)
        {
            GarantirCarregado();
            if (_entradas.TryGetValue(anilistId.ToString(), out var item)
                && string.Equals(item.Hash, hashEsperado, StringComparison.Ordinal)
                && !string.IsNullOrEmpty(item.Pt))
            {
                return item.Pt;
            }
        }
        return null;
    }

    public void Salvar(int anilistId, string textoOriginal, string textoPt)
    {
        var limpoOrig = (textoOriginal ?? string.Empty).Trim();
        var limpoPt = (textoPt ?? string.Empty).Trim();
        if (string.IsNullOrEmpty(limpoOrig) || string.IsNullOrEmpty(limpoPt))
        {
            return;
        }

        lock (_lock)
        {
            GarantirCarregado();
            _entradas[anilistId.ToString()] = new EntradaCache
            {
                Hash = HashTexto(limpoOrig),
                Pt = limpoPt,
            };
            GravarAtomico();
        }
    }

    public int LimparDisco()
    {
        lock (_lock)
        {
            var qtd = _entradas.Count;
            _entradas.Clear();
            _carregado = true;
            var caminho = ResolverCaminhoCache();
            if (string.IsNullOrEmpty(caminho))
            {
                return 0;
            }

            var removido = 0;
            string[] alvos = [caminho, $"{caminho}.tmp"];
            for (var idx = 0; idx < alvos.Length; idx++)
            {
                if (!File.Exists(alvos[idx]))
                {
                    continue;
                }
                try
                {
                    File.Delete(alvos[idx]);
                    if (idx == 0)
                    {
                        removido = Math.Max(1, qtd);
                    }
                }
                catch
                {
                    // Ignora arquivo bloqueado durante limpeza.
                }
            }
            return removido;
        }
    }

    private void GarantirCarregado()
    {
        if (_carregado)
        {
            return;
        }
        _carregado = true;
        var caminho = ResolverCaminhoCache();
        if (string.IsNullOrEmpty(caminho) || !File.Exists(caminho))
        {
            return;
        }

        try
        {
            var dados = JsonSerializer.Deserialize<Dictionary<string, EntradaCache>>(
                File.ReadAllText(caminho),
                JsonOptions);
            if (dados is null)
            {
                return;
            }
            foreach (var kv in dados)
            {
                if (!string.IsNullOrEmpty(kv.Value.Hash) && !string.IsNullOrEmpty(kv.Value.Pt))
                {
                    _entradas[kv.Key] = kv.Value;
                }
            }
        }
        catch
        {
            // Ignora cache corrompido para reconstrução gradual.
        }
    }

    private void GravarAtomico()
    {
        var caminho = ResolverCaminhoCache();
        if (string.IsNullOrEmpty(caminho))
        {
            return;
        }
        try
        {
            var pasta = Path.GetDirectoryName(Path.GetFullPath(caminho));
            if (!string.IsNullOrEmpty(pasta))
            {
                Directory.CreateDirectory(pasta);
            }
            var tmp = $"{caminho}.tmp";
            File.WriteAllText(tmp, JsonSerializer.Serialize(_entradas, JsonOptions));
            File.Move(tmp, caminho, overwrite: true);
        }
        catch
        {
            // Escrita best-effort no cache em disco.
        }
    }

    private static string HashTexto(string texto)
    {
        var bytes = SHA1.HashData(Encoding.UTF8.GetBytes(texto.Trim()));
        return Convert.ToHexStringLower(bytes)[..12];
    }
}
