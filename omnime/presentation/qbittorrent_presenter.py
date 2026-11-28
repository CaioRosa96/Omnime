"""Presenter puro (Zero-GUI) para configuracao e diagnostico do qBittorrent."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from ..domain.enums import StatusConexaoDownloader
from .contracts import SystemStatusDTO


@dataclass(frozen=True, slots=True)
class QBittorrentConfigVM:
    """ViewModel para alternancia Gerenciado vs. Avancado e acoes contextuais na UI."""

    modo_gerenciado: bool
    exibir_campos_manuais: bool
    executavel_encontrado: bool
    texto_executavel: str
    badge_texto: str
    badge_variante: str
    mensagem_ajuda_modo: str
    acao_primaria_gerenciado: str


def formatar_diagnostico_qbittorrent_ui(
    codigo: str,
    detalhe: str = "",
    modo: str = "gerenciado",
    online: bool = False,
) -> tuple[str, str, str]:
    """Converte codigo de diagnostico em (badge_texto, mensagem_acao, variante_chip)."""
    cod = str(codigo or "").strip().lower()
    if online or cod == StatusConexaoDownloader.CONECTADO.value:
        return "● Conectado", detalhe or "Conexão estabelecida com sucesso!", "chip_sucesso"
    if cod == StatusConexaoDownloader.NAO_INSTALADO.value:
        return (
            "● Não instalado",
            detalhe or "Instale o qBittorrent com 1 clique ou selecione o executável.",
            "chip",
        )
    if cod == StatusConexaoDownloader.AUTH_INVALIDA.value:
        msg_padrao = (
            "Falha de autenticação na WebUI. No modo automático, clique em 'Preparar e Conectar Agora' para regravar as credenciais."
            if modo == "gerenciado"
            else "Usuário ou senha inválidos na WebUI do qBittorrent."
        )
        return "● Erro de login", detalhe or msg_padrao, "chip"
    if cod == StatusConexaoDownloader.IP_BANIDO.value:
        return (
            "● IP bloqueado",
            detalhe or "IP bloqueado temporariamente pelo qBittorrent após várias tentativas. Aguarde alguns minutos ou reinicie o qBittorrent.",
            "chip",
        )
    if cod == StatusConexaoDownloader.PORTA_OUTRO_SERVICO.value:
        return (
            "● Porta ocupada",
            detalhe or "Outro serviço está respondendo nesta porta. Use uma porta dedicada (ex.: 18080).",
            "chip",
        )
    if cod == StatusConexaoDownloader.TIMEOUT.value:
        return (
            "● Timeout",
            detalhe or "O qBittorrent demorou para responder. Verifique se ele não está travado ou bloqueado pelo firewall.",
            "chip",
        )
    msg_offline = (
        "qBittorrent fechado no momento. O Omnime inicia automaticamente ao buscar episódios ou ao clicar em 'Preparar e Conectar Agora'."
        if modo == "gerenciado"
        else "qBittorrent fechado ou WebUI desativada. Abra o qBittorrent e confirme WebUI ativa em Opções > Web UI."
    )
    return "● Offline", detalhe or msg_offline, "chip"


def apresentar_config_qbittorrent(
    modo: str,
    exe_path: str,
    status: Optional[SystemStatusDTO] = None,
) -> QBittorrentConfigVM:
    """Projeta o estado da secao qBittorrent respeitando Progressive Disclosure."""
    modo_norm = "avancado" if str(modo or "").strip().lower() == "avancado" else "gerenciado"
    eh_gerenciado = modo_norm == "gerenciado"
    exe_limpo = str(exe_path or "").strip()
    encontrado = bool(exe_limpo)

    if status is not None:
        badge_txt, _, badge_var = formatar_diagnostico_qbittorrent_ui(
            status.qbittorrent_status_codigo,
            status.qbittorrent_status_detalhe,
            modo=modo_norm,
            online=bool(status.qbittorrent_online),
        )
    else:
        badge_txt = "● Pronto" if encontrado else "● Ausente"
        badge_var = "chip_sucesso" if encontrado else "chip"

    texto_exe = (
        f"Executável detectado: {exe_limpo}"
        if encontrado
        else "qBittorrent não localizado no sistema ou na pasta bin/."
    )
    msg_ajuda = (
        "O Omnime cria um perfil isolado e inicia o qBittorrent automaticamente em segundo plano, sem alterar seus torrents pessoais."
        if eh_gerenciado
        else "Conecte-se manualmente a uma instância própria local ou remota do qBittorrent com WebUI ativada."
    )
    acao_primaria = "preparar" if encontrado else "instalar"

    return QBittorrentConfigVM(
        modo_gerenciado=eh_gerenciado,
        exibir_campos_manuais=not eh_gerenciado,
        executavel_encontrado=encontrado,
        texto_executavel=texto_exe,
        badge_texto=badge_txt,
        badge_variante=badge_var,
        mensagem_ajuda_modo=msg_ajuda,
        acao_primaria_gerenciado=acao_primaria,
    )


def formatar_status_rodape_integracoes(status: SystemStatusDTO) -> Optional[str]:
    """Retorna alerta curto para o rodape quando o qBittorrent exigir acao do usuario."""
    if status.qbittorrent_online:
        return None
    cod = str(status.qbittorrent_status_codigo or "").strip().lower()
    if cod == StatusConexaoDownloader.NAO_INSTALADO.value:
        return "qBittorrent não instalado — clique em 'Configurar serviços' na barra lateral"
    if cod == StatusConexaoDownloader.AUTH_INVALIDA.value:
        return "Falha de login no qBittorrent — verifique em Config -> Integrações"
    if cod == StatusConexaoDownloader.IP_BANIDO.value:
        return "qBittorrent bloqueou conexões temporariamente — aguarde alguns minutos"
    if cod == StatusConexaoDownloader.PORTA_OUTRO_SERVICO.value:
        return "Conflito de porta na WebUI do qBittorrent — verifique em Config -> Integrações"
    return None
