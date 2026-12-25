using System.Globalization;

namespace Ace.Domain;

/// <summary>Formatadores, constantes e funções puras de cálculo do domínio do ACE.</summary>
public static class Formatadores
{
    public const double LimiarAssistidoRatio = 0.85;
    public const int CarenciaPosExibicaoMinutos = 30;

    public static readonly IReadOnlyList<string> DiasSemanaAbrev =
        ["Seg", "Ter", "Qua", "Qui", "Sex", "Sab", "Dom"];

    public static readonly IReadOnlyList<string> EstacoesAno =
        ["Winter", "Spring", "Summer", "Fall"];

    /// <summary>Calcula a razão de progresso de reprodução no intervalo fechado [0.0, 1.0].</summary>
    public static double CalcularPlaybackRatio(long positionMs, long durationMs)
    {
        if (durationMs <= 0)
        {
            return 0.0;
        }
        var ratio = (double)positionMs / durationMs;
        return Math.Clamp(ratio, 0.0, 1.0);
    }

    /// <summary>Verifica se a reprodução atual atingiu ou superou o limiar de conclusão.</summary>
    public static bool AtingiuLimiarAssistido(
        long positionMs,
        long durationMs,
        double limiar = LimiarAssistidoRatio)
    {
        if (durationMs <= 0)
        {
            return false;
        }
        return CalcularPlaybackRatio(positionMs, durationMs) >= limiar;
    }

    /// <summary>Gera o identificador canônico de episódio no padrão {anilistId}:ep{num}.</summary>
    public static string GerarEpisodeId(int anilistId, double episodeNumber)
    {
        if (double.IsFinite(episodeNumber) && Math.Abs(episodeNumber - Math.Truncate(episodeNumber)) < 1e-9)
        {
            var inteiro = (int)Math.Truncate(episodeNumber);
            return $"{anilistId}:ep{inteiro.ToString("00", CultureInfo.InvariantCulture)}";
        }
        return $"{anilistId}:ep{episodeNumber.ToString("G", CultureInfo.InvariantCulture)}";
    }

    /// <summary>Formata uma quantidade de bytes em unidade legível (B, KB, MB, GB, TB).</summary>
    public static string FormatarTamanhoBytes(long numBytes)
    {
        string[] unidades = ["B", "KB", "MB", "GB", "TB"];
        double valor = Math.Max(0, numBytes);
        foreach (var unidade in unidades)
        {
            if (valor < 1024.0 || unidade == "TB")
            {
                return unidade == "B"
                    ? $"{(long)valor} B"
                    : string.Create(CultureInfo.InvariantCulture, $"{valor:F2} {unidade}");
            }
            valor /= 1024.0;
        }
        return string.Create(CultureInfo.InvariantCulture, $"{(long)valor} B");
    }

    /// <summary>Converte string ISO-8601 em DateTimeOffset em UTC.</summary>
    public static DateTimeOffset? ParseIsoUtc(string? isoStr)
    {
        if (string.IsNullOrWhiteSpace(isoStr))
        {
            return null;
        }
        if (DateTimeOffset.TryParse(
            isoStr.Trim(),
            CultureInfo.InvariantCulture,
            DateTimeStyles.AssumeUniversal | DateTimeStyles.AdjustToUniversal,
            out var dto))
        {
            return dto.ToUniversalTime();
        }
        return null;
    }

    /// <summary>Indica se o horário oficial do episódio acrescido da carência pós-exibição já passou.</summary>
    public static bool EpisodioLiberadoParaBusca(
        string? airingAtUtc,
        DateTimeOffset? agoraUtc = null,
        int carenciaMinutos = CarenciaPosExibicaoMinutos)
    {
        var dtEp = ParseIsoUtc(airingAtUtc);
        if (dtEp is null)
        {
            return true;
        }
        var referencia = (agoraUtc ?? DateTimeOffset.UtcNow).ToUniversalTime();
        var liberacao = dtEp.Value.AddMinutes(Math.Max(0, carenciaMinutos));
        return liberacao <= referencia;
    }

    /// <summary>Indica se o horário oficial acrescido da carência já passou a partir de um DateTimeOffset.</summary>
    public static bool EpisodioLiberadoParaBusca(
        DateTimeOffset airingAtUtc,
        DateTimeOffset? agoraUtc = null,
        int carenciaMinutos = CarenciaPosExibicaoMinutos)
    {
        var referencia = (agoraUtc ?? DateTimeOffset.UtcNow).ToUniversalTime();
        var liberacao = airingAtUtc.ToUniversalTime().AddMinutes(Math.Max(0, carenciaMinutos));
        return liberacao <= referencia;
    }

    /// <summary>Retorna a estação (Winter/Spring/Summer/Fall) e o ano da data de referência.</summary>
    public static (string Estacao, int Ano) ObterEstacaoEAnoAtuais(
        DateTimeOffset? referencia = null,
        bool uppercase = false)
    {
        var dt = (referencia ?? DateTimeOffset.UtcNow).ToUniversalTime();
        var estacao = EstacoesAno[(dt.Month - 1) / 3];
        return (uppercase ? estacao.ToUpperInvariant() : estacao, dt.Year);
    }
}
