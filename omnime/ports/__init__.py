"""Subpacote de portas formais (Protocols) da arquitetura hexagonal do Omnime."""

from .adapter_factory_port import AdapterFactoryPort
from .config_store_port import ConfigStorePort
from .cover_cache_port import CoverCachePort
from .downloader_port import DownloaderPort
from .indexer_port import IndexerPort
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
    "DownloaderPort",
    "IndexerPort",
    "MetadataPort",
    "PlayerPort",
    "PostProcessorPort",
    "RepositoryPort",
    "SynopsisTranslatorPort",
    "SystemLauncherPort",
    "ToolInstallerPort",
]
