using Microsoft.Win32;

namespace Ace.Adapters.System;

/// <summary>Resultado da detecção determinística de uma ferramenta externa sidecar.</summary>
public sealed record ResultadoDeteccao(
    string Caminho,
    string Origem,
    string? PythonPath = null)
{
    public bool Encontrado => Origem != DetectorFerramentas.OrigemAusente && !string.IsNullOrEmpty(Caminho);
}

/// <summary>Localiza executáveis em bin/ local, Registro do Windows, Program Files e PATH.</summary>
public sealed class DetectorFerramentas
{
    public const string OrigemPortatil = "portatil";
    public const string OrigemSistema = "sistema";
    public const string OrigemPersonalizado = "personalizado";
    public const string OrigemAusente = "ausente";

    public const string NomePastaBin = "bin";
    public const string PastaMpchc = "mpc-hc";
    public const string PastaTradutor = "TradutorLegendas";
    public const string PastaQBittorrent = "qbittorrent";
    public const string PastaMkvToolNix = "mkvtoolnix";

    public static readonly string[] ExesMpchc = ["mpc-hc64.exe", "mpc-hc.exe"];
    public static readonly string[] ExesTradutor =
    [
        "tdl-cli.exe",
        "TradutorLegendas26.py",
        "TradutorLegendas.py",
        "TradutorLegendas26.exe",
        "TradutorLegendas.exe",
    ];
    public const string ExeQBittorrent = "qbittorrent.exe";
    public static readonly string[] ExesMkvToolNix = ["mkvmerge.exe"];

    private readonly string _diretorioBase;
    private readonly string[] _pastasExtrasTradutor;
    private readonly Func<string, string?> _envGetter;

    public DetectorFerramentas(
        string diretorioBase,
        IEnumerable<string>? pastasExtrasTradutor = null,
        Func<string, string?>? envGetter = null)
    {
        _diretorioBase = Path.GetFullPath(diretorioBase);
        _pastasExtrasTradutor = pastasExtrasTradutor?
            .Where(p => !string.IsNullOrWhiteSpace(p))
            .Select(p => p.Trim())
            .ToArray() ?? [];
        _envGetter = envGetter ?? Environment.GetEnvironmentVariable;
    }

    public string PastaBin => Path.Combine(_diretorioBase, NomePastaBin);

    public string PastaPortatil(string subpasta) => Path.Combine(PastaBin, subpasta);

    public ResultadoDeteccao DetectarMpchc()
    {
        var locais = ExesMpchc.Select(exe => Path.Combine(PastaPortatil(PastaMpchc), exe)).ToArray();
        return Resolver(locais, ExesMpchc, ["MPC-HC"]);
    }

    public ResultadoDeteccao DetectarTradutor()
    {
        var locais = new List<string>();
        foreach (var nome in ExesTradutor)
        {
            locais.Add(Path.Combine(PastaPortatil(PastaTradutor), nome));
            locais.Add(Path.Combine(_diretorioBase, nome));
        }

        var pai = Path.GetDirectoryName(_diretorioBase);
        var avo = !string.IsNullOrEmpty(pai) ? Path.GetDirectoryName(pai) : null;
        string[] subs = ["TDL", "TradutorLegendas", "TradutorLegendas26"];
        foreach (var sub in subs)
        {
            foreach (var baseDir in new[] { pai, avo })
            {
                if (string.IsNullOrEmpty(baseDir))
                {
                    continue;
                }
                foreach (var nome in ExesTradutor)
                {
                    locais.Add(Path.Combine(baseDir, sub, nome));
                }
                locais.Add(Path.Combine(baseDir, sub, "dist", "TradutorLegendas", "TradutorLegendas.exe"));
            }
        }

        return Resolver(
            locais,
            ExesTradutor,
            ["TDL", "TradutorLegendas", "TradutorLegendas26"],
            ObterPastasExtrasTradutor());
    }

    public ResultadoDeteccao DetectarQBittorrent()
    {
        var locais = new[] { Path.Combine(PastaPortatil(PastaQBittorrent), ExeQBittorrent) };
        return Resolver(locais, [ExeQBittorrent], ["qBittorrent"]);
    }

    public ResultadoDeteccao DetectarMkvToolNix()
    {
        var locais = ExesMkvToolNix.Select(exe => Path.Combine(PastaPortatil(PastaMkvToolNix), exe)).ToArray();
        return Resolver(locais, ExesMkvToolNix, ["MKVToolNix"]);
    }

    private static readonly HashSet<string> NomesTradutorLegadoSemHeadless = new(StringComparer.OrdinalIgnoreCase)
    {
        "TaradutorLegendas.exe",
        "TradutorLegendas_Classico.exe",
        "TaradutorLegendas_Classico.exe",
    };

    /// <summary>Indica se o executável informado corresponde a um build legado sem suporte a --headless.</summary>
    public static bool EhExecutavelTradutorLegadoSemHeadless(string? caminho)
    {
        if (string.IsNullOrWhiteSpace(caminho)) { return false; }
        return NomesTradutorLegadoSemHeadless.Contains(Path.GetFileName(caminho.Trim()));
    }

    /// <summary>Localiza o interpretador python no venv adjacente ao script .py.</summary>
    public static string? ResolverPythonVenv(string? caminhoScript)
    {
        if (string.IsNullOrWhiteSpace(caminhoScript)
            || !caminhoScript.Trim().EndsWith(".py", StringComparison.OrdinalIgnoreCase))
        {
            return null;
        }
        var dirScript = Path.GetDirectoryName(Path.GetFullPath(caminhoScript));
        if (string.IsNullOrEmpty(dirScript))
        {
            return null;
        }
        var paiDir = Path.GetDirectoryName(dirScript);
        var candidatos = new List<string>
        {
            Path.Combine(dirScript, "venv", "Scripts", "python.exe"),
        };
        if (!string.IsNullOrEmpty(paiDir))
        {
            candidatos.Add(Path.Combine(paiDir, "venv", "Scripts", "python.exe"));
        }
        foreach (var c in candidatos)
        {
            if (File.Exists(c))
            {
                return Path.GetFullPath(c);
            }
        }
        return null;
    }

    private string[] ObterPastasExtrasTradutor()
    {
        var brutoEnv = (_envGetter("ACE_EXTRA_TOOL_DIRS") ?? _envGetter("OMNIME_EXTRA_TOOL_DIRS") ?? string.Empty).Trim();
        var extrasEnv = string.IsNullOrEmpty(brutoEnv)
            ? []
            : brutoEnv.Split(Path.PathSeparator, StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries);

        return _pastasExtrasTradutor
            .Concat(extrasEnv)
            .Distinct(StringComparer.OrdinalIgnoreCase)
            .ToArray();
    }

    private ResultadoDeteccao Resolver(
        IReadOnlyList<string> locaisPortateis,
        IReadOnlyList<string> nomesExe,
        IReadOnlyList<string> pastasPrograma,
        IReadOnlyList<string>? pastasConhecidas = null)
    {
        foreach (var local in locaisPortateis)
        {
            if (File.Exists(local))
            {
                return new ResultadoDeteccao(local, OrigemPortatil, ResolverPythonVenv(local));
            }
        }

        var noSistema = BuscarNoSistema(nomesExe, pastasPrograma, pastasConhecidas ?? []);
        if (!string.IsNullOrEmpty(noSistema))
        {
            return new ResultadoDeteccao(noSistema, OrigemSistema, ResolverPythonVenv(noSistema));
        }

        return new ResultadoDeteccao(string.Empty, OrigemAusente);
    }

    private string BuscarNoSistema(
        IReadOnlyList<string> nomesExe,
        IReadOnlyList<string> pastasPrograma,
        IReadOnlyList<string> pastasConhecidas)
    {
        foreach (var nome in nomesExe)
        {
            var registrado = ConsultarAppPaths(nome);
            if (!string.IsNullOrEmpty(registrado))
            {
                return registrado;
            }
        }

        var emConhecidas = BuscarEmPastas(pastasConhecidas, nomesExe);
        if (!string.IsNullOrEmpty(emConhecidas))
        {
            return emConhecidas;
        }

        var pastasExpandidas = ObterRaizesProgramas()
            .SelectMany(raiz => pastasPrograma.Select(pasta => Path.Combine(raiz, pasta)))
            .ToArray();
        var emProgramas = BuscarEmPastas(pastasExpandidas, nomesExe);
        if (!string.IsNullOrEmpty(emProgramas))
        {
            return emProgramas;
        }

        var pathEnv = _envGetter("PATH") ?? string.Empty;
        var pathDirs = pathEnv.Split(Path.PathSeparator, StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries);
        return BuscarEmPastas(pathDirs, nomesExe);
    }

    private IEnumerable<string> ObterRaizesProgramas()
    {
        string[] chaves = ["ProgramFiles", "ProgramFiles(x86)", "ProgramW6432"];
        var raizes = new List<string>();
        foreach (var c in chaves)
        {
            var val = _envGetter(c);
            if (!string.IsNullOrWhiteSpace(val))
            {
                raizes.Add(val);
            }
        }
        var localApp = _envGetter("LOCALAPPDATA");
        if (!string.IsNullOrWhiteSpace(localApp))
        {
            raizes.Add(Path.Combine(localApp, "Programs"));
        }
        return raizes.Distinct(StringComparer.OrdinalIgnoreCase);
    }

    private static string BuscarEmPastas(IReadOnlyList<string> pastas, IReadOnlyList<string> nomesExe)
    {
        foreach (var pasta in pastas)
        {
            if (string.IsNullOrWhiteSpace(pasta) || !Directory.Exists(pasta))
            {
                continue;
            }
            foreach (var nome in nomesExe)
            {
                var candidato = Path.Combine(pasta, nome);
                if (File.Exists(candidato))
                {
                    return Path.GetFullPath(candidato);
                }
            }
        }
        return string.Empty;
    }

    private static string ConsultarAppPaths(string nomeExe)
    {
        if (!OperatingSystem.IsWindows())
        {
            return string.Empty;
        }

        var subchave = $@"Software\Microsoft\Windows\CurrentVersion\App Paths\{nomeExe}";
        foreach (var raiz in new[] { Registry.CurrentUser, Registry.LocalMachine })
        {
            try
            {
                using var chave = raiz.OpenSubKey(subchave);
                var valor = Convert.ToString(chave?.GetValue(null))?.Trim().Trim('"');
                if (!string.IsNullOrEmpty(valor) && File.Exists(valor))
                {
                    return valor;
                }
            }
            catch
            {
                // Ignora chaves inacessíveis no Registro.
            }
        }
        return string.Empty;
    }
}
