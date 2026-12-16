namespace Ace.Presentation;

/// <summary>Item individual da checklist 4/4 de serviços essenciais no onboarding.</summary>
public sealed record OnboardingItemVm(
    string Chave,
    string Titulo,
    string Descricao,
    bool Pronto,
    string Detalhe);

/// <summary>ViewModel da faixa de onboarding 1-clique exibida no topo da janela principal.</summary>
public sealed record OnboardingBannerVm(
    bool Visivel,
    string Titulo,
    string Subtitulo,
    IReadOnlyList<OnboardingItemVm> Itens,
    int ProntosCount,
    int TotalCount,
    string TextoBotaoPrimario);

/// <summary>Presenter puro (Zero-GUI) para faixa de onboarding 1-clique e alertas de rodapé.</summary>
public static class OnboardingPresenter
{
    public static OnboardingBannerVm ApresentarBanner(
        SystemStatusDto? status,
        bool dispensado = false)
    {
        if (status is null || dispensado)
        {
            return new OnboardingBannerVm(
                Visivel: false,
                Titulo: string.Empty,
                Subtitulo: string.Empty,
                Itens: [],
                ProntosCount: 0,
                TotalCount: 4,
                TextoBotaoPrimario: "Preparar tudo automaticamente");
        }

        IReadOnlyList<OnboardingItemVm> itens =
        [
            new(
                "qb",
                "Downloads (qBittorrent)",
                "Gerencia os torrents isolados em segundo plano.",
                status.QbittorrentOnline,
                status.QbittorrentOnline ? "Conectado" : "Pendente"),
            new(
                "mpchc",
                "Player (MPC-HC)",
                "Reproduz episódios e monitora progresso automaticamente.",
                status.MpchcDisponivel,
                status.MpchcDisponivel ? "Pronto" : "Ausente"),
            new(
                "tdl",
                "Legendas (Tradutor)",
                "Traduz e embute legendas em português (PT-BR).",
                status.TradutorDisponivel,
                status.TradutorDisponivel ? "Pronto" : "Ausente"),
            new(
                "mkv",
                "MKVToolNix (Empacotador)",
                "Une vídeo e legenda traduzida com segurança.",
                status.MkvtoolnixDisponivel,
                status.MkvtoolnixDisponivel ? "Pronto" : "Ausente"),
        ];

        var prontos = itens.Count(i => i.Pronto);
        var total = itens.Count;
        return new OnboardingBannerVm(
            Visivel: prontos < total,
            Titulo: $"Prepare o ACE para começar ({prontos}/{total} prontos)",
            Subtitulo: "Baixe e configure automaticamente os utilitários que faltam em um único clique.",
            Itens: itens,
            ProntosCount: prontos,
            TotalCount: total,
            TextoBotaoPrimario: "Preparar tudo automaticamente");
    }

    public static string? FormatarAlertaRodape(SystemStatusDto? status)
    {
        if (status is null)
        {
            return null;
        }

        var faltantes = new List<string>();
        if (!status.MpchcDisponivel) { faltantes.Add("MPC-HC"); }
        if (!status.TradutorDisponivel) { faltantes.Add("TradutorLegendas"); }
        if (!status.MkvtoolnixDisponivel) { faltantes.Add("MKVToolNix"); }
        if (!status.QbittorrentOnline) { faltantes.Add("qBittorrent"); }

        if (faltantes.Count == 0)
        {
            return null;
        }

        return $"Serviço(s) pendente(s): {string.Join(", ", faltantes)} — configure na aba Integrações ou no Assistente.";
    }
}
