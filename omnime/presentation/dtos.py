"""Constantes, enums e DTOs imutaveis agnosticos a toolkit para Presentation e View."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType
from typing import Any

from ..domain.formatadores import calcular_playback_ratio
from ..domain.models import normalizar_campos_perfil

TOOL_MPCHC = "mpchc"
TOOL_TRADUTOR = "tradutor"
TOOL_QBITTORRENT = "qbittorrent"
TOOL_MKVTOOLNIX = "mkvtoolnix"
TOOL_MODE_PORTATIL = "portatil"
TOOL_MODE_WINGET = "winget"


class EpisodeUiStatus(StrEnum):
    """Estados normalizados de exibicao de um episodio na camada de interface."""

    AGUARDANDO = "AGUARDANDO"
    BUSCANDO = "BUSCANDO"
    BAIXANDO = "BAIXANDO"
    TRADUZINDO = "TRADUZINDO"
    PRONTO = "PRONTO"
    EM_ANDAMENTO = "EM_ANDAMENTO"
    ASSISTIDO = "ASSISTIDO"
    ERRO = "ERRO"


@dataclass(frozen=True, slots=True)
class SearchProfileDTO:
    """DTO de configuracao de perfil de busca para a interface."""

    preferred_groups: tuple[str, ...] = ("SubsPlease", "Erai-raws")
    resolution: str = "1080p"
    codec: str = "Qualquer"
    target_subtitle_lang: str = "pt-br"
    recap_policy: str = "ignorar"
    enable_whisper: bool = False
    custom_aliases: tuple[str, ...] = ()
    start_from_episode: int = 1
    modo_download: str = "PADRAO"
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


@dataclass(frozen=True, slots=True)
class AnimeSeasonCardDTO:
    """DTO para renderizacao de um anime na Grade Semanal da temporada."""

    anilist_id: int
    canonical_title: str
    subtitle_romaji: str | None
    studio: str | None
    weekday_index: int
    airing_time_local: str
    next_episode_number: int | None
    total_episodes: int | None
    cover_local_path: str | None
    is_tracked: bool = False
    is_delayed: bool = False
    synopsis_short: str = ""
    synopsis_pt: str | None = None


@dataclass(frozen=True, slots=True)
class ReleaseCandidateDTO:
    """DTO imutavel de release candidato exibido para confirmacao na interface."""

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
class EpisodeViewDTO:
    """DTO para renderizacao de um card de episodio na Watchlist."""

    episode_id: str
    anilist_id: int
    episode_number: float
    title: str
    airing_at_local_str: str
    status: EpisodeUiStatus | str
    download_progress: float = 0.0
    playback_position_ms: int = 0
    duration_ms: int = 0
    is_watched: bool = False
    processed_file_path: str | None = None
    error_message: str | None = None
    raw_file_path: str | None = None
    fonte_legenda: str = "PENDENTE"
    em_substituicao: bool = False
    pode_buscar_pt: bool = False
    retry_count: int = 0
    torrent_hash: str | None = None
    airing_at_utc: str = ""
    em_batch: bool = False
    file_size_bytes: int = 0
    anime_disk_usage_bytes: int | None = None
    anime_watched_disk_usage_bytes: int | None = None

    @property
    def playback_ratio(self) -> float:
        return calcular_playback_ratio(self.playback_position_ms, self.duration_ms)


@dataclass(frozen=True, slots=True)
class TrackedAnimeDTO:
    """DTO para agrupamento de anime seguido na Watchlist com seus episodios."""

    anilist_id: int
    canonical_title: str
    cover_local_path: str | None
    total_episodes: int | None
    profile: SearchProfileDTO
    episodes: tuple[EpisodeViewDTO, ...] = field(default_factory=tuple)
    disk_usage_bytes: int = 0
    watched_disk_usage_bytes: int = 0

    def __post_init__(self) -> None:
        object.__setattr__(self, "episodes", tuple(self.episodes))


@dataclass(frozen=True, slots=True)
class SystemStatusDTO:
    """DTO de status das integracoes e servicos externos."""

    qbittorrent_online: bool
    tradutor_disponivel: bool
    mpchc_disponivel: bool
    scheduler_ativo: bool
    active_player_episode_id: str | None = None
    qbittorrent_status_codigo: str = ""
    qbittorrent_status_detalhe: str = ""
    qbittorrent_modo: str = "gerenciado"
    mkvtoolnix_disponivel: bool = True


@dataclass(frozen=True, slots=True)
class AppConfigDTO:
    """DTO para leitura e persistencia das configuracoes na tela de configuracoes."""

    library_dir: str
    tradutor_exe_path: str
    mpchc_exe_path: str
    qb_url: str
    qb_username: str
    qb_password: str
    auto_delete_watched_video: bool = False
    tradutor_python_path: str | None = None
    dev_mode: bool = False
    temp_downloads_dir: str = ""
    auto_translate_synopses: bool = True
    shortcuts: Mapping[str, str] = field(default_factory=dict)
    qb_modo: str = "gerenciado"
    qb_exe_path: str = ""
    qb_profile_dir: str = ""
    qb_encerrar_ao_sair: bool = True
    onboarding_dispensado: bool = False
    verificar_atualizacoes_auto: bool = True
    versao_atualizacao_ignorada: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "shortcuts", MappingProxyType(dict(self.shortcuts or {})))


@dataclass(frozen=True, slots=True)
class LibraryOptimizationResultDTO:
    """DTO imutavel com resultado da deduplicacao de hardlinks NTFS na Biblioteca."""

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
class LibraryMigrationResultDTO:
    """DTO com o resultado da verificacao de espaco e migracao da pasta da Biblioteca."""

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
class ToolActionResultDTO:
    """Resultado imutavel da deteccao ou instalacao de uma ferramenta externa."""

    sucesso: bool
    caminho: str = ""
    mensagem: str = ""
    python_path: str | None = None


ResultadoAcaoFerramenta = ToolActionResultDTO


@dataclass(frozen=True, slots=True)
class DiagnosticoSistemaDTO:
    """DTO imutavel com relatorio tecnico estruturado e livre de segredos."""

    versao_app: str = ""
    sistema_operacional: str = ""
    python_versao: str = ""
    dev_mode: bool = False
    nivel_log: str = "INFO"
    caminhos: Mapping[str, str] = field(default_factory=dict)
    arquivos_config: Mapping[str, Any] = field(default_factory=dict)
    integracoes: Mapping[str, Any] = field(default_factory=dict)
    banco: Mapping[str, Any] = field(default_factory=dict)
    cache_disco: Mapping[str, int] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "caminhos", MappingProxyType(dict(self.caminhos)))
        object.__setattr__(self, "arquivos_config", MappingProxyType(dict(self.arquivos_config)))
        object.__setattr__(self, "integracoes", MappingProxyType(dict(self.integracoes)))
        object.__setattr__(self, "banco", MappingProxyType(dict(self.banco)))
        object.__setattr__(self, "cache_disco", MappingProxyType(dict(self.cache_disco)))


@dataclass(frozen=True, slots=True)
class CacheCleanupResultDTO:
    """DTO imutavel com contadores resultantes da limpeza de cache em disco."""

    capas_removidas: int = 0
    cache_temporada_removido: int = 0
    sinopses_removidas: int = 0


@dataclass(frozen=True, slots=True)
class WatchedCleanupResultDTO:
    """DTO imutavel com resumo da limpeza de videos assistidos de uma obra."""

    anilist_id: int
    arquivos_removidos: int = 0
    bytes_liberados: int = 0
    mensagem: str = ""


@dataclass(frozen=True, slots=True)
class BatchReconciliationResultDTO:
    """DTO imutavel com o resumo da reconciliacao local de arquivos Batch de uma obra."""

    anilist_id: int
    arquivos_mapeados: int = 0
    episodios_corrigidos: int = 0
    episodios_atualizados_pt: int = 0
    episodios_vinculados: int = 0
    mensagem: str = ""


@dataclass(frozen=True, slots=True)
class UpdateInfoDTO:
    """DTO imutavel de estado de atualizacao do Omnime ou de utilitario sidecar."""

    alvo: str
    versao_atual: str
    versao_disponivel: str = ""
    disponivel: bool = False
    pode_auto_atualizar: bool = False
    url_release: str = ""
    notas_resumo: str = ""
    erro: str = ""
    codigo_erro: str = ""
    sha256_disponivel: bool = False
    modo_execucao: str = "source"


@dataclass(frozen=True, slots=True)
class DiskStorageSummaryDTO:
    """DTO imutavel com resumo de uso de espaco e sobras limpaveis em disco."""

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
class OrphanCleanupResultDTO:
    """DTO imutavel com o resultado da limpeza seletiva de sobras e orfaos."""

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
