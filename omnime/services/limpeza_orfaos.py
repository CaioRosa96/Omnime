"""Servico de inspecao real de disco e limpeza seletiva de sobras e orfaos."""
from __future__ import annotations

import os
import shutil
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace

from ..domain.enums import EpisodeStatus
from ..domain.formatadores import formatar_tamanho_bytes
from ..domain.models import (
    DiagnosticoArmazenamentoDisco,
    ResultadoLimpezaSobrasDisco,
    TrackedEpisode,
)
from ..ports.downloader_port import DownloaderPort
from ..ports.repository_port import RepositoryPort
from .caminhos_pipeline import (
    esta_dentro_de,
    listar_raizes_temp_downloads,
    obter_pasta_temp_downloads_legada,
    sanitizar_nome_pasta,
)
from .limpeza_downloads import remover_torrent_e_temp_se_exclusivo
from .storage_stats_service import _chave_inode

EXTENSOES_MIDIA_ORFAOS = frozenset({".mkv", ".mp4", ".avi", ".mov", ".webm", ".srt", ".ass"})
_EXTENSOES_INCOMPLETAS = frozenset({".!qb", ".part", ".tmp"})


def _norm(caminho: str) -> str:
    return os.path.normcase(os.path.abspath(caminho))


def _stat_seguro(caminho: str) -> os.stat_result | None:
    try:
        return os.stat(caminho)
    except OSError:
        return None


def _caminhar_arquivos(raiz: str) -> Iterable[tuple[str, os.stat_result]]:
    if not raiz or not os.path.isdir(raiz):
        return
    for dirpath, _, filenames in os.walk(raiz):
        for nome in filenames:
            caminho = os.path.join(dirpath, nome)
            st = _stat_seguro(caminho)
            if st is not None:
                yield caminho, st


def _bytes_livres_volume(caminho: str) -> int:
    alvo = os.path.abspath(caminho.strip()) if str(caminho or "").strip() else ""
    while alvo and not os.path.exists(alvo):
        pai = os.path.dirname(alvo)
        if pai == alvo:
            break
        alvo = pai
    if not alvo or not os.path.exists(alvo):
        return 0
    try:
        return int(shutil.disk_usage(alvo).free)
    except OSError:
        return 0


def _limpar_pastas_vazias_subarvore(raiz: str) -> int:
    if not raiz or not os.path.isdir(raiz):
        return 0
    raiz_abs = _norm(raiz)
    removidas = 0
    for dirpath, _, _ in os.walk(raiz, topdown=False):
        if _norm(dirpath) == raiz_abs:
            continue
        try:
            if not os.listdir(dirpath):
                os.rmdir(dirpath)
                removidas += 1
        except OSError:
            continue
    return removidas


@dataclass(slots=True)
class _ProtecaoLimpeza:
    paths_ativos: set[str]
    inodes_ativos: set[tuple[object, ...]]
    hashes_ativos: set[str]
    paths_bib_protegidos: set[str]
    inodes_bib_protegidos: set[tuple[object, ...]]
    pastas_obras_ativas: tuple[str, ...]
    watched_por_temp_path: dict[str, list[TrackedEpisode]]


class LimpezaOrfaosService:
    """Inspeciona uso real em disco e remove sobras temporarias ou orfaos sem tocar em ativos."""

    def __init__(
        self,
        repo: RepositoryPort,
        downloader: DownloaderPort | None,
        library_dir: str,
        temp_downloads_dir: str | None = None,
    ) -> None:
        self._repo = repo
        self._downloader = downloader
        self._library_dir = library_dir
        self._temp_downloads_dir = temp_downloads_dir

    def definir_downloader(self, downloader: DownloaderPort | None) -> None:
        """Atualiza referencia ao adaptador do downloader."""
        self._downloader = downloader

    def definir_library_dir(self, library_dir: str) -> None:
        """Atualiza o diretorio raiz da Biblioteca."""
        self._library_dir = library_dir

    def definir_temp_downloads_dir(self, temp_downloads_dir: str | None) -> None:
        """Atualiza o diretorio customizado de downloads temporarios."""
        self._temp_downloads_dir = temp_downloads_dir

    def _construir_protecao(self) -> _ProtecaoLimpeza:
        obras = self._repo.listar_obras()
        episodios = self._repo.listar_episodios()
        anilist_ativos = {obra.anilist_id for obra in obras}
        pastas_ativas = tuple(
            os.path.join(self._library_dir, sanitizar_nome_pasta(obra.canonical_title))
            for obra in obras
            if self._library_dir
        )
        paths_ativos: set[str] = set()
        inodes_ativos: set[tuple[object, ...]] = set()
        hashes_ativos: set[str] = set()
        paths_bib: set[str] = set()
        inodes_bib: set[tuple[object, ...]] = set()
        watched_temp: dict[str, list[TrackedEpisode]] = {}

        for ep in episodios:
            ativo = (not ep.is_watched) and ep.status != EpisodeStatus.ASSISTIDO
            if ativo and ep.torrent_hash:
                hashes_ativos.add(ep.torrent_hash.strip().lower())
            for caminho in (ep.raw_file_path, ep.processed_file_path):
                if not caminho:
                    continue
                norm = _norm(caminho)
                st = _stat_seguro(caminho)
                if ativo:
                    paths_ativos.add(norm)
                    if st is not None:
                        inodes_ativos.add(_chave_inode(caminho, st))
                if ativo or ep.anilist_id in anilist_ativos:
                    paths_bib.add(norm)
                    if st is not None:
                        inodes_bib.add(_chave_inode(caminho, st))
            if not ativo and ep.raw_file_path:
                watched_temp.setdefault(_norm(ep.raw_file_path), []).append(ep)

        return _ProtecaoLimpeza(
            paths_ativos=paths_ativos,
            inodes_ativos=inodes_ativos,
            hashes_ativos=hashes_ativos,
            paths_bib_protegidos=paths_bib,
            inodes_bib_protegidos=inodes_bib,
            pastas_obras_ativas=pastas_ativas,
            watched_por_temp_path=watched_temp,
        )

    def _escanear_biblioteca(
        self, protecao: _ProtecaoLimpeza
    ) -> tuple[int, set[tuple[object, ...]], list[tuple[str, int]]]:
        inodes_bib: set[tuple[object, ...]] = set()
        bytes_bib = 0
        bib_orfaos: list[tuple[str, int]] = []
        for caminho, st in _caminhar_arquivos(self._library_dir):
            chave = _chave_inode(caminho, st)
            if chave not in inodes_bib:
                inodes_bib.add(chave)
                bytes_bib += int(st.st_size)
            if self._biblioteca_arquivo_protegido(caminho, chave, protecao):
                continue
            bib_orfaos.append((caminho, int(st.st_size)))
        return bytes_bib, inodes_bib, bib_orfaos

    def _biblioteca_arquivo_protegido(
        self, caminho: str, chave: tuple[object, ...], protecao: _ProtecaoLimpeza
    ) -> bool:
        if os.path.splitext(caminho)[1].lower() not in EXTENSOES_MIDIA_ORFAOS:
            return True
        norm = _norm(caminho)
        if norm in protecao.paths_bib_protegidos or chave in protecao.inodes_bib_protegidos:
            return True
        return any(esta_dentro_de(caminho, pasta) for pasta in protecao.pastas_obras_ativas)

    def _escanear_temp(
        self,
        raizes_temp: Sequence[str],
        inodes_bib: set[tuple[object, ...]],
        protecao: _ProtecaoLimpeza,
    ) -> tuple[int, list[tuple[str, int, list[TrackedEpisode]]], tuple[int, int, int, int]]:
        inodes_dl: set[tuple[object, ...]] = set()
        bytes_dl = 0
        temp_candidatos: list[tuple[str, int, list[TrackedEpisode]]] = []
        arqs_assist, bytes_assist, arqs_orf_t, bytes_orf_t = 0, 0, 0, 0

        for raiz in raizes_temp:
            for caminho, st in _caminhar_arquivos(raiz):
                chave = _chave_inode(caminho, st)
                if chave not in inodes_bib and chave not in inodes_dl:
                    inodes_dl.add(chave)
                    bytes_dl += int(st.st_size)
                eps_w = self._classificar_candidato_temp(caminho, chave, protecao)
                if eps_w is None:
                    continue
                tam = int(st.st_size)
                temp_candidatos.append((caminho, tam, eps_w))
                if eps_w:
                    arqs_assist += 1
                    bytes_assist += tam
                else:
                    arqs_orf_t += 1
                    bytes_orf_t += tam
        return bytes_dl, temp_candidatos, (arqs_assist, bytes_assist, arqs_orf_t, bytes_orf_t)

    def _classificar_candidato_temp(
        self,
        caminho: str,
        chave: tuple[object, ...],
        protecao: _ProtecaoLimpeza,
    ) -> list[TrackedEpisode] | None:
        if os.path.splitext(caminho)[1].lower() in _EXTENSOES_INCOMPLETAS:
            return None
        norm = _norm(caminho)
        if norm in protecao.paths_ativos or chave in protecao.inodes_ativos:
            return None
        eps_w = protecao.watched_por_temp_path.get(norm, [])
        if any((e.torrent_hash or "").strip().lower() in protecao.hashes_ativos for e in eps_w):
            return None
        return eps_w

    def _coletar_plano(
        self,
    ) -> tuple[
        DiagnosticoArmazenamentoDisco,
        list[tuple[str, int, list[TrackedEpisode]]],
        list[tuple[str, int]],
        Sequence[str],
    ]:
        protecao = self._construir_protecao()
        bytes_bib, inodes_bib, bib_orfaos = self._escanear_biblioteca(protecao)
        raizes_temp = listar_raizes_temp_downloads(self._library_dir, self._temp_downloads_dir)
        bytes_dl, temp_cands, contadores = self._escanear_temp(raizes_temp, inodes_bib, protecao)
        arqs_assist, bytes_assist, arqs_orf_t, bytes_orf_t = contadores
        legado = obter_pasta_temp_downloads_legada(self._library_dir)
        diag = DiagnosticoArmazenamentoDisco(
            bytes_biblioteca=bytes_bib,
            bytes_downloads=bytes_dl,
            bytes_livres_volume=_bytes_livres_volume(self._library_dir),
            arquivos_temp_assistidos=arqs_assist,
            bytes_temp_assistidos=bytes_assist,
            arquivos_temp_orfaos=arqs_orf_t,
            bytes_temp_orfaos=bytes_orf_t,
            arquivos_biblioteca_orfaos=len(bib_orfaos),
            bytes_biblioteca_orfaos=sum(tam for _, tam in bib_orfaos),
            possui_temp_legado=bool(legado and os.path.isdir(legado)),
        )
        return diag, temp_cands, bib_orfaos, raizes_temp

    def inspecionar_armazenamento(self) -> DiagnosticoArmazenamentoDisco:
        """Retorna snapshot deduplicado de espaco usado e sobras limpaveis."""
        diag, _, _, _ = self._coletar_plano()
        return diag

    def _remover_temp_candidato(
        self,
        caminho: str,
        eps_watched: list[TrackedEpisode],
        bloqueados: list[str],
        erros: list[str],
    ) -> tuple[bool, int]:
        if eps_watched:
            hashes = [(e.torrent_hash or "").strip() for e in eps_watched if (e.torrent_hash or "").strip()]
            if hashes and self._downloader is not None:
                remover_torrent_e_temp_se_exclusivo(
                    self._repo,
                    self._downloader,
                    hashes[0],
                    None,
                    self._library_dir,
                    temp_downloads_dir=self._temp_downloads_dir,
                    ignorar_episode_ids=[e.episode_id for e in eps_watched],
                )
        if not self._excluir_arquivo(caminho, bloqueados, erros):
            return False, 0
        atualizados = 0
        for ep in eps_watched:
            tem_bib = bool(ep.processed_file_path and os.path.isfile(ep.processed_file_path))
            if tem_bib:
                self._repo.salvar_episodio(replace(ep, raw_file_path=None, torrent_hash=None))
            else:
                self._repo.limpar_arquivo_processado(ep.episode_id, limpar_raw=True)
            atualizados += 1
        return True, atualizados

    def _excluir_arquivo(self, caminho: str, bloqueados: list[str], erros: list[str]) -> bool:
        if not os.path.isfile(caminho):
            return True
        try:
            os.remove(caminho)
            return True
        except PermissionError:
            bloqueados.append(caminho)
            return False
        except OSError as exc:
            erros.append(f"{os.path.basename(caminho)}: {exc}")
            return False

    def _limpar_lista_biblioteca(
        self,
        bib_orfaos: Sequence[tuple[str, int]],
        bloqueados: list[str],
        erros: list[str],
    ) -> tuple[int, int, int]:
        arqs, freed = 0, 0
        for caminho, tamanho in bib_orfaos:
            if os.path.splitext(caminho)[1].lower() not in EXTENSOES_MIDIA_ORFAOS:
                continue
            if not esta_dentro_de(caminho, self._library_dir):
                continue
            if self._excluir_arquivo(caminho, bloqueados, erros):
                arqs += 1
                freed += tamanho
        pastas = _limpar_pastas_vazias_subarvore(self._library_dir)
        return arqs, freed, pastas

    def limpar_sobras(
        self,
        incluir_sobras_temp: bool = True,
        incluir_orfaos_biblioteca: bool = False,
    ) -> ResultadoLimpezaSobrasDisco:
        """Executa limpeza seletiva conforme opcoes marcadas e retorna resumo auditavel."""
        _, temp_cands, bib_orfaos, raizes_temp = self._coletar_plano()
        arqs_temp, bytes_temp, eps_atualizados, pastas = 0, 0, 0, 0
        arqs_bib, bytes_bib = 0, 0
        bloqueados: list[str] = []
        erros: list[str] = []

        if incluir_sobras_temp:
            for caminho, tamanho, eps_w in temp_cands:
                ok, qtd_ep = self._remover_temp_candidato(caminho, eps_w, bloqueados, erros)
                if ok:
                    arqs_temp += 1
                    bytes_temp += tamanho
                    eps_atualizados += qtd_ep
            pastas += sum(_limpar_pastas_vazias_subarvore(raiz) for raiz in raizes_temp)

        if incluir_orfaos_biblioteca:
            arqs_bib, bytes_bib, pastas_bib = self._limpar_lista_biblioteca(bib_orfaos, bloqueados, erros)
            pastas += pastas_bib

        total = arqs_temp + arqs_bib
        liberados = formatar_tamanho_bytes(bytes_temp + bytes_bib)
        if total == 0 and not bloqueados and not erros:
            msg = "Nenhuma sobra removivel foi encontrada."
        else:
            msg = f"Limpeza concluida: {total} arquivo(s) removido(s) ({liberados} liberados)."
            if bloqueados:
                msg += f" {len(bloqueados)} arquivo(s) em uso foram ignorados."
        return ResultadoLimpezaSobrasDisco(
            arquivos_temp_removidos=arqs_temp,
            bytes_temp_liberados=bytes_temp,
            arquivos_biblioteca_removidos=arqs_bib,
            bytes_biblioteca_liberados=bytes_bib,
            episodios_atualizados=eps_atualizados,
            pastas_vazias_removidas=pastas,
            bloqueados=tuple(bloqueados),
            erros=tuple(erros),
            mensagem=msg,
        )
