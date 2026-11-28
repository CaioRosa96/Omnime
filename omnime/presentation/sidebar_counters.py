"""Contadores e projeção de estado visual da Sidebar (Zero-GUI)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Optional, Sequence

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
    status: SystemStatusDTO, paleta: Optional[Mapping[str, str | int]] = None
) -> SidebarStatusVM:
    """Projeta SystemStatusDTO nos rotulos e cores dos servicos monitorados."""
    cores = paleta if paleta is not None else TEMAS["escuro"]
    verde = str(cores["destaque_verde"])
    vermelho = str(cores["destaque_vermelho"])
    ambar = str(cores["destaque_ambar"])

    badges = {
        "qb": ("● Conectado", verde) if status.qbittorrent_online else ("● Offline", vermelho),
        "tdl": ("● Pronto", verde) if status.tradutor_disponivel else ("● Ausente", vermelho),
        "mpchc": ("● Pronto", verde) if status.mpchc_disponivel else ("● Ausente", vermelho),
        "scheduler": ("● Ativa", verde) if status.scheduler_ativo else ("● Pausada", ambar),
    }
    indisponivel = not (
        status.qbittorrent_online and status.tradutor_disponivel and status.mpchc_disponivel
    )
    return SidebarStatusVM(
        badges=badges,
        botao_scheduler_texto="Pausar Automação" if status.scheduler_ativo else "Retomar Automação",
        scheduler_ativo=bool(status.scheduler_ativo),
        algum_servico_indisponivel=indisponivel,
    )
