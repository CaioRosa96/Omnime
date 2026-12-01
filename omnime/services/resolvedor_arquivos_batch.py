"""Servico puro (Zero-GUI) de resolucao deterministica de arquivos dentro de torrents Batch."""
from __future__ import annotations

import os
import re
from collections.abc import Sequence

from ..domain.enums import RecapPolicy
from ..domain.models import TorrentFileEntry
from ..domain.release_parser import ReleaseParser
from ..domain.release_sanitizacao import extrair_temporada_de_titulo_obra, extrair_temporadas_release
from ..ports.downloader_port import DownloaderPort

EXTENSOES_VIDEO_SUPORTADAS = frozenset({".mkv", ".mp4", ".avi", ".m4v"})

_RE_PASTA_EXTRA = re.compile(
    r"(?i)^(?:extras?|specials?|bonus|nc|oped|op|ed|menus?|previews?|trailers?|scans?|fonts?|subs?|samples?|ovas?)$"
)
_RE_ARQUIVO_EXTRA = re.compile(
    r"(?i)(?:^|[\s\-_\.\[\(])(?:ncop\d*|nced\d*|clean\s*op\d*|clean\s*ed\d*|"
    r"creditless(?:\s*(?:op|ed)\d*)?|op\d+|ed\d+|pv\d*|cm\d*|trailers?\d*|menus?\d*|"
    r"sample|ova\d*|oad\d*)(?:v\d+)?(?=[\s\-_\.\]\)]|\.[a-z0-9]{2,4}$|$)"
    r"|(?:[-_\[\(]\s*(?:op|ed)\s*(?:[\]\)]|[-_.\s]|\.[a-z0-9]{2,4}$))"
)
_RE_SE_DIRETO = re.compile(r"(?i)\bS0?(\d{1,2})\s*E0*(\d+(?:\.\d+)?)(?:v\d+)?\b")
_RE_NXN = re.compile(r"(?i)\b0?(\d{1,2})x0*(\d+(?:\.\d+)?)(?:v\d+)?\b")
_RE_EP_PREFIXO = re.compile(
    r"(?i)(?:^|[\s\-_\.\[\(])(?:ep(?:isode)?|e)\s*0*(\d+(?:\.\d+)?)(?:v\d+)?(?=[\s\-_\.\]\)]|$)"
)
_RE_INICIO_NUMERICO = re.compile(r"^0*(\d{1,4}(?:\.\d+)?)(?:v\d+)?(?=\s*[-_.\[\(]|$)")
_NUMEROS_RESOLUCAO = frozenset({360.0, 480.0, 576.0, 720.0, 1080.0, 1440.0, 2160.0})


class ResolvedorArquivosBatchService:
    """Mapeia com seguranca episodios para entradas de arquivo em torrents simples ou Batches."""

    @staticmethod
    def eh_arquivo_video(caminho: str) -> bool:
        """Verifica se o caminho possui extensao de container de video suportada."""
        ext = os.path.splitext(caminho or "")[1].lower()
        return ext in EXTENSOES_VIDEO_SUPORTADAS

    @classmethod
    def eh_arquivo_extra(cls, relative_path: str) -> bool:
        """Identifica aberturas, encerramentos, trailers, menus, OVAs e pastas de extras."""
        normalizado = (relative_path or "").replace("\\", "/").strip("/")
        if not normalizado:
            return True
        partes = normalizado.split("/")
        for pasta in partes[:-1]:
            if _RE_PASTA_EXTRA.match(pasta.strip()):
                return True
        nome_arq = partes[-1]
        return bool(_RE_ARQUIVO_EXTRA.search(nome_arq))

    @classmethod
    def extrair_temporada_arquivo(cls, relative_path: str) -> int | None:
        """Extrai o numero da temporada do arquivo ou da subpasta (ignorando pastas multi-season)."""
        normalizado = (relative_path or "").replace("\\", "/").strip("/")
        partes = [p for p in normalizado.split("/") if p]
        if not partes:
            return None

        nome_base = os.path.splitext(partes[-1])[0]
        m_se = _RE_SE_DIRETO.search(nome_base)
        if m_se:
            return int(m_se.group(1))
        m_nxn = _RE_NXN.search(nome_base)
        if m_nxn:
            return int(m_nxn.group(1))

        for segmento in reversed(partes):
            temps = extrair_temporadas_release(segmento)
            if len(temps) == 1:
                return temps[0]
            if len(temps) > 1:
                continue
            num_obra, _ = extrair_temporada_de_titulo_obra(os.path.splitext(segmento)[0])
            if num_obra is not None:
                return num_obra
        return None

    @classmethod
    def extrair_episodio_de_arquivo(cls, relative_path: str) -> float | None:
        """Extrai o numero do episodio a partir do nome do arquivo individual."""
        nome_arq = os.path.basename((relative_path or "").replace("\\", "/"))
        sem_ext = os.path.splitext(nome_arq)[0]
        if not sem_ext:
            return None

        m_se = _RE_SE_DIRETO.search(sem_ext)
        if m_se:
            return float(m_se.group(2))
        m_nxn = _RE_NXN.search(sem_ext)
        if m_nxn:
            return float(m_nxn.group(2))

        ep_parser = ReleaseParser.extrair_numero_episodio(nome_arq)
        if ep_parser is not None:
            return ep_parser

        m_ep = _RE_EP_PREFIXO.search(sem_ext)
        if m_ep:
            val = float(m_ep.group(1))
            if val not in _NUMEROS_RESOLUCAO:
                return val

        m_ini = _RE_INICIO_NUMERICO.match(sem_ext.strip())
        if m_ini:
            val = float(m_ini.group(1))
            if val not in _NUMEROS_RESOLUCAO and not (1960.0 <= val <= 2039.0):
                return val
        return None

    @classmethod
    def resolver_arquivo_episodio(
        cls,
        arquivos: Sequence[TorrentFileEntry],
        episode_number: float,
        season_number: int | None = None,
        recap_policy: RecapPolicy = RecapPolicy.IGNORAR,
    ) -> TorrentFileEntry | None:
        """Resolve a entrada exata do episodio; retorna None se nao identificado em batch >= 2 videos."""
        alvo_eh_recap = (float(episode_number) % 1.0) == 0.5
        if alvo_eh_recap and recap_policy == RecapPolicy.IGNORAR:
            return None

        videos_validos = [
            f
            for f in arquivos
            if cls.eh_arquivo_video(f.relative_path or f.full_path)
            and not cls.eh_arquivo_extra(f.relative_path or f.full_path)
        ]
        if not videos_validos:
            return None

        exato = cls._encontrar_candidato_exato(
            videos_validos, episode_number, season_number, recap_policy, alvo_eh_recap
        )
        if exato is not None:
            return exato
        if len(videos_validos) >= 2:
            return None
        return cls._validar_video_unico(
            videos_validos[0], episode_number, season_number, recap_policy, alvo_eh_recap
        )

    @classmethod
    def _encontrar_candidato_exato(
        cls,
        videos_validos: Sequence[TorrentFileEntry],
        episode_number: float,
        season_number: int | None,
        recap_policy: RecapPolicy,
        alvo_eh_recap: bool,
    ) -> TorrentFileEntry | None:
        candidatos_exatos: list[tuple[int, int, TorrentFileEntry]] = []
        for entry in videos_validos:
            caminho_ref = entry.relative_path or entry.full_path
            ep_num = cls.extrair_episodio_de_arquivo(caminho_ref)
            temp_num = cls.extrair_temporada_arquivo(caminho_ref)
            if cls._deve_ignorar_recap(caminho_ref, ep_num, alvo_eh_recap, recap_policy):
                continue
            if season_number is not None and temp_num is not None and temp_num != season_number:
                continue
            if ep_num is not None and abs(ep_num - float(episode_number)) < 0.001:
                bonus_temp = 1 if (season_number is not None and temp_num == season_number) else 0
                candidatos_exatos.append((bonus_temp, entry.size_bytes, entry))
        if not candidatos_exatos:
            return None
        candidatos_exatos.sort(key=lambda item: (item[0], item[1]), reverse=True)
        return candidatos_exatos[0][2]

    @classmethod
    def _validar_video_unico(
        cls,
        unico: TorrentFileEntry,
        episode_number: float,
        season_number: int | None,
        recap_policy: RecapPolicy,
        alvo_eh_recap: bool,
    ) -> TorrentFileEntry | None:
        caminho_unico = unico.relative_path or unico.full_path
        temp_unico = cls.extrair_temporada_arquivo(caminho_unico)
        if season_number is not None and temp_unico is not None and temp_unico != season_number:
            return None
        ep_unico = cls.extrair_episodio_de_arquivo(caminho_unico)
        if ep_unico is not None and abs(ep_unico - float(episode_number)) >= 0.001:
            return None
        if not alvo_eh_recap and recap_policy == RecapPolicy.IGNORAR:
            if ReleaseParser.is_recap(os.path.basename(caminho_unico), ep_unico):
                return None
        return unico

    @staticmethod
    def _deve_ignorar_recap(
        caminho_ref: str,
        ep_num: float | None,
        alvo_eh_recap: bool,
        recap_policy: RecapPolicy,
    ) -> bool:
        if alvo_eh_recap or recap_policy != RecapPolicy.IGNORAR:
            return False
        return (ep_num is not None and (ep_num % 1.0) == 0.5) or ReleaseParser.is_recap(
            os.path.basename(caminho_ref), ep_num
        )

    @classmethod
    def mapear_episodios_do_batch(
        cls,
        arquivos: Sequence[TorrentFileEntry],
        season_number: int | None = None,
        recap_policy: RecapPolicy = RecapPolicy.IGNORAR,
    ) -> dict[float, TorrentFileEntry]:
        """Retorna mapa {episode_number: TorrentFileEntry} de todos os episodios validos no pacote."""
        mapa: dict[float, TorrentFileEntry] = {}
        for entry in arquivos:
            caminho_ref = entry.relative_path or entry.full_path
            if not cls.eh_arquivo_video(caminho_ref) or cls.eh_arquivo_extra(caminho_ref):
                continue
            ep_num = cls.extrair_episodio_de_arquivo(caminho_ref)
            if ep_num is None:
                continue
            if recap_policy == RecapPolicy.IGNORAR and (
                (ep_num % 1.0) == 0.5 or ReleaseParser.is_recap(os.path.basename(caminho_ref), ep_num)
            ):
                continue
            temp_num = cls.extrair_temporada_arquivo(caminho_ref)
            if season_number is not None and temp_num is not None and temp_num != season_number:
                continue
            atual = mapa.get(ep_num)
            if atual is None or entry.size_bytes > atual.size_bytes:
                mapa[ep_num] = entry
        return mapa


def consultar_conclusao_episodio(
    downloader: DownloaderPort,
    torrent_hash: str,
    episode_number: float,
    season_number: int | None = None,
) -> bool:
    """Consulta esta_concluido_para_processamento suportando dubles legados de 1 parametro."""
    try:
        res = downloader.esta_concluido_para_processamento(
            torrent_hash, episode_number=episode_number
        )
    except TypeError:
        res = downloader.esta_concluido_para_processamento(torrent_hash)
    return bool(res)


def consultar_arquivo_episodio(
    downloader: DownloaderPort,
    torrent_hash: str,
    episode_number: float,
    season_number: int | None = None,
) -> str | None:
    """Resolve o caminho do episodio via DownloaderPort com fallback seguro para torrents unitarios."""
    metodo = getattr(downloader, "obter_arquivo_episodio", None)
    if callable(metodo):
        try:
            caminho = metodo(torrent_hash, episode_number, season_number=season_number)
        except TypeError:
            caminho = metodo(torrent_hash, episode_number)
        if isinstance(caminho, str) and caminho:
            return caminho
        if caminho is None:
            listar = getattr(downloader, "listar_arquivos_torrent", None)
            arquivos = listar(torrent_hash) if callable(listar) else None
            if isinstance(arquivos, list) and len(arquivos) > 0:
                resolvido = ResolvedorArquivosBatchService.resolver_arquivo_episodio(
                    arquivos, episode_number, season_number=season_number
                )
                return resolvido.full_path if resolvido is not None else None

    principal = downloader.obter_arquivo_principal(torrent_hash)
    return principal if isinstance(principal, str) and principal else None
