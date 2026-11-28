"""Apresentacao Zero-GUI para verificacao e notificacao de atualizacoes do Omnime e sidecars."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .dtos import UpdateInfoDTO


@dataclass(frozen=True, slots=True)
class UpdateBannerVM:
    """ViewModel puro da faixa discreta de atualizacao disponivel."""

    visivel: bool
    titulo: str
    subtitulo: str
    rotulo_acao: str
    pode_auto_atualizar: bool
    versao_alvo: str
    url_release: str


def _formatar_tag(versao: str) -> str:
    limpa = str(versao or "").strip()
    if not limpa:
        return ""
    return limpa if limpa.lower().startswith("v") else f"v{limpa}"


def apresentar_banner_atualizacao(info: Optional[UpdateInfoDTO]) -> UpdateBannerVM:
    """Constroi o ViewModel de exibicao do banner de nova versao disponivel."""
    if info is None or not info.disponivel:
        return UpdateBannerVM(
            visivel=False,
            titulo="",
            subtitulo="",
            rotulo_acao="",
            pode_auto_atualizar=False,
            versao_alvo="",
            url_release="",
        )

    tag_nova = _formatar_tag(info.versao_disponivel)
    tag_atual = _formatar_tag(info.versao_atual)
    titulo = f"Nova versão disponível: Omnime {tag_nova} (atual: {tag_atual})"

    if info.pode_auto_atualizar:
        subtitulo = (
            "Atualização verificada com SHA-256. Suas configurações, banco de dados e biblioteca serão preservados."
        )
        rotulo_acao = "Atualizar e Reiniciar"
    elif info.codigo_erro == "sem_permissao":
        subtitulo = (
            "A pasta de instalação exige permissão de administrador. Baixe e extraia a nova versão manualmente."
        )
        rotulo_acao = "Ver no GitHub"
    elif info.modo_execucao == "source":
        subtitulo = (
            "Você está executando o Omnime a partir do código-fonte. "
            "Atualize pelo Git ou baixe o pacote pronto no GitHub."
        )
        rotulo_acao = "Ver no GitHub"
    else:
        subtitulo = "Uma nova release está disponível para download no GitHub."
        rotulo_acao = "Ver no GitHub"

    return UpdateBannerVM(
        visivel=True,
        titulo=titulo,
        subtitulo=subtitulo,
        rotulo_acao=rotulo_acao,
        pode_auto_atualizar=bool(info.pode_auto_atualizar),
        versao_alvo=str(info.versao_disponivel or "").strip(),
        url_release=str(info.url_release or "").strip(),
    )


def formatar_status_atualizacao_sobre(
    info_app: Optional[UpdateInfoDTO],
    info_tdl: Optional[UpdateInfoDTO],
) -> tuple[str, str]:
    """Retorna par (texto_omnime, texto_tradutor) em PT-BR para a aba Sobre."""
    texto_app = _formatar_linha_omnime(info_app)
    texto_tdl = _formatar_linha_tradutor(info_tdl)
    return texto_app, texto_tdl


def _formatar_linha_omnime(info: Optional[UpdateInfoDTO]) -> str:
    if info is None:
        return "Omnime: clique em 'Verificar Atualizações' para consultar o GitHub Releases."
    if info.codigo_erro == "sem_release":
        return (
            f"Omnime ({_formatar_tag(info.versao_atual)}): nenhuma release pública publicada ainda neste repositório."
        )
    if info.erro:
        return f"Omnime: não foi possível verificar agora ({info.erro})."
    if info.disponivel:
        tag_nova = _formatar_tag(info.versao_disponivel)
        if info.pode_auto_atualizar:
            return f"Omnime: nova versão {tag_nova} pronta para atualização automática segura (SHA-256)."
        return f"Omnime: nova versão {tag_nova} disponível no GitHub Releases."
    return f"Omnime ({_formatar_tag(info.versao_atual)}): você já está usando a versão mais recente."


def _formatar_linha_tradutor(info: Optional[UpdateInfoDTO]) -> str:
    if info is None:
        return "Tradutor de Legendas (bin/): verificação sob demanda disponível."
    if info.erro:
        return f"Tradutor de Legendas: verificação indisponível ({info.erro})."
    if info.modo_execucao == "nao_portatil":
        return "Tradutor de Legendas: versão personalizada/script detectada (atualização portátil em bin/ não aplicável)."
    if info.modo_execucao == "ausente":
        tag_nova = _formatar_tag(info.versao_disponivel)
        return (
            f"Tradutor de Legendas: não instalado em bin/ (release {tag_nova} disponível para instalação)."
        )
    if info.disponivel:
        tag_nova = _formatar_tag(info.versao_disponivel)
        tag_atual = _formatar_tag(info.versao_atual) or "local"
        return f"Tradutor de Legendas (bin/): atualização {tag_nova} disponível (atual: {tag_atual})."
    tag_atual = _formatar_tag(info.versao_atual)
    sufixo = f" ({tag_atual})" if tag_atual else ""
    return f"Tradutor de Legendas (bin/): atualizado{sufixo}."
