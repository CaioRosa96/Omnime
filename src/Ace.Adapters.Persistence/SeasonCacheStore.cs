using System.Text.Json;
using Ace.Domain;
using Ace.Ports;

namespace Ace.Adapters.Persistence;

/// <summary>Armazenamento local em memória e disco (temporada_cache.json) do catálogo sazonal.</summary>
public sealed class SeasonCacheStore : ISeasonCachePort
{
    private static readonly string[] ExtensoesCapa = [".jpg", ".jpeg", ".png", ".webp"];

    private readonly string? _cacheFilePath;
    private readonly Dictionary<int, SeasonCatalogEntry> _itens = [];
    private readonly Dictionary<(string Season, int Year), List<SeasonCatalogEntry>> _temporadas = [];
    private readonly Lock _sync = new();
    private string _capasDir;

    public SeasonCacheStore(string? cacheFilePath = null, string? capasDir = null)
    {
        _cacheFilePath = cacheFilePath;
        _capasDir = capasDir ?? AcePaths.ObterCapasDirPadrao();
    }

    public void DefinirCapasDir(string capasDir)
    {
        lock (_sync)
        {
            _capasDir = capasDir;
        }
    }

    public string? ResolverCaminhoCache(string? season = null, int? year = null)
    {
        if (!string.IsNullOrEmpty(_cacheFilePath) && season is null && year is null)
        {
            return _cacheFilePath;
        }
        if (!string.IsNullOrWhiteSpace(season) && year.HasValue)
        {
            var nome = $"temporada_cache_{season.Trim().ToUpperInvariant()}_{year.Value}.json";
            if (!string.IsNullOrEmpty(_capasDir))
            {
                return Path.Combine(_capasDir, nome);
            }
            if (!string.IsNullOrEmpty(_cacheFilePath))
            {
                var pasta = Path.GetDirectoryName(Path.GetFullPath(_cacheFilePath)) ?? ".";
                return Path.Combine(pasta, nome);
            }
            return null;
        }
        if (!string.IsNullOrEmpty(_cacheFilePath))
        {
            return _cacheFilePath;
        }
        return !string.IsNullOrEmpty(_capasDir) ? Path.Combine(_capasDir, "temporada_cache.json") : null;
    }

    public SeasonCatalogEntry? Obter(int anilistId)
    {
        lock (_sync)
        {
            return _itens.GetValueOrDefault(anilistId);
        }
    }

    public void Registrar(IEnumerable<SeasonCatalogEntry> itens)
    {
        lock (_sync)
        {
            foreach (var item in itens)
            {
                _itens[item.AnilistId] = item;
            }
        }
    }

    public void Salvar(IEnumerable<SeasonCatalogEntry> itens, string? season = null, int? year = null)
    {
        var lista = itens.ToList();
        lock (_sync)
        {
            if (!string.IsNullOrWhiteSpace(season) && year.HasValue)
            {
                var chave = (season.Trim().ToUpperInvariant(), year.Value);
                _temporadas[chave] = lista;
                var caminhoTemp = ResolverCaminhoCache(chave.Item1, chave.Item2);
                if (!string.IsNullOrEmpty(caminhoTemp))
                {
                    GravarJson(caminhoTemp, lista);
                }

                var (estAtual, anoAtual) = Formatadores.ObterEstacaoEAnoAtuais(uppercase: true);
                if (chave != (estAtual, anoAtual))
                {
                    return;
                }
            }

            var caminho = ResolverCaminhoCache();
            if (!string.IsNullOrEmpty(caminho))
            {
                GravarJson(caminho, lista);
            }
        }
    }

    public IReadOnlyList<SeasonCatalogEntry> Carregar(
        IReadOnlySet<int> idsSeguidos,
        string? season = null,
        int? year = null)
    {
        lock (_sync)
        {
            if (!string.IsNullOrWhiteSpace(season) && year.HasValue)
            {
                var chave = (season.Trim().ToUpperInvariant(), year.Value);
                if (_temporadas.TryGetValue(chave, out var emMemoria) && emMemoria.Count > 0)
                {
                    return HidratarLista(emMemoria, idsSeguidos);
                }
            }

            var caminho = ResolverCaminhoCache(season, year);
            if (string.IsNullOrEmpty(caminho) || !File.Exists(caminho))
            {
                return [];
            }

            try
            {
                var brutos = JsonSerializer.Deserialize<List<SeasonCatalogEntry>>(File.ReadAllText(caminho));
                if (brutos is null)
                {
                    return [];
                }
                var hidratados = HidratarLista(brutos, idsSeguidos);
                if (!string.IsNullOrWhiteSpace(season) && year.HasValue && hidratados.Count > 0)
                {
                    _temporadas[(season.Trim().ToUpperInvariant(), year.Value)] = hidratados;
                }
                return hidratados;
            }
            catch
            {
                return [];
            }
        }
    }

    public IReadOnlyDictionary<string, int> LimparDisco()
    {
        lock (_sync)
        {
            var caminhosJson = new List<string>();
            var caminhoPrincipal = ResolverCaminhoCache();
            if (!string.IsNullOrEmpty(caminhoPrincipal))
            {
                caminhosJson.Add(caminhoPrincipal);
                caminhosJson.Add($"{caminhoPrincipal}.tmp");
            }

            var capasRemovidas = LimparCapasEColetarJsons(caminhosJson);
            var cacheRemovido = RemoverArquivosJson(caminhosJson);

            _itens.Clear();
            _temporadas.Clear();

            return new Dictionary<string, int>(StringComparer.Ordinal)
            {
                ["capas_removidas"] = capasRemovidas,
                ["cache_temporada_removido"] = cacheRemovido,
            };
        }
    }

    private List<SeasonCatalogEntry> HidratarLista(
        IEnumerable<SeasonCatalogEntry> brutos,
        IReadOnlySet<int> idsSeguidos)
    {
        var resultado = new List<SeasonCatalogEntry>();
        foreach (var item in brutos)
        {
            var capaLocal = item.CoverLocalPath;
            if (!string.IsNullOrEmpty(capaLocal) && !File.Exists(capaLocal))
            {
                capaLocal = null;
            }
            if (string.IsNullOrEmpty(capaLocal) && !string.IsNullOrEmpty(_capasDir))
            {
                var cand = Path.Combine(_capasDir, $"{item.AnilistId}.jpg");
                if (File.Exists(cand))
                {
                    capaLocal = cand;
                }
            }

            var entry = item with
            {
                IsTracked = idsSeguidos.Contains(item.AnilistId),
                CoverLocalPath = capaLocal,
            };
            _itens[entry.AnilistId] = entry;
            resultado.Add(entry);
        }
        return resultado;
    }

    private int LimparCapasEColetarJsons(List<string> caminhosJson)
    {
        if (string.IsNullOrEmpty(_capasDir) || !Directory.Exists(_capasDir))
        {
            return 0;
        }
        var removidas = 0;
        foreach (var arq in Directory.EnumerateFiles(_capasDir))
        {
            var nomeLow = Path.GetFileName(arq).ToLowerInvariant();
            if (ExtensoesCapa.Any(ext => nomeLow.EndsWith(ext, StringComparison.Ordinal)))
            {
                if (TentarRemover(arq))
                {
                    removidas++;
                }
            }
            else if (nomeLow.StartsWith("temporada_cache", StringComparison.Ordinal)
                && (nomeLow.EndsWith(".json", StringComparison.Ordinal) || nomeLow.EndsWith(".json.tmp", StringComparison.Ordinal)))
            {
                caminhosJson.Add(arq);
            }
        }
        return removidas;
    }

    private static int RemoverArquivosJson(IEnumerable<string> caminhos)
    {
        var removidos = 0;
        var vistos = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach (var caminho in caminhos)
        {
            if (string.IsNullOrEmpty(caminho))
            {
                continue;
            }
            var abs = Path.GetFullPath(caminho);
            if (!vistos.Add(abs))
            {
                continue;
            }
            if (TentarRemover(abs))
            {
                removidos++;
            }
        }
        return removidos;
    }

    private static void GravarJson(string caminho, IReadOnlyList<SeasonCatalogEntry> itens)
    {
        try
        {
            var pasta = Path.GetDirectoryName(Path.GetFullPath(caminho));
            if (!string.IsNullOrEmpty(pasta))
            {
                Directory.CreateDirectory(pasta);
            }
            var tmp = $"{caminho}.tmp";
            File.WriteAllText(tmp, JsonSerializer.Serialize(itens));
            File.Move(tmp, caminho, overwrite: true);
        }
        catch
        {
            // Escrita best-effort no cache de temporada.
        }
    }

    private static bool TentarRemover(string caminho)
    {
        try
        {
            if (!File.Exists(caminho))
            {
                return false;
            }
            File.Delete(caminho);
            return true;
        }
        catch
        {
            return false;
        }
    }
}
