"""Contadores e projeção de estado visual da Sidebar (Zero-GUI)."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from .contracts import SystemStatusDTO, TrackedAnimeDTO
from .episode_card_presenter import ESTADOS_UI_EM_ANDAMENTO, ESTADOS_UI_PIPELINE_ATIVO
from .theme_tokens import TEMAS

ABAS_NAVEGACAO: tuple[tuple[str, str], ...] = (
    ("grade", "Grade Semanal"),
    ("watchlist", "Minha Watchlist"),
    ("em_andamento", "Prontos para Assistir"),
    ("downloads", "Downloads em Andamento"),
)

SERVICOS_UI: tuple[tuple[str, str], ...] = (
    ("qb", "qBittorrent"),
    ("tdl", "Tradutor de Legendas"),
    ("mkv", "MKVToolNix"),
    ("mpchc", "Player (MPC-HC)"),
    ("scheduler", "Busca Automática"),
)


@dataclass(frozen=True, slots=True)
class SidebarCounters:
    """Totais exibidos nos botoes de navegacao lateral."""

    total_grade: int
    total_watchlist: int
    downloads: int
    em_andamento: int

    def como_mapa(self) -> dict[str, int]:
        return {
            "grade": self.total_grade,
            "watchlist": self.total_watchlist,
            "em_andamento": self.em_andamento,
            "downloads": self.downloads,
        }


@dataclass(frozen=True, slots=True)
class SidebarStatusVM:
    """ViewModel com rotulos e cores dos indicadores de integracao da Sidebar."""

    badges: dict[str, tuple[str, str]]
    botao_scheduler_texto: str
    scheduler_ativo: bool
    algum_servico_indisponivel: bool = False


def calcular_contadores_sidebar(
    total_grade: int, animes: Sequence[TrackedAnimeDTO]
) -> SidebarCounters:
    """Calcula os totais da barra lateral a partir da grade e da watchlist."""
    em_andamento = 0
    downloads = 0
    for anime in animes:
        for ep in anime.episodes:
            st = str(ep.status).upper()
            if st in ESTADOS_UI_EM_ANDAMENTO or (ep.playback_position_ms > 0 and not ep.is_watched):
                em_andamento += 1
            elif st in ESTADOS_UI_PIPELINE_ATIVO:
                downloads += 1
    return SidebarCounters(
        total_grade=int(total_grade),
        total_watchlist=len(animes),
        downloads=downloads,
        em_andamento=em_andamento,
    )


def formatar_rotulo_aba_sidebar(rotulo_base: str, quantidade: int) -> str:
    """Formata o rotulo de uma aba lateral incluindo contador quando positivo."""
    return f"{rotulo_base} ({quantidade})" if quantidade > 0 else rotulo_base


def apresentar_status_sidebar(
    status: SystemStatusDTO, paleta: Mapping[str, str | int] | None = None
) -> SidebarStatusVM:
    """Projeta SystemStatusDTO nos rotulos e cores dos servicos monitorados."""
    cores = paleta if paleta is not None else TEMAS["escuro"]
    verde = str(cores["destaque_verde"])
    vermelho = str(cores["destaque_vermelho"])
    ambar = str(cores["destaque_ambar"])

    badges = {
        "qb": _formatar_badge_qb(status, verde, vermelho, ambar),
        "tdl": ("● Pronto", verde) if status.tradutor_disponivel else ("● Ausente", vermelho),
        "mkv": ("● Pronto", verde) if status.mkvtoolnix_disponivel else ("● Ausente", vermelho),
        "mpchc": ("● Pronto", verde) if status.mpchc_disponivel else ("● Ausente", vermelho),
        "scheduler": ("● Ativa", verde) if status.scheduler_ativo else ("● Pausada", ambar),
    }
    indisponivel = not (
        status.qbittorrent_online
        and status.tradutor_disponivel
        and status.mkvtoolnix_disponivel
        and status.mpchc_disponivel
    )
    return SidebarStatusVM(
        badges=badges,
        botao_scheduler_texto="Pausar Automação" if status.scheduler_ativo else "Retomar Automação",
        scheduler_ativo=bool(status.scheduler_ativo),
        algum_servico_indisponivel=indisponivel,
    )


def _formatar_badge_qb(
    status: SystemStatusDTO, verde: str, vermelho: str, ambar: str
) -> tuple[str, str]:
    if status.qbittorrent_online:
        return ("● Conectado", verde)
    cod = str(getattr(status, "qbittorrent_status_codigo", "") or "").strip().lower()
    if cod == "nao_instalado":
        return ("● Não instalado", vermelho)
    if cod == "auth_invalida":
        return ("● Erro login", vermelho)
    if cod == "ip_banido":
        return ("● IP bloqueado", ambar)
    if cod == "porta_outro_servico":
        return ("● Porta ocupada", vermelho)
    if cod == "timeout":
        return ("● Timeout", ambar)
    return ("● Offline", vermelho)
