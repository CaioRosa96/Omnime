"""Protocolos (Portas) agnosticos a toolkit entre Presentation/View e Controller."""
from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any, Protocol, runtime_checkable

from .dtos import (
    AnimeSeasonCardDTO,
    AppConfigDTO,
    BatchReconciliationResultDTO,
    CacheCleanupResultDTO,
    DiagnosticoSistemaDTO,
    DiskStorageSummaryDTO,
    EpisodeViewDTO,
    LibraryMigrationResultDTO,
    LibraryOptimizationResultDTO,
    OrphanCleanupResultDTO,
    ReleaseCandidateDTO,
    SearchProfileDTO,
    SystemStatusDTO,
    ToolActionResultDTO,
    TrackedAnimeDTO,
    UpdateInfoDTO,
    WatchedCleanupResultDTO,
)


@runtime_checkable
class CatalogoControllerPort(Protocol):
    """Operacoes de catalogo de temporada, busca textual e Watchlist."""

    def sync_season(
        self, season: str | None = None, year: int | None = None, forcar_rede: bool = True
    ) -> None: ...
    def add_to_watchlist(self, anilist_id: int, profile: SearchProfileDTO) -> None: ...
    def update_search_profile(self, anilist_id: int, profile: SearchProfileDTO) -> None: ...
    def remove_from_watchlist(self, anilist_id: int) -> None: ...
    def buscar_animes_por_texto(
        self, query: str, ao_concluir: Callable[[list[AnimeSeasonCardDTO]], None] | None = None
    ) -> None: ...
    def reconciliar_batch_obra(
        self,
        anilist_id: int,
        ao_concluir: Callable[[BatchReconciliationResultDTO], None] | None = None,
    ) -> None: ...
    def solicitar_traducao_sinopses(
        self, itens: Sequence[tuple[int, str]], forcar: bool = False
    ) -> None: ...
    def limpar_assistidos_obra(
        self,
        anilist_id: int,
        ao_concluir: Callable[[WatchedCleanupResultDTO], None] | None = None,
    ) -> None: ...
    def abrir_pasta_obra(self, anilist_id: int) -> None: ...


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
        ao_concluir: Callable[[ReleaseCandidateDTO | None, str | None], None] | None = None,
    ) -> None: ...
    def confirmar_substituicao_pt(self, episode_id: str, candidato: ReleaseCandidateDTO) -> None: ...
    def cancelar_substituicao_pt(self, episode_id: str) -> None: ...


@runtime_checkable
class ConfiguracaoControllerPort(Protocol):
    """Operacoes de configuracoes, tema visual, ferramentas e links externos."""

    def save_settings(self, config: AppConfigDTO) -> None: ...
    def get_current_settings(self) -> AppConfigDTO: ...
    def refresh_system_status(self) -> None: ...
    def testar_conexao_qbittorrent(
        self,
        url: str,
        usuario: str,
        senha: str,
        ao_concluir: Callable[[bool, str], None] | None = None,
    ) -> None: ...
    def preparar_qbittorrent_gerenciado(
        self,
        ao_concluir: Callable[[bool, str], None] | None = None,
    ) -> None: ...
    def preparar_todos_servicos(
        self,
        ao_progredir: Callable[[float, str], None] | None = None,
        ao_concluir: Callable[[bool, str], None] | None = None,
    ) -> None: ...
    def dispensar_onboarding(self) -> None: ...
    def salvar_tema(self, tema: str) -> None: ...
    def registrar_caminho_ferramenta(
        self, tipo: str, caminho: str, python_path: str | None = None
    ) -> None: ...
    def abrir_url_externa(self, url: str) -> None: ...
    def otimizar_hardlinks_biblioteca(
        self, ao_concluir: Callable[[LibraryOptimizationResultDTO], None] | None = None
    ) -> None: ...
    def migrar_temp_downloads_legado(
        self, ao_concluir: Callable[[LibraryMigrationResultDTO], None] | None = None
    ) -> None: ...
    def obter_animes_recolhidos(self) -> set[int]: ...
    def salvar_animes_recolhidos(self, ids: Sequence[int]) -> None: ...


@runtime_checkable
class ArmazenamentoControllerPort(Protocol):
    """Subcontrato ISP para inspecao de disco e limpeza seletiva de sobras."""

    def inspecionar_armazenamento_disco(
        self, ao_concluir: Callable[[DiskStorageSummaryDTO], None] | None = None
    ) -> None: ...
    def limpar_sobras_armazenamento(
        self,
        incluir_sobras_temp: bool = True,
        incluir_orfaos_biblioteca: bool = False,
        ao_concluir: Callable[[OrphanCleanupResultDTO], None] | None = None,
    ) -> None: ...


@runtime_checkable
class FerramentasControllerPort(Protocol):
    """Operacoes de deteccao e provisionamento de ferramentas externas."""

    def detectar_ferramenta(
        self, tipo: str, ao_concluir: Callable[[ToolActionResultDTO], None] | None = None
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
        self, ao_concluir: Callable[[DiagnosticoSistemaDTO], None] | None = None
    ) -> None: ...
    def limpar_cache_temporada_e_capas(
        self, ao_concluir: Callable[[CacheCleanupResultDTO], None] | None = None
    ) -> None: ...


@runtime_checkable
class CicloVidaControllerPort(Protocol):
    """Operacoes de inicializacao, scheduler e encerramento da aplicacao."""

    def load_initial_data(self) -> None: ...
    def trigger_scheduler_cycle(self) -> None: ...
    def toggle_scheduler(self, enabled: bool) -> None: ...
    def on_closing(self) -> None: ...


@runtime_checkable
class AtualizacaoControllerPort(Protocol):
    """Operacoes de verificacao e aplicacao segura de atualizacoes."""

    def verificar_atualizacoes(
        self,
        manual: bool = False,
        ao_concluir: Callable[[UpdateInfoDTO, UpdateInfoDTO | None], None] | None = None,
    ) -> None: ...
    def aplicar_atualizacao_omnime(
        self,
        ao_progredir: Callable[[float, str], None] | None = None,
        ao_concluir: Callable[[bool, str], None] | None = None,
    ) -> None: ...
    def atualizar_tradutor_bin(
        self,
        ao_progredir: Callable[[float, str], None] | None = None,
        ao_concluir: Callable[[ToolActionResultDTO], None] | None = None,
    ) -> None: ...
    def ignorar_versao_atualizacao(self, versao: str) -> None: ...


@runtime_checkable
class ControladorViewPort(
    CatalogoControllerPort,
    EpisodiosControllerPort,
    ConfiguracaoControllerPort,
    FerramentasControllerPort,
    DiagnosticoControllerPort,
    CicloVidaControllerPort,
    AtualizacaoControllerPort,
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
    def update_synopsis(self, anilist_id: int, synopsis_pt: str) -> None: ...
    def apply_shortcuts(self, shortcuts: Mapping[str, str]) -> None: ...
    def update_system_status(self, status: SystemStatusDTO) -> None: ...
    def log(self, msg: str) -> None: ...
    def update_progress(self, current: int, total: int, status_msg: str | None = None) -> None: ...
    def show_library_migration_notice(self, result: LibraryMigrationResultDTO) -> None: ...
    def show_update_available(self, info: UpdateInfoDTO) -> None: ...
    def set_dev_mode(self, enabled: bool) -> None: ...
    def dispatch(self, callback: Callable[[], None]) -> None: ...
    def schedule(self, delay_ms: int, callback: Callable[[], None]) -> Any: ...
    def run(self) -> None: ...
    def close(self) -> None: ...


def _membros_protocolo(protocolo: Any) -> set[str]:
    """Extrai nomes de metodos publicos definidos em um Protocol (Python 3.11+)."""
    membros: set[str] = set()
    for cls in getattr(protocolo, "__mro__", ()):
        if getattr(cls, "_is_protocol", False) and cls is not Protocol:
            for nome in cls.__dict__:
                if not nome.startswith("_"):
                    membros.add(nome)
    return membros


def resolver_subcontrolador_isp(
    controller: Any, atributo: str, protocolo: Any
) -> Any:
    """Extrai o subcontrolador ISP quando exposto explicitamente ou valida compatibilidade."""
    if controller is None:
        return None
    if (
        getattr(type(controller), atributo, None) is not None
        or atributo in getattr(controller, "__dict__", {})
    ):
        candidato = getattr(controller, atributo)
        if isinstance(candidato, protocolo):
            return candidato
    if isinstance(controller, protocolo):
        return controller
    membros = _membros_protocolo(protocolo)
    if membros and any(hasattr(controller, nome) for nome in membros):
        return controller
    return None
