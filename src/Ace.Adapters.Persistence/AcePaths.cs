namespace Ace.Adapters.Persistence;

/// <summary>Resolução pura de diretórios e caminhos padrão com fallback legado para Omnime.</summary>
public static class AcePaths
{
    public const string NomeArquivoPreferencias = "preferencias.json";

    /// <summary>Retorna o diretório raiz de execução (pasta do executável ou raiz do workspace).</summary>
    public static string ObterDiretorioExecucao()
    {
        var baseDir = AppContext.BaseDirectory.TrimEnd(Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar);
        var cwd = Directory.GetCurrentDirectory();
        if (File.Exists(Path.Combine(cwd, "ACE.sln"))
            || File.Exists(Path.Combine(cwd, "ace.db"))
            || File.Exists(Path.Combine(cwd, "omnime.db")))
        {
            return cwd;
        }
        return baseDir;
    }

    public static string ObterDiretorioProjeto() => ObterDiretorioExecucao();

    public static string ObterCaminhoPreferencias(string? diretorio = null) =>
        Path.Combine(diretorio ?? ObterDiretorioExecucao(), NomeArquivoPreferencias);

    /// <summary>Resolve o diretório da Biblioteca a partir de ACE_LIBRARY_DIR (fallback OMNIME_LIBRARY_DIR) ou pasta padrão.</summary>
    public static string ObterLibraryDirPadrao(
        string? diretorioBase = null,
        IReadOnlyDictionary<string, string>? env = null)
    {
        var raiz = diretorioBase ?? ObterDiretorioProjeto();
        var padrao = Path.Combine(raiz, "Biblioteca");
        var valor = LerChave(env, "ACE_LIBRARY_DIR") ?? LerChave(env, "OMNIME_LIBRARY_DIR");
        return Path.GetFullPath(string.IsNullOrWhiteSpace(valor) ? padrao : valor);
    }

    /// <summary>Resolve o caminho do banco SQLite WAL com fallback automático para omnime.db legado.</summary>
    public static string ObterDbPathPadrao(
        string? diretorioBase = null,
        IReadOnlyDictionary<string, string>? env = null)
    {
        var raiz = diretorioBase ?? ObterDiretorioProjeto();
        var dbEnv = LerChave(env, "ACE_DB_PATH") ?? LerChave(env, "OMNIME_DB_PATH");
        if (!string.IsNullOrWhiteSpace(dbEnv))
        {
            return Path.IsPathRooted(dbEnv)
                ? dbEnv
                : Path.GetFullPath(Path.Combine(raiz, dbEnv));
        }

        var caminhoAce = Path.GetFullPath(Path.Combine(raiz, "ace.db"));
        var caminhoLegado = Path.GetFullPath(Path.Combine(raiz, "omnime.db"));
        if (!File.Exists(caminhoAce) && File.Exists(caminhoLegado))
        {
            return caminhoLegado;
        }
        return caminhoAce;
    }

    public static string ObterCapasDirPadrao(string? diretorioBase = null)
    {
        var raiz = diretorioBase ?? ObterDiretorioProjeto();
        return Path.Combine(raiz, "cache_capas");
    }

    /// <summary>Resolve o diretório de gravação de logs (ACE_LOG_DIR ou fallback OMNIME_LOG_DIR).</summary>
    public static string ObterLogDirPadrao(
        string? diretorioBase = null,
        IReadOnlyDictionary<string, string>? env = null)
    {
        var raiz = diretorioBase ?? ObterDiretorioProjeto();
        var envDir = LerChave(env, "ACE_LOG_DIR") ?? LerChave(env, "OMNIME_LOG_DIR");
        return Path.GetFullPath(string.IsNullOrWhiteSpace(envDir) ? Path.Combine(raiz, "logs") : envDir);
    }

    /// <summary>Resolve o diretório isolado do perfil qBittorrent gerenciado pelo ACE.</summary>
    public static string ObterQBittorrentProfileDirPadrao(
        string? diretorioBase = null,
        IReadOnlyDictionary<string, string>? env = null)
    {
        var raiz = diretorioBase ?? ObterDiretorioProjeto();
        var envDir = (LerChave(env, "QBITTORRENT_PROFILE_DIR") ?? string.Empty).Trim();
        return Path.GetFullPath(string.IsNullOrWhiteSpace(envDir) ? Path.Combine(raiz, "qbittorrent_profile") : envDir);
    }

    private static string? LerChave(IReadOnlyDictionary<string, string>? env, string chave)
    {
        if (env is not null)
        {
            return env.TryGetValue(chave, out var valor) && !string.IsNullOrWhiteSpace(valor) ? valor : null;
        }
        var procVal = Environment.GetEnvironmentVariable(chave);
        return string.IsNullOrWhiteSpace(procVal) ? null : procVal;
    }
}
