using System.Globalization;
using System.Text.RegularExpressions;

namespace Ace.Domain;

/// <summary>Padrões e funções puras de sanitização técnica, batches, temporadas e idiomas de releases.</summary>
public static partial class ReleaseSanitizacao
{
    private static readonly Dictionary<string, int> MapaRomanos = new(StringComparer.OrdinalIgnoreCase)
    {
        ["ii"] = 2,
        ["iii"] = 3,
        ["iv"] = 4,
        ["v"] = 5,
        ["vi"] = 6,
        ["vii"] = 7,
        ["viii"] = 8,
        ["ix"] = 9,
        ["x"] = 10,
    };

    private static readonly Regex ReGrupoInicial = new(@"^\[([a-zA-Z0-9_\-\.\s]+)\]", RegexOptions.Compiled);
    private static readonly Regex ReCrcColchetes = new(@"\[[0-9A-Fa-f]{8}\]", RegexOptions.Compiled);

    private static readonly Regex ReAudioCanais = new(
        @"(?i)\b(?:ddp|dd\+?|eac3|e-ac-3|ac3|aac|flac|opus|lpcm|pcm|dts(?:-hd)?|truehd|mp3)[-\s._]*\d+(?:\.\d+)?(?:\s*ch)?\b",
        RegexOptions.Compiled | RegexOptions.CultureInvariant);

    private static readonly Regex ReCanaisSoltos = new(
        @"(?i)\b(?:2\.0|2\.1|5\.1|7\.1)(?:\s*ch)?\b|\b\d+(?:\.\d+)?\s*ch(?:annels?)?\b",
        RegexOptions.Compiled | RegexOptions.CultureInvariant);

    private static readonly Regex ReVideoCodecs = new(
        @"(?i)\b(?:h\.?264|h\.?265|x264|x265|hevc|avc|av1|vp9|mpeg-?[24]|vc-?1)\b",
        RegexOptions.Compiled | RegexOptions.CultureInvariant);

    private static readonly Regex ReBitsCor = new(
        @"(?i)\b(?:8|10|12)[-\s]*bits?\b",
        RegexOptions.Compiled | RegexOptions.CultureInvariant);

    private static readonly Regex ReResolucoesFps = new(
        @"(?i)\b(?:\d{3,4}x\d{3,4}|2160p|1440p|1080[pi]|720p|576p|480p|360p|4k|\d+(?:\.\d+)?\s*fps)\b",
        RegexOptions.Compiled | RegexOptions.CultureInvariant);

    private static readonly Regex ReAnos = new(
        @"(?i)(?:\(\s*(?:19[6-9]\d|20[0-3]\d)\s*\)|\[\s*(?:19[6-9]\d|20[0-3]\d)\s*\]|\b(?:19[6-9]\d|20[0-3]\d)\b)",
        RegexOptions.Compiled | RegexOptions.CultureInvariant);

    private static readonly Regex ReMultiTemporada = new(
        @"(?i)\b(?:S0?(\d{1,2})\s*(?:[-~]|to)\s*S?0?(\d{1,2})(?!\d)|Seasons?\s*0?(\d{1,2})\s*(?:[-~]|to)\s*0?(\d{1,2}))\b",
        RegexOptions.Compiled | RegexOptions.CultureInvariant);

    private static readonly Regex ReBatchSeRange = new(
        @"(?i)\bS0?(\d{1,2})\s*E0*(\d+(?:\.\d+)?)\s*(?:[-~]|to)\s*(?:S0?\d{1,2}\s*)?E?0*(\d+(?:\.\d+)?)(?:v\d+)?\b",
        RegexOptions.Compiled | RegexOptions.CultureInvariant);

    private static readonly Regex ReBatchEpRange = new(
        @"(?i)(?:[-_\s\(\[]|^)(?:ep(?:isode)?s?\s*)?0*(\d{1,4}(?:\.\d+)?)\s*(?:[-~]|to)\s*0*(\d{1,4}(?:\.\d+)?)(?:v\d+)?(?=[\s\)\]\._-]|$)",
        RegexOptions.Compiled | RegexOptions.CultureInvariant);

    private static readonly Regex ReBatchPalavra = new(
        @"(?i)(?:\[\s*batch\s*\]|\(\s*batch\s*\)|\b(?:batch|complete|completa|full\s+season|temporada\s+completa)\b)",
        RegexOptions.Compiled | RegexOptions.CultureInvariant);

    private static readonly Regex ReTemporadaExplicita = new(
        @"(?i)(?:\bS0?(\d{1,2})(?:E\d|\b)|\bSeason\s*0?(\d{1,2})\b|\b(\d{1,2})(?:st|nd|rd|th)\s+Season\b|\bTemporada\s*0?(\d{1,2})\b)",
        RegexOptions.Compiled | RegexOptions.CultureInvariant);

    private static readonly Regex ReTemporadaSemEp = new(
        @"(?i)(?:\bS0?(\d{1,2})\b(?!\s*E\d)|\bSeason\s*0?(\d{1,2})\b|\b(\d{1,2})(?:st|nd|rd|th)\s+Season\b)",
        RegexOptions.Compiled | RegexOptions.CultureInvariant);

    private static readonly Regex ReSufixoRomano = new(
        @"(?i)\b(ii|iii|iv|v|vi|vii|viii|ix|x)(?=\s*(?:$|:|-|\(|\[))",
        RegexOptions.Compiled | RegexOptions.CultureInvariant);

    public static readonly Regex RePtSub = new(
        @"(?i)(?:\b(?:pt[-_\s]?br|por[-_\s]?br|portugu[eê]s|legendado|leg[-_\s]?pt|sub[-_\s]?pt)\b|\[pt(?:[-_]br)?\]|\(pt(?:[-_]br)?\))",
        RegexOptions.Compiled | RegexOptions.CultureInvariant);

    public static readonly Regex ReMultiSub = new(
        @"(?i)\b(?:multi[-\s_]*subs?|msubs?|multiple\s+subtitles?)\b",
        RegexOptions.Compiled | RegexOptions.CultureInvariant);

    public static readonly Regex ReDualAudio = new(
        @"(?i)\b(?:dual[-\s_]*audio|multi[-\s_]*audio|dual)\b",
        RegexOptions.Compiled | RegexOptions.CultureInvariant);

    public static readonly Regex ReDubladoPt = new(
        @"(?i)(?:\b(?:dublado|dub)\b.*\b(?:pt[-_\s]?br|portugu[eê]s)\b|\b(?:pt[-_\s]?br|portugu[eê]s)\b.*\b(?:dublado|dub)\b|\[\s*(?:dublado|dub)\s*(?:pt[-_\s]?br)?\s*\]|\(\s*(?:dublado|dub)\s*(?:pt[-_\s]?br)?\s*\))",
        RegexOptions.Compiled | RegexOptions.CultureInvariant);

    /// <summary>Grupos de fansub PT-BR que publicam dublados (ordem de importância na Nyaa).</summary>
    public static readonly IReadOnlyList<string> GruposDublagemPt =
        ["SoulBR", "LegendasBR", "AniDub", "JudasBR", "AnimePlanetBR"];

    /// <summary>Detecta dublagem PT-BR: marca [Dublado]/PT-BR Dub ou grupo de dublagem conhecido.</summary>
    public static bool EhDubladoPt(string rawTitle)
    {
        if (string.IsNullOrWhiteSpace(rawTitle))
        {
            return false;
        }
        if (ReDubladoPt.IsMatch(rawTitle))
        {
            return true;
        }
        var grupo = ExtrairGrupoInicial(rawTitle);
        return grupo is not null && GruposDublagemPt.Contains(grupo, StringComparer.OrdinalIgnoreCase);
    }

    public static readonly Regex ReEnglishDub = new(
        @"(?i)(?:\b(?:english\s+dub|eng\s+dub|en\s+dub|dubbed)\b|\[\s*(?:english\s+)?dub\s*\]|\(\s*(?:english\s+)?dub\s*\))",
        RegexOptions.Compiled | RegexOptions.CultureInvariant);

    public static readonly Regex ReEnglishSub = new(
        @"(?i)(?:\b(?:english[-\s_]*subs?|eng[-\s_]*subs?|en[-\s_]*subs?)\b|\[\s*eng(?:lish)?\s*subs?\s*\])",
        RegexOptions.Compiled | RegexOptions.CultureInvariant);

    private static readonly Regex ReCaudaTags = new(
        @"(?i)\b(?:web-?dl|webrip|bluray|bdrip|crunchyroll|cr|bilibili|b-global|amzn|nf|hidive|dual[-\s_]*audio|multi[-\s_]*subs?|english[-\s_]*subs?|english\s+dub|complete|completa|batch)\b.*$",
        RegexOptions.Compiled | RegexOptions.CultureInvariant);

    private static readonly Regex ReColchetesOuParenteses = new(@"\[.*?\]|\(.*?\)", RegexOptions.Compiled);
    private static readonly Regex ReSeasonEpTag = new(@"(?i)\bS\d+\s*E\d+(?:\.\d+)?(?:v\d+)?\b", RegexOptions.Compiled);
    private static readonly Regex ReCaudaEpisodio = new(@"(?:[-_\s]+)\d+(?:\.\d+)?(?:v\d+)?.*$", RegexOptions.Compiled);
    private static readonly Regex ReEspacosMultiplos = new(@"\s+", RegexOptions.Compiled);

    public static string? ExtrairGrupoInicial(string rawTitle)
    {
        var match = ReGrupoInicial.Match((rawTitle ?? string.Empty).Trim());
        return match.Success ? match.Groups[1].Value.Trim() : null;
    }

    public static string RemoverGrupoInicial(string texto) =>
        ReGrupoInicial.Replace(texto ?? string.Empty, string.Empty).Trim();

    /// <summary>Retorna a porção principal do título antes do separador de alias '|'.</summary>
    public static string ObterCabecalhoAntesPipe(string? rawTitle)
    {
        if (string.IsNullOrEmpty(rawTitle))
        {
            return string.Empty;
        }
        var idx = rawTitle.IndexOf('|');
        return (idx >= 0 ? rawTitle[..idx] : rawTitle).Trim();
    }

    /// <summary>Remove codecs, canais de áudio (2.0/5.1), resoluções, bits e anos para evitar falsos episódios.</summary>
    public static string RemoverTokensTecnicos(string texto)
    {
        var limpo = ReCrcColchetes.Replace(texto ?? string.Empty, " ");
        limpo = ReAudioCanais.Replace(limpo, " ");
        limpo = ReCanaisSoltos.Replace(limpo, " ");
        limpo = ReVideoCodecs.Replace(limpo, " ");
        limpo = ReBitsCor.Replace(limpo, " ");
        limpo = ReResolucoesFps.Replace(limpo, " ");
        limpo = ReAnos.Replace(limpo, " ");
        return ReEspacosMultiplos.Replace(limpo, " ").Trim();
    }

    /// <summary>Extrai todas as temporadas explicitamente declaradas no release (ex.: S02 -> [2], S01-S02 -> [1, 2]).</summary>
    public static IReadOnlyList<int> ExtrairTemporadasRelease(string? rawTitle)
    {
        var cabecalho = ObterCabecalhoAntesPipe(rawTitle);
        var mMulti = ReMultiTemporada.Match(cabecalho);
        if (mMulti.Success)
        {
            var iniStr = mMulti.Groups[1].Success ? mMulti.Groups[1].Value : mMulti.Groups[3].Value;
            var fimStr = mMulti.Groups[2].Success ? mMulti.Groups[2].Value : mMulti.Groups[4].Value;
            var ini = int.Parse(iniStr, CultureInfo.InvariantCulture);
            var fim = int.Parse(fimStr, CultureInfo.InvariantCulture);
            if (ini >= 1 && ini <= fim && fim <= 30)
            {
                return Enumerable.Range(ini, fim - ini + 1).ToArray();
            }
        }

        var encontradas = new List<int>();
        foreach (Match m in ReTemporadaExplicita.Matches(cabecalho))
        {
            var val = ObterPrimeiroGrupoInt(m);
            if (val.HasValue && !encontradas.Contains(val.Value))
            {
                encontradas.Add(val.Value);
            }
        }
        return encontradas;
    }

    /// <summary>Extrai o número da temporada e o título-base de um nome/alias de obra (suporta Season X e II..X).</summary>
    public static (int? NumeroTemporada, string TituloBase) ExtrairTemporadaDeTituloObra(string? titulo)
    {
        var texto = (titulo ?? string.Empty).Trim();
        if (string.IsNullOrEmpty(texto))
        {
            return (null, string.Empty);
        }

        var mExp = ReTemporadaExplicita.Match(texto);
        if (mExp.Success)
        {
            var num = ObterPrimeiroGrupoInt(mExp);
            var baseStr = ReTemporadaExplicita.Replace(texto, " ").Trim(' ', '-', '_', ':');
            return (num, baseStr);
        }

        var mRom = ReSufixoRomano.Match(texto);
        if (mRom.Success && MapaRomanos.TryGetValue(mRom.Groups[1].Value, out var numRom))
        {
            var baseStr = texto[..mRom.Index].Trim(' ', '-', '_', ':');
            if (!string.IsNullOrEmpty(baseStr))
            {
                return (numRom, baseStr);
            }
        }

        return (null, texto);
    }

    /// <summary>Determina o número da temporada da obra acompanhada a partir do título canônico e aliases.</summary>
    public static int? ExtrairTemporadaObra(string canonicalTitle, IReadOnlyList<string>? aliases = null)
    {
        IEnumerable<string> candidatos = aliases is null ? [canonicalTitle] : new[] { canonicalTitle }.Concat(aliases);
        foreach (var bruto in candidatos)
        {
            var (num, _) = ExtrairTemporadaDeTituloObra(bruto);
            if (num.HasValue)
            {
                return num.Value;
            }
        }
        return null;
    }

    public static (bool HasPtSub, bool HasMultiSub, bool HasDualAudio, bool IsEnglishSubOnly, bool IsEnglishDubOnly)
        ExtrairFlagsIdioma(string rawTitle)
    {
        var temPt = RePtSub.IsMatch(rawTitle);
        var temMulti = ReMultiSub.IsMatch(rawTitle);
        var temDual = ReDualAudio.IsMatch(rawTitle);
        var temEngSub = ReEnglishSub.IsMatch(rawTitle);
        var temEngDub = ReEnglishDub.IsMatch(rawTitle);

        var engSubOnly = temEngSub && !temMulti && !temPt;
        var engDubOnly = temEngDub && !temDual && !temMulti && !temPt;
        return (temPt, temMulti, temDual, engSubOnly, engDubOnly);
    }

    /// <summary>Detecta se o release é um batch e extrai (IsBatch, EpStart, EpEnd, SeasonNumber).</summary>
    public static (bool IsBatch, double? EpStart, double? EpEnd, int? SeasonNumber) ExtrairMetadadosBatch(
        string rawTitle,
        bool possuiEpisodioUnico)
    {
        var cabecalho = ObterCabecalhoAntesPipe(rawTitle);
        var semGrupo = RemoverGrupoInicial(cabecalho);

        var mMulti = ReMultiTemporada.Match(semGrupo);
        if (mMulti.Success)
        {
            var iniS = int.Parse(mMulti.Groups[1].Success ? mMulti.Groups[1].Value : mMulti.Groups[3].Value, CultureInfo.InvariantCulture);
            var fimS = int.Parse(mMulti.Groups[2].Success ? mMulti.Groups[2].Value : mMulti.Groups[4].Value, CultureInfo.InvariantCulture);
            if (fimS > iniS)
            {
                return (true, null, null, null);
            }
        }

        var mSeRange = ReBatchSeRange.Match(semGrupo);
        if (mSeRange.Success)
        {
            var sNum = int.Parse(mSeRange.Groups[1].Value, CultureInfo.InvariantCulture);
            var epIni = double.Parse(mSeRange.Groups[2].Value, CultureInfo.InvariantCulture);
            var epFim = double.Parse(mSeRange.Groups[3].Value, CultureInfo.InvariantCulture);
            if (epFim > epIni)
            {
                return (true, epIni, epFim, sNum);
            }
        }

        var temps = ExtrairTemporadasRelease(rawTitle);
        int? seasonUnica = temps.Count == 1 ? temps[0] : null;

        var semTecnicos = RemoverTokensTecnicos(ReTemporadaSemEp.Replace(semGrupo, " "));
        foreach (Match mRange in ReBatchEpRange.Matches(semTecnicos))
        {
            var epIni = double.Parse(mRange.Groups[1].Value, CultureInfo.InvariantCulture);
            var epFim = double.Parse(mRange.Groups[2].Value, CultureInfo.InvariantCulture);
            if (epIni >= 0 && epIni < epFim && epFim <= 2000 && (epFim - epIni) <= 500)
            {
                return (true, epIni, epFim, seasonUnica);
            }
        }

        if (ReBatchPalavra.IsMatch(cabecalho))
        {
            return (true, null, null, seasonUnica);
        }

        if (!possuiEpisodioUnico && ReTemporadaSemEp.IsMatch(semGrupo))
        {
            return (true, null, null, seasonUnica);
        }

        return (false, null, null, seasonUnica);
    }

    /// <summary>Limpa tags técnicas, intervalos de batch e sufixos deixando apenas o nome base do anime.</summary>
    public static string LimparTituloBatchOuEpisodio(string semGrupo)
    {
        var baseStr = ObterCabecalhoAntesPipe(semGrupo);
        baseStr = ReColchetesOuParenteses.Replace(baseStr, " ");
        baseStr = ReMultiTemporada.Replace(baseStr, " ");
        baseStr = ReBatchSeRange.Replace(baseStr, " ");
        baseStr = ReSeasonEpTag.Replace(baseStr, " ");
        baseStr = ReTemporadaSemEp.Replace(baseStr, " ");
        baseStr = RemoverTokensTecnicos(baseStr);
        baseStr = ReBatchEpRange.Replace(baseStr, " ");
        baseStr = ReCaudaTags.Replace(baseStr, " ");
        baseStr = ReCaudaEpisodio.Replace(baseStr, " ");
        baseStr = baseStr.Replace('_', ' ').Trim(' ', '-', '_', '.');
        return ReEspacosMultiplos.Replace(baseStr, " ").Trim();
    }

    private static int? ObterPrimeiroGrupoInt(Match match)
    {
        for (var i = 1; i < match.Groups.Count; i++)
        {
            if (match.Groups[i].Success && int.TryParse(match.Groups[i].Value, NumberStyles.Integer, CultureInfo.InvariantCulture, out var val))
            {
                return val;
            }
        }
        return null;
    }
}
