using Ace.Ports;

namespace Ace.Presentation;

/// <summary>ViewModel puro da faixa discreta de atualização disponível do ACE.</summary>
public sealed record UpdateBannerVm(
    bool Visivel,
    string Titulo,
    string Subtitulo,
    string RotuloAcao,
    bool PodeAutoAtualizar,
    string VersaoAlvo,
    string UrlRelease);

/// <summary>Presenter Zero-GUI para banners e status de atualização (SemVer / SHA-256).</summary>
public static class UpdatePresenter
{
    public static UpdateBannerVm ApresentarBanner(
        ResultadoVerificacaoAtualizacao? info,
        string? versaoIgnorada = null)
    {
        if (info is null || !info.Disponivel)
        {
            return Oculto();
        }

        var limpaDisp = LimparVersao(info.VersaoDisponivel);
        var limpaIgnorada = LimparVersao(versaoIgnorada);
        if (!string.IsNullOrEmpty(limpaDisp) && string.Equals(limpaDisp, limpaIgnorada, StringComparison.OrdinalIgnoreCase))
        {
            return Oculto();
        }

        var tagNova = FormatarTag(info.VersaoDisponivel);
        var tagAtual = FormatarTag(info.VersaoAtual);
        var titulo = $"Nova versão disponível: ACE {tagNova} (atual: {tagAtual})";

        string subtitulo;
        string rotuloAcao;
        if (info.PodeAutoAtualizar)
        {
            subtitulo = "Atualização verificada com SHA-256. Configurações, banco de dados e biblioteca serão preservados.";
            rotuloAcao = "Atualizar e Reiniciar";
        }
        else if (info.CodigoErro == "sem_permissao")
        {
            subtitulo = "A pasta de instalação exige permissão elevada. Baixe e extraia a nova versão manualmente.";
            rotuloAcao = "Ver no GitHub";
        }
        else if (info.ModoExecucao == "source")
        {
            subtitulo = "Você está executando o ACE a partir do código-fonte. Atualize via Git ou baixe o pacote no GitHub.";
            rotuloAcao = "Ver no GitHub";
        }
        else
        {
            subtitulo = "Uma nova release está disponível para download no GitHub.";
            rotuloAcao = "Ver no GitHub";
        }

        return new UpdateBannerVm(
            Visivel: true,
            Titulo: titulo,
            Subtitulo: subtitulo,
            RotuloAcao: rotuloAcao,
            PodeAutoAtualizar: info.PodeAutoAtualizar,
            VersaoAlvo: (info.VersaoDisponivel ?? string.Empty).Trim(),
            UrlRelease: (info.UrlRelease ?? string.Empty).Trim());
    }

    public static (string TextoAce, string TextoTradutor) FormatarStatusSobre(
        ResultadoVerificacaoAtualizacao? infoApp,
        ResultadoVerificacaoAtualizacao? infoTdl)
        => (FormatarLinhaAce(infoApp), FormatarLinhaTradutor(infoTdl));

    private static UpdateBannerVm Oculto()
        => new(false, string.Empty, string.Empty, string.Empty, false, string.Empty, string.Empty);

    private static string LimparVersao(string? v) => (v ?? string.Empty).Trim().TrimStart('v', 'V');

    private static string FormatarTag(string? v)
    {
        var limpa = LimparVersao(v);
        return string.IsNullOrEmpty(limpa) ? string.Empty : $"v{limpa}";
    }

    private static string FormatarLinhaAce(ResultadoVerificacaoAtualizacao? info)
    {
        if (info is null) { return "ACE: clique em 'Verificar Atualizações' para consultar o GitHub Releases."; }
        if (info.CodigoErro == "sem_release") { return $"ACE ({FormatarTag(info.VersaoAtual)}): nenhuma release pública publicada ainda."; }
        if (!string.IsNullOrWhiteSpace(info.Erro)) { return $"ACE: verificação indisponível ({info.Erro})."; }
        if (info.Disponivel)
        {
            var tagNova = FormatarTag(info.VersaoDisponivel);
            return info.PodeAutoAtualizar
                ? $"ACE: nova versão {tagNova} pronta para atualização automática segura (SHA-256)."
                : $"ACE: nova versão {tagNova} disponível no GitHub Releases.";
        }
        return $"ACE ({FormatarTag(info.VersaoAtual)}): você já está usando a versão mais recente.";
    }

    private static string FormatarLinhaTradutor(ResultadoVerificacaoAtualizacao? info)
    {
        if (info is null) { return "Tradutor de Legendas (bin/): verificação sob demanda disponível."; }
        if (!string.IsNullOrWhiteSpace(info.Erro)) { return $"Tradutor de Legendas: verificação indisponível ({info.Erro})."; }
        if (info.Disponivel) { return $"Tradutor de Legendas (bin/): atualização {FormatarTag(info.VersaoDisponivel)} disponível."; }
        return $"Tradutor de Legendas ({FormatarTag(info.VersaoAtual)}): atualizado.";
    }
}
