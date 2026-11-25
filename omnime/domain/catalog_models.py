"""Value Objects imutaveis de fronteira para catalogo, torrents e obras acompanhadas."""
from __future__ import annotations

from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import Any, Mapping, Optional

from .models import SearchProfile


@dataclass(frozen=True, slots=True)
class TorrentFileEntry:
    """Entrada imutavel de arquivo individual pertencente a um torrent."""

    index: int
    relative_path: str
    full_path: str
    size_bytes: int
    progress: float = 0.0
    priority: int = 1

    def __post_init__(self) -> None:
        object.__setattr__(self, "index", int(self.index))
        object.__setattr__(self, "relative_path", str(self.relative_path or ""))
        object.__setattr__(self, "full_path", str(self.full_path or ""))
        object.__setattr__(self, "size_bytes", max(0, int(self.size_bytes or 0)))
        prog = max(0.0, min(1.0, float(self.progress or 0.0)))
        object.__setattr__(self, "progress", prog)
        object.__setattr__(self, "priority", int(self.priority if self.priority is not None else 1))


@dataclass(frozen=True, slots=True)
class ResultadoReconciliacaoBatch:
    """Resultado imutavel da reconciliacao local de pacotes de temporada (Batches)."""

    anilist_id: int
    arquivos_mapeados: int = 0
    episodios_corrigidos: int = 0
    episodios_atualizados_pt: int = 0
    episodios_vinculados: int = 0
    mensagem: str = ""


@dataclass(frozen=True, slots=True)
class ResultadoOtimizacaoBiblioteca:
    """Resultado imutavel da deduplicacao NTFS via hardlinks na Biblioteca."""

    arquivos_verificados: int = 0
    hardlinks_criados: int = 0
    bytes_economizados: int = 0
    ja_hardlinks: int = 0
    ignorados_diferentes: int = 0
    erros: tuple[str, ...] = ()
    mensagem: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "erros", tuple(self.erros))


@dataclass(frozen=True, slots=True)
class TorrentStatus:
    """Snapshot imutavel do estado e progresso de um torrent."""

    hash: str
    name: str = ""
    state: str = ""
    progress: float = 0.0
    save_path: str = ""
    content_path: str = ""
    amount_left: int = 0

    def __post_init__(self) -> None:
        object.__setattr__(self, "hash", str(self.hash or "").strip().lower())
        prog = max(0.0, min(1.0, float(self.progress or 0.0)))
        object.__setattr__(self, "progress", prog)
        object.__setattr__(self, "amount_left", int(self.amount_left or 0))


@dataclass(frozen=True, slots=True)
class TrackedMedia:
    """Entidade de dominio imutavel representando uma obra acompanhada na Watchlist."""

    anilist_id: int
    canonical_title: str
    profile: SearchProfile
    title_romaji: Optional[str] = None
    title_english: Optional[str] = None
    title_native: Optional[str] = None
    total_episodes: Optional[int] = None
    studio: Optional[str] = None
    cover_url: Optional[str] = None
    cover_local_path: Optional[str] = None


@dataclass(frozen=True, slots=True)
class SeasonCatalogEntry:
    """Entrada imutavel de catalogo da temporada ou busca global de obras."""

    anilist_id: int
    canonical_title: str
    mal_id: Optional[int] = None
    subtitle_romaji: Optional[str] = None
    english_title: Optional[str] = None
    aliases: tuple[str, ...] = ()
    studio: Optional[str] = None
    episodes: Optional[int] = None
    status: Optional[str] = None
    synopsis_short: str = ""
    cover_url: Optional[str] = None
    cover_local_path: Optional[str] = None
    next_episode_number: Optional[int] = None
    next_airing_at_utc: Optional[str] = None
    weekday_index: int = 0
    airing_time_local: str = "--:--"
    airing_schedule: tuple[Mapping[str, Any], ...] = ()
    is_tracked: bool = False
    is_delayed: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "anilist_id", int(self.anilist_id))
        object.__setattr__(self, "aliases", tuple(self.aliases))
        slots = tuple(
            MappingProxyType(dict(node))
            for node in (self.airing_schedule or ())
            if isinstance(node, Mapping)
        )
        object.__setattr__(self, "airing_schedule", slots)

    def com_tracked(self, is_tracked: bool) -> SeasonCatalogEntry:
        """Retorna copia da entrada com flag de acompanhamento atualizada."""
        return replace(self, is_tracked=bool(is_tracked))

    def to_dict(self) -> dict[str, Any]:
        """Serializa a entrada de catalogo para persistencia em cache JSON."""
        return {
            "anilist_id": self.anilist_id,
            "mal_id": self.mal_id,
            "canonical_title": self.canonical_title,
            "subtitle_romaji": self.subtitle_romaji,
            "english_title": self.english_title,
            "aliases": list(self.aliases),
            "studio": self.studio,
            "episodes": self.episodes,
            "status": self.status,
            "synopsis_short": self.synopsis_short,
            "cover_url": self.cover_url,
            "cover_local_path": self.cover_local_path,
            "next_episode_number": self.next_episode_number,
            "next_airing_at_utc": self.next_airing_at_utc,
            "weekday_index": self.weekday_index,
            "airing_time_local": self.airing_time_local,
            "airing_schedule": [dict(node) for node in self.airing_schedule],
            "is_tracked": self.is_tracked,
            "is_delayed": self.is_delayed,
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any], default_id: Optional[int] = None) -> SeasonCatalogEntry:
        """Reconstroi SeasonCatalogEntry a partir de mapeamento ou cache JSON."""
        aid_raw = raw.get("anilist_id")
        aid = int(aid_raw) if aid_raw is not None else int(default_id or 0)
        return cls(
            anilist_id=aid,
            mal_id=int(raw["mal_id"]) if raw.get("mal_id") is not None else None,
            canonical_title=str(raw.get("canonical_title") or f"AniList {aid}"),
            subtitle_romaji=raw.get("subtitle_romaji"),
            english_title=raw.get("english_title"),
            aliases=tuple(str(a) for a in (raw.get("aliases") or ())),
            studio=raw.get("studio"),
            episodes=int(raw["episodes"]) if raw.get("episodes") is not None else None,
            status=raw.get("status"),
            synopsis_short=str(raw.get("synopsis_short") or ""),
            cover_url=raw.get("cover_url"),
            cover_local_path=raw.get("cover_local_path"),
            next_episode_number=(
                int(raw["next_episode_number"]) if raw.get("next_episode_number") is not None else None
            ),
            next_airing_at_utc=raw.get("next_airing_at_utc"),
            weekday_index=int(raw.get("weekday_index") or 0),
            airing_time_local=str(raw.get("airing_time_local") or "--:--"),
            airing_schedule=tuple(raw.get("airing_schedule") or ()),
            is_tracked=bool(raw.get("is_tracked", False)),
            is_delayed=bool(raw.get("is_delayed", False)),
        )
