using Ace.Domain;
using Ace.Ports;

namespace Ace.Presentation;

/// <summary>Projeção amigável (Zero-GUI) do diagnóstico de conexão do qBittorrent.</summary>
public sealed record QbittorrentStatusVisualVm(
    string TituloCurto,
    string DetalheAmigavel,
    string Nivel);

/// <summary>Resumo explícito do modo de instância do qBittorrent (2 instâncias vs 1 instância única).</summary>
public sealed record QbittorrentModoResumoVm(
    string TituloCurto,
    string DescricaoCurta,
    bool EhDuasInstancias);

/// <summary>Traduz estados técnicos do qBittorrent WebUI em orientações claras ao usuário.</summary>
public static class QBittorrentPresenter
{
    public static QbittorrentModoResumoVm ObterResumoModo(ModoQBittorrent modo, string? url)
    {
        if (modo == ModoQBittorrent.Gerenciado)
        {
            var urlEfetiva = string.IsNullOrWhiteSpace(url) ? "http://127.0.0.1:18080" : url.Trim();
            return new(
                "2 instâncias (dedicada do ACE)",
                $"Instância isolada do ACE em {urlEfetiva} (porta 18080), sem interferir no seu qBittorrent pessoal.",
                EhDuasInstancias: true);
        }

        var urlManual = string.IsNullOrWhiteSpace(url) ? "http://127.0.0.1:8080" : url.Trim();
        return new(
            "1 instância única (qBittorrent atual)",
            $"Conexão direta na WebUI do seu qBittorrent pessoal ({urlManual}), sem abrir uma segunda instância.",
            EhDuasInstancias: false);
    }

    public static QbittorrentStatusVisualVm ApresentarDiagnostico(DiagnosticoConexaoDownloader diag)
    {
        return diag.Codigo switch
        {
            StatusConexaoDownloader.Conectado => new(
                "Conectado",
                string.IsNullOrWhiteSpace(diag.VersaoApp)
                    ? $"qBittorrent WebUI operando em {diag.UrlTestada}."
                    : $"qBittorrent {diag.VersaoApp} conectado em {diag.UrlTestada}.",
                "ok"),
            StatusConexaoDownloader.AuthInvalida => new(
                "Credenciais inválidas",
                "Usuário ou senha da WebUI recusados. Em 2 instâncias (dedicada), clique em 'Iniciar Instância Dedicada (ACE)'. Em 1 instância única, confira usuário e senha em Ferramentas -> Opções -> Interface Web.",
                "erro"),
            StatusConexaoDownloader.PortaOutroServico => new(
                "WebUI desativada / Porta ocupada",
                "Outro serviço respondeu na porta configurada ou a WebUI do qBittorrent está desabilitada.",
                "erro"),
            StatusConexaoDownloader.OfflineRecusado => new(
                "Offline",
                "qBittorrent não respondeu na porta configurada. Em 2 instâncias (dedicada), inicie a instância do ACE; em 1 instância única, abra seu qBittorrent pessoal e ative a Interface Web (WebUI).",
                "aviso"),
            StatusConexaoDownloader.NaoInstalado => new(
                "Não instalado",
                "Executável do qBittorrent não localizado. Instale via Winget ou informe o caminho manual.",
                "erro"),
            StatusConexaoDownloader.Timeout => new(
                "Tempo esgotado",
                "A WebUI não respondeu dentro do limite. Verifique firewall local ou porta.",
                "aviso"),
            StatusConexaoDownloader.IpBanido => new(
                "IP bloqueado",
                "A WebUI bloqueou tentativas locais temporariamente. Reinicie o qBittorrent.",
                "erro"),
            _ => new(
                "Erro de conexão",
                string.IsNullOrWhiteSpace(diag.Mensagem)
                    ? "Falha inesperada ao consultar o qBittorrent."
                    : diag.Mensagem,
                "erro"),
        };
    }

    public static QbittorrentStatusVisualVm ApresentarStatusSidebar(SystemStatusDto status, ConfiguracaoSistema cfg)
    {
        if (status.QbittorrentOnline)
        {
            return cfg.QbModo == ModoQBittorrent.Gerenciado
                ? new("Conectado", $"Instância ACE (18080 / Zero-Config) ativa em {cfg.QbUrl}.", "ok")
                : new("Conectado", $"Instância única ativa em {cfg.QbUrl}.", "ok");
        }
        return cfg.QbModo == ModoQBittorrent.Gerenciado
            ? new("Offline", "Instância ACE (18080 / Zero-Config) parada. Verifique em Configurações -> Integrações.", "aviso")
            : new("Offline", $"Instância única offline em {cfg.QbUrl}. Abra seu qBittorrent e verifique se a WebUI está ativa.", "aviso");
    }
}
