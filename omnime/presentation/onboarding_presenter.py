"""Presenter puro (Zero-GUI) para faixa de onboarding 1-clique e status do rodape."""
from __future__ import annotations

from dataclasses import dataclass

from .contracts import SystemStatusDTO
from .qbittorrent_presenter import formatar_status_rodape_integracoes


@dataclass(frozen=True, slots=True)
class OnboardingItemVM:
    """Item individual da checklist de servicos essenciais no banner inicial."""

    chave: str
    titulo: str
    pronto: bool
    detalhe: str


@dataclass(frozen=True, slots=True)
class OnboardingBannerVM:
    """ViewModel do banner de primeiro uso exibido acima das abas principais."""

    visivel: bool
    titulo: str
    subtitulo: str
    itens: tuple[OnboardingItemVM, ...]
    prontos_count: int
    total_count: int
    texto_botao_primario: str


def apresentar_banner_onboarding(
    status: SystemStatusDTO | None, dispensado: bool = False
) -> OnboardingBannerVM:
    """Projeta SystemStatusDTO no estado da faixa de primeiro uso em 1 clique."""
    if status is None or dispensado:
        return OnboardingBannerVM(
            visivel=False,
            titulo="",
            subtitulo="",
            itens=(),
            prontos_count=0,
            total_count=4,
            texto_botao_primario="Preparar tudo automaticamente",
        )

    itens = (
        OnboardingItemVM(
            chave="qb",
            titulo="Downloads (qBittorrent)",
            pronto=bool(status.qbittorrent_online),
            detalhe="Conectado" if status.qbittorrent_online else "Pendente",
        ),
        OnboardingItemVM(
            chave="mpchc",
            titulo="Player (MPC-HC)",
            pronto=bool(status.mpchc_disponivel),
            detalhe="Pronto" if status.mpchc_disponivel else "Ausente",
        ),
        OnboardingItemVM(
            chave="tdl",
            titulo="Legendas (Tradutor)",
            pronto=bool(status.tradutor_disponivel),
            detalhe="Pronto" if status.tradutor_disponivel else "Ausente",
        ),
        OnboardingItemVM(
            chave="mkv",
            titulo="MKVToolNix (Empacotador)",
            pronto=bool(status.mkvtoolnix_disponivel),
            detalhe="Pronto" if status.mkvtoolnix_disponivel else "Ausente",
        ),
    )
    prontos = sum(1 for item in itens if item.pronto)
    total = len(itens)
    visivel = prontos < total
    return OnboardingBannerVM(
        visivel=visivel,
        titulo=f"Prepare o Omnime para começar ({prontos}/{total} prontos)",
        subtitulo=(
            "Baixe e configure automaticamente os utilitários que faltam em um único clique, "
            "sem precisar mexer em ajustes técnicos."
        ),
        itens=itens,
        prontos_count=prontos,
        total_count=total,
        texto_botao_primario="Preparar tudo automaticamente",
    )


def formatar_status_rodape_completo(status: SystemStatusDTO) -> str | None:
    """Retorna alerta coerente para o rodape quando qualquer servico essencial faltar."""
    alerta_qb = formatar_status_rodape_integracoes(status)
    if alerta_qb:
        return alerta_qb
    faltantes: list[str] = []
    if not status.mpchc_disponivel:
        faltantes.append("Player (MPC-HC)")
    if not status.tradutor_disponivel:
        faltantes.append("Tradutor de Legendas")
    if not status.mkvtoolnix_disponivel:
        faltantes.append("MKVToolNix")
    if not status.qbittorrent_online:
        faltantes.append("qBittorrent")
    if not faltantes:
        return None
    lista = ", ".join(faltantes)
    return f"Serviço(s) pendente(s): {lista} — clique em 'Configurar serviços' ou prepare no topo"
