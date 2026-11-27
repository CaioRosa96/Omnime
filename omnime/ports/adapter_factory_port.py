"""Porta abstrata da fabrica de adaptadores de infraestrutura para o Composition Root."""
from __future__ import annotations

from typing import Any, Optional, Protocol, runtime_checkable

from .cover_cache_port import CoverCachePort
from .downloader_port import DownloaderPort
from .indexer_port import IndexerPort
from .metadata_port import MetadataPort
from .player_port import PlayerPort
from .post_processor_port import PostProcessorPort
from .synopsis_translator_port import SynopsisTranslatorPort


@runtime_checkable
class AdapterFactoryPort(Protocol):
    """Contrato para criacao e recarga de adaptadores a partir de ConfiguracaoSistema."""

    def criar_cover_cache(self, cfg: Any) -> CoverCachePort: ...

    def criar_metadata(self, cfg: Any, cover_cache: CoverCachePort) -> MetadataPort: ...

    def criar_indexer(self, cfg: Any) -> IndexerPort: ...

    def criar_downloader(self, cfg: Any) -> DownloaderPort: ...

    def criar_post_processor(self, cfg: Any) -> PostProcessorPort: ...

    def criar_player(self, cfg: Any) -> PlayerPort: ...

    def criar_synopsis_translator(self, cfg: Any) -> SynopsisTranslatorPort: ...

    def recarregar_se_concreto(
        self,
        cfg: Any,
        downloader: DownloaderPort,
        post_processor: PostProcessorPort,
        player: PlayerPort,
    ) -> tuple[Optional[DownloaderPort], Optional[PostProcessorPort], Optional[PlayerPort]]: ...
