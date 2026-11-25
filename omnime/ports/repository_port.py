"""Porta abstrata de persistencia de obras acompanhadas, aliases e episodios."""
from __future__ import annotations

from typing import Optional, Protocol, Sequence, runtime_checkable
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
        title_romaji: Optional[str] = None,
        title_english: Optional[str] = None,
        title_native: Optional[str] = None,
        total_episodes: Optional[int] = None,
        studio: Optional[str] = None,
        cover_url: Optional[str] = None,
        cover_local_path: Optional[str] = None,
    ) -> None: ...

    def remover_obra(self, anilist_id: int) -> bool: ...

    def obter_obra(self, anilist_id: int) -> Optional[TrackedMedia]: ...

    def listar_obras(self) -> list[TrackedMedia]: ...

    def adicionar_aliases(self, anilist_id: int, aliases: Sequence[str]) -> None: ...

    def obter_aliases(self, anilist_id: int) -> list[str]: ...

    def salvar_episodio(self, ep: TrackedEpisode) -> None: ...

    def obter_episodio(self, episode_id: str) -> Optional[TrackedEpisode]: ...

    def obter_episodio_por_numero(self, anilist_id: int, episode_number: float) -> Optional[TrackedEpisode]: ...

    def listar_episodios(
        self,
        anilist_id: Optional[int] = None,
        status: Optional[EpisodeStatus] = None,
    ) -> list[TrackedEpisode]: ...

    def listar_episodios_agrupados(self) -> dict[int, list[TrackedEpisode]]: ...

    def atualizar_reproducao(
        self,
        episode_id: str,
        position_ms: int,
        duration_ms: int,
        is_watched: Optional[bool] = None,
    ) -> bool: ...

    def limpar_arquivo_processado(self, episode_id: str, limpar_raw: bool = False) -> bool: ...

    def checkpoint_wal(self) -> None: ...

    def encerrar(self) -> None: ...
