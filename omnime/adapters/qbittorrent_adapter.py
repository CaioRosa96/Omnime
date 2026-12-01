"""Adaptador para controle de downloads via WebUI API do qBittorrent."""
from __future__ import annotations

import base64
import os
import re
import socket
import threading
from collections.abc import Callable, Sequence
from typing import Any
from urllib.parse import urlparse

import qbittorrentapi
import requests
from qbittorrentapi import exceptions as qb_exc

from ..domain.downloader_diagnostics import DiagnosticoConexaoDownloader
from ..domain.enums import StatusConexaoDownloader
from ..domain.models import TorrentFileEntry, TorrentStatus
from ..logger import app_logger
from ..ports.downloader_port import DownloaderDiagnosticsPort, DownloaderPort
from ..services.resolvedor_arquivos_batch import (
    EXTENSOES_VIDEO_SUPORTADAS,
    ResolvedorArquivosBatchService,
)

_RE_BTIH = re.compile(r"(?:^|[?&])xt=urn:btih:([A-Za-z0-9]+)", re.IGNORECASE)
_ESTADOS_SEED_SEGUROS = frozenset({"uploading", "stalledUP", "queuedUP", "pausedUP", "stoppedUP", "forcedUP"})


def extrair_hash_de_magnet(magnet_url: str) -> str | None:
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


def _porta_local_acessivel(url: str, timeout: float = 0.6) -> bool | None:
    try:
        parsed = urlparse(url)
    except Exception:
        return None
    host = (parsed.hostname or "").strip().lower()
    if host not in ("127.0.0.1", "localhost", "::1"):
        return None
    porta = parsed.port or (443 if parsed.scheme == "https" else 80)
    try:
        with socket.create_connection((host, porta), timeout=timeout):
            return True
    except OSError:
        return False


class QBittorrentAdapter(DownloaderPort, DownloaderDiagnosticsPort):
    """Gerencia envio e monitoramento de torrents via qbittorrent-api."""

    def __init__(
        self,
        url: str | None = None,
        username: str | None = None,
        password: str | None = None,
        category: str | None = None,
        client_factory: Callable[..., Any] | None = None,
    ) -> None:
        self._url = url or os.environ.get("QBITTORRENT_URL", "http://127.0.0.1:18080")
        self._username = username if username is not None else os.environ.get("QBITTORRENT_USERNAME", "omnime")
        self._password = password if password is not None else os.environ.get("QBITTORRENT_PASSWORD", "")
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

    def _classificar_excecao(self, exc: Exception) -> DiagnosticoConexaoDownloader:
        texto = str(exc or "").lower()
        if isinstance(exc, (qb_exc.Forbidden403Error, qb_exc.HTTP403Error)) and (
            "banned" in texto or "ban" in texto or "too many" in texto
        ):
            return DiagnosticoConexaoDownloader(
                ok=False,
                codigo=StatusConexaoDownloader.IP_BANIDO,
                mensagem="IP bloqueado temporariamente pelo qBittorrent apos tentativas invalidas.",
                url_testada=self._url,
            )
        if isinstance(
            exc,
            (
                qb_exc.LoginFailed,
                qb_exc.Unauthorized401Error,
                qb_exc.HTTP401Error,
                qb_exc.Forbidden403Error,
                qb_exc.HTTP403Error,
            ),
        ):
            return DiagnosticoConexaoDownloader(
                ok=False,
                codigo=StatusConexaoDownloader.AUTH_INVALIDA,
                mensagem="Usuario ou senha invalidos na WebUI do qBittorrent.",
                url_testada=self._url,
            )
        if isinstance(exc, (requests.Timeout, TimeoutError)) or "timed out" in texto or "timeout" in texto:
            return DiagnosticoConexaoDownloader(
                ok=False,
                codigo=StatusConexaoDownloader.TIMEOUT,
                mensagem="Tempo esgotado ao aguardar resposta da WebUI do qBittorrent.",
                url_testada=self._url,
            )
        if isinstance(
            exc,
            (
                qb_exc.NotFound404Error,
                qb_exc.HTTP404Error,
                qb_exc.UnsupportedQbittorrentVersion,
                qb_exc.HTTP4XXError,
                qb_exc.HTTP5XXError,
            ),
        ):
            return DiagnosticoConexaoDownloader(
                ok=False,
                codigo=StatusConexaoDownloader.PORTA_OUTRO_SERVICO,
                mensagem="A porta configurada respondeu, mas nao parece ser uma WebUI valida do qBittorrent.",
                url_testada=self._url,
            )
        if isinstance(
            exc,
            (
                ConnectionRefusedError,
                qb_exc.APIConnectionError,
                requests.ConnectionError,
            ),
        ) or "connection refused" in texto or "actively refused" in texto or "recusou" in texto:
            return DiagnosticoConexaoDownloader(
                ok=False,
                codigo=StatusConexaoDownloader.OFFLINE_RECUSADO,
                mensagem="qBittorrent fechado ou WebUI desativada na porta configurada.",
                url_testada=self._url,
            )
        return DiagnosticoConexaoDownloader(
            ok=False,
            codigo=StatusConexaoDownloader.ERRO_DESCONHECIDO,
            mensagem="Nao foi possivel conectar ao qBittorrent.",
            url_testada=self._url,
        )

    def diagnosticar_conexao(self) -> DiagnosticoConexaoDownloader:
        """Executa verificacao passiva na WebUI retornando codigo e acao recomendada."""
        with self._lock:
            if (
                self._client_factory is qbittorrentapi.Client
                and _porta_local_acessivel(self._url) is False
            ):
                self._resetar_cliente()
                return DiagnosticoConexaoDownloader(
                    ok=False,
                    codigo=StatusConexaoDownloader.OFFLINE_RECUSADO,
                    mensagem="qBittorrent fechado ou WebUI desativada na porta configurada.",
                    url_testada=self._url,
                )
            try:
                versao = self._obter_cliente().app_version()
                return DiagnosticoConexaoDownloader(
                    ok=True,
                    codigo=StatusConexaoDownloader.CONECTADO,
                    mensagem="Conexão estabelecida com sucesso!",
                    versao_app=str(versao) if versao else None,
                    url_testada=self._url,
                )
            except Exception as exc:
                self._resetar_cliente()
                diag = self._classificar_excecao(exc)
                app_logger.warning(
                    "[QBITTORRENT] Diagnostico WebUI (%s): %s",
                    diag.codigo.value,
                    diag.mensagem,
                )
                return diag

    def esta_online(self) -> bool:
        """Verifica se a WebUI do qBittorrent esta acessivel e autenticavel."""
        return self.diagnosticar_conexao().ok

    def encerrar_aplicacao(self) -> bool:
        """Solicita encerramento gracioso da instancia do qBittorrent via WebUI API."""
        with self._lock:
            try:
                cliente = self._obter_cliente()
                cliente.app_shutdown()
                self._resetar_cliente()
                return True
            except Exception as exc:
                app_logger.warning("[QBITTORRENT] Falha ao encerrar aplicacao via WebUI: %s", exc)
                self._resetar_cliente()
                return False

    def adicionar_torrent(
        self,
        magnet_url: str,
        save_path: str | None = None,
        category: str | None = None,
    ) -> str | None:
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

    def obter_status_torrent(self, torrent_hash: str) -> TorrentStatus | None:
        """Retorna TorrentStatus padronizado com estado, progresso e caminhos do torrent."""
        hash_norm = (torrent_hash or "").strip().lower()
        if not hash_norm:
            return None
        with self._lock:
            try:
                lista = self._obter_cliente().torrents_info(torrent_hashes=hash_norm)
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
                lista = self._obter_cliente().torrents_info(torrent_hashes="|".join(hashes_unicos)) or []
                return {
                    info.hash: info
                    for t in lista
                    if (info := self._serializar_status_torrent(t)).hash
                }
            except Exception as exc:
                app_logger.warning("[QBITTORRENT] Falha ao obter status em lote (%d): %s", len(hashes_unicos), exc, exc_info=True)
                self._resetar_cliente()
                return {}

    def listar_arquivos_torrent(self, torrent_hash: str) -> list[TorrentFileEntry]:
        """Lista todos os arquivos individuais de um torrent convertidos em TorrentFileEntry."""
        status = self.obter_status_torrent(torrent_hash)
        if status is None:
            return []
        with self._lock:
            try:
                arquivos = self._obter_cliente().torrents_files(torrent_hash=status.hash) or []
            except Exception as exc:
                app_logger.warning("[QBITTORRENT] Falha ao listar arquivos do torrent %s: %s", status.hash, exc, exc_info=True)
                self._resetar_cliente()
                return []

        resultado: list[TorrentFileEntry] = []
        for idx_enum, arq in enumerate(arquivos):
            rel = str(_ler_campo(arq, "name", ""))
            if not rel:
                continue
            full = os.path.normpath(os.path.join(status.save_path, rel)) if status.save_path else os.path.normpath(rel)
            resultado.append(
                TorrentFileEntry(
                    index=int(_ler_campo(arq, "index", idx_enum)),
                    relative_path=rel,
                    full_path=full,
                    size_bytes=int(_ler_campo(arq, "size", 0)),
                    progress=float(_ler_campo(arq, "progress", status.progress)),
                    priority=int(_ler_campo(arq, "priority", 1)),
                )
            )
        return resultado

    def definir_prioridade_arquivos(
        self, torrent_hash: str, file_ids: Sequence[int], priority: int
    ) -> bool:
        """Define a prioridade de download de arquivos especificos (0 = nao baixar, 1 = normal)."""
        hash_norm = (torrent_hash or "").strip().lower()
        ids = [int(i) for i in file_ids]
        if not hash_norm:
            return False
        if not ids:
            return True
        with self._lock:
            try:
                self._obter_cliente().torrents_file_priority(
                    torrent_hash=hash_norm, file_ids=ids, priority=int(priority)
                )
                return True
            except Exception as exc:
                app_logger.warning(
                    "[QBITTORRENT] Falha ao definir prioridade (%d) no torrent %s: %s",
                    priority, hash_norm, exc, exc_info=True,
                )
                self._resetar_cliente()
                return False

    def obter_arquivo_principal(self, torrent_hash: str) -> str | None:
        """Identifica o maior arquivo de video do torrent resolvido para caminho local."""
        status = self.obter_status_torrent(torrent_hash)
        if status is None:
            return None
        arquivos = self.listar_arquivos_torrent(status.hash)
        videos = [a for a in arquivos if os.path.splitext(a.relative_path)[1].lower() in EXTENSOES_VIDEO_SUPORTADAS]
        if videos:
            return max(videos, key=lambda a: a.size_bytes).full_path
        if status.content_path and os.path.splitext(status.content_path)[1].lower() in EXTENSOES_VIDEO_SUPORTADAS:
            return os.path.normpath(status.content_path)
        return None

    def obter_arquivo_episodio(
        self,
        torrent_hash: str,
        episode_number: float,
        season_number: int | None = None,
    ) -> str | None:
        """Resolve com seguranca o caminho local do arquivo correspondente a um episodio especifico."""
        status = self.obter_status_torrent(torrent_hash)
        if status is None:
            return None
        arquivos = self.listar_arquivos_torrent(status.hash)
        if arquivos:
            entry = ResolvedorArquivosBatchService.resolver_arquivo_episodio(
                arquivos, episode_number=episode_number, season_number=season_number
            )
            return entry.full_path if entry is not None else None
        if status.content_path and os.path.splitext(status.content_path)[1].lower() in EXTENSOES_VIDEO_SUPORTADAS:
            caminho_unico = os.path.normpath(status.content_path)
            entry_unica = TorrentFileEntry(
                index=0,
                relative_path=os.path.basename(caminho_unico),
                full_path=caminho_unico,
                size_bytes=os.path.getsize(caminho_unico) if os.path.isfile(caminho_unico) else 0,
                progress=status.progress,
            )
            res = ResolvedorArquivosBatchService.resolver_arquivo_episodio(
                [entry_unica], episode_number=episode_number, season_number=season_number
            )
            return res.full_path if res is not None else None
        return None

    def esta_concluido_para_processamento(
        self, torrent_hash: str, episode_number: float | None = None
    ) -> bool:
        """Valida conclusao em estado seguro de seed e integridade do arquivo (global ou por episodio)."""
        status = self.obter_status_torrent(torrent_hash)
        if status is None or status.state not in _ESTADOS_SEED_SEGUROS:
            return False

        if episode_number is not None:
            arquivos = self.listar_arquivos_torrent(status.hash)
            if arquivos:
                entry = ResolvedorArquivosBatchService.resolver_arquivo_episodio(arquivos, episode_number)
                if entry is None or entry.priority <= 0 or entry.progress < 1.0:
                    return False
                return os.path.isfile(entry.full_path) and os.path.getsize(entry.full_path) > 0

        if status.progress < 1.0 or status.amount_left != 0:
            return False
        caminho = (
            self.obter_arquivo_episodio(status.hash, episode_number)
            if episode_number is not None
            else self.obter_arquivo_principal(status.hash)
        )
        return bool(caminho and os.path.isfile(caminho) and os.path.getsize(caminho) > 0)

    def mover_torrent(self, torrent_hash: str, novo_save_path: str) -> bool:
        """Atualiza o diretorio de armazenamento de um torrent no qBittorrent."""
        hash_norm = (torrent_hash or "").strip().lower()
        destino = (novo_save_path or "").strip()
        if not hash_norm or not destino:
            return False
        with self._lock:
            try:
                self._obter_cliente().torrents_set_location(location=destino, torrent_hashes=hash_norm)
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
                self._obter_cliente().torrents_delete(delete_files=bool(apagar_dados), torrent_hashes=hash_norm)
                return True
            except Exception as exc:
                app_logger.warning("[QBITTORRENT] Falha ao remover torrent %s: %s", hash_norm, exc, exc_info=True)
                self._resetar_cliente()
                return False
