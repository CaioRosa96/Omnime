"""Eventos tipados de dominio/aplicacao e adaptador retrocompativel de callbacks."""
from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Union

from .domain.models import TrackedEpisode


@dataclass(frozen=True, slots=True)
class LogEmitido:
    """Evento de registro textual emitido pelo nucleo para a camada de apresentacao."""

    mensagem: str


@dataclass(frozen=True, slots=True)
class WatchlistAlterada:
    """Evento indicando inclusao, remocao ou recarga na Watchlist."""

    anilist_id: int | None = None


@dataclass(frozen=True, slots=True)
class EpisodioAtualizado:
    """Evento emitido quando um episodio sofre transicao de estado ou progresso."""

    episodio: TrackedEpisode


@dataclass(frozen=True, slots=True)
class CicloConcluido:
    """Evento emitido ao termino de um ciclo completo do scheduler."""

    resumo: Mapping[str, int]

    def __post_init__(self) -> None:
        object.__setattr__(self, "resumo", MappingProxyType(dict(self.resumo)))


AppEvent = Union[LogEmitido, WatchlistAlterada, EpisodioAtualizado, CicloConcluido]


def para_evento_tipado(nome: str, payload: Any = None) -> AppEvent | None:
    """Converte par legado (nome_evento, payload) no respectivo evento tipado."""
    if nome == "log" and isinstance(payload, str):
        return LogEmitido(mensagem=payload)
    if nome == "watchlist_alterada":
        aid = int(payload) if isinstance(payload, int) else None
        return WatchlistAlterada(anilist_id=aid)
    if nome == "episodio_atualizado" and isinstance(payload, TrackedEpisode):
        return EpisodioAtualizado(episodio=payload)
    if nome == "ciclo_concluido" and isinstance(payload, Mapping):
        return CicloConcluido(resumo={str(k): int(v) for k, v in payload.items()})
    return None


def para_evento_legado(evento: AppEvent) -> tuple[str, Any]:
    """Converte um AppEvent tipado para o formato legado (nome, payload)."""
    if isinstance(evento, LogEmitido):
        return "log", evento.mensagem
    if isinstance(evento, WatchlistAlterada):
        return "watchlist_alterada", evento.anilist_id
    if isinstance(evento, EpisodioAtualizado):
        return "episodio_atualizado", evento.episodio
    if isinstance(evento, CicloConcluido):
        return "ciclo_concluido", dict(evento.resumo)
    raise TypeError(f"Evento desconhecido: {evento!r}")


def adaptar_callback_legado(
    callback: Callable[[str, Any], None],
) -> Callable[[AppEvent], None]:
    """Envolve um callback legado (nome, payload) para consumir AppEvent tipado."""
    def _handler(evento: AppEvent) -> None:
        nome, payload = para_evento_legado(evento)
        callback(nome, payload)

    return _handler
