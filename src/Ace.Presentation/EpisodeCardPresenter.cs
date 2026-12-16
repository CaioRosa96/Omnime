using Ace.Domain;

namespace Ace.Presentation;

/// <summary>ViewModel visual imutável de um card de episódio na Watchlist.</summary>
public sealed record EpisodeCardVisualVm(
    string EpisodeId,
    string TituloFormatado,
    string AiringDisplay,
    string BadgeRotulo,
    string BadgeTextoHex,
    string BadgeFundoHex,
    bool MostrarBadgeFonte,
    string FonteLegendaTexto,
    bool MostrarBarraProgresso,
    bool ProgressoIndeterminado,
    double ProgressoPercent,
    string ProgressoTexto,
    string ProgressoCorHex,
    string? ErroTexto,
    bool MostrarPlay,
    string PrimarioTexto,
    bool PrimarioHabilitado,
    string PrimarioAcao,
    bool MostrarRecomecar,
    bool MostrarAbrirPasta,
    bool MostrarConcluirComConfirmacao,
    bool MostrarRetraduzir,
    bool MostrarSelecaoManual,
    bool MostrarResetarErro,
    bool ExibirBotaoPt,
    string BotaoPtTexto,
    bool BotaoPtHabilitado,
    string MetadadosDevTexto);

/// <summary>Presenter puro (Zero-GUI) que projeta EpisodeViewDto e tema em ações e badges.</summary>
public static class EpisodeCardPresenter
{
    public static EpisodeCardVisualVm Apresentar(EpisodeViewDto ep, ThemePalette paleta)
    {
        var badge = ThemeTokens.ObterBadgeStatus(ep.Status, paleta);
        var emPipeline = ep.Status is EpisodeUiStatus.Baixando or EpisodeUiStatus.Traduzindo;
        var temVideo = !string.IsNullOrWhiteSpace(ep.ProcessedFilePath);
        var reproduzivel = !emPipeline && !ep.EmSubstituicao && (temVideo || ep.Status is EpisodeUiStatus.Pronto or EpisodeUiStatus.EmAndamento);
        var temArquivoLocal = temVideo || !string.IsNullOrWhiteSpace(ep.RawFilePath);

        var (mostrarBarra, indet, progPct, progTxt, progCor) = CalcularProgresso(ep, paleta);
        var (primTexto, primHab, primAcao) = CalcularAcaoPrimaria(ep, reproduzivel, emPipeline);
        var (mostrarFonte, fonteTexto) = FormatarFonteLegenda(ep.FonteLegenda);

        return new EpisodeCardVisualVm(
            ep.EpisodeId,
            FormatarTituloEpisodio(ep.EpisodeNumber),
            ep.AiringAtDisplay,
            badge.Rotulo,
            badge.TextoHex,
            badge.FundoHex,
            mostrarFonte,
            fonteTexto,
            mostrarBarra,
            indet,
            progPct,
            progTxt,
            progCor,
            ResumirErro(ep.ErrorMessage),
            reproduzivel,
            primTexto,
            primHab,
            primAcao,
            reproduzivel && ep.PlaybackPositionMs > 0,
            temArquivoLocal,
            !ep.IsWatched && (temArquivoLocal || ep.Status is EpisodeUiStatus.Pronto or EpisodeUiStatus.EmAndamento),
            ep.PodeForcarTraducao,
            !emPipeline && !ep.EmSubstituicao,
            ep.ExibirResetarErro,
            ep.ExibirBotaoSubstituicaoPt,
            ep.EmSubstituicao ? "Cancelar PT-BR" : "Buscar PT-BR",
            !emPipeline,
            ep.MetadadosDevTexto);
    }

    public static string FormatarTempoMs(long ms)
    {
        var totalSeg = Math.Max(0, (int)(ms / 1000));
        return $"{totalSeg / 60:D2}:{totalSeg % 60:D2}";
    }

    public static string FormatarTituloEpisodio(double numero)
    {
        var inteiro = Math.Abs(numero - Math.Round(numero)) < 0.001;
        return inteiro ? $"Episódio {(int)Math.Round(numero):D2}" : $"Episódio {numero:G}";
    }

    private static (bool Mostrar, bool Indet, double Pct, string Texto, string CorHex) CalcularProgresso(
        EpisodeViewDto ep,
        ThemePalette paleta)
    {
        if (ep.Status == EpisodeUiStatus.Baixando)
        {
            var pct = Math.Clamp(ep.DownloadProgressPercent, 0, 100);
            var rotulo = ep.EmBatch ? $"Baixando pacote (Batch) {pct}%" : $"Baixando {pct}%";
            return (true, false, pct, rotulo, paleta.DestaquePrimario);
        }
        if (ep.Status == EpisodeUiStatus.Traduzindo)
        {
            return (true, true, 0, "Traduzindo legenda...", paleta.DestaquePrimario);
        }
        if (ep.Status == EpisodeUiStatus.Buscando)
        {
            return (true, true, 0, "Buscando episódio...", paleta.DestaquePrimario);
        }
        if (ep.PlaybackPositionMs > 0 && ep.DurationMs > 0 && (!ep.IsWatched || ep.ProgressRatio > 0))
        {
            var ratio = Math.Clamp(ep.ProgressRatio, 0, 1);
            var pct = (int)Math.Round(ratio * 100);
            var txt = $"Parou em {FormatarTempoMs(ep.PlaybackPositionMs)} / {FormatarTempoMs(ep.DurationMs)} ({pct}%)";
            return (true, false, pct, txt, paleta.DestaqueVerde);
        }
        return (false, false, 0, string.Empty, paleta.DestaquePrimario);
    }

    private static (string Texto, bool Habilitado, string Acao) CalcularAcaoPrimaria(
        EpisodeViewDto ep,
        bool reproduzivel,
        bool emPipeline)
    {
        if (ep.EmSubstituicao) { return ("Substituindo...", false, "nenhuma"); }
        if (emPipeline) { return ("Processando...", false, "nenhuma"); }
        if (reproduzivel)
        {
            if (ep.IsWatched || ep.Status == EpisodeUiStatus.Assistido)
            {
                return ("Reassistir", true, "play");
            }
            if (ep.PlaybackPositionMs > 0 && ep.ProgressRatio < Formatadores.LimiarAssistidoRatio)
            {
                return ($"Continuar ({FormatarTempoMs(ep.PlaybackPositionMs)})", true, "play");
            }
            return ("Assistir", true, "play");
        }
        if (ep.IsWatched || ep.Status == EpisodeUiStatus.Assistido)
        {
            return ("Vídeo Excluído", false, "nenhuma");
        }
        if (!ep.LiberadoParaBusca && !ep.ShowDevMetadata)
        {
            return ("Aguardando Exibição", false, "nenhuma");
        }
        return (ep.ShowDevMetadata && !ep.LiberadoParaBusca ? "Forçar Busca (Dev)" : "Buscar Agora", true, "buscar");
    }

    private static (bool Mostrar, string Texto) FormatarFonteLegenda(string? fonte) => (fonte ?? string.Empty).ToUpperInvariant() switch
    {
        "TDL" or "TDL_TRADUZIDA" => (true, "TDL PT"),
        "ORIGINAL_PT" or "PT_BR_NATIVA" => (true, "Original PT"),
        _ => (false, string.Empty),
    };

    private static string? ResumirErro(string? mensagem)
    {
        if (string.IsNullOrWhiteSpace(mensagem)) { return null; }
        var texto = string.Join(' ', mensagem.Split(['\r', '\n'], StringSplitOptions.RemoveEmptyEntries)).Trim();
        return texto.Length > 180 ? texto[..177].TrimEnd() + "..." : texto;
    }
}
