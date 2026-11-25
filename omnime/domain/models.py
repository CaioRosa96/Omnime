"""Value Objects e Entidades imutaveis do dominio do Omnime."""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from types import MappingProxyType
from typing import Any, Mapping, Optional, Sequence
from .enums import EpisodeStatus, MediaType, ModoDownload, RecapPolicy
from .formatadores import atingiu_limiar_assistido, calcular_playback_ratio, gerar_episode_id


def normalizar_campos_perfil(
    preferred_groups: Sequence[str] = (),
    custom_aliases: Sequence[str] = (),
    start_from_episode: int | str = 1,
    modo_download: Any = "PADRAO",
    on_demand_janela: int | str = 3,
    faixa_inicio: int | str = 1,
    faixa_fim: Optional[int | str] = None,
    preferir_batch: Optional[bool] = None,
) -> dict[str, Any]:
    """Normaliza e sanitiza campos de SearchProfile e SearchProfileDTO."""
    modo = str(modo_download.value if hasattr(modo_download, "value") else modo_download or "PADRAO")
    fim_val = int(faixa_fim) if faixa_fim is not None else None
    batch_val = bool(preferir_batch) if preferir_batch is not None else None
    return {
        "preferred_groups": tuple(preferred_groups),
        "custom_aliases": tuple(custom_aliases),
        "start_from_episode": max(1, int(start_from_episode or 1)),
        "modo_download": modo,
        "on_demand_janela": max(1, int(on_demand_janela or 3)),
        "faixa_inicio": max(1, int(faixa_inicio or 1)),
        "faixa_fim": fim_val,
        "preferir_batch": batch_val,
    }


def resolver_preferir_batch(modo_download: Any, preferir_batch: Optional[bool]) -> bool:
    """Resolve a preferencia efetiva por batch aplicando default coerente por modo quando None."""
    if preferir_batch is not None:
        return bool(preferir_batch)
    modo_str = str(modo_download.value if hasattr(modo_download, "value") else modo_download or "PADRAO")
    return modo_str.strip().upper() in ("PADRAO", "FAIXA")


@dataclass(frozen=True, slots=True)
class MediaIdentity:
    """Identidade imutavel de uma obra de midia."""

    media_id: str
    canonical_title: str
    media_type: MediaType = MediaType.ANIME_TV
    external_ids: Mapping[str, int | str] = field(default_factory=dict)
    aliases: tuple[str, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        object.__setattr__(self, "external_ids", MappingProxyType(dict(self.external_ids)))
        object.__setattr__(self, "aliases", tuple(self.aliases))


@dataclass(frozen=True, slots=True)
class SearchProfile:
    """Perfil de busca e filtragem de releases para uma obra acompanhada."""

    preferred_groups: tuple[str, ...] = ("SubsPlease", "Erai-raws")
    resolution: str = "1080p"
    codec: str = "Qualquer"
    target_subtitle_lang: str = "pt-br"
    recap_policy: RecapPolicy = RecapPolicy.IGNORAR
    enable_whisper: bool = False
    custom_aliases: tuple[str, ...] = field(default_factory=tuple)
    start_from_episode: int = 1
    modo_download: ModoDownload | str = ModoDownload.PADRAO
    on_demand_janela: int = 3
    faixa_inicio: int = 1
    faixa_fim: Optional[int] = None
    preferir_batch: Optional[bool] = None

    def __post_init__(self) -> None:
        norm = normalizar_campos_perfil(
            preferred_groups=self.preferred_groups,
            custom_aliases=self.custom_aliases,
            start_from_episode=self.start_from_episode,
            modo_download=self.modo_download,
            on_demand_janela=self.on_demand_janela,
            faixa_inicio=self.faixa_inicio,
            faixa_fim=self.faixa_fim,
            preferir_batch=self.preferir_batch,
        )
        for campo, val in norm.items():
            object.__setattr__(self, campo, val)

    def to_dict(self) -> dict[str, Any]:
        """Converte o perfil para um dicionario serializavel em JSON."""
        return {
            "preferred_groups": list(self.preferred_groups),
            "resolution": self.resolution,
            "codec": self.codec,
            "target_subtitle_lang": self.target_subtitle_lang,
            "recap_policy": self.recap_policy.value,
            "enable_whisper": self.enable_whisper,
            "custom_aliases": list(self.custom_aliases),
            "start_from_episode": int(self.start_from_episode),
            "modo_download": str(self.modo_download),
            "on_demand_janela": int(self.on_demand_janela),
            "faixa_inicio": int(self.faixa_inicio),
            "faixa_fim": int(self.faixa_fim) if self.faixa_fim is not None else None,
            "preferir_batch": self.preferir_batch,
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> SearchProfile:
        """Reconstroi SearchProfile a partir de um dicionario/JSON decodificado."""
        recap_str = str(raw.get("recap_policy", RecapPolicy.IGNORAR.value))
        try:
            recap = RecapPolicy(recap_str)
        except ValueError:
            recap = RecapPolicy.IGNORAR

        pref_batch_raw = raw.get("preferir_batch")
        pref_batch = bool(pref_batch_raw) if pref_batch_raw is not None else None

        return cls(
            preferred_groups=tuple(raw.get("preferred_groups") or ("SubsPlease", "Erai-raws")),
            resolution=str(raw.get("resolution", "1080p")),
            codec=str(raw.get("codec", "Qualquer")),
            target_subtitle_lang=str(raw.get("target_subtitle_lang", "pt-br")),
            recap_policy=recap,
            enable_whisper=bool(raw.get("enable_whisper", False)),
            custom_aliases=tuple(raw.get("custom_aliases") or ()),
            start_from_episode=int(raw.get("start_from_episode", 1) or 1),
            modo_download=str(raw.get("modo_download", "PADRAO")),
            on_demand_janela=int(raw.get("on_demand_janela", 3) or 3),
            faixa_inicio=int(raw.get("faixa_inicio", 1) or 1),
            faixa_fim=int(raw["faixa_fim"]) if raw.get("faixa_fim") is not None else None,
            preferir_batch=pref_batch,
        )


@dataclass(frozen=True, slots=True)
class ReleaseCandidate:
    """Informacoes extraidas de um release candidato de torrent no indexador."""

    raw_title: str
    parsed_title: str
    episode_number: float
    is_recap: bool
    group: Optional[str]
    resolution: Optional[str]
    codec: Optional[str]
    magnet_url: str
    torrent_hash: str
    pub_date_utc: str
    size_bytes: int = 0
    is_batch: bool = False
    episode_start: Optional[float] = None
    episode_end: Optional[float] = None
    season_number: Optional[int] = None
    has_multi_sub: bool = False
    has_pt_sub: bool = False
    is_english_dub_only: bool = False


@dataclass(frozen=True, slots=True)
class TrackedEpisode:
    """Entidade imutavel de acompanhamento do ciclo de vida de um episodio."""

    episode_id: str
    anilist_id: int
    episode_number: float
    airing_at_utc: str
    status: EpisodeStatus = EpisodeStatus.AGUARDANDO_EXIBICAO
    torrent_hash: Optional[str] = None
    raw_file_path: Optional[str] = None
    processed_file_path: Optional[str] = None
    retry_count: int = 0
    playback_position_ms: int = 0
    duration_ms: int = 0
    is_watched: bool = False
    last_watched_at_utc: Optional[str] = None
    error_message: Optional[str] = None
    fonte_legenda: str = "PENDENTE"
    em_substituicao: bool = False

    @staticmethod
    def gerar_id(anilist_id: int, episode_number: float) -> str:
        """Gera o identificador canônico do episodio."""
        return gerar_episode_id(anilist_id, episode_number)

    @property
    def playback_ratio(self) -> float:
        return calcular_playback_ratio(self.playback_position_ms, self.duration_ms)

    def com_status(
        self,
        novo_status: EpisodeStatus,
        torrent_hash: Optional[str] = None,
        raw_file_path: Optional[str] = None,
        processed_file_path: Optional[str] = None,
        error_message: Optional[str] = None,
        fonte_legenda: Optional[str] = None,
        em_substituicao: Optional[bool] = None,
    ) -> TrackedEpisode:
        return replace(
            self,
            status=novo_status,
            torrent_hash=torrent_hash or self.torrent_hash,
            raw_file_path=raw_file_path or self.raw_file_path,
            processed_file_path=processed_file_path or self.processed_file_path,
            error_message=error_message,
            fonte_legenda=fonte_legenda if fonte_legenda is not None else self.fonte_legenda,
            em_substituicao=em_substituicao if em_substituicao is not None else self.em_substituicao,
        )

    def com_reproducao(
        self,
        position_ms: int,
        duration_ms: int,
        is_watched: Optional[bool] = None,
        last_watched_at_utc: Optional[str] = None,
    ) -> TrackedEpisode:
        watched_efetivo = (
            is_watched
            if is_watched is not None
            else atingiu_limiar_assistido(position_ms, duration_ms)
        )
        return replace(
            self,
            status=EpisodeStatus.ASSISTIDO if watched_efetivo else EpisodeStatus.EM_ANDAMENTO,
            playback_position_ms=position_ms,
            duration_ms=duration_ms,
            is_watched=watched_efetivo,
            last_watched_at_utc=last_watched_at_utc or self.last_watched_at_utc,
        )


@dataclass(frozen=True, slots=True)
class PostProcessRequest:
    """Requisicao enviada a porta do pos-processador (TradutorLegendas26 CLI)."""

    input_mkv_path: str
    output_dir: str
    canonical_anime_title: str
    anilist_id: Optional[int] = None
    target_lang: str = "pt-br"
    enable_whisper: bool = False
    skip_if_target_exists: bool = True
    overwrite: bool = True


@dataclass(frozen=True, slots=True)
class PostProcessResult:
    """Resultado retornado pelo pos-processador."""

    success: bool
    exit_code: int
    skipped_already_exists: bool
    should_retry: bool
    output_video_path: Optional[str]
    error_message: Optional[str] = None


@dataclass(frozen=True, slots=True)
class PlayerSessionStatus:
    """Estado instantaneo de uma sessao de reproducao no player."""

    is_running: bool
    filepath: Optional[str]
    position_ms: int
    duration_ms: int
    state: int  # 0=stopped, 1=paused, 2=playing


@dataclass(frozen=True, slots=True)
class ResultadoMigracaoBiblioteca:
    """Entidade de dominio com o resultado da verificacao de espaco e migracao da biblioteca."""

    success: bool
    has_enough_space: bool
    old_library_dir: str
    new_library_dir: str
    moved_files_count: int
    required_bytes: int
    available_bytes: int
    temp_downloads_dir: str
    message: str
    errors: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "errors", tuple(self.errors))


from .catalog_models import (  # noqa: E402
    ResultadoOtimizacaoBiblioteca as ResultadoOtimizacaoBiblioteca,
    ResultadoReconciliacaoBatch as ResultadoReconciliacaoBatch,
    SeasonCatalogEntry as SeasonCatalogEntry,
    TorrentFileEntry as TorrentFileEntry,
    TorrentStatus as TorrentStatus,
    TrackedMedia as TrackedMedia,
)

