using Ace.Domain;

namespace Ace.Presentation;

/// <summary>DTO de release candidato exibido no Modal de Seleção Manual.</summary>
public sealed record ReleaseCandidateItemDto(
    ReleaseCandidate Candidato,
    int Score,
    bool Recomendado,
    string BadgesTexto,
    string TamanhoTexto)
{
    public static ReleaseCandidateItemDto Criar(ReleaseCandidate cand, int score, bool recomendado)
    {
        var badges = new List<string>();
        if (recomendado) { badges.Add("RECOMENDADO"); }
        if (cand.IsBatch) { badges.Add("BATCH"); }
        if (cand.HasPtSub) { badges.Add("PT-BR"); }
        else if (cand.HasMultiSub) { badges.Add("MULTI-SUB"); }
        if (cand.IsEnglishDubOnly) { badges.Add("DUB-EN"); }
        if (!string.IsNullOrWhiteSpace(cand.Resolution)) { badges.Add(cand.Resolution); }
        if (!string.IsNullOrWhiteSpace(cand.Codec)) { badges.Add(cand.Codec); }
        if (!string.IsNullOrWhiteSpace(cand.Group)) { badges.Add(cand.Group); }
        badges.Add($"Score: {score}");

        var tamanho = cand.SizeBytes > 0
            ? Formatadores.FormatarTamanhoBytes(cand.SizeBytes)
            : "Tamanho N/D";

        return new ReleaseCandidateItemDto(
            cand,
            score,
            recomendado,
            string.Join(" • ", badges),
            tamanho);
    }
}

/// <summary>Snapshot sanitizado de diagnóstico técnico para o Modal de Ferramentas Dev.</summary>
public sealed record DiagnosticoAmbienteDto(
    string VersaoApp,
    string Runtime,
    string SistemaOperacional,
    bool DevMode,
    SystemStatusDto StatusSistema,
    int TotalObras,
    int TotalEpisodios,
    IReadOnlyDictionary<string, int> EpisodiosPorStatus,
    bool BancoExiste,
    long BancoBytes,
    int CapasArquivos,
    long CapasBytes,
    IReadOnlyDictionary<string, string> Caminhos);

/// <summary>Resultado consolidado da limpeza de caches de temporada, sinopses e miniaturas.</summary>
public sealed record ResultadoLimpezaCacheDevDto(
    int ArquivosTemporadaRemovidos,
    int SinopsesRemovidas,
    string Mensagem,
    int CapasRemovidas = 0);
