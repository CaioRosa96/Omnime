"""Porta abstrata para clientes de download (qBittorrent / Transmission / Aria2)."""
from __future__ import annotations

from typing import Optional, Protocol, Sequence, runtime_checkable

from ..domain.downloader_diagnostics import DiagnosticoConexaoDownloader
from ..domain.models import TorrentFileEntry, TorrentStatus


@runtime_checkable
class DownloaderPort(Protocol):
    """Contrato formal para enfileiramento e monitoramento de downloads torrent."""

    def esta_online(self) -> bool: ...

    def adicionar_torrent(
        self,
        magnet_url: str,
        save_path: Optional[str] = None,
        category: Optional[str] = None,
    ) -> Optional[str]: ...

    def obter_status_torrent(self, torrent_hash: str) -> Optional[TorrentStatus]: ...

    def obter_status_torrents_em_lote(
        self, torrent_hashes: Sequence[str]
    ) -> dict[str, TorrentStatus]: ...

    def listar_arquivos_torrent(self, torrent_hash: str) -> list[TorrentFileEntry]: ...

    def definir_prioridade_arquivos(
        self, torrent_hash: str, file_ids: Sequence[int], priority: int
    ) -> bool: ...

    def obter_arquivo_principal(self, torrent_hash: str) -> Optional[str]: ...

    def obter_arquivo_episodio(
        self,
        torrent_hash: str,
        episode_number: float,
        season_number: Optional[int] = None,
    ) -> Optional[str]: ...

    def esta_concluido_para_processamento(
        self, torrent_hash: str, episode_number: Optional[float] = None
    ) -> bool: ...

    def mover_torrent(self, torrent_hash: str, novo_save_path: str) -> bool: ...

    def remover_torrent(self, torrent_hash: str, apagar_dados: bool = False) -> bool: ...


@runtime_checkable
class DownloaderDiagnosticsPort(Protocol):
    """Extensao opcional para diagnostico granular e encerramento gracioso do cliente."""

    def diagnosticar_conexao(self) -> DiagnosticoConexaoDownloader: ...

    def encerrar_aplicacao(self) -> bool: ...
