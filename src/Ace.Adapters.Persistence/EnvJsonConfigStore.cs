using System.Collections;
using System.Text.Json;
using System.Text.Json.Nodes;
using Ace.Domain;
using Ace.Ports;

namespace Ace.Adapters.Persistence;

/// <summary>Armazenamento desacoplado de .env e preferencias.json com fallback tolerante para chaves OMNIME_*.</summary>
public sealed class EnvJsonConfigStore : IConfigStorePort
{
    private static readonly HashSet<string> TemasValidos = new(StringComparer.Ordinal)
    {
        "slate",
        "clean",
        "high_contrast",
        "dos",
        "escuro",
        "claro",
        "alto_contraste",
        "ms_dos",
    };

    private static readonly HashSet<string> ChavesPermitidasPreferencias = new(StringComparer.OrdinalIgnoreCase)
    {
        "ACE_LIBRARY_DIR",
        "ACE_TEMP_DOWNLOADS_DIR",
        "TRADUTOR_EXE_PATH",
        "TRADUTOR_PYTHON_PATH",
        "MPCHC_EXE_PATH",
        "QBITTORRENT_URL",
        "QBITTORRENT_USERNAME",
        "QBITTORRENT_CATEGORY",
        "QBITTORRENT_MODO",
        "QBITTORRENT_EXE_PATH",
        "QBITTORRENT_PROFILE_DIR",
        "QBITTORRENT_ENCERRAR_AO_SAIR",
        "ACE_AUTO_DELETE_WATCHED",
        "ACE_DEV_MODE",
        "ACE_TRANSLATE_SYNOPSES",
        "ACE_ONBOARDING_DISPENSADO",
        "ACE_VERIFICAR_ATUALIZACOES",
        "ACE_ATUALIZACAO_IGNORADA",
        "ACE_SHORTCUTS_JSON",
        "ACE_WATCHLIST_RECOLHIDOS",
        "ACE_TEMA",
        "tema",
        "OMNIME_LIBRARY_DIR",
        "OMNIME_TEMP_DOWNLOADS_DIR",
        "OMNIME_AUTO_DELETE_WATCHED",
        "OMNIME_DEV_MODE",
        "OMNIME_TRANSLATE_SYNOPSES",
        "OMNIME_ONBOARDING_DISPENSADO",
        "OMNIME_VERIFICAR_ATUALIZACOES",
        "OMNIME_ATUALIZACAO_IGNORADA",
        "OMNIME_SHORTCUTS_JSON",
        "OMNIME_WATCHLIST_RECOLHIDOS",
        "OMNIME_TEMA",
    };

    private static readonly HashSet<string> ChavesSensiveisProibidas = new(StringComparer.OrdinalIgnoreCase)
    {
        "QBITTORRENT_PASSWORD",
        "ANIMESCHEDULE_API_KEY",
    };

    private static readonly JsonSerializerOptions JsonPrettyOptions = new()
    {
        WriteIndented = true,
    };

    private readonly string _dirExecucao;
    private readonly string _dirProjeto;
    private readonly IReadOnlyDictionary<string, string>? _processEnvOverride;
    private readonly Dictionary<string, string> _overrides = new(StringComparer.Ordinal);
    private readonly Lock _sync = new();

    public EnvJsonConfigStore(
        string? diretorioExecucao = null,
        string? diretorioProjeto = null,
        IReadOnlyDictionary<string, string>? processEnvOverride = null)
    {
        var baseDir = diretorioExecucao ?? AcePaths.ObterDiretorioExecucao();
        _dirExecucao = baseDir;
        _dirProjeto = diretorioProjeto ?? baseDir;
        _processEnvOverride = processEnvOverride;
    }

    public string ObterDiretorioProjeto() => _dirProjeto;

    public string ObterDiretorioExecucao() => _dirExecucao;

    public void Resetar()
    {
        lock (_sync)
        {
            _overrides.Clear();
        }
    }

    public static Dictionary<string, string> LerArquivoEnv(string diretorioBase)
    {
        var dados = new Dictionary<string, string>(StringComparer.Ordinal);
        var caminhoEnv = Path.Combine(diretorioBase, ".env");
        if (!File.Exists(caminhoEnv))
        {
            return dados;
        }

        try
        {
            foreach (var linha in File.ReadLines(caminhoEnv))
            {
                var limpa = linha.Trim();
                if (string.IsNullOrEmpty(limpa) || limpa.StartsWith('#') || !limpa.Contains('='))
                {
                    continue;
                }
                var idx = limpa.IndexOf('=');
                var chave = limpa[..idx].Trim();
                var valor = limpa[(idx + 1)..].Trim().Trim('"', '\'');
                if (!string.IsNullOrEmpty(chave) && !dados.ContainsKey(chave))
                {
                    dados[chave] = valor;
                }
            }
        }
        catch
        {
            // Leitura tolerante a falhas de I/O em .env opcional.
        }
        return dados;
    }

    private Dictionary<string, string> MontarMapaEfetivo()
    {
        var mapa = new Dictionary<string, string>(StringComparer.Ordinal);

        foreach (var kv in LerArquivoEnv(_dirProjeto))
        {
            mapa[kv.Key] = kv.Value;
        }

        foreach (var kv in CarregarPreferenciasComoMapa(_dirProjeto))
        {
            mapa[kv.Key] = kv.Value;
        }

        if (_processEnvOverride is not null)
        {
            foreach (var kv in _processEnvOverride)
            {
                mapa[kv.Key] = kv.Value;
            }
        }
        else
        {
            foreach (DictionaryEntry entry in Environment.GetEnvironmentVariables())
            {
                if (entry.Key is string key && entry.Value is string val)
                {
                    mapa[key] = val;
                }
            }
        }

        lock (_sync)
        {
            foreach (var kv in _overrides)
            {
                mapa[kv.Key] = kv.Value;
            }
        }

        // Fallback legado tolerante: mapeia chaves OMNIME_* para ACE_* quando ACE_* estiver ausente.
        foreach (var kv in mapa.ToArray())
        {
            if (kv.Key.StartsWith("OMNIME_", StringComparison.Ordinal) && !string.IsNullOrEmpty(kv.Value))
            {
                var chaveAce = $"ACE_{kv.Key["OMNIME_".Length..]}";
                if (!mapa.TryGetValue(chaveAce, out var atual) || string.IsNullOrEmpty(atual))
                {
                    mapa[chaveAce] = kv.Value;
                }
            }
        }

        return mapa;
    }

    public string ObterDbPath() => AcePaths.ObterDbPathPadrao(_dirProjeto, MontarMapaEfetivo());

    public string ObterCapasDir()
    {
        var pasta = AcePaths.ObterCapasDirPadrao(_dirProjeto);
        Directory.CreateDirectory(pasta);
        return pasta;
    }

    public string ObterLogDir() => AcePaths.ObterLogDirPadrao(_dirProjeto, MontarMapaEfetivo());

    public ConfiguracaoSistema Carregar()
    {
        var mapa = MontarMapaEfetivo();
        var qbProfileDir = AcePaths.ObterQBittorrentProfileDirPadrao(_dirProjeto, mapa);
        var qbModo = ResolverQbModo(mapa, qbProfileDir);
        var urlPadrao = qbModo == ModoQBittorrent.Gerenciado ? "http://127.0.0.1:18080" : "http://127.0.0.1:8080";
        var userPadrao = qbModo == ModoQBittorrent.Gerenciado ? "ace" : "admin";

        return new ConfiguracaoSistema
        {
            LibraryDir = AcePaths.ObterLibraryDirPadrao(_dirProjeto, mapa),
            DbPath = AcePaths.ObterDbPathPadrao(_dirProjeto, mapa),
            LogDir = AcePaths.ObterLogDirPadrao(_dirProjeto, mapa),
            CapasDir = ObterCapasDir(),
            TradutorExePath = ObterValor(mapa, "TRADUTOR_EXE_PATH"),
            TradutorPythonPath = NullSeVazio(ObterValor(mapa, "TRADUTOR_PYTHON_PATH")),
            MpchcExePath = ObterValor(mapa, "MPCHC_EXE_PATH"),
            QbUrl = NullSeVazio(ObterValor(mapa, "QBITTORRENT_URL")) ?? urlPadrao,
            QbUsername = NullSeVazio(ObterValor(mapa, "QBITTORRENT_USERNAME")) ?? userPadrao,
            QbPassword = ObterValorPreservandoEspacos(mapa, "QBITTORRENT_PASSWORD"),
            QbCategory = NullSeVazio(ObterValor(mapa, "QBITTORRENT_CATEGORY")) ?? "ace",
            AnilistApiUrl = NullSeVazio(ObterValor(mapa, "ANILIST_API_URL")) ?? "https://graphql.anilist.co",
            NyaaRssUrl = NullSeVazio(ObterValor(mapa, "NYAA_RSS_URL")) ?? "https://nyaa.si/?page=rss&c=1_2&f=0",
            AnimeFireUrl = NullSeVazio(ObterValor(mapa, "ANIMEFIRE_URL")) ?? "https://www.animefire.plus",
            LegendasBrUrl = NullSeVazio(ObterValor(mapa, "LEGENDASBR_URL")) ?? "https://legendasbr.com",
            AnimescheduleApiKey = NullSeVazio(ObterValor(mapa, "ANIMESCHEDULE_API_KEY")),
            AutoDeleteWatchedVideo = ParseBool(ObterValor(mapa, "ACE_AUTO_DELETE_WATCHED", "false")),
            DevMode = ParseBool(ObterValor(mapa, "ACE_DEV_MODE", "false")),
            TempDownloadsDir = ObterValor(mapa, "ACE_TEMP_DOWNLOADS_DIR"),
            AutoTranslateSynopses = ParseBool(ObterValor(mapa, "ACE_TRANSLATE_SYNOPSES", "true")),
            Shortcuts = DesserializarAtalhos(ObterValor(mapa, "ACE_SHORTCUTS_JSON")),
            QbModo = qbModo,
            QbExePath = ObterValor(mapa, "QBITTORRENT_EXE_PATH"),
            QbProfileDir = qbProfileDir,
            QbEncerrarAoSair = ParseBool(ObterValor(mapa, "QBITTORRENT_ENCERRAR_AO_SAIR", "true")),
            OnboardingDispensado = ParseBool(ObterValor(mapa, "ACE_ONBOARDING_DISPENSADO", "false")),
            VerificarAtualizacoesAuto = ParseBool(ObterValor(mapa, "ACE_VERIFICAR_ATUALIZACOES", "true")),
            VersaoAtualizacaoIgnorada = ObterValor(mapa, "ACE_ATUALIZACAO_IGNORADA"),
            Tema = NullSeVazio(ObterValor(mapa, "ACE_TEMA")) ?? NullSeVazio(ObterValor(mapa, "tema")) ?? "slate",
        };
    }

    public void Salvar(string caminhoEnv, ConfiguracaoSistema config)
    {
        var atualizacoes = SerializarAtualizacoes(config);
        var atalhosJson = JsonSerializer.Serialize(config.Shortcuts);

        lock (_sync)
        {
            foreach (var kv in atualizacoes)
            {
                _overrides[kv.Key] = kv.Value;
            }
            _overrides["ACE_SHORTCUTS_JSON"] = atalhosJson;
        }

        var linhasExistentes = File.Exists(caminhoEnv) ? File.ReadAllLines(caminhoEnv) : [];
        var chavesGravadas = new HashSet<string>(StringComparer.Ordinal);
        var novasLinhas = new List<string>();

        foreach (var linha in linhasExistentes)
        {
            var bruta = linha.Trim();
            if (!string.IsNullOrEmpty(bruta) && !bruta.StartsWith('#') && linha.Contains('='))
            {
                var chave = linha[..linha.IndexOf('=')].Trim();
                if (atualizacoes.TryGetValue(chave, out var novoVal))
                {
                    novasLinhas.Add($"{chave}={FormatarValorEnv(novoVal)}");
                    chavesGravadas.Add(chave);
                    continue;
                }
            }
            novasLinhas.Add(linha);
        }

        foreach (var kv in atualizacoes)
        {
            if (!chavesGravadas.Contains(kv.Key))
            {
                novasLinhas.Add($"{kv.Key}={FormatarValorEnv(kv.Value)}");
            }
        }

        var caminhoAbs = Path.GetFullPath(caminhoEnv);
        var pastaPai = Path.GetDirectoryName(caminhoAbs);
        if (!string.IsNullOrEmpty(pastaPai))
        {
            Directory.CreateDirectory(pastaPai);
        }
        File.WriteAllText(caminhoAbs, string.Join('\n', novasLinhas) + '\n');

        var prefs = new Dictionary<string, string>(atualizacoes, StringComparer.Ordinal)
        {
            ["ACE_SHORTCUTS_JSON"] = atalhosJson,
        };
        SalvarPreferenciasMesclando(AcePaths.ObterCaminhoPreferencias(pastaPai ?? _dirProjeto), prefs);
    }

    public IReadOnlySet<int> ObterAnimesRecolhidos()
    {
        var mapa = MontarMapaEfetivo();
        var bruto = ObterValor(mapa, "ACE_WATCHLIST_RECOLHIDOS");
        if (string.IsNullOrWhiteSpace(bruto))
        {
            return new HashSet<int>();
        }
        try
        {
            var lista = JsonSerializer.Deserialize<List<int>>(bruto);
            return lista is null ? new HashSet<int>() : [.. lista];
        }
        catch
        {
            return new HashSet<int>();
        }
    }

    public void SalvarAnimesRecolhidos(IEnumerable<int> ids)
    {
        var ordenados = ids.Distinct().Order().ToArray();
        var payload = JsonSerializer.Serialize(ordenados);
        lock (_sync)
        {
            _overrides["ACE_WATCHLIST_RECOLHIDOS"] = payload;
        }
        SalvarPreferenciasMesclando(
            AcePaths.ObterCaminhoPreferencias(_dirProjeto),
            new Dictionary<string, string>(StringComparer.Ordinal)
            {
                ["ACE_WATCHLIST_RECOLHIDOS"] = payload,
            });
    }

    public void SalvarTema(string tema)
    {
        if (!TemasValidos.Contains(tema))
        {
            return;
        }
        lock (_sync)
        {
            _overrides["ACE_TEMA"] = tema;
        }
        SalvarPreferenciasMesclando(
            AcePaths.ObterCaminhoPreferencias(_dirProjeto),
            new Dictionary<string, string>(StringComparer.Ordinal)
            {
                ["ACE_TEMA"] = tema,
            });
    }

    private static Dictionary<string, string> CarregarPreferenciasComoMapa(string diretorio)
    {
        var resultado = new Dictionary<string, string>(StringComparer.Ordinal);
        var caminho = AcePaths.ObterCaminhoPreferencias(diretorio);
        if (!File.Exists(caminho))
        {
            return resultado;
        }

        try
        {
            using var doc = JsonDocument.Parse(File.ReadAllText(caminho));
            if (doc.RootElement.ValueKind != JsonValueKind.Object)
            {
                return resultado;
            }
            foreach (var prop in doc.RootElement.EnumerateObject())
            {
                if (ChavesSensiveisProibidas.Contains(prop.Name))
                {
                    continue;
                }
                resultado[prop.Name] = prop.Value.ValueKind switch
                {
                    JsonValueKind.String => prop.Value.GetString() ?? string.Empty,
                    JsonValueKind.True => "true",
                    JsonValueKind.False => "false",
                    JsonValueKind.Null => string.Empty,
                    _ => prop.Value.GetRawText(),
                };
            }
        }
        catch
        {
            // Ignora JSON inválido para manter inicialização resiliente.
        }
        return resultado;
    }

    private static void SalvarPreferenciasMesclando(string caminho, IReadOnlyDictionary<string, string> atualizacoes)
    {
        var pasta = Path.GetDirectoryName(Path.GetFullPath(caminho));
        if (!string.IsNullOrEmpty(pasta))
        {
            Directory.CreateDirectory(pasta);
        }

        JsonObject raiz;
        if (File.Exists(caminho))
        {
            try
            {
                raiz = JsonNode.Parse(File.ReadAllText(caminho)) as JsonObject ?? [];
            }
            catch
            {
                raiz = [];
            }
        }
        else
        {
            raiz = [];
        }

        foreach (var kv in atualizacoes)
        {
            if (EhChavePermitidaPreferencias(kv.Key))
            {
                raiz[kv.Key] = kv.Value;
            }
        }
        foreach (var proibida in ChavesSensiveisProibidas)
        {
            raiz.Remove(proibida);
        }

        var tmp = $"{caminho}.tmp";
        File.WriteAllText(tmp, raiz.ToJsonString(JsonPrettyOptions));
        File.Move(tmp, caminho, overwrite: true);
    }

    private static Dictionary<string, string> SerializarAtualizacoes(ConfiguracaoSistema config) => new(StringComparer.Ordinal)
    {
        ["ACE_LIBRARY_DIR"] = config.LibraryDir.Trim(),
        ["ACE_TEMP_DOWNLOADS_DIR"] = config.TempDownloadsDir.Trim(),
        ["TRADUTOR_EXE_PATH"] = config.TradutorExePath.Trim(),
        ["TRADUTOR_PYTHON_PATH"] = (config.TradutorPythonPath ?? string.Empty).Trim(),
        ["MPCHC_EXE_PATH"] = config.MpchcExePath.Trim(),
        ["QBITTORRENT_URL"] = config.QbUrl.Trim(),
        ["QBITTORRENT_USERNAME"] = config.QbUsername.Trim(),
        ["QBITTORRENT_PASSWORD"] = config.QbPassword,
        ["QBITTORRENT_CATEGORY"] = config.QbCategory.Trim(),
        ["QBITTORRENT_MODO"] = config.QbModo.ToWire(),
        ["ANIMESCHEDULE_API_KEY"] = (config.AnimescheduleApiKey ?? string.Empty).Trim(),
        ["QBITTORRENT_EXE_PATH"] = config.QbExePath.Trim(),
        ["QBITTORRENT_PROFILE_DIR"] = config.QbProfileDir.Trim(),
        ["QBITTORRENT_ENCERRAR_AO_SAIR"] = config.QbEncerrarAoSair ? "true" : "false",
        ["ACE_AUTO_DELETE_WATCHED"] = config.AutoDeleteWatchedVideo ? "true" : "false",
        ["ACE_DEV_MODE"] = config.DevMode ? "true" : "false",
        ["ACE_TRANSLATE_SYNOPSES"] = config.AutoTranslateSynopses ? "true" : "false",
        ["ACE_ONBOARDING_DISPENSADO"] = config.OnboardingDispensado ? "true" : "false",
        ["ACE_VERIFICAR_ATUALIZACOES"] = config.VerificarAtualizacoesAuto ? "true" : "false",
        ["ACE_ATUALIZACAO_IGNORADA"] = config.VersaoAtualizacaoIgnorada.Trim(),
        ["ACE_TEMA"] = config.Tema.Trim(),
    };

    private static ModoQBittorrent ResolverQbModo(IReadOnlyDictionary<string, string> mapa, string profileDir)
    {
        var modoExplicito = ObterValor(mapa, "QBITTORRENT_MODO").ToLowerInvariant();
        if (modoExplicito is "gerenciado" or "avancado")
        {
            return EnumWireExtensions.ParseModoQBittorrent(modoExplicito);
        }

        var temCfgManual = !string.IsNullOrWhiteSpace(ObterValor(mapa, "QBITTORRENT_URL"))
            || !string.IsNullOrWhiteSpace(ObterValor(mapa, "QBITTORRENT_PASSWORD"));
        var iniPath = Path.Combine(profileDir, "qBittorrent", "config", "qBittorrent.ini");
        if (temCfgManual && !File.Exists(iniPath))
        {
            return ModoQBittorrent.Avancado;
        }
        return ModoQBittorrent.Gerenciado;
    }

    private static IReadOnlyDictionary<string, string> DesserializarAtalhos(string bruto)
    {
        if (string.IsNullOrWhiteSpace(bruto))
        {
            return new Dictionary<string, string>();
        }
        try
        {
            return JsonSerializer.Deserialize<Dictionary<string, string>>(bruto)
                ?? new Dictionary<string, string>();
        }
        catch
        {
            return new Dictionary<string, string>();
        }
    }

    private static bool EhChavePermitidaPreferencias(string chave) =>
        !ChavesSensiveisProibidas.Contains(chave) && ChavesPermitidasPreferencias.Contains(chave);

    private static string FormatarValorEnv(string valor)
    {
        if (string.IsNullOrEmpty(valor))
        {
            return string.Empty;
        }
        return valor != valor.Trim() ? $"\"{valor}\"" : valor;
    }

    private static string ObterValor(IReadOnlyDictionary<string, string> mapa, string chave, string padrao = "") =>
        mapa.TryGetValue(chave, out var valor) ? valor.Trim() : padrao;

    private static string ObterValorPreservandoEspacos(IReadOnlyDictionary<string, string> mapa, string chave, string padrao = "") =>
        mapa.TryGetValue(chave, out var valor) ? valor : padrao;

    private static string? NullSeVazio(string valor) => string.IsNullOrWhiteSpace(valor) ? null : valor;

    private static bool ParseBool(string valor) =>
        valor.Trim().ToLowerInvariant() is "1" or "true" or "sim" or "yes";
}
