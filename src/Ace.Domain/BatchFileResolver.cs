using System.Globalization;
using System.Text.RegularExpressions;

namespace Ace.Domain;

/// <summary>Resolvedor determinístico e puro de arquivos individuais dentro de pacotes Batch.</summary>
public static class BatchFileResolver
{
    public static readonly IReadOnlySet<string> ExtensoesVideoSuportadas =
        new HashSet<string>(StringComparer.OrdinalIgnoreCase) { ".mkv", ".mp4", ".avi", ".m4v" };

    private static readonly Regex RePastaExtra = new(
        @"^(?:extras?|specials?|bonus|nc|oped|op|ed|menus?|previews?|trailers?|scans?|fonts?|subs?|samples?|ovas?)$",
        RegexOptions.IgnoreCase | RegexOptions.Compiled | RegexOptions.CultureInvariant);

    private static readonly Regex ReArquivoExtra = new(
        @"(?:^|[\s\-_\.\[\(])(?:ncop\d*|nced\d*|clean\s*op\d*|clean\s*ed\d*|creditless(?:\s*(?:op|ed)\d*)?|op\d+|ed\d+|pv\d*|cm\d*|trailers?\d*|menus?\d*|sample|ova\d*|oad\d*)(?:v\d+)?(?=[\s\-_\.\]\)]|\.[a-z0-9]{2,4}$|$)|(?:[-_\[\(]\s*(?:op|ed)\s*(?:[\]\)]|[-_.\s]|\.[a-z0-9]{2,4}$))",
        RegexOptions.IgnoreCase | RegexOptions.Compiled | RegexOptions.CultureInvariant);

    private static readonly Regex ReSeDireto = new(
        @"\bS0?(\d{1,2})\s*E0*(\d+(?:\.\d+)?)(?:v\d+)?\b",
        RegexOptions.IgnoreCase | RegexOptions.Compiled | RegexOptions.CultureInvariant);

    private static readonly Regex ReNxn = new(
        @"\b0?(\d{1,2})x0*(\d+(?:\.\d+)?)(?:v\d+)?\b",
        RegexOptions.IgnoreCase | RegexOptions.Compiled | RegexOptions.CultureInvariant);

    private static readonly Regex ReEpPrefixo = new(
        @"(?:^|[\s\-_\.\[\(])(?:ep(?:isode)?|e)\s*0*(\d+(?:\.\d+)?)(?:v\d+)?(?=[\s\-_\.\]\)]|$)",
        RegexOptions.IgnoreCase | RegexOptions.Compiled | RegexOptions.CultureInvariant);

    private static readonly Regex ReInicioNumerico = new(
        @"^0*(\d{1,4}(?:\.\d+)?)(?:v\d+)?(?=\s*[-_.\[\(]|$)",
        RegexOptions.Compiled | RegexOptions.CultureInvariant);

    private static readonly HashSet<double> NumerosResolucao = [360.0, 480.0, 576.0, 720.0, 1080.0, 1440.0, 2160.0];

    /// <summary>Verifica se o caminho possui extensão de contêiner de vídeo suportada.</summary>
    public static bool EhArquivoVideo(string? caminho)
    {
        if (string.IsNullOrWhiteSpace(caminho))
        {
            return false;
        }
        return ExtensoesVideoSuportadas.Contains(Path.GetExtension(caminho));
    }

    /// <summary>Identifica aberturas, encerramentos, trailers, menus, OVAs e pastas de extras.</summary>
    public static bool EhArquivoExtra(string? relativePath)
    {
        var normalizado = (relativePath ?? string.Empty).Replace('\\', '/').Trim('/');
        if (string.IsNullOrEmpty(normalizado))
        {
            return true;
        }

        var partes = normalizado.Split('/', StringSplitOptions.RemoveEmptyEntries);
        if (partes.Length == 0)
        {
            return true;
        }

        for (var i = 0; i < partes.Length - 1; i++)
        {
            if (RePastaExtra.IsMatch(partes[i].Trim()))
            {
                return true;
            }
        }
        return ReArquivoExtra.IsMatch(partes[^1]);
    }

    /// <summary>Extrai o número da temporada do arquivo ou da subpasta (ignorando pastas multi-season).</summary>
    public static int? ExtrairTemporadaArquivo(string? relativePath)
    {
        var normalizado = (relativePath ?? string.Empty).Replace('\\', '/').Trim('/');
        var partes = normalizado.Split('/', StringSplitOptions.RemoveEmptyEntries);
        if (partes.Length == 0)
        {
            return null;
        }

        var nomeBase = Path.GetFileNameWithoutExtension(partes[^1]);
        var mSe = ReSeDireto.Match(nomeBase);
        if (mSe.Success)
        {
            return int.Parse(mSe.Groups[1].Value, CultureInfo.InvariantCulture);
        }

        var mNxn = ReNxn.Match(nomeBase);
        if (mNxn.Success)
        {
            return int.Parse(mNxn.Groups[1].Value, CultureInfo.InvariantCulture);
        }

        for (var i = partes.Length - 1; i >= 0; i--)
        {
            var segmento = partes[i];
            var temps = ReleaseSanitizacao.ExtrairTemporadasRelease(segmento);
            if (temps.Count == 1)
            {
                return temps[0];
            }
            if (temps.Count > 1)
            {
                continue;
            }
            var (numObra, _) = ReleaseSanitizacao.ExtrairTemporadaDeTituloObra(Path.GetFileNameWithoutExtension(segmento));
            if (numObra.HasValue)
            {
                return numObra.Value;
            }
        }
        return null;
    }

    /// <summary>Extrai o número do episódio a partir do nome do arquivo individual.</summary>
    public static double? ExtrairEpisodioDeArquivo(string? relativePath)
    {
        var normalizado = (relativePath ?? string.Empty).Replace('\\', '/');
        var nomeArq = Path.GetFileName(normalizado);
        var semExt = Path.GetFileNameWithoutExtension(nomeArq);
        if (string.IsNullOrEmpty(semExt))
        {
            return null;
        }

        var mSe = ReSeDireto.Match(semExt);
        if (mSe.Success)
        {
            return double.Parse(mSe.Groups[2].Value, CultureInfo.InvariantCulture);
        }

        var mNxn = ReNxn.Match(semExt);
        if (mNxn.Success)
        {
            return double.Parse(mNxn.Groups[2].Value, CultureInfo.InvariantCulture);
        }

        var epParser = ReleaseParser.ExtrairNumeroEpisodio(nomeArq);
        if (epParser.HasValue)
        {
            return epParser.Value;
        }

        var mEp = ReEpPrefixo.Match(semExt);
        if (mEp.Success && double.TryParse(mEp.Groups[1].Value, NumberStyles.Float, CultureInfo.InvariantCulture, out var valEp))
        {
            if (!NumerosResolucao.Contains(valEp))
            {
                return valEp;
            }
        }

        var mIni = ReInicioNumerico.Match(semExt.Trim());
        if (mIni.Success && double.TryParse(mIni.Groups[1].Value, NumberStyles.Float, CultureInfo.InvariantCulture, out var valIni))
        {
            if (!NumerosResolucao.Contains(valIni) && valIni is < 1960.0 or > 2039.0)
            {
                return valIni;
            }
        }

        return null;
    }

    /// <summary>Resolve a entrada exata do episódio; retorna null se não identificado em batch >= 2 vídeos.</summary>
    public static TorrentFileEntry? ResolverArquivoEpisodio(
        IReadOnlyList<TorrentFileEntry> arquivos,
        double episodeNumber,
        int? seasonNumber = null,
        RecapPolicy recapPolicy = RecapPolicy.Ignorar)
    {
        var alvoEhRecap = Math.Abs((episodeNumber % 1.0) - 0.5) < 1e-9;
        if (alvoEhRecap && recapPolicy == RecapPolicy.Ignorar)
        {
            return null;
        }

        var videosValidos = arquivos
            .Where(f =>
            {
                var refPath = string.IsNullOrEmpty(f.RelativePath) ? f.FullPath : f.RelativePath;
                return EhArquivoVideo(refPath) && !EhArquivoExtra(refPath);
            })
            .ToList();

        if (videosValidos.Count == 0)
        {
            return null;
        }

        var exato = EncontrarCandidatoExato(videosValidos, episodeNumber, seasonNumber, recapPolicy, alvoEhRecap);
        if (exato is not null)
        {
            return exato;
        }

        return videosValidos.Count >= 2
            ? null
            : ValidarVideoUnico(videosValidos[0], episodeNumber, seasonNumber, recapPolicy, alvoEhRecap);
    }

    /// <summary>Retorna mapa {episodeNumber: TorrentFileEntry} de todos os episódios válidos no pacote.</summary>
    public static Dictionary<double, TorrentFileEntry> MapearEpisodiosDoBatch(
        IReadOnlyList<TorrentFileEntry> arquivos,
        int? seasonNumber = null,
        RecapPolicy recapPolicy = RecapPolicy.Ignorar)
    {
        var mapa = new Dictionary<double, TorrentFileEntry>();
        foreach (var entry in arquivos)
        {
            var caminhoRef = string.IsNullOrEmpty(entry.RelativePath) ? entry.FullPath : entry.RelativePath;
            if (!EhArquivoVideo(caminhoRef) || EhArquivoExtra(caminhoRef))
            {
                continue;
            }

            var epNum = ExtrairEpisodioDeArquivo(caminhoRef);
            if (!epNum.HasValue)
            {
                continue;
            }

            if (recapPolicy == RecapPolicy.Ignorar && DeveIgnorarRecap(caminhoRef, epNum, alvoEhRecap: false, recapPolicy))
            {
                continue;
            }

            var tempNum = ExtrairTemporadaArquivo(caminhoRef);
            if (seasonNumber.HasValue && tempNum.HasValue && tempNum.Value != seasonNumber.Value)
            {
                continue;
            }

            if (!mapa.TryGetValue(epNum.Value, out var atual) || entry.SizeBytes > atual.SizeBytes)
            {
                mapa[epNum.Value] = entry;
            }
        }
        return mapa;
    }

    private static TorrentFileEntry? EncontrarCandidatoExato(
        List<TorrentFileEntry> videosValidos,
        double episodeNumber,
        int? seasonNumber,
        RecapPolicy recapPolicy,
        bool alvoEhRecap)
    {
        TorrentFileEntry? melhor = null;
        var melhorBonus = -1;
        var melhorSize = -1L;

        foreach (var entry in videosValidos)
        {
            var caminhoRef = string.IsNullOrEmpty(entry.RelativePath) ? entry.FullPath : entry.RelativePath;
            var epNum = ExtrairEpisodioDeArquivo(caminhoRef);
            var tempNum = ExtrairTemporadaArquivo(caminhoRef);

            if (DeveIgnorarRecap(caminhoRef, epNum, alvoEhRecap, recapPolicy))
            {
                continue;
            }
            if (seasonNumber.HasValue && tempNum.HasValue && tempNum.Value != seasonNumber.Value)
            {
                continue;
            }
            if (epNum.HasValue && Math.Abs(epNum.Value - episodeNumber) < 0.001)
            {
                var bonusTemp = seasonNumber.HasValue && tempNum == seasonNumber.Value ? 1 : 0;
                if (bonusTemp > melhorBonus || (bonusTemp == melhorBonus && entry.SizeBytes > melhorSize))
                {
                    melhor = entry;
                    melhorBonus = bonusTemp;
                    melhorSize = entry.SizeBytes;
                }
            }
        }
        return melhor;
    }

    private static TorrentFileEntry? ValidarVideoUnico(
        TorrentFileEntry unico,
        double episodeNumber,
        int? seasonNumber,
        RecapPolicy recapPolicy,
        bool alvoEhRecap)
    {
        var caminhoUnico = string.IsNullOrEmpty(unico.RelativePath) ? unico.FullPath : unico.RelativePath;
        var tempUnico = ExtrairTemporadaArquivo(caminhoUnico);
        if (seasonNumber.HasValue && tempUnico.HasValue && tempUnico.Value != seasonNumber.Value)
        {
            return null;
        }

        var epUnico = ExtrairEpisodioDeArquivo(caminhoUnico);
        if (epUnico.HasValue && Math.Abs(epUnico.Value - episodeNumber) >= 0.001)
        {
            return null;
        }

        if (!alvoEhRecap && recapPolicy == RecapPolicy.Ignorar
            && ReleaseParser.IsRecap(Path.GetFileName(caminhoUnico), epUnico))
        {
            return null;
        }
        return unico;
    }

    private static bool DeveIgnorarRecap(
        string caminhoRef,
        double? epNum,
        bool alvoEhRecap,
        RecapPolicy recapPolicy)
    {
        if (alvoEhRecap || recapPolicy != RecapPolicy.Ignorar)
        {
            return false;
        }
        var ehMeio = epNum.HasValue && Math.Abs((epNum.Value % 1.0) - 0.5) < 1e-9;
        return ehMeio || ReleaseParser.IsRecap(Path.GetFileName(caminhoRef.Replace('\\', '/')), epNum);
    }
}
