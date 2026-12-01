"""Porta abstrata de persistencia de obras acompanhadas, aliases e episodios."""
from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol, runtime_checkable

from ..domain.enums import EpisodeStatus
from ..domain.models import SearchProfile, TrackedEpisode, TrackedMedia


@runtime_checkable
class RepositoryPort(Protocol):
    """Contrato formal para repositorios de persistencia do dominio do Omnime."""

    def salvar_obra(
        self,
        anilist_id: int,
        canonical_title: str,
        profile: SearchProfile,
        title_romaji: str | None = None,
        title_english: str | None = None,
        title_native: str | None = None,
        total_episodes: int | None = None,
        studio: str | None = None,
        cover_url: str | None = None,
        cover_local_path: str | None = None,
    ) -> None: ...

    def remover_obra(self, anilist_id: int) -> bool: ...

    def obter_obra(self, anilist_id: int) -> TrackedMedia | None: ...

    def listar_obras(self) -> list[TrackedMedia]: ...

    def adicionar_aliases(self, anilist_id: int, aliases: Sequence[str]) -> None: ...

    def obter_aliases(self, anilist_id: int) -> list[str]: ...

    def salvar_episodio(self, ep: TrackedEpisode) -> None: ...

    def obter_episodio(self, episode_id: str) -> TrackedEpisode | None: ...

    def obter_episodio_por_numero(self, anilist_id: int, episode_number: float) -> TrackedEpisode | None: ...

    def listar_episodios(
        self,
        anilist_id: int | None = None,
        status: EpisodeStatus | None = None,
    ) -> list[TrackedEpisode]: ...

    def listar_episodios_agrupados(self) -> dict[int, list[TrackedEpisode]]: ...

    def atualizar_reproducao(
        self,
        episode_id: str,
        position_ms: int,
        duration_ms: int,
        is_watched: bool | None = None,
    ) -> bool: ...

    def limpar_arquivo_processado(self, episode_id: str, limpar_raw: bool = False) -> bool: ...

    def checkpoint_wal(self) -> None: ...

    def encerrar(self) -> None: ...
