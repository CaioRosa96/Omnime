using Ace.Domain;
using Ace.Ports;

namespace Ace.Presentation;

/// <summary>Opção de perfil inicial oferecida no Passo 1 do Assistente Inicial.</summary>
public sealed record PerfilInicialOptionVm(string Chave, string Titulo, string Descricao);

/// <summary>Estado derivado de bloqueio e checklist 4/4 do Assistente de Configuração Inicial.</summary>
public sealed record WizardInicialVm(
    bool Bloqueado,
    int ProntosCount,
    int TotalCount,
    string Titulo,
    string Subtitulo,
    IReadOnlyList<OnboardingItemVm> Itens);

/// <summary>Presenter puro (Zero-GUI) do Assistente Inicial Bloqueante (4/4 dependências).</summary>
public static class WizardInicialPresenter
{
    public const int PassoBoasVindas = 0;
    public const int PassoDependencias = 1;
    public const int PassoConcluido = 2;

    public const string PerfilRecomendado = "recomendado";
    public const string PerfilCompacto = "compacto";
    public const string PerfilPersonalizado = "personalizado";

    public static IReadOnlyList<PerfilInicialOptionVm> ListarPerfisIniciais() =>
    [
        new(
            PerfilRecomendado,
            "Recomendado (Automático)",
            "Configura tradução automática PT-BR de sinopses, limpeza automática de assistidos e verificação de atualizações."),
        new(
            PerfilCompacto,
            "Compacto (Economia de Espaço)",
            "Prioriza menor uso de disco: limpa episódios assistidos automaticamente e mantém a Biblioteca enxuta."),
        new(
            PerfilPersonalizado,
            "Personalizado (Avançado)",
            "Permite escolher pastas separadas para Biblioteca e downloads temporários antes de verificar as ferramentas."),
    ];

    public static ConfiguracaoSistema AplicarPerfilInicial(
        ConfiguracaoSistema configBase,
        string perfil,
        string libraryDir,
        string tempDownloadsDir = "",
        ModoQBittorrent? modoQbExplicito = null,
        string? qbUrlManual = null,
        string? qbUsuarioManual = null,
        string? qbSenhaManual = null)
    {
        var chave = (perfil ?? PerfilRecomendado).Trim().ToLowerInvariant();
        var lib = string.IsNullOrWhiteSpace(libraryDir) ? configBase.LibraryDir : libraryDir.Trim();
        var temp = chave == PerfilPersonalizado ? (tempDownloadsDir ?? string.Empty).Trim() : string.Empty;

        var resultado = chave is PerfilRecomendado or PerfilCompacto
            ? configBase with
            {
                LibraryDir = lib,
                TempDownloadsDir = string.Empty,
                AutoDeleteWatchedVideo = true,
                AutoTranslateSynopses = true,
                QbModo = ModoQBittorrent.Gerenciado,
                QbEncerrarAoSair = true,
                VerificarAtualizacoesAuto = true,
            }
            : configBase with
            {
                LibraryDir = lib,
                TempDownloadsDir = temp,
            };

        if (modoQbExplicito == ModoQBittorrent.Avancado)
        {
            var url = !string.IsNullOrWhiteSpace(qbUrlManual)
                ? qbUrlManual.Trim()
                : (!string.IsNullOrWhiteSpace(resultado.QbUrl) && !EhUrlNaPorta(resultado.QbUrl, 18080)
                    ? resultado.QbUrl
                    : "http://127.0.0.1:8080");
            var usuario = qbUsuarioManual is not null ? qbUsuarioManual.Trim() : resultado.QbUsername;
            var senha = qbSenhaManual ?? resultado.QbPassword;
            return resultado with
            {
                QbModo = ModoQBittorrent.Avancado,
                QbEncerrarAoSair = false,
                QbUrl = url,
                QbUsername = usuario,
                QbPassword = senha,
            };
        }

        if (modoQbExplicito == ModoQBittorrent.Gerenciado)
        {
            var url = string.IsNullOrWhiteSpace(resultado.QbUrl) || EhUrlNaPorta(resultado.QbUrl, 8080)
                ? "http://127.0.0.1:18080"
                : resultado.QbUrl;
            return resultado with
            {
                QbModo = ModoQBittorrent.Gerenciado,
                QbUrl = url,
                QbEncerrarAoSair = true,
            };
        }

        return resultado;
    }

    private static bool EhUrlNaPorta(string? url, int porta)
    {
        if (string.IsNullOrWhiteSpace(url)) { return false; }
        var texto = url.Trim();
        if (Uri.TryCreate(texto, UriKind.Absolute, out var uri))
        {
            return uri.Port == porta;
        }
        return texto.Contains($":{porta}", StringComparison.Ordinal);
    }

    public static WizardInicialVm AvaliarWizard(SystemStatusDto? status)
    {
        if (status is null)
        {
            return new WizardInicialVm(
                Bloqueado: false,
                ProntosCount: 0,
                TotalCount: 4,
                Titulo: "Preparando verificação inicial...",
                Subtitulo: "Conferindo ferramentas instaladas no sistema.",
                Itens: []);
        }

        var banner = OnboardingPresenter.ApresentarBanner(status, dispensado: false);
        var bloqueado = banner.ProntosCount < banner.TotalCount;
        var titulo = bloqueado
            ? $"Prepare o ACE para começar ({banner.ProntosCount}/{banner.TotalCount} prontos)"
            : "Tudo pronto para começar!";
        var subtitulo = bloqueado
            ? "Para buscar, baixar e legendar animes automaticamente, todas as 4 ferramentas abaixo precisam estar prontas."
            : "Todas as 4 ferramentas essenciais foram verificadas e estão operando normalmente.";

        return new WizardInicialVm(
            bloqueado,
            banner.ProntosCount,
            banner.TotalCount,
            titulo,
            subtitulo,
            banner.Itens);
    }

    public static bool DeveExibirWizardBloqueante(
        SystemStatusDto? status,
        ConfiguracaoSistema cfg,
        bool modoMock)
        => !modoMock && !cfg.OnboardingDispensado && AvaliarWizard(status).Bloqueado;
}
