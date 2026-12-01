"""Composition Root unico conectando configuracao, infraestrutura, nucleo e interface."""
from __future__ import annotations

import os
from typing import Any

from .adapters import (
    AniListAdapter,
    GoogleTranslateAdapter,
    MpcHcAdapter,
    NyaaRssAdapter,
    QBittorrentAdapter,
    TradutorLegendasCliAdapter,
)
from .adapters.cover_cache_adapter import CoverCacheAdapter
from .detector_ferramentas import DetectorFerramentas
from .infra.aplicador_atualizacao import ServicoAtualizacao
from .infra.config_store import ConfiguracaoSistema, EnvJsonConfigStore
from .infra.instalador_dependencias import InstaladorDependencias
from .infra.qbittorrent_process_manager import QBittorrentProcessManager
from .infra.season_cache_store import SeasonCacheStore
from .infra.synopsis_cache_store import SynopsisCacheStore
from .infra.system_launcher import SystemLauncher
from .ports.adapter_factory_port import AdapterFactoryPort
from .ports.config_store_port import ConfigStorePort
from .ports.cover_cache_port import CoverCachePort
from .ports.downloader_port import DownloaderPort
from .ports.indexer_port import IndexerPort
from .ports.managed_qbittorrent_port import ManagedQBittorrentPort
from .ports.metadata_port import MetadataPort
from .ports.player_port import PlayerPort
from .ports.post_processor_port import PostProcessorPort
from .ports.repository_port import RepositoryPort
from .ports.season_cache_port import SeasonCachePort
from .ports.synopsis_cache_port import SynopsisCachePort
from .ports.synopsis_translator_port import SynopsisTranslatorPort
from .ports.system_launcher_port import SystemLauncherPort
from .ports.tool_installer_port import ToolInstallerPort
from .ports.updater_port import UpdaterPort
from .repositories.sqlite_repository import RepositorioSqlite


class AdapterFactory(AdapterFactoryPort):
    """Fabrica concreta de adaptadores externos desacoplada do OrquestradorOmnime."""

    def __init__(self, diretorio_execucao: str | None = None) -> None:
        self._diretorio_execucao = (diretorio_execucao or "").strip() or None

    def criar_cover_cache(self, cfg: ConfiguracaoSistema) -> CoverCachePort:
        return CoverCacheAdapter(cfg.capas_dir)

    def criar_metadata(
        self, cfg: ConfiguracaoSistema, cover_cache: CoverCachePort
    ) -> MetadataPort:
        return AniListAdapter(api_url=cfg.anilist_api_url, cover_cache=cover_cache)

    def criar_indexer(self, cfg: ConfiguracaoSistema) -> IndexerPort:
        return NyaaRssAdapter(rss_url=cfg.nyaa_rss_url)

    def criar_downloader(self, cfg: ConfiguracaoSistema) -> DownloaderPort:
        return QBittorrentAdapter(
            url=cfg.qb_url,
            username=cfg.qb_username,
            password=cfg.qb_password,
            category=cfg.qb_category,
        )

    def criar_post_processor(self, cfg: ConfiguracaoSistema) -> PostProcessorPort:
        return TradutorLegendasCliAdapter(
            cfg.tradutor_exe_path,
            cfg.tradutor_python_path,
            diretorio_base=self._diretorio_execucao,
        )

    def criar_player(self, cfg: ConfiguracaoSistema) -> PlayerPort:
        return MpcHcAdapter(cfg.mpchc_exe_path)

    def criar_synopsis_translator(self, cfg: ConfiguracaoSistema) -> SynopsisTranslatorPort:
        return GoogleTranslateAdapter()

    def recarregar_se_concreto(
        self,
        cfg: ConfiguracaoSistema,
        downloader: DownloaderPort,
        post_processor: PostProcessorPort,
        player: PlayerPort,
    ) -> tuple[DownloaderPort | None, PostProcessorPort | None, PlayerPort | None]:
        """Recria apenas adaptadores concretos de producao preservando dubles de teste."""
        dl = self.criar_downloader(cfg) if isinstance(downloader, QBittorrentAdapter) else None
        pp = (
            self.criar_post_processor(cfg)
            if isinstance(post_processor, TradutorLegendasCliAdapter)
            else None
        )
        pl = self.criar_player(cfg) if isinstance(player, MpcHcAdapter) else None
        return dl, pp, pl


def criar_config_store(
    diretorio_execucao: str | None = None,
    diretorio_projeto: str | None = None,
) -> EnvJsonConfigStore:
    """Instancia o armazenamento de configuracao (.env + preferencias.json)."""
    return EnvJsonConfigStore(
        diretorio_execucao=diretorio_execucao,
        diretorio_projeto=diretorio_projeto,
    )


def criar_repositorio_padrao(cfg: ConfiguracaoSistema) -> RepositoryPort:
    """Instancia o repositorio SQLite WAL padrao para a configuracao informada."""
    return RepositorioSqlite(cfg.db_path)


def criar_fabrica_adaptadores(diretorio_execucao: str | None = None) -> AdapterFactoryPort:
    """Instancia a fabrica concreta de adaptadores."""
    return AdapterFactory(diretorio_execucao=diretorio_execucao)


def criar_sistema_launcher() -> SystemLauncherPort:
    """Instancia o launcher de sistema operacional para pastas e URLs."""
    return SystemLauncher()


def criar_season_cache(
    capas_dir: str | None = None,
    cache_file_path: str | None = None,
) -> SeasonCachePort:
    """Instancia o cache persistente de catalogo sazonal em disco."""
    return SeasonCacheStore(cache_file_path=cache_file_path, capas_dir=capas_dir)


def criar_synopsis_cache(
    capas_dir: str | None = None,
    cache_file_path: str | None = None,
) -> SynopsisCachePort:
    """Instancia o cache persistente de sinopses traduzidas em disco."""
    return SynopsisCacheStore(capas_dir=capas_dir, cache_file_path=cache_file_path)


def criar_instalador_ferramentas(
    detector: DetectorFerramentas | None = None,
    config_store: ConfigStorePort | None = None,
) -> ToolInstallerPort:
    """Instancia o provisionador de executaveis sidecar."""
    det = detector
    if det is None:
        store = config_store or criar_config_store()
        det = DetectorFerramentas(store.obter_diretorio_execucao())
    return InstaladorDependencias(det)


def criar_gerenciador_qbittorrent(
    detector: DetectorFerramentas | None = None,
    config_store: ConfigStorePort | None = None,
) -> ManagedQBittorrentPort:
    """Instancia o gerenciador de perfil isolado e auto-start do qBittorrent."""
    det = detector
    if det is None:
        store = config_store or criar_config_store()
        det = DetectorFerramentas(store.obter_diretorio_execucao())
    return QBittorrentProcessManager(det)


def criar_servico_atualizacao(
    detector: DetectorFerramentas | None = None,
    config_store: ConfigStorePort | None = None,
) -> UpdaterPort:
    """Instancia o servico seguro de verificacao e aplicacao de atualizacoes."""
    store = config_store or criar_config_store()
    det = detector or DetectorFerramentas(store.obter_diretorio_execucao())
    return ServicoAtualizacao(det, diretorio_app=store.obter_diretorio_execucao())


def criar_orquestrador(
    config_store: ConfigStorePort | None = None,
    adapter_factory: AdapterFactoryPort | None = None,
    managed_qbittorrent: ManagedQBittorrentPort | None = None,
) -> Any:
    """Compoe OrquestradorOmnime completo com adaptadores e repositorio de producao."""
    from .orquestrador import OrquestradorOmnime

    store = config_store or criar_config_store()
    factory = adapter_factory or criar_fabrica_adaptadores(
        diretorio_execucao=store.obter_diretorio_execucao()
    )
    cfg = store.carregar()
    cover_cache = factory.criar_cover_cache(cfg)
    gerenciador_qb = managed_qbittorrent or criar_gerenciador_qbittorrent(config_store=store)
    return OrquestradorOmnime(
        repo=criar_repositorio_padrao(cfg),
        metadata=factory.criar_metadata(cfg, cover_cache),
        indexer=factory.criar_indexer(cfg),
        downloader=factory.criar_downloader(cfg),
        post_processor=factory.criar_post_processor(cfg),
        player=factory.criar_player(cfg),
        library_dir=cfg.library_dir,
        capas_dir=cfg.capas_dir,
        config_store=store,
        adapter_factory=factory,
        synopsis_translator=factory.criar_synopsis_translator(cfg),
        managed_qbittorrent=gerenciador_qb,
        season_cache=criar_season_cache(capas_dir=cfg.capas_dir),
        synopsis_cache=criar_synopsis_cache(capas_dir=cfg.capas_dir),
    )


def criar_controlador(
    view: Any,
    caminho_env: str | None = None,
    config_store: ConfigStorePort | None = None,
) -> Any:
    """Compoe a aplicacao completa ligando View, ControladorApp e OrquestradorOmnime."""
    from .controlador import ControladorApp

    store = config_store or criar_config_store()
    orq = criar_orquestrador(config_store=store)
    env_path = caminho_env or os.path.join(store.obter_diretorio_projeto(), ".env")
    return ControladorApp(
        view=view,
        orquestrador=orq,
        caminho_env=env_path,
        config_store=store,
        system_launcher=criar_sistema_launcher(),
        updater=criar_servico_atualizacao(config_store=store),
        instalador=criar_instalador_ferramentas(config_store=store),
    )
