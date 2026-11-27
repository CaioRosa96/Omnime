"""Servico de calculo de espaco ocupado por obra (deduplicando hardlinks) e limpeza de assistidos."""
from __future__ import annotations

from dataclasses import dataclass
import os
from types import MappingProxyType
from typing import Callable, Mapping, Optional, Sequence

from ..domain.formatadores import formatar_tamanho_bytes
from ..domain.models import TrackedEpisode
from ..ports.downloader_port import DownloaderPort
from ..ports.repository_port import RepositoryPort
from .caminhos_pipeline import (
    esta_em_pasta_temp_downloads,
    listar_raizes_temp_downloads,
    pode_modificar_arquivo_biblioteca,
    sanitizar_nome_pasta,
)
from .limpeza_downloads import (
    limpar_pastas_vazias_temp,
    remover_torrent_e_temp_se_exclusivo,
)


@dataclass(frozen=True, slots=True)
class SnapshotEspacoWatchlist:
    """Snapshot imutavel com bytes reais ocupados por obra e episodio na Biblioteca."""

    bytes_por_obra: Mapping[int, int]
    bytes_assistidos_por_obra: Mapping[int, int]
    bytes_por_episodio: Mapping[str, int]

    def __post_init__(self) -> None:
        object.__setattr__(self, "bytes_por_obra", MappingProxyType(dict(self.bytes_por_obra)))
        object.__setattr__(
            self, "bytes_assistidos_por_obra", MappingProxyType(dict(self.bytes_assistidos_por_obra))
        )
        object.__setattr__(self, "bytes_por_episodio", MappingProxyType(dict(self.bytes_por_episodio)))


@dataclass(frozen=True, slots=True)
class ResultadoLimpezaAssistidos:
    """Resumo imutavel da limpeza de videos de episodios ja assistidos de uma obra."""

    anilist_id: int
    arquivos_removidos: int = 0
    bytes_liberados: int = 0
    mensagem: str = ""


def _chave_inode(caminho: str, st: os.stat_result) -> tuple[object, ...]:
    if getattr(st, "st_ino", 0):
        return ("ino", int(st.st_dev), int(st.st_ino))
    return ("path", os.path.normcase(os.path.abspath(caminho)))


class StorageStatsService:
    """Mede espaco real em disco deduplicando hardlinks e limpa videos assistidos com seguranca."""

    def __init__(
        self,
        repo: RepositoryPort,
        downloader: Optional[DownloaderPort],
        library_dir: str,
        temp_downloads_dir: Optional[str] = None,
    ) -> None:
        self._repo = repo
        self._downloader = downloader
        self._library_dir = library_dir
        self._temp_downloads_dir = temp_downloads_dir

    def definir_downloader(self, downloader: Optional[DownloaderPort]) -> None:
        """Atualiza referencia do downloader."""
        self._downloader = downloader

    def definir_library_dir(self, library_dir: str) -> None:
        """Atualiza o diretorio raiz da Biblioteca."""
        self._library_dir = library_dir

    def definir_temp_downloads_dir(self, temp_downloads_dir: Optional[str]) -> None:
        """Atualiza o diretorio customizado de downloads temporarios."""
        self._temp_downloads_dir = temp_downloads_dir

    def calcular_espaco_obras(
        self, episodios_por_obra: Mapping[int, Sequence[TrackedEpisode]]
    ) -> SnapshotEspacoWatchlist:
        """Calcula o espaco fisico ocupado na Biblioteca deduplicando hardlinks NTFS."""
        bytes_por_obra: dict[int, int] = {}
        bytes_assistidos_por_obra: dict[int, int] = {}
        bytes_por_episodio: dict[str, int] = {}
        inodes_vistos_global: set[tuple[object, ...]] = set()

        for aid, lista_eps in episodios_por_obra.items():
            total_obra = 0
            total_assistidos = 0
            inodes_obra: set[tuple[object, ...]] = set()
            inodes_assistidos: set[tuple[object, ...]] = set()
            for ep in lista_eps:
                caminho = ep.processed_file_path
                if not caminho:
                    continue
                if self._library_dir and esta_em_pasta_temp_downloads(
                    caminho, self._library_dir, self._temp_downloads_dir
                ):
                    continue
                try:
                    if not os.path.isfile(caminho):
                        continue
                    st = os.stat(caminho)
                except OSError:
                    continue
                tam = max(0, int(st.st_size))
                bytes_por_episodio[ep.episode_id] = tam
                chave = _chave_inode(caminho, st)
                if chave not in inodes_obra and chave not in inodes_vistos_global:
                    inodes_obra.add(chave)
                    inodes_vistos_global.add(chave)
                    total_obra += tam
                if ep.is_watched and chave not in inodes_assistidos:
                    inodes_assistidos.add(chave)
                    total_assistidos += tam
            bytes_por_obra[aid] = total_obra
            bytes_assistidos_por_obra[aid] = total_assistidos

        return SnapshotEspacoWatchlist(
            bytes_por_obra=bytes_por_obra,
            bytes_assistidos_por_obra=bytes_assistidos_por_obra,
            bytes_por_episodio=bytes_por_episodio,
        )

    def limpar_assistidos_obra(
        self,
        anilist_id: int,
        encerrar_player_cb: Optional[Callable[[str], None]] = None,
    ) -> ResultadoLimpezaAssistidos:
        """Remove videos na Biblioteca de episodios assistidos preservando seeding e Batches."""
        eps = self._repo.listar_episodios(anilist_id=anilist_id)
        assistidos = [
            ep for ep in eps if ep.is_watched and (ep.processed_file_path or ep.raw_file_path)
        ]
        if not assistidos:
            return ResultadoLimpezaAssistidos(
                anilist_id=anilist_id,
                mensagem="Nenhum episodio assistido com arquivo para limpar.",
            )

        ids_limpando = [ep.episode_id for ep in assistidos]
        removidos = 0
        bytes_liberados = 0
        hashes_removidos: set[str] = set()
        raws_processados: set[str] = set()

        for ep in assistidos:
            if encerrar_player_cb is not None:
                encerrar_player_cb(ep.episode_id)

            proc = ep.processed_file_path
            if proc and self._library_dir:
                pode, _motivo = pode_modificar_arquivo_biblioteca(
                    proc, ep.raw_file_path, self._library_dir, self._temp_downloads_dir
                )
                if pode and os.path.isfile(proc):
                    try:
                        tam = max(0, int(os.path.getsize(proc)))
                        os.remove(proc)
                        removidos += 1
                        bytes_liberados += tam
                    except OSError:
                        pass

            limpar_raw = False
            th_norm = (ep.torrent_hash or "").strip().lower()
            raw_norm = os.path.normcase(os.path.abspath(ep.raw_file_path)) if ep.raw_file_path else ""
            th_alvo = ep.torrent_hash if (th_norm and th_norm not in hashes_removidos) else None
            raw_alvo = ep.raw_file_path if (raw_norm and raw_norm not in raws_processados) else None
            if (th_alvo or raw_alvo) and self._library_dir:
                limpou, bloqueado = remover_torrent_e_temp_se_exclusivo(
                    self._repo,
                    self._downloader,
                    th_alvo or ep.torrent_hash,
                    raw_alvo,
                    self._library_dir,
                    self._temp_downloads_dir,
                    ignorar_episode_ids=ids_limpando,
                    downloader_ja_acionado=th_norm in hashes_removidos,
                )
                if not bloqueado and limpou:
                    limpar_raw = True
                    if th_norm:
                        hashes_removidos.add(th_norm)
                    if raw_norm:
                        raws_processados.add(raw_norm)

            self._repo.limpar_arquivo_processado(ep.episode_id, limpar_raw=limpar_raw)

        obra = self._repo.obter_obra(anilist_id)
        if obra is not None and self._library_dir:
            raizes_temp = listar_raizes_temp_downloads(self._library_dir, self._temp_downloads_dir)
            pasta_obra = sanitizar_nome_pasta(obra.canonical_title)
            for raiz in raizes_temp:
                limpar_pastas_vazias_temp(os.path.join(raiz, pasta_obra), raizes_temp)

        msg = (
            f"Limpeza concluida: {removidos} arquivo(s) removido(s), "
            f"{formatar_tamanho_bytes(bytes_liberados)} liberado(s)."
        )
        return ResultadoLimpezaAssistidos(
            anilist_id=anilist_id,
            arquivos_removidos=removidos,
            bytes_liberados=bytes_liberados,
            mensagem=msg,
        )
