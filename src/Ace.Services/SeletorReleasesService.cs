using System.Globalization;
using Ace.Domain;

namespace Ace.Services;

/// <summary>Responsável por ranquear releases candidatos e casar com o perfil de busca.</summary>
public static class SeletorReleasesService
{
    /// <summary>Combina aliases do AniList, banco local e perfil de busca em lista deduplicada.</summary>
    public static IReadOnlyList<string> CombinarAliases(
        TrackedMedia obra,
        IReadOnlyList<string> aliasesBanco,
        SearchProfile profile)
    {
        var vistos = new HashSet<string>(StringComparer.Ordinal);
        var resultado = new List<string>();
        IEnumerable<string?> brutos =
        [
            obra.TitleRomaji,
            obra.TitleEnglish,
            obra.TitleNative,
            .. aliasesBanco,
            .. profile.CustomAliases,
        ];
        foreach (var item in brutos)
        {
            var limpo = (item ?? string.Empty).Trim();
            if (!string.IsNullOrEmpty(limpo) && vistos.Add(limpo))
            {
                resultado.Add(limpo);
            }
        }
        return resultado;
    }

    /// <summary>Gera lista deduplicada de termos ASCII de busca priorizando título canônico e aliases curtos.</summary>
    public static IReadOnlyList<string> GerarTermosBusca(
        string canonicalTitle,
        IReadOnlyList<string> aliases)
    {
        var termos = new List<string>();
        var vistos = new HashSet<string>(StringComparer.OrdinalIgnoreCase);

        void Registrar(string? valor, bool exigirAscii)
        {
            var termo = (valor ?? string.Empty).Trim();
            if (string.IsNullOrEmpty(termo))
            {
                return;
            }
            if (exigirAscii && (!EhAscii(termo) || termo.Length > 80))
            {
                return;
            }
            if (vistos.Add(termo))
            {
                termos.Add(termo);
            }
        }

        var candidatos = new[] { canonicalTitle }.Concat(aliases).ToArray();
        for (var idx = 0; idx < candidatos.Length; idx++)
        {
            var bruto = candidatos[idx];
            Registrar(bruto, exigirAscii: idx > 0);
            var (numTemp, baseStr) = ReleaseSanitizacao.ExtrairTemporadaDeTituloObra(bruto);
            if (numTemp.HasValue && !string.IsNullOrEmpty(baseStr))
            {
                Registrar($"{baseStr} S{numTemp.Value:00}", exigirAscii: true);
            }
        }
        return termos;
    }

    /// <summary>Gera queries direcionadas para um episódio específico.</summary>
    public static IReadOnlyList<string> GerarTermosBuscaEpisodio(
        string canonicalTitle,
        IReadOnlyList<string> aliases,
        double episodeNumber,
        int? seasonNumber = null)
    {
        var epStr = Math.Abs(episodeNumber - Math.Truncate(episodeNumber)) < 1e-9
            ? ((int)Math.Truncate(episodeNumber)).ToString("00", CultureInfo.InvariantCulture)
            : episodeNumber.ToString("G", CultureInfo.InvariantCulture);

        var temp = seasonNumber ?? ReleaseSanitizacao.ExtrairTemporadaObra(canonicalTitle, aliases);
        var termos = new List<string>();
        var vistos = new HashSet<string>(StringComparer.OrdinalIgnoreCase);

        void Add(string candTermo)
        {
            var limpo = candTermo.Trim();
            if (string.IsNullOrEmpty(limpo) || limpo.Length > 90)
            {
                return;
            }
            if (vistos.Add(limpo))
            {
                termos.Add(limpo);
            }
        }

        var candidatos = new[] { canonicalTitle }.Concat(aliases).ToArray();
        for (var idx = 0; idx < candidatos.Length; idx++)
        {
            var txt = (candidatos[idx] ?? string.Empty).Trim();
            if (string.IsNullOrEmpty(txt) || (idx > 0 && !EhAscii(txt)))
            {
                continue;
            }
            var (numLocal, baseStr) = ReleaseSanitizacao.ExtrairTemporadaDeTituloObra(txt);
            var tempEfetiva = numLocal ?? temp;
            if (tempEfetiva is >= 2 && !string.IsNullOrEmpty(baseStr) && EhAscii(baseStr))
            {
                Add($"{baseStr} S{tempEfetiva.Value:00}E{epStr}");
            }
            if (txt.Length <= 65)
            {
                Add($"{txt} {epStr}");
                if (!tempEfetiva.HasValue || tempEfetiva.Value == 1)
                {
                    Add($"{txt} S01E{epStr}");
                }
            }
            if (termos.Count >= 4)
            {
                break;
            }
        }
        return termos;
    }

    /// <summary>Verifica se o candidato atende integralmente à resolução, grupo e codec preferidos.</summary>
    public static bool EhReleaseIdeal(ReleaseCandidate? cand, SearchProfile profile)
    {
        if (cand is null)
        {
            return false;
        }
        var resAlvo = (profile.Resolution ?? string.Empty).Trim().ToLowerInvariant();
        if (!string.IsNullOrEmpty(resAlvo) && resAlvo != "qualquer")
        {
            if (string.IsNullOrWhiteSpace(cand.Resolution)
                || !string.Equals(cand.Resolution.Trim(), resAlvo, StringComparison.OrdinalIgnoreCase))
            {
                return false;
            }
        }
        if (profile.PreferredGroups.Count > 0 && cand.Fonte is FonteRelease.Nyaa)
        {
            var grupos = profile.PreferredGroups
                .Where(g => !string.IsNullOrWhiteSpace(g))
                .Select(g => g.Trim().ToLowerInvariant())
                .ToHashSet(StringComparer.Ordinal);
            if (grupos.Count > 0 && (string.IsNullOrWhiteSpace(cand.Group) || !grupos.Contains(cand.Group.Trim().ToLowerInvariant())))
            {
                return false;
            }
        }
        var alvoCodec = ReleaseParser.NormalizarCodec(profile.Codec);
        if (!string.IsNullOrEmpty(alvoCodec))
        {
            var candCodec = ReleaseParser.NormalizarCodec(cand.Codec);
            if (!string.Equals(candCodec, alvoCodec, StringComparison.Ordinal))
            {
                return false;
            }
        }
        return true;
    }

    /// <summary>Avalia lista de candidatos de episódio único (nunca batches) e retorna o melhor com pontuação.</summary>
    public static (ReleaseCandidate? Melhor, int Score) RanquearMelhorRelease(
        IReadOnlyList<ReleaseCandidate> candidatos,
        string canonicalTitle,
        IReadOnlyList<string> aliases,
        double episodeNumber,
        SearchProfile profile)
    {
        ReleaseCandidate? melhor = null;
        var melhorScore = -1;
        foreach (var cand in candidatos)
        {
            if (cand.IsBatch)
            {
                continue;
            }
            if (Math.Abs(cand.EpisodeNumber - episodeNumber) >= 0.001)
            {
                continue;
            }
            if (!ReleaseParser.CorrespondeAoAnime(cand.ParsedTitle, canonicalTitle, aliases, cand.RawTitle))
            {
                continue;
            }
            var score = ReleaseParser.CalcularPontuacaoPerfil(cand, profile);
            if (score > melhorScore)
            {
                melhor = cand;
                melhorScore = score;
            }
        }
        return (melhor, melhorScore);
    }

    public static ReleaseCandidate? SelecionarMelhorRelease(
        IReadOnlyList<ReleaseCandidate> candidatos,
        string canonicalTitle,
        IReadOnlyList<string> aliases,
        double episodeNumber,
        SearchProfile profile) =>
        RanquearMelhorRelease(candidatos, canonicalTitle, aliases, episodeNumber, profile).Melhor;

    /// <summary>Verifica se um ReleaseCandidate batch cobre o número de episódio desejado.</summary>
    public static bool BatchCobreEpisodio(ReleaseCandidate cand, double episodeNumber)
    {
        if (!cand.IsBatch)
        {
            return false;
        }
        if (cand.EpisodeStart.HasValue && cand.EpisodeEnd.HasValue)
        {
            return (cand.EpisodeStart.Value - 0.001) <= episodeNumber && episodeNumber <= (cand.EpisodeEnd.Value + 0.001);
        }
        return true;
    }

    /// <summary>Avalia candidatos de temporada/faixa completa (Batch) e retorna o melhor com pontuação.</summary>
    public static (ReleaseCandidate? Melhor, int Score) RanquearMelhorBatch(
        IReadOnlyList<ReleaseCandidate> candidatos,
        string canonicalTitle,
        IReadOnlyList<string> aliases,
        SearchProfile profile,
        IReadOnlyList<double>? episodiosDesejados = null)
    {
        ReleaseCandidate? melhor = null;
        var melhorScore = -1;
        var alvos = episodiosDesejados ?? [];
        foreach (var cand in candidatos)
        {
            if (!cand.IsBatch)
            {
                continue;
            }
            if (alvos.Count > 0 && !alvos.Any(ep => BatchCobreEpisodio(cand, ep)))
            {
                continue;
            }
            if (!ReleaseParser.CorrespondeAoAnime(cand.ParsedTitle, canonicalTitle, aliases, cand.RawTitle))
            {
                continue;
            }
            var score = ReleaseParser.CalcularPontuacaoPerfil(cand, profile);
            if (score < 0)
            {
                continue;
            }
            if (alvos.Count > 0 && alvos.All(ep => BatchCobreEpisodio(cand, ep)))
            {
                score += 15;
            }
            if (score > melhorScore)
            {
                melhor = cand;
                melhorScore = score;
            }
        }
        return (melhor, melhorScore);
    }

    public static ReleaseCandidate? SelecionarMelhorBatch(
        IReadOnlyList<ReleaseCandidate> candidatos,
        string canonicalTitle,
        IReadOnlyList<string> aliases,
        SearchProfile profile,
        IReadOnlyList<double>? episodiosDesejados = null) =>
        RanquearMelhorBatch(candidatos, canonicalTitle, aliases, profile, episodiosDesejados).Melhor;

    /// <summary>Mescla listas de releases deduplicando por torrent_hash, magnet_url ou raw_title.</summary>
    public static List<ReleaseCandidate> AcumularCandidatosUnicos(
        IReadOnlyList<ReleaseCandidate> existentes,
        IReadOnlyList<ReleaseCandidate> novos,
        Func<ReleaseCandidate, bool>? filtroOpcional = null)
    {
        var acumulados = new List<ReleaseCandidate>(existentes);
        var vistos = new HashSet<string>(StringComparer.Ordinal);
        foreach (var item in acumulados)
        {
            vistos.Add(ChaveUnica(item));
        }
        foreach (var cand in novos)
        {
            var chave = ChaveUnica(cand);
            if (vistos.Add(chave) && (filtroOpcional is null || filtroOpcional(cand)))
            {
                acumulados.Add(cand);
            }
        }
        return acumulados;
    }

    private static string ChaveUnica(ReleaseCandidate cand) =>
        !string.IsNullOrEmpty(cand.TorrentHash) ? cand.TorrentHash
        : !string.IsNullOrEmpty(cand.MagnetUrl) ? cand.MagnetUrl
        : cand.RawTitle;

    private static bool EhAscii(string texto) => texto.All(ch => ch <= 0x7F);
}
