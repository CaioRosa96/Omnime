"""Value Objects e Entidades imutaveis do dominio do Omnime."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from types import MappingProxyType
from typing import Any

from .enums import EpisodeStatus, MediaType, ModoDownload, RecapPolicy
from .formatadores import atingiu_limiar_assistido, calcular_playback_ratio, gerar_episode_id


def normalizar_campos_perfil(
    preferred_groups: Sequence[str] = (),
    custom_aliases: Sequence[str] = (),
    start_from_episode: int | str = 1,
    modo_download: Any = "PADRAO",
    on_demand_janela: int | str = 3,
    faixa_inicio: int | str = 1,
    faixa_fim: int | str | None = None,
    preferir_batch: bool | None = None,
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


def resolver_preferir_batch(modo_download: Any, preferir_batch: bool | None) -> bool:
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
    faixa_fim: int | None = None
    preferir_batch: bool | None = None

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
    group: str | None
    resolution: str | None
    codec: str | None
    magnet_url: str
    torrent_hash: str
    pub_date_utc: str
    size_bytes: int = 0
    is_batch: bool = False
    episode_start: float | None = None
    episode_end: float | None = None
    season_number: int | None = None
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
    torrent_hash: str | None = None
    raw_file_path: str | None = None
    processed_file_path: str | None = None
    retry_count: int = 0
    playback_position_ms: int = 0
    duration_ms: int = 0
    is_watched: bool = False
    last_watched_at_utc: str | None = None
    error_message: str | None = None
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
        torrent_hash: str | None = None,
        raw_file_path: str | None = None,
        processed_file_path: str | None = None,
        error_message: str | None = None,
        fonte_legenda: str | None = None,
        em_substituicao: bool | None = None,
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
        is_watched: bool | None = None,
        last_watched_at_utc: str | None = None,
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
    anilist_id: int | None = None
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
    output_video_path: str | None
    error_message: str | None = None


@dataclass(frozen=True, slots=True)
class PlayerSessionStatus:
    """Estado instantaneo de uma sessao de reproducao no player."""

    is_running: bool
    filepath: str | None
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


@dataclass(frozen=True, slots=True)
class DiagnosticoArmazenamentoDisco:
    """Snapshot deduplicado do uso de disco entre Biblioteca e downloads temporarios."""

    bytes_biblioteca: int = 0
    bytes_downloads: int = 0
    bytes_livres_volume: int = 0
    arquivos_temp_assistidos: int = 0
    bytes_temp_assistidos: int = 0
    arquivos_temp_orfaos: int = 0
    bytes_temp_orfaos: int = 0
    arquivos_biblioteca_orfaos: int = 0
    bytes_biblioteca_orfaos: int = 0
    possui_temp_legado: bool = False

    @property
    def arquivos_sobras_temp(self) -> int:
        """Total de arquivos removiveis em pastas temporarias de download."""
        return self.arquivos_temp_assistidos + self.arquivos_temp_orfaos

    @property
    def bytes_sobras_temp(self) -> int:
        """Total de bytes removiveis em pastas temporarias de download."""
        return self.bytes_temp_assistidos + self.bytes_temp_orfaos


@dataclass(frozen=True, slots=True)
class ResultadoLimpezaSobrasDisco:
    """Resultado consolidado da limpeza seletiva de sobras e orfaos em disco."""

    arquivos_temp_removidos: int = 0
    bytes_temp_liberados: int = 0
    arquivos_biblioteca_removidos: int = 0
    bytes_biblioteca_liberados: int = 0
    episodios_atualizados: int = 0
    pastas_vazias_removidas: int = 0
    bloqueados: tuple[str, ...] = ()
    erros: tuple[str, ...] = ()
    mensagem: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "bloqueados", tuple(self.bloqueados))
        object.__setattr__(self, "erros", tuple(self.erros))


from .catalog_models import (  # noqa: E402
    ResultadoOtimizacaoBiblioteca as ResultadoOtimizacaoBiblioteca,
    ResultadoReconciliacaoBatch as ResultadoReconciliacaoBatch,
    SeasonCatalogEntry as SeasonCatalogEntry,
    TorrentFileEntry as TorrentFileEntry,
    TorrentStatus as TorrentStatus,
    TrackedMedia as TrackedMedia,
)

