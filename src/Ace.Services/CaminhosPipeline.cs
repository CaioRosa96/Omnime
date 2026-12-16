using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using Ace.Ports;

namespace Ace.Services;

/// <summary>Utilitários puros de caminhos, sanitização de pastas e segurança da Biblioteca.</summary>
public static class CaminhosPipeline
{
    public const string NomePastaTempDownloads = "_temp_downloads";
    public const int LimiteNomePastaWindows = 80;

    private static readonly HashSet<string> NomesReservadosWindows = new(StringComparer.OrdinalIgnoreCase)
    {
        "CON", "PRN", "AUX", "NUL",
        "COM1", "COM2", "COM3", "COM4", "COM5", "COM6", "COM7", "COM8", "COM9",
        "LPT1", "LPT2", "LPT3", "LPT4", "LPT5", "LPT6", "LPT7", "LPT8", "LPT9",
    };

    private static readonly Regex ReCaracteresInvalidos = new(@"[<>:""/\\|?*]+", RegexOptions.Compiled);
    private static readonly Regex ReEspacos = new(@"\s+", RegexOptions.Compiled);
    private static readonly Regex ReSufixoErradaIdioma = new(
        @"(?:_(?:PT-BR|PT_BR|PT|EN|ES|JA|FR|DE|IT|RU|KO|ZH-CN))?_legenda_errada(?:_\d+)?(?=_[A-Z]{2}(?:-[A-Z]{2})?$)",
        RegexOptions.IgnoreCase | RegexOptions.Compiled);

    private static readonly Regex ReSufixoErradaSimples = new(
        @"_legenda_errada(?:_\d+)?",
        RegexOptions.IgnoreCase | RegexOptions.Compiled);

    public static bool EstaDentroDe(string? caminho, string? diretorioBase)
    {
        if (string.IsNullOrWhiteSpace(caminho) || string.IsNullOrWhiteSpace(diretorioBase))
        {
            return false;
        }
        try
        {
            var cAbs = NormalizarCaminhoComparacao(caminho);
            var dAbs = NormalizarCaminhoComparacao(diretorioBase).TrimEnd(Path.DirectorySeparatorChar);
            return string.Equals(cAbs, dAbs, StringComparison.OrdinalIgnoreCase)
                || cAbs.StartsWith(dAbs + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase);
        }
        catch
        {
            return false;
        }
    }

    public static (bool PodeModificar, string? MotivoBloqueio) PodeModificarArquivoBiblioteca(
        string? processedPath,
        string? rawPath,
        string libraryDir,
        string? tempDownloadsDir = null)
    {
        if (string.IsNullOrWhiteSpace(processedPath))
        {
            return (true, null);
        }
        var procAbs = NormalizarCaminhoComparacao(processedPath);
        var rawAbs = string.IsNullOrWhiteSpace(rawPath) ? null : NormalizarCaminhoComparacao(rawPath);
        if (rawAbs is not null && string.Equals(procAbs, rawAbs, StringComparison.OrdinalIgnoreCase))
        {
            return (false, "arquivo aponta para o torrent em seed.");
        }
        if (EstaEmPastaTempDownloads(procAbs, libraryDir, tempDownloadsDir))
        {
            return (false, "arquivo dentro da pasta temporária de downloads.");
        }
        if (!EstaDentroDe(procAbs, libraryDir))
        {
            return (false, "arquivo fora da pasta da Biblioteca.");
        }
        return (true, null);
    }

    public static string SanitizarNomePasta(string? titulo, int maxLen = LimiteNomePastaWindows)
    {
        var limpo = ReCaracteresInvalidos.Replace(titulo ?? "Anime", " ");
        limpo = ReEspacos.Replace(limpo, " ").Trim(' ', '.');
        if (string.IsNullOrEmpty(limpo))
        {
            limpo = "Anime";
        }
        if (NomesReservadosWindows.Contains(limpo))
        {
            limpo = $"{limpo}_anime";
        }
        return TruncarNomePastaDeterministico(limpo, Math.Max(16, maxLen));
    }

    public static string ObterPastaTempDownloadsLegada(string libraryDir, string? tituloAnime = null)
    {
        var baseDir = Path.Combine(Path.GetFullPath(libraryDir), NomePastaTempDownloads);
        return string.IsNullOrWhiteSpace(tituloAnime)
            ? baseDir
            : Path.Combine(baseDir, SanitizarNomePasta(tituloAnime));
    }

    public static string ObterPastaTempDownloads(
        string libraryDir,
        string? tituloAnime = null,
        string? tempDownloadsDir = null)
    {
        string baseDir;
        var custom = (tempDownloadsDir ?? string.Empty).Trim();
        if (!string.IsNullOrEmpty(custom))
        {
            baseDir = Path.GetFullPath(custom);
        }
        else
        {
            var libAbs = Path.GetFullPath(libraryDir).TrimEnd(Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar);
            var pai = Path.GetDirectoryName(libAbs);
            var nome = Path.GetFileName(libAbs);
            baseDir = !string.IsNullOrEmpty(pai) && !string.IsNullOrEmpty(nome)
                ? Path.Combine(pai, $"{nome}{NomePastaTempDownloads}")
                : Path.Combine(libAbs, NomePastaTempDownloads);
        }

        return string.IsNullOrWhiteSpace(tituloAnime)
            ? baseDir
            : Path.Combine(baseDir, SanitizarNomePasta(tituloAnime));
    }

    public static IReadOnlyList<string> ListarRaizesTempDownloads(
        string libraryDir,
        string? tempDownloadsDir = null)
    {
        var candidatos = new[]
        {
            ObterPastaTempDownloads(libraryDir, tempDownloadsDir: tempDownloadsDir),
            ObterPastaTempDownloadsLegada(libraryDir),
        };
        var vistos = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var resultado = new List<string>();
        foreach (var cam in candidatos)
        {
            var abs = Path.GetFullPath(cam);
            if (vistos.Add(abs))
            {
                resultado.Add(abs);
            }
        }
        return resultado;
    }

    public static bool EstaEmPastaTempDownloads(
        string? caminho,
        string libraryDir,
        string? tempDownloadsDir = null)
    {
        if (string.IsNullOrWhiteSpace(caminho))
        {
            return false;
        }
        return ListarRaizesTempDownloads(libraryDir, tempDownloadsDir)
            .Any(raiz => EstaDentroDe(caminho, raiz));
    }

    public static string GerarCaminhoLegendaErrada(string caminhoAtual, IFileSystemPort fs)
    {
        var pasta = Path.GetDirectoryName(caminhoAtual) ?? string.Empty;
        var baseNome = Path.GetFileNameWithoutExtension(caminhoAtual);
        var ext = Path.GetExtension(caminhoAtual);
        var candidato = Path.Combine(pasta, $"{baseNome}_legenda_errada{ext}");
        var indice = 1;
        while (fs.ArquivoExiste(candidato) || fs.DiretorioExiste(candidato))
        {
            candidato = Path.Combine(pasta, $"{baseNome}_legenda_errada_{indice}{ext}");
            indice++;
        }
        return candidato;
    }

    public static string LimparNomePosRetraducao(string caminhoSaida)
    {
        var pasta = Path.GetDirectoryName(caminhoSaida) ?? string.Empty;
        var nome = Path.GetFileNameWithoutExtension(caminhoSaida);
        var ext = Path.GetExtension(caminhoSaida);
        var limpo = ReSufixoErradaIdioma.Replace(nome, string.Empty);
        if (limpo == nome)
        {
            limpo = ReSufixoErradaSimples.Replace(nome, string.Empty);
        }
        return Path.Combine(pasta, $"{limpo}{ext}");
    }

    private static string NormalizarCaminhoComparacao(string caminho) =>
        Path.GetFullPath(caminho).TrimEnd(Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar);

    private static string TruncarNomePastaDeterministico(string limpo, int maxLen)
    {
        if (limpo.Length <= maxLen)
        {
            return limpo;
        }
        var hashBytes = SHA256.HashData(Encoding.UTF8.GetBytes(limpo.ToLowerInvariant()));
        var sufixo = $"_{Convert.ToHexStringLower(hashBytes)[..6]}";
        var orcamento = Math.Max(1, maxLen - sufixo.Length);
        var bruto = limpo[..orcamento];
        var ultimoEspaco = bruto.LastIndexOf(' ');
        if (ultimoEspaco >= orcamento / 2)
        {
            bruto = bruto[..ultimoEspaco];
        }
        var prefixo = bruto.TrimEnd(' ', '.', ',', '-', '_');
        if (string.IsNullOrEmpty(prefixo))
        {
            prefixo = limpo[..orcamento].TrimEnd(' ', '.');
        }
        return string.IsNullOrEmpty(prefixo) ? $"Anime{sufixo}" : $"{prefixo}{sufixo}";
    }
}
