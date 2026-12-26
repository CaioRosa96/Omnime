using System.Globalization;
using System.Text.RegularExpressions;

namespace Ace.Domain;

/// <summary>Parser determinístico de nomenclatura de releases de animes (Nyaa / Fansubs).</summary>
public static class ReleaseParser
{
    private static readonly Regex ReResolucao = new(@"(?i)\b(2160p|1080p|720p|480p)\b", RegexOptions.Compiled);
    private static readonly Regex ReCodec = new(@"(?i)\b(x264|x265|h\.?264|h\.?265|hevc|avc)\b", RegexOptions.Compiled);
    private static readonly Regex ReTemporadaEp = new(
        @"(?i)\bS\d+\s*E(\d+(?:\.\d+)?)(?:v\d+)?\b(?!\s*(?:[-~]|to)\s*(?:S\d+\s*)?E?\d)",
        RegexOptions.Compiled);

    private static readonly Regex ReEpisodioSimples = new(
        @"(?:[-_\s]+|^)(\d+(?:\.\d+)?)(?:v\d+)?(?=[\s\(\[_]|\.mkv|\.mp4|$)",
        RegexOptions.Compiled);

    private static readonly Regex ReRecap = new(@"(?i)\b(recap|special|sp)\b|\.5\b", RegexOptions.Compiled);
    private static readonly Regex ReTemporadaIsolada = new(
        @"(?i)(?:\bS0?\d{1,2}\b(?!\s*E\d)|\bSeasons?\s*0?\d{1,2}(?:\s*[-~]\s*0?\d{1,2})?\b|\b\d{1,2}(?:st|nd|rd|th)\s+Season\b)",
        RegexOptions.Compiled);

    private static readonly Regex ReColchetesOuParenteses = new(@"\[.*?\]|\(.*?\)", RegexOptions.Compiled);
    private static readonly Regex RePontuacao = new(@"[^\w\s]", RegexOptions.Compiled);
    private static readonly Regex ReEspacos = new(@"\s+", RegexOptions.Compiled);
    private static readonly Regex ReCodecSep = new(@"[\s._-]+", RegexOptions.Compiled);

    /// <summary>Remove pontuação e espaços múltiplos para comparação resiliente.</summary>
    public static string NormalizarTexto(string? texto)
    {
        var limpo = RePontuacao.Replace((texto ?? string.Empty).ToLowerInvariant(), " ");
        return ReEspacos.Replace(limpo, " ").Trim();
    }

    public static string? ExtrairGrupo(string rawTitle) =>
        ReleaseSanitizacao.ExtrairGrupoInicial(rawTitle);

    public static string? ExtrairResolucao(string rawTitle)
    {
        var match = ReResolucao.Match(rawTitle ?? string.Empty);
        return match.Success ? match.Groups[1].Value.ToLowerInvariant() : null;
    }

    /// <summary>Normaliza H.264/AVC para x264 e H.265/HEVC para x265.</summary>
    public static string? NormalizarCodec(string? codec)
    {
        if (string.IsNullOrWhiteSpace(codec))
        {
            return null;
        }
        var limpo = ReCodecSep.Replace(codec.Trim().ToLowerInvariant(), string.Empty);
        if (string.IsNullOrEmpty(limpo) || limpo == "qualquer")
        {
            return null;
        }
        return limpo switch
        {
            "x264" or "h264" or "avc" => "x264",
            "x265" or "h265" or "hevc" => "x265",
            _ => codec.Trim().ToLowerInvariant(),
        };
    }

    public static string? ExtrairCodec(string rawTitle)
    {
        var match = ReCodec.Match(rawTitle ?? string.Empty);
        return match.Success ? NormalizarCodec(match.Groups[1].Value) : null;
    }

    private static double? ExtrairEpisodioBruto(string rawTitle)
    {
        var cabecalho = ReleaseSanitizacao.ObterCabecalhoAntesPipe(rawTitle);
        var matchSe = ReTemporadaEp.Match(cabecalho);
        if (matchSe.Success && double.TryParse(matchSe.Groups[1].Value, NumberStyles.Float, CultureInfo.InvariantCulture, out var epSe))
        {
            return epSe;
        }

        var semGrupo = ReleaseSanitizacao.RemoverGrupoInicial(cabecalho);
        var semTags = ReColchetesOuParenteses.Replace(semGrupo, " ");
        var semTemp = ReTemporadaIsolada.Replace(semTags, " ");
        var limpo = ReleaseSanitizacao.RemoverTokensTecnicos(semTemp);

        double? ultimo = null;
        foreach (Match match in ReEpisodioSimples.Matches(limpo))
        {
            if (double.TryParse(match.Groups[1].Value, NumberStyles.Float, CultureInfo.InvariantCulture, out var epVal))
            {
                ultimo = epVal;
            }
        }
        return ultimo;
    }

    /// <summary>Extrai o número do episódio individual; retorna null se o título for um Batch ou sem episódio.</summary>
    public static double? ExtrairNumeroEpisodio(string rawTitle)
    {
        var epCand = ExtrairEpisodioBruto(rawTitle);
        var (ehBatch, _, _, _) = ReleaseSanitizacao.ExtrairMetadadosBatch(rawTitle, possuiEpisodioUnico: epCand.HasValue);
        return ehBatch ? null : epCand;
    }

    /// <summary>Remove tags de grupo, resolução, hash, batch e episódio, deixando o nome do anime.</summary>
    public static string ExtrairTituloLimpo(string rawTitle)
    {
        var semGrupo = ReleaseSanitizacao.RemoverGrupoInicial(rawTitle);
        return ReleaseSanitizacao.LimparTituloBatchOuEpisodio(semGrupo);
    }

    public static bool IsRecap(string rawTitle, double? episodeNumber = null)
    {
        if (episodeNumber.HasValue && Math.Abs((episodeNumber.Value % 1.0) - 0.5) < 1e-9)
        {
            return true;
        }
        return ReRecap.IsMatch(ReleaseSanitizacao.ObterCabecalhoAntesPipe(rawTitle));
    }

    /// <summary>Realiza o parse completo de uma string de release do Nyaa (episódio único ou Batch).</summary>
    public static ReleaseCandidate? ParseRelease(
        string rawTitle,
        string magnetUrl = "",
        string torrentHash = "",
        string pubDateUtc = "",
        long sizeBytes = 0,
        FonteRelease fonte = FonteRelease.Nyaa)
    {
        var epBruto = ExtrairEpisodioBruto(rawTitle);
        var (ehBatch, epIni, epFim, seasonNum) = ReleaseSanitizacao.ExtrairMetadadosBatch(
            rawTitle,
            possuiEpisodioUnico: epBruto.HasValue);

        if (!ehBatch && !epBruto.HasValue)
        {
            return null;
        }

        var epNum = ehBatch ? 0.0 : epBruto.GetValueOrDefault();
        var parsedTitle = ExtrairTituloLimpo(rawTitle);
        var group = ExtrairGrupo(rawTitle);
        var resolution = ExtrairResolucao(rawTitle);
        var codec = ExtrairCodec(rawTitle);
        var recap = !ehBatch && IsRecap(rawTitle, epNum);
        var (temPt, temMulti, _, _, engDubOnly) = ReleaseSanitizacao.ExtrairFlagsIdioma(rawTitle);
        var dubladoPt = ReleaseSanitizacao.EhDubladoPt(rawTitle);
        if (dubladoPt)
        {
            engDubOnly = false;
        }

        return new ReleaseCandidate(
            RawTitle: rawTitle,
            ParsedTitle: parsedTitle,
            EpisodeNumber: epNum,
            IsRecap: recap,
            Group: group,
            Resolution: resolution,
            Codec: codec,
            MagnetUrl: magnetUrl,
            TorrentHash: torrentHash,
            PubDateUtc: pubDateUtc,
            SizeBytes: sizeBytes,
            IsBatch: ehBatch,
            EpisodeStart: epIni,
            EpisodeEnd: epFim,
            SeasonNumber: seasonNum,
            HasMultiSub: temMulti,
            HasPtSub: temPt || dubladoPt,
            IsEnglishDubOnly: engDubOnly,
            Fonte: fonte,
            IsDubladoPt: dubladoPt);
    }

    /// <summary>Verifica se o título corresponde ao anime/aliases validando estritamente a temporada.</summary>
    public static bool CorrespondeAoAnime(
        string candidateTitle,
        string canonicalTitle,
        IReadOnlyList<string>? aliases = null,
        string rawTitle = "")
    {
        var fonteMarcador = string.IsNullOrEmpty(rawTitle) ? candidateTitle : rawTitle;
        var tempsRel = ReleaseSanitizacao.ExtrairTemporadasRelease(fonteMarcador);
        var tempObra = ReleaseSanitizacao.ExtrairTemporadaObra(canonicalTitle, aliases);

        if (tempsRel.Count > 0)
        {
            var tempEsperada = tempObra ?? 1;
            if (!tempsRel.Contains(tempEsperada))
            {
                return false;
            }
        }

        var textosCand = new[] { NormalizarTexto(candidateTitle), NormalizarTexto(rawTitle) }
            .Where(t => !string.IsNullOrEmpty(t))
            .ToArray();

        var alvos = aliases is null ? new[] { canonicalTitle } : new[] { canonicalTitle }.Concat(aliases);
        foreach (var alvoBruto in alvos)
        {
            var alvo = NormalizarTexto(alvoBruto);
            if (string.IsNullOrEmpty(alvo))
            {
                continue;
            }

            var padraoAlvo = $@"\b{Regex.Escape(alvo)}\b";
            if (textosCand.Any(t => t == alvo || Regex.IsMatch(t, padraoAlvo)))
            {
                return true;
            }

            var (numTemp, baseBruta) = ReleaseSanitizacao.ExtrairTemporadaDeTituloObra(alvoBruto);
            if (numTemp.HasValue && !string.IsNullOrEmpty(baseBruta))
            {
                var baseAlvo = NormalizarTexto(baseBruta);
                if (!string.IsNullOrEmpty(baseAlvo) && tempsRel.Contains(numTemp.Value))
                {
                    var padraoBase = $@"\b{Regex.Escape(baseAlvo)}\b";
                    if (textosCand.Any(t => t == baseAlvo || Regex.IsMatch(t, padraoBase)))
                    {
                        return true;
                    }
                }
            }
        }
        return false;
    }

    /// <summary>Verifica se o candidato satisfaz os critérios técnicos (ou obrigatórios se estrito=false).</summary>
    public static bool AtendePerfil(ReleaseCandidate candidate, SearchProfile profile, bool estrito = true)
    {
        if (candidate.IsRecap && profile.RecapPolicy == RecapPolicy.Ignorar)
        {
            return false;
        }

        if (!string.IsNullOrWhiteSpace(profile.Resolution)
            && !string.Equals(profile.Resolution, "Qualquer", StringComparison.OrdinalIgnoreCase)
            && !string.IsNullOrEmpty(candidate.Resolution)
            && !string.Equals(candidate.Resolution, profile.Resolution, StringComparison.OrdinalIgnoreCase))
        {
            return false;
        }

        if (!estrito)
        {
            return true;
        }

        if (profile.PreferredGroups.Count > 0 && !string.IsNullOrEmpty(candidate.Group)
            && candidate.Fonte is FonteRelease.Nyaa)
        {
            var gruposAlvo = profile.PreferredGroups
                .Where(g => !string.IsNullOrWhiteSpace(g))
                .Select(g => g.ToLowerInvariant())
                .ToHashSet(StringComparer.Ordinal);

            if (gruposAlvo.Count > 0 && !gruposAlvo.Contains(candidate.Group.ToLowerInvariant()))
            {
                return false;
            }
        }

        var alvoCodec = NormalizarCodec(profile.Codec);
        var candCodec = NormalizarCodec(candidate.Codec);
        if (!string.IsNullOrEmpty(alvoCodec) && !string.IsNullOrEmpty(candCodec) && candCodec != alvoCodec)
        {
            return false;
        }

        return true;
    }

    /// <summary>Pontua candidato priorizando PT-BR/Multi-Sub e penalizando English-Sub/English Dub.</summary>
    public static int CalcularPontuacaoPerfil(ReleaseCandidate candidate, SearchProfile profile)
    {
        if (!AtendePerfil(candidate, profile, estrito: false))
        {
            return -1;
        }

        var score = 10;
        if (!string.IsNullOrWhiteSpace(profile.Resolution)
            && !string.Equals(profile.Resolution, "Qualquer", StringComparison.OrdinalIgnoreCase)
            && !string.IsNullOrEmpty(candidate.Resolution)
            && string.Equals(candidate.Resolution, profile.Resolution, StringComparison.OrdinalIgnoreCase))
        {
            score += 20;
        }

        if (profile.PreferredGroups.Count > 0 && !string.IsNullOrEmpty(candidate.Group))
        {
            var gruposAlvo = profile.PreferredGroups
                .Where(g => !string.IsNullOrWhiteSpace(g))
                .Select(g => g.Trim().ToLowerInvariant())
                .ToList();
            var grpLow = candidate.Group.ToLowerInvariant();
            var idx = gruposAlvo.IndexOf(grpLow);
            if (idx >= 0)
            {
                score += Math.Max(50, 100 - idx * 10);
            }
        }

        score += PontuarCodec(candidate, profile);
        score += PontuarIdioma(candidate, profile);
        if (profile.PreferirDublado)
        {
            score += candidate.IsDubladoPt ? 60 : -40;
        }
        return Math.Max(1, score);
    }

    private static int PontuarCodec(ReleaseCandidate candidate, SearchProfile profile)
    {
        var alvoCodec = NormalizarCodec(profile.Codec);
        if (string.IsNullOrEmpty(alvoCodec))
        {
            return 0;
        }
        var candCodec = NormalizarCodec(candidate.Codec);
        if (candCodec == alvoCodec)
        {
            return 30;
        }
        return candCodec is null ? 10 : 0;
    }

    private static int PontuarIdioma(ReleaseCandidate candidate, SearchProfile profile)
    {
        var (temPt, temMulti, temDual, engSubOnly, engDubOnly) = ReleaseSanitizacao.ExtrairFlagsIdioma(candidate.RawTitle);
        temPt = temPt || candidate.HasPtSub;
        temMulti = temMulti || candidate.HasMultiSub;
        engDubOnly = engDubOnly || candidate.IsEnglishDubOnly;
        var alvoPt = (profile.TargetSubtitleLang ?? string.Empty).Trim().StartsWith("pt", StringComparison.OrdinalIgnoreCase);

        var bonus = 0;
        if (candidate.IsDubladoPt && alvoPt)
        {
            bonus += 45;
        }
        else if (temPt && alvoPt)
        {
            bonus += 35;
        }
        else if (temMulti)
        {
            bonus += 25;
        }
        else if (temDual && !engDubOnly)
        {
            bonus += 3;
        }

        if (engSubOnly && alvoPt)
        {
            bonus -= 10;
        }
        if (engDubOnly)
        {
            bonus -= 30;
        }
        return bonus;
    }
}
