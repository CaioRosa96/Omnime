"""Dubles em memoria dos adaptadores externos (Metadata, Indexer, Downloader, PostProcessor, Player)."""
from __future__ import annotations

from typing import Any, Optional, Sequence

from omnime.domain.downloader_diagnostics import DiagnosticoConexaoDownloader
from omnime.domain.enums import StatusConexaoDownloader
from omnime.domain.models import (
    MediaIdentity,
    PlayerSessionStatus,
    PostProcessRequest,
    PostProcessResult,
    ReleaseCandidate,
    SeasonCatalogEntry,
    TorrentFileEntry,
    TorrentStatus,
)


class FakeMetadata:
    """Duble de MetadataPort para testes de catalogo e controlador."""

    def __init__(self, cover_path: str = "") -> None:
        self._cover_path = cover_path

    def buscar_temporada(
        self, season: Optional[str] = None, year: Optional[int] = None
    ) -> list[SeasonCatalogEntry]:
        return [
            SeasonCatalogEntry(
                anilist_id=139587,
                canonical_title="Tensei Shitara Ken Deshita",
                subtitle_romaji="Reincarnated as a Sword",
                english_title="Reincarnated as a Sword",
                aliases=("TenKen",),
                studio="C2C",
                episodes=12,
                synopsis_short="Aventura",
                cover_url="https://img.local/139587.jpg",
                cover_local_path=None,
                next_episode_number=1,
                weekday_index=2,
                airing_time_local="11:30",
                airing_schedule=({"episode": 1, "airingAt": 1700000000},),
            )
        ]

    def buscar_animes_por_texto(self, query: str, page: int = 1) -> list[SeasonCatalogEntry]:
        if not query.strip():
            return []
        return [item for item in self.buscar_temporada() if query.lower() in item.canonical_title.lower()]

    def obter_detalhes_obra(self, external_id: int | str) -> Optional[MediaIdentity]:
        return MediaIdentity(media_id=f"anilist:{external_id}", canonical_title="TenKen")

    def obter_calendario_obra(self, external_id: int | str) -> Optional[dict[str, Any]]:
        return None

    def buscar_personagens(self, external_id: int | str) -> list[str]:
        return ["Fran"]

    def baixar_capa(self, anilist_id: int, cover_url: Optional[str]) -> Optional[str]:
        return self._cover_path if cover_url else None

    def fechar(self) -> None:
        pass


class FakeIndexer:
    """Duble de IndexerPort retornando candidato deterministicamente."""

    def buscar_por_termo(self, termo: str, limit: int = 50) -> list[ReleaseCandidate]:
        return [
            ReleaseCandidate(
                "[SubsPlease] TenKen - 01 (1080p) [AA11BB22].mkv",
                "TenKen",
                1.0,
                False,
                "SubsPlease",
                "1080p",
                "x264",
                "magnet:?xt=urn:btih:0123456789abcdef0123456789abcdef01234567",
                "0123456789abcdef0123456789abcdef01234567",
                "",
            )
        ]

    def obter_ultimos_lancamentos(self, limit: int = 75) -> list[ReleaseCandidate]:
        return []


class FakeDownloader:
    """Duble de DownloaderPort para testes de pipeline e migracao."""

    def __init__(
        self,
        online: bool = True,
        codigo: Optional[StatusConexaoDownloader] = None,
        mensagem: str = "",
    ) -> None:
        self._online = online
        self._codigo = codigo or (
            StatusConexaoDownloader.CONECTADO if online else StatusConexaoDownloader.OFFLINE_RECUSADO
        )
        self._mensagem = mensagem or (
            "Conexão estabelecida com sucesso!" if online else "qBittorrent offline (simulado)."
        )
        self.encerramentos_chamados = 0

    def esta_online(self) -> bool:
        return self._online

    def diagnosticar_conexao(self) -> DiagnosticoConexaoDownloader:
        return DiagnosticoConexaoDownloader(
            ok=self._online,
            codigo=self._codigo,
            mensagem=self._mensagem,
            versao_app="v5.0.0" if self._online else None,
            url_testada="http://127.0.0.1:18080",
        )

    def encerrar_aplicacao(self) -> bool:
        self.encerramentos_chamados += 1
        self._online = False
        return True

    def adicionar_torrent(
        self, magnet_url: str, save_path: Optional[str] = None, category: Optional[str] = None
    ) -> Optional[str]:
        return "0123456789abcdef0123456789abcdef01234567"

    def obter_status_torrent(self, torrent_hash: str) -> Optional[TorrentStatus]:
        return TorrentStatus(hash=torrent_hash, progress=0.5)

    def obter_status_torrents_em_lote(self, torrent_hashes: Sequence[str]) -> dict[str, TorrentStatus]:
        return {h: TorrentStatus(hash=h, progress=0.5) for h in torrent_hashes}

    def listar_arquivos_torrent(self, torrent_hash: str) -> list[TorrentFileEntry]:
        return []

    def definir_prioridade_arquivos(
        self, torrent_hash: str, file_ids: Sequence[int], priority: int
    ) -> bool:
        return True

    def obter_arquivo_principal(self, torrent_hash: str) -> Optional[str]:
        return None

    def obter_arquivo_episodio(
        self,
        torrent_hash: str,
        episode_number: float,
        season_number: Optional[int] = None,
    ) -> Optional[str]:
        return None

    def esta_concluido_para_processamento(
        self, torrent_hash: str, episode_number: Optional[float] = None
    ) -> bool:
        return False

    def mover_torrent(self, torrent_hash: str, novo_save_path: str) -> bool:
        return True

    def remover_torrent(self, torrent_hash: str, apagar_dados: bool = False) -> bool:
        return True


class FakePostProcessor:
    """Duble de PostProcessorPort retornando sucesso imediato."""

    def esta_disponivel(self) -> bool:
        return True

    def processar_episodio(self, req: PostProcessRequest) -> PostProcessResult:
        return PostProcessResult(True, 0, False, False, req.input_mkv_path)


class FakePlayer:
    """Duble de PlayerPort com sessao controlada por parametro."""

    def __init__(self, status: Optional[PlayerSessionStatus] = None) -> None:
        self._status = status or PlayerSessionStatus(False, None, 0, 0, 0)

    def esta_disponivel(self) -> bool:
        return True

    def reproduzir(self, file_path: str, start_ms: int = 0) -> bool:
        return True

    def obter_status_reproducao(self) -> PlayerSessionStatus:
        return self._status

    def parar(self) -> None:
        pass
