"""Contratos e DTOs imutaveis agnosticos a toolkit entre Presentation/View e Controller."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType
from typing import Any, Callable, Mapping, Optional, Protocol, runtime_checkable

from ..domain.formatadores import calcular_playback_ratio
from ..domain.models import normalizar_campos_perfil

TOOL_MPCHC = "mpchc"
TOOL_TRADUTOR = "tradutor"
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


@dataclass(frozen=True, slots=True)
class AnimeSeasonCardDTO:
    """DTO para renderizacao de um anime na Grade Semanal da temporada."""

    anilist_id: int
    canonical_title: str
    subtitle_romaji: Optional[str]
    studio: Optional[str]
    weekday_index: int
    airing_time_local: str
    next_episode_number: Optional[int]
    total_episodes: Optional[int]
    cover_local_path: Optional[str]
    is_tracked: bool = False
    is_delayed: bool = False
    synopsis_short: str = ""


@dataclass(frozen=True, slots=True)
class ReleaseCandidateDTO:
    """DTO imutavel de release candidato exibido para confirmacao na interface."""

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
    processed_file_path: Optional[str] = None
    error_message: Optional[str] = None
    raw_file_path: Optional[str] = None
    fonte_legenda: str = "PENDENTE"
    em_substituicao: bool = False
    pode_buscar_pt: bool = False
    retry_count: int = 0
    torrent_hash: Optional[str] = None
    airing_at_utc: str = ""
    em_batch: bool = False

    @property
    def playback_ratio(self) -> float:
        return calcular_playback_ratio(self.playback_position_ms, self.duration_ms)


@dataclass(frozen=True, slots=True)
class TrackedAnimeDTO:
    """DTO para agrupamento de anime seguido na Watchlist com seus episodios."""

    anilist_id: int
    canonical_title: str
    cover_local_path: Optional[str]
    total_episodes: Optional[int]
    profile: SearchProfileDTO
    episodes: tuple[EpisodeViewDTO, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        object.__setattr__(self, "episodes", tuple(self.episodes))


@dataclass(frozen=True, slots=True)
class SystemStatusDTO:
    """DTO de status das integracoes e servicos externos."""

    qbittorrent_online: bool
    tradutor_disponivel: bool
    mpchc_disponivel: bool
    scheduler_ativo: bool
    active_player_episode_id: Optional[str] = None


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
    tradutor_python_path: Optional[str] = None
    dev_mode: bool = False
    temp_downloads_dir: str = ""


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
    python_path: Optional[str] = None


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


@dataclass(frozen=True, slots=True)
class BatchReconciliationResultDTO:
    """DTO imutavel com o resumo da reconciliacao local de arquivos Batch de uma obra."""

    anilist_id: int
    arquivos_mapeados: int = 0
    episodios_corrigidos: int = 0
    episodios_atualizados_pt: int = 0
    episodios_vinculados: int = 0
    mensagem: str = ""


@runtime_checkable
class CatalogoControllerPort(Protocol):
    """Operacoes de catalogo de temporada, busca textual e Watchlist."""

    def sync_season(self, season: Optional[str] = None, year: Optional[int] = None) -> None: ...
    def add_to_watchlist(self, anilist_id: int, profile: SearchProfileDTO) -> None: ...
    def update_search_profile(self, anilist_id: int, profile: SearchProfileDTO) -> None: ...
    def remove_from_watchlist(self, anilist_id: int) -> None: ...
    def buscar_animes_por_texto(
        self, query: str, ao_concluir: Optional[Callable[[list[AnimeSeasonCardDTO]], None]] = None
    ) -> None: ...
    def reconciliar_batch_obra(
        self,
        anilist_id: int,
        ao_concluir: Optional[Callable[[BatchReconciliationResultDTO], None]] = None,
    ) -> None: ...


@runtime_checkable
class EpisodiosControllerPort(Protocol):
    """Operacoes sobre episodios individuais, player e legendas PT."""

    def trigger_episode_search(self, episode_id: str, forcar_futuro: bool = False) -> None: ...
    def resetar_erro_episodio(self, episode_id: str) -> None: ...
    def force_episode_translation(self, episode_id: str) -> None: ...
    def play_episode(self, episode_id: str, from_beginning: bool = False) -> None: ...
    def toggle_episode_watched(self, episode_id: str, watched: bool) -> None: ...
    def concluir_episodio(
        self, episode_id: str, excluir_video: bool = False, sempre_excluir: bool = False
    ) -> None: ...
    def open_episode_folder(self, episode_id: str) -> None: ...
    def buscar_versao_pt(
        self,
        episode_id: str,
        ao_concluir: Optional[Callable[[Optional[ReleaseCandidateDTO], Optional[str]], None]] = None,
    ) -> None: ...
    def confirmar_substituicao_pt(self, episode_id: str, candidato: ReleaseCandidateDTO) -> None: ...
    def cancelar_substituicao_pt(self, episode_id: str) -> None: ...


@runtime_checkable
class ConfiguracaoControllerPort(Protocol):
    """Operacoes de configuracoes, tema visual, ferramentas e links externos."""

    def save_settings(self, config: AppConfigDTO) -> None: ...
    def get_current_settings(self) -> AppConfigDTO: ...
    def refresh_system_status(self) -> None: ...
    def salvar_tema(self, tema: str) -> None: ...
    def registrar_caminho_ferramenta(
        self, tipo: str, caminho: str, python_path: Optional[str] = None
    ) -> None: ...
    def abrir_url_externa(self, url: str) -> None: ...
    def otimizar_hardlinks_biblioteca(
        self, ao_concluir: Optional[Callable[[LibraryOptimizationResultDTO], None]] = None
    ) -> None: ...
    def migrar_temp_downloads_legado(
        self, ao_concluir: Optional[Callable[[LibraryMigrationResultDTO], None]] = None
    ) -> None: ...


@runtime_checkable
class FerramentasControllerPort(Protocol):
    """Operacoes de deteccao e provisionamento de ferramentas externas."""

    def detectar_ferramenta(
        self, tipo: str, ao_concluir: Optional[Callable[[ToolActionResultDTO], None]] = None
    ) -> None: ...
    def obter_ferramenta(
        self,
        tipo: str,
        modo: str,
        ao_progredir: Callable[[float, str], None],
        ao_concluir: Callable[[ToolActionResultDTO], None],
    ) -> None: ...


@runtime_checkable
class DiagnosticoControllerPort(Protocol):
    """Operacoes de diagnostico, logs, atalhos de pastas e limpeza de cache."""

    def open_logs_folder(self) -> None: ...
    def abrir_pasta_banco(self) -> None: ...
    def abrir_pasta_cache(self) -> None: ...
    def definir_nivel_log(self, nivel: str) -> None: ...
    def obter_diagnostico_sistema(
        self, ao_concluir: Optional[Callable[[DiagnosticoSistemaDTO], None]] = None
    ) -> None: ...
    def limpar_cache_temporada_e_capas(
        self, ao_concluir: Optional[Callable[[CacheCleanupResultDTO], None]] = None
    ) -> None: ...


@runtime_checkable
class CicloVidaControllerPort(Protocol):
    """Operacoes de inicializacao, scheduler e encerramento da aplicacao."""

    def load_initial_data(self) -> None: ...
    def trigger_scheduler_cycle(self) -> None: ...
    def toggle_scheduler(self, enabled: bool) -> None: ...
    def on_closing(self) -> None: ...


@runtime_checkable
class ControladorViewPort(
    CatalogoControllerPort,
    EpisodiosControllerPort,
    ConfiguracaoControllerPort,
    FerramentasControllerPort,
    DiagnosticoControllerPort,
    CicloVidaControllerPort,
    Protocol,
):
    """Contrato completo agregado do controlador consumido pela View principal."""


@runtime_checkable
class InterfaceGraficaPort(Protocol):
    """Metodos thread-safe e agnosticos a toolkit que o ControladorApp chama na View."""

    def set_controller(self, controller: ControladorViewPort) -> None: ...
    def render_season_schedule(self, cards: list[AnimeSeasonCardDTO]) -> None: ...
    def render_watchlist(self, animes: list[TrackedAnimeDTO]) -> None: ...
    def update_episode_card(self, episode: EpisodeViewDTO) -> None: ...
    def update_cover_image(self, anilist_id: int, image_path: str) -> None: ...
    def update_system_status(self, status: SystemStatusDTO) -> None: ...
    def log(self, msg: str) -> None: ...
    def update_progress(self, current: int, total: int, status_msg: Optional[str] = None) -> None: ...
    def show_library_migration_notice(self, result: LibraryMigrationResultDTO) -> None: ...
    def set_dev_mode(self, enabled: bool) -> None: ...
    def dispatch(self, callback: Callable[[], None]) -> None: ...
    def schedule(self, delay_ms: int, callback: Callable[[], None]) -> Any: ...
    def run(self) -> None: ...
    def close(self) -> None: ...
