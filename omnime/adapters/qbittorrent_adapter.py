"""Adaptador para controle de downloads via WebUI API do qBittorrent."""
from __future__ import annotations

import base64
import os
import re
import threading
from typing import Any, Callable, Optional, Sequence

import qbittorrentapi

from ..domain.models import TorrentStatus
from ..logger import app_logger
from ..ports.downloader_port import DownloaderPort

_RE_BTIH = re.compile(r"(?:^|[?&])xt=urn:btih:([A-Za-z0-9]+)", re.IGNORECASE)
_ESTADOS_SEED_SEGUROS = frozenset({"uploading", "stalledUP", "queuedUP", "pausedUP", "stoppedUP", "forcedUP"})
_EXTENSOES_VIDEO = frozenset({".mkv", ".mp4", ".avi", ".m4v"})


def extrair_hash_de_magnet(magnet_url: str) -> Optional[str]:
    """Extrai e normaliza o infoHash SHA-1 hexadecimal (40 chars) de uma URI magnet."""
    if not magnet_url:
        return None
    match = _RE_BTIH.search(magnet_url.strip())
    if not match:
        return None
    bruto = match.group(1)
    if len(bruto) == 40 and re.fullmatch(r"[0-9a-fA-F]{40}", bruto):
        return bruto.lower()
    if len(bruto) == 32:
        try:
            return base64.b32decode(bruto.upper()).hex().lower()
        except Exception:
            return None
    return None


def _ler_campo(obj: Any, chave: str, padrao: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(chave, padrao)
    return getattr(obj, chave, padrao)


class QBittorrentAdapter(DownloaderPort):
    """Gerencia envio e monitoramento de torrents via qbittorrent-api."""

    def __init__(
        self,
        url: Optional[str] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
        category: Optional[str] = None,
        client_factory: Optional[Callable[..., Any]] = None,
    ) -> None:
        self._url = url or os.environ.get("QBITTORRENT_URL", "http://127.0.0.1:8080")
        self._username = username if username is not None else os.environ.get("QBITTORRENT_USERNAME", "admin")
        self._password = password if password is not None else os.environ.get("QBITTORRENT_PASSWORD", "adminadmin")
        self._category = category or os.environ.get("QBITTORRENT_CATEGORY", "omnime")
        self._client_factory = client_factory or qbittorrentapi.Client
        self._cliente: Any = None
        self._lock = threading.RLock()

    def _obter_cliente(self) -> Any:
        with self._lock:
            if self._cliente is None:
                try:
                    cliente = self._client_factory(
                        host=self._url,
                        username=self._username,
                        password=self._password,
                        REQUESTS_ARGS={"timeout": (1.5, 2.5)},
                    )
                except TypeError:
                    cliente = self._client_factory(
                        host=self._url,
                        username=self._username,
                        password=self._password,
                    )
                cliente.auth_log_in()
                self._cliente = cliente
            return self._cliente

    def _resetar_cliente(self) -> None:
        with self._lock:
            self._cliente = None

    def esta_online(self) -> bool:
        """Verifica se a WebUI do qBittorrent esta acessivel e autenticavel."""
        with self._lock:
            try:
                cliente = self._obter_cliente()
                cliente.app_version()
                return True
            except Exception as exc:
                app_logger.warning("[QBITTORRENT] Falha ao verificar status online: %s", exc, exc_info=True)
                self._resetar_cliente()
                return False

    def adicionar_torrent(
        self,
        magnet_url: str,
        save_path: Optional[str] = None,
        category: Optional[str] = None,
    ) -> Optional[str]:
        """Enfileira o magnet com tag omnime e retorna o hash lowercase se aceito."""
        torrent_hash = extrair_hash_de_magnet(magnet_url)
        if not torrent_hash:
            return None
        with self._lock:
            try:
                cliente = self._obter_cliente()
                kwargs: dict[str, Any] = {
                    "urls": magnet_url,
                    "category": category or self._category,
                    "tags": "omnime",
                }
                if save_path:
                    kwargs["save_path"] = save_path
                    kwargs["use_auto_torrent_management"] = False
                    kwargs["use_download_path"] = False
                resposta = cliente.torrents_add(**kwargs)
                if isinstance(resposta, str) and "fail" in resposta.lower():
                    return None
                return torrent_hash
            except Exception as exc:
                app_logger.warning("[QBITTORRENT] Falha ao adicionar torrent %s: %s", torrent_hash, exc, exc_info=True)
                self._resetar_cliente()
                return None

    @staticmethod
    def _serializar_status_torrent(t: Any, hash_padrao: str = "") -> TorrentStatus:
        return TorrentStatus(
            hash=str(_ler_campo(t, "hash", hash_padrao)).lower(),
            name=str(_ler_campo(t, "name", "")),
            state=str(_ler_campo(t, "state", "")),
            progress=float(_ler_campo(t, "progress", 0.0)),
            save_path=str(_ler_campo(t, "save_path", "")),
            content_path=str(_ler_campo(t, "content_path", "")),
            amount_left=int(_ler_campo(t, "amount_left", 0)),
        )

    def obter_status_torrent(self, torrent_hash: str) -> Optional[TorrentStatus]:
        """Retorna TorrentStatus padronizado com estado, progresso e caminhos do torrent."""
        hash_norm = (torrent_hash or "").strip().lower()
        if not hash_norm:
            return None
        with self._lock:
            try:
                cliente = self._obter_cliente()
                lista = cliente.torrents_info(torrent_hashes=hash_norm)
                if not lista:
                    return None
                return self._serializar_status_torrent(lista[0], hash_norm)
            except Exception as exc:
                app_logger.warning("[QBITTORRENT] Falha ao obter status do torrent %s: %s", hash_norm, exc, exc_info=True)
                self._resetar_cliente()
                return None

    def obter_status_torrents_em_lote(self, torrent_hashes: Sequence[str]) -> dict[str, TorrentStatus]:
        """Consulta multiplos torrents em uma unica chamada HTTP na WebUI API."""
        hashes_unicos = list(dict.fromkeys((h or "").strip().lower() for h in torrent_hashes if (h or "").strip()))
        if not hashes_unicos:
            return {}
        with self._lock:
            try:
                cliente = self._obter_cliente()
                lista = cliente.torrents_info(torrent_hashes="|".join(hashes_unicos)) or []
                resultado: dict[str, TorrentStatus] = {}
                for t in lista:
                    info = self._serializar_status_torrent(t)
                    if info.hash:
                        resultado[info.hash] = info
                return resultado
            except Exception as exc:
                app_logger.warning("[QBITTORRENT] Falha ao obter status em lote (%d torrents): %s", len(hashes_unicos), exc, exc_info=True)
                self._resetar_cliente()
                return {}

    def obter_arquivo_principal(self, torrent_hash: str) -> Optional[str]:
        """Identifica o maior arquivo de video do torrent resolvido para caminho local."""
        status = self.obter_status_torrent(torrent_hash)
        if status is None:
            return None
        hash_norm = status.hash
        save_path = status.save_path
        with self._lock:
            try:
                arquivos = self._obter_cliente().torrents_files(torrent_hash=hash_norm) or []
            except Exception as exc:
                app_logger.warning("[QBITTORRENT] Falha ao obter arquivos do torrent %s: %s", hash_norm, exc, exc_info=True)
                self._resetar_cliente()
                arquivos = []

        melhor_nome: Optional[str] = None
        melhor_tamanho = -1
        for arq in arquivos:
            nome = str(_ler_campo(arq, "name", ""))
            tamanho = int(_ler_campo(arq, "size", 0))
            ext = os.path.splitext(nome)[1].lower()
            if ext in _EXTENSOES_VIDEO and tamanho > melhor_tamanho:
                melhor_tamanho = tamanho
                melhor_nome = nome

        if melhor_nome:
            if save_path:
                return os.path.normpath(os.path.join(save_path, melhor_nome))
            return os.path.normpath(melhor_nome)

        content_path = status.content_path
        if content_path and os.path.splitext(content_path)[1].lower() in _EXTENSOES_VIDEO:
            return os.path.normpath(content_path)
        return None

    def esta_concluido_para_processamento(self, torrent_hash: str) -> bool:
        """Garante conclusao total em seed e arquivo integro antes de acionar o tradutor."""
        status = self.obter_status_torrent(torrent_hash)
        if status is None:
            return False
        if status.progress < 1.0 or status.amount_left != 0:
            return False
        if status.state not in _ESTADOS_SEED_SEGUROS:
            return False
        caminho = self.obter_arquivo_principal(torrent_hash)
        if not caminho or not os.path.isfile(caminho):
            return False
        return os.path.getsize(caminho) > 0

    def mover_torrent(self, torrent_hash: str, novo_save_path: str) -> bool:
        """Atualiza o diretorio de armazenamento de um torrent no qBittorrent."""
        hash_norm = (torrent_hash or "").strip().lower()
        destino = (novo_save_path or "").strip()
        if not hash_norm or not destino:
            return False
        with self._lock:
            try:
                cliente = self._obter_cliente()
                cliente.torrents_set_location(location=destino, torrent_hashes=hash_norm)
                return True
            except Exception as exc:
                app_logger.warning("[QBITTORRENT] Falha ao mover torrent %s para %s: %s", hash_norm, destino, exc, exc_info=True)
                self._resetar_cliente()
                return False

    def remover_torrent(self, torrent_hash: str, apagar_dados: bool = False) -> bool:
        """Remove o torrent do qBittorrent e opcionalmente exclui os arquivos em disco."""
        hash_norm = (torrent_hash or "").strip().lower()
        if not hash_norm:
            return False
        with self._lock:
            try:
                cliente = self._obter_cliente()
                cliente.torrents_delete(delete_files=bool(apagar_dados), torrent_hashes=hash_norm)
                return True
            except Exception as exc:
                app_logger.warning(
                    "[QBITTORRENT] Falha ao remover torrent %s: %s", hash_norm, exc, exc_info=True
                )
                self._resetar_cliente()
                return False
