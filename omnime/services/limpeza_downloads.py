"""Utilitarios de exclusao segura de torrents e arquivos temporarios respeitando Batches."""
from __future__ import annotations

import os
from typing import Optional, Sequence

from ..domain.models import TrackedEpisode
from ..logger import app_logger
from ..ports.downloader_port import DownloaderPort
from ..ports.repository_port import RepositoryPort
from .caminhos_pipeline import (
    esta_dentro_de,
    esta_em_pasta_temp_downloads,
    listar_raizes_temp_downloads,
)


def _episodio_ativo_no_temp(
    ep: TrackedEpisode, library_dir: str, temp_downloads_dir: Optional[str]
) -> bool:
    if not ep.is_watched:
        return True
    return bool(
        ep.processed_file_path
        and esta_em_pasta_temp_downloads(ep.processed_file_path, library_dir, temp_downloads_dir)
    )


def torrent_compartilhado_por_episodio_ativo(
    repo: RepositoryPort,
    torrent_hash: Optional[str],
    library_dir: str,
    temp_downloads_dir: Optional[str] = None,
    ignorar_episode_ids: Sequence[str] = (),
    ignorar_anilist_id: Optional[int] = None,
) -> bool:
    """Indica se outro episodio ativo compartilha o mesmo torrent_hash."""
    hash_norm = (torrent_hash or "").strip().lower()
    if not hash_norm:
        return False
    todos = repo.listar_episodios()
    if not isinstance(todos, (list, tuple)):
        return False
    ignorados = set(ignorar_episode_ids)
    for outro in todos:
        if outro.episode_id in ignorados:
            continue
        if ignorar_anilist_id is not None and outro.anilist_id == ignorar_anilist_id:
            continue
        outro_hash = (outro.torrent_hash or "").strip().lower()
        if outro_hash != hash_norm:
            continue
        if _episodio_ativo_no_temp(outro, library_dir, temp_downloads_dir):
            return True
    return False


def raw_compartilhado_por_episodio_ativo(
    repo: RepositoryPort,
    raw_file_path: Optional[str],
    library_dir: str,
    temp_downloads_dir: Optional[str] = None,
    ignorar_episode_ids: Sequence[str] = (),
    ignorar_anilist_id: Optional[int] = None,
) -> bool:
    """Indica se outro episodio ativo aponta para o mesmo arquivo fisico temporario."""
    if not raw_file_path:
        return False
    raw_norm = os.path.normcase(os.path.abspath(raw_file_path))
    todos = repo.listar_episodios()
    if not isinstance(todos, (list, tuple)):
        return False
    ignorados = set(ignorar_episode_ids)
    for outro in todos:
        if outro.episode_id in ignorados:
            continue
        if ignorar_anilist_id is not None and outro.anilist_id == ignorar_anilist_id:
            continue
        if not outro.raw_file_path:
            continue
        if os.path.normcase(os.path.abspath(outro.raw_file_path)) != raw_norm:
            continue
        if _episodio_ativo_no_temp(outro, library_dir, temp_downloads_dir):
            return True
    return False


def limpar_pastas_vazias_temp(caminho_inicial: str, raizes_temp: Sequence[str]) -> None:
    """Remove subdiretorios vazios abaixo das raizes temporarias sem apagar as proprias raizes."""
    if not caminho_inicial or not raizes_temp:
        return
    raizes_norm = {os.path.normcase(os.path.abspath(r)) for r in raizes_temp if r}
    atual = os.path.abspath(caminho_inicial)
    while atual:
        atual_norm = os.path.normcase(atual)
        if atual_norm in raizes_norm:
            break
        dentro = any(esta_dentro_de(atual, r) for r in raizes_temp if r)
        if not dentro:
            break
        try:
            if not os.path.isdir(atual) or os.listdir(atual):
                break
            os.rmdir(atual)
        except OSError:
            break
        pai = os.path.dirname(atual)
        if pai == atual:
            break
        atual = pai


def remover_torrent_e_temp_se_exclusivo(
    repo: RepositoryPort,
    downloader: Optional[DownloaderPort],
    torrent_hash: Optional[str],
    raw_file_path: Optional[str],
    library_dir: str,
    temp_downloads_dir: Optional[str] = None,
    ignorar_episode_ids: Sequence[str] = (),
    ignorar_anilist_id: Optional[int] = None,
    downloader_ja_acionado: bool = False,
) -> tuple[bool, bool]:
    """Remove torrent do cliente e sobra em temp apenas se nenhum episodio ativo compartilhar.

    Retorna (limpeza_liberada: bool, bloqueado_por_compartilhamento: bool).
    """
    compart_hash = torrent_compartilhado_por_episodio_ativo(
        repo,
        torrent_hash,
        library_dir,
        temp_downloads_dir=temp_downloads_dir,
        ignorar_episode_ids=ignorar_episode_ids,
        ignorar_anilist_id=ignorar_anilist_id,
    )
    compart_raw = raw_compartilhado_por_episodio_ativo(
        repo,
        raw_file_path,
        library_dir,
        temp_downloads_dir=temp_downloads_dir,
        ignorar_episode_ids=ignorar_episode_ids,
        ignorar_anilist_id=ignorar_anilist_id,
    )
    if compart_hash or compart_raw:
        return False, True

    hash_limpo = (torrent_hash or "").strip()
    if (
        not downloader_ja_acionado
        and hash_limpo
        and downloader is not None
        and callable(getattr(downloader, "remover_torrent", None))
    ):
        try:
            downloader.remover_torrent(hash_limpo, apagar_dados=True)
        except Exception as exc:
            app_logger.warning("[LIMPEZA] Falha ao remover torrent %s no downloader: %s", hash_limpo, exc)

    if (
        raw_file_path
        and os.path.isfile(raw_file_path)
        and esta_em_pasta_temp_downloads(raw_file_path, library_dir, temp_downloads_dir)
    ):
        try:
            os.remove(raw_file_path)
            limpar_pastas_vazias_temp(
                os.path.dirname(raw_file_path),
                listar_raizes_temp_downloads(library_dir, temp_downloads_dir),
            )
        except OSError as exc:
            app_logger.warning("[LIMPEZA] Nao foi possivel excluir arquivo temporario %s: %s", raw_file_path, exc)
            return False, False

    return True, False
