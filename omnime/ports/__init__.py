"""Subpacote de portas formais (Protocols) da arquitetura hexagonal do Omnime."""

from .adapter_factory_port import AdapterFactoryPort
from .config_store_port import ConfigStorePort
from .cover_cache_port import CoverCachePort
from .downloader_port import DownloaderDiagnosticsPort, DownloaderPort
from .indexer_port import IndexerPort
from .managed_qbittorrent_port import ManagedQBittorrentPort, ResultadoPreparacaoQB
from .metadata_port import MetadataPort
from .player_port import PlayerPort
from .post_processor_port import PostProcessorPort
from .repository_port import RepositoryPort
from .synopsis_translator_port import SynopsisTranslatorPort
from .system_launcher_port import SystemLauncherPort
from .tool_installer_port import ToolInstallerPort

__all__ = [
    "AdapterFactoryPort",
    "ConfigStorePort",
    "CoverCachePort",
    "DownloaderDiagnosticsPort",
    "DownloaderPort",
    "IndexerPort",
    "ManagedQBittorrentPort",
    "MetadataPort",
    "PlayerPort",
    "PostProcessorPort",
    "RepositoryPort",
    "ResultadoPreparacaoQB",
    "SynopsisTranslatorPort",
    "SystemLauncherPort",
    "ToolInstallerPort",
]
