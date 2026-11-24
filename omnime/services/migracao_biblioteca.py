"""Servico de verificacao de espaco em disco e migracao da pasta da Biblioteca."""
from __future__ import annotations

from dataclasses import replace
import os
import shutil
from typing import Optional

from ..domain.formatadores import formatar_tamanho_bytes
from ..domain.models import ResultadoMigracaoBiblioteca, TrackedEpisode
from ..logger import app_logger
from ..ports.downloader_port import DownloaderPort
from ..ports.repository_port import RepositoryPort
from .caminhos_pipeline import esta_dentro_de, obter_pasta_temp_downloads, sanitizar_nome_pasta

_esta_dentro_de = esta_dentro_de


def obter_espaco_livre_destino(caminho_destino: str) -> int:
    """Consulta o espaco livre em bytes do volume onde o destino sera gravado."""
    atual = os.path.abspath(caminho_destino)
    while atual and not os.path.exists(atual):
        pai = os.path.dirname(atual)
        if pai == atual:
            break
        atual = pai
    return int(shutil.disk_usage(atual).free)


def _remover_pastas_vazias(raiz: str, ignorar: Optional[str] = None) -> None:
    if not os.path.isdir(raiz):
        return
    for atual, _, _ in os.walk(raiz, topdown=False):
        if ignorar and _esta_dentro_de(atual, ignorar):
            continue
        try:
            if not os.listdir(atual):
                os.rmdir(atual)
        except OSError:
            pass


def _mensagem_resultado(
    novo_abs: str, temp_novo: str, qtd_movidos: int, required_bytes: int, qtd_erros: int
) -> str:
    if qtd_erros > 0:
        return f"{qtd_movidos} arquivo(s) movido(s) com {qtd_erros} falha(s) ao migrar para '{novo_abs}'."
    if qtd_movidos == 0:
        return (
            f"Pasta da Biblioteca atualizada para '{novo_abs}'. "
            f"Pasta temporaria de downloads pronta em '{temp_novo}'."
        )
    return (
        f"{qtd_movidos} arquivo(s) ({formatar_tamanho_bytes(required_bytes)}) "
        f"movido(s) para '{novo_abs}' mantendo a separacao por anime."
    )


class MigradorBibliotecaService:
    """Move arquivos e torrents ativos ao alterar a pasta da Biblioteca preservando pastas por anime."""

    def __init__(self, repo: RepositoryPort, downloader: Optional[DownloaderPort] = None) -> None:
        self._repo = repo
        self._downloader = downloader

    def definir_downloader(self, downloader: Optional[DownloaderPort]) -> None:
        """Atualiza a referencia do adaptador de downloads apos alteracao de configuracoes."""
        self._downloader = downloader

    def _mapa_titulos_obras(self) -> dict[int, str]:
        return {
            int(obra.anilist_id): sanitizar_nome_pasta(obra.canonical_title)
            for obra in self._repo.listar_obras()
        }

    def _planejar_movimentacoes(
        self, antigo_abs: str, novo_abs: str, episodios: list[TrackedEpisode], titulos_por_id: dict[int, str]
    ) -> list[tuple[str, str, int]]:
        plano: list[tuple[str, str, int]] = []
        vistos: set[str] = set()
        eps_por_arq = {
            os.path.normcase(os.path.abspath(c)): ep
            for ep in episodios
            for c in (ep.processed_file_path, ep.raw_file_path)
            if c
        }
        mesmo_dir = os.path.normcase(antigo_abs) == os.path.normcase(novo_abs)
        novo_dentro_antigo = _esta_dentro_de(novo_abs, antigo_abs) and not mesmo_dir

        if os.path.isdir(antigo_abs) and not mesmo_dir:
            for raiz, _, arquivos in os.walk(antigo_abs):
                if novo_dentro_antigo and _esta_dentro_de(raiz, novo_abs):
                    continue
                rel_dir = os.path.relpath(raiz, antigo_abs)
                for nome in arquivos:
                    origem = os.path.abspath(os.path.join(raiz, nome))
                    chave = os.path.normcase(origem)
                    if chave in vistos:
                        continue
                    if rel_dir == ".":
                        ep_ref = eps_por_arq.get(chave)
                        pasta = titulos_por_id.get(ep_ref.anilist_id) if ep_ref else None
                        destino = os.path.join(novo_abs, pasta, nome) if pasta else os.path.join(novo_abs, nome)
                    else:
                        destino = os.path.join(novo_abs, rel_dir, nome)
                    vistos.add(chave)
                    plano.append((origem, os.path.abspath(destino), os.path.getsize(origem)))

        for ep in episodios:
            proc = ep.processed_file_path
            if not proc or not os.path.isfile(proc):
                continue
            proc_abs = os.path.abspath(proc)
            chave = os.path.normcase(proc_abs)
            if chave in vistos or _esta_dentro_de(proc_abs, novo_abs):
                continue
            if ep.raw_file_path and os.path.normcase(os.path.abspath(ep.raw_file_path)) == chave:
                continue
            pasta = titulos_por_id.get(ep.anilist_id) or sanitizar_nome_pasta(f"Anime {ep.anilist_id}")
            vistos.add(chave)
            plano.append((proc_abs, os.path.abspath(os.path.join(novo_abs, pasta, os.path.basename(proc_abs))), os.path.getsize(proc_abs)))
        return plano

    def possui_arquivos_para_migrar(self, antigo_dir: str, novo_dir: str) -> bool:
        """Indica se existem arquivos na pasta antiga ou processados fora do novo destino."""
        return bool(
            self._planejar_movimentacoes(
                os.path.abspath(antigo_dir), os.path.abspath(novo_dir), self._repo.listar_episodios(), self._mapa_titulos_obras()
            )
        )

    def migrar_biblioteca(self, antigo_dir: str, novo_dir: str) -> ResultadoMigracaoBiblioteca:
        """Verifica espaco livre no destino, move arquivos preservando pastas por anime e atualiza banco."""
        antigo_abs, novo_abs = os.path.abspath(antigo_dir), os.path.abspath(novo_dir)
        temp_novo = obter_pasta_temp_downloads(novo_abs)
        titulos = self._mapa_titulos_obras()
        episodios = self._repo.listar_episodios()
        plano = self._planejar_movimentacoes(antigo_abs, novo_abs, episodios, titulos)

        required_bytes = sum(tam for _, _, tam in plano)
        available_bytes = obter_espaco_livre_destino(novo_abs)
        if required_bytes > available_bytes:
            msg = (
                f"Espaco insuficiente em '{novo_abs}'. "
                f"Necessario: {formatar_tamanho_bytes(required_bytes)} | Disponivel: {formatar_tamanho_bytes(available_bytes)}."
            )
            app_logger.warning("[MIGRACAO] %s", msg)
            return ResultadoMigracaoBiblioteca(
                False, False, antigo_abs, novo_abs, 0, required_bytes, available_bytes, temp_novo, msg
            )

        os.makedirs(novo_abs, exist_ok=True)
        os.makedirs(temp_novo, exist_ok=True)
        delegados = self._delegar_torrents_qbit(episodios, antigo_abs, novo_abs, titulos)
        movidos, erros = self._executar_movimentacoes(plano, delegados)
        self._atualizar_episodios(episodios, movidos)
        _remover_pastas_vazias(antigo_abs, ignorar=novo_abs if _esta_dentro_de(novo_abs, antigo_abs) else None)

        sucesso = len(erros) == 0
        msg = _mensagem_resultado(novo_abs, temp_novo, len(movidos), required_bytes, len(erros))
        app_logger.info("[MIGRACAO] %s", msg)
        return ResultadoMigracaoBiblioteca(
            sucesso, True, antigo_abs, novo_abs, len(movidos), required_bytes, available_bytes, temp_novo, msg, tuple(erros)
        )

    def _delegar_torrents_qbit(
        self, episodios: list[TrackedEpisode], antigo_abs: str, novo_abs: str, titulos_por_id: dict[int, str]
    ) -> set[str]:
        delegados: set[str] = set()
        dl = self._downloader
        if not (dl and callable(getattr(dl, "mover_torrent", None)) and callable(getattr(dl, "esta_online", None)) and dl.esta_online()):
            return delegados
        hashes_ok: dict[str, bool] = {}
        for ep in episodios:
            if not ep.torrent_hash:
                continue
            nome_anime = titulos_por_id.get(ep.anilist_id) or f"Anime {ep.anilist_id}"
            if ep.torrent_hash not in hashes_ok:
                pasta_temp = obter_pasta_temp_downloads(novo_abs, nome_anime)
                os.makedirs(pasta_temp, exist_ok=True)
                hashes_ok[ep.torrent_hash] = bool(dl.mover_torrent(ep.torrent_hash, pasta_temp))
            if hashes_ok[ep.torrent_hash]:
                if ep.raw_file_path:
                    delegados.add(os.path.normcase(os.path.abspath(ep.raw_file_path)))
                delegados.add(os.path.normcase(os.path.abspath(obter_pasta_temp_downloads(antigo_abs, nome_anime))))
        return delegados

    def _executar_movimentacoes(
        self, plano: list[tuple[str, str, int]], delegados: set[str]
    ) -> tuple[dict[str, str], list[str]]:
        movidos: dict[str, str] = {}
        erros: list[str] = []
        for origem, destino, _ in plano:
            chave_orig = os.path.normcase(origem)
            if chave_orig == os.path.normcase(destino):
                continue
            if not os.path.exists(origem) and os.path.exists(destino):
                movidos[chave_orig] = destino
                continue
            try:
                os.makedirs(os.path.dirname(destino), exist_ok=True)
                try:
                    shutil.move(origem, destino)
                except FileExistsError:
                    os.replace(origem, destino)
                movidos[chave_orig] = destino
            except OSError as exc:
                eh_delegado = chave_orig in delegados or any(_esta_dentro_de(origem, d) for d in delegados)
                if eh_delegado:
                    app_logger.info("[MIGRACAO] Arquivo '%s' gerenciado via mover_torrent no qBittorrent.", origem)
                    movidos[chave_orig] = destino
                else:
                    erros.append(f"{os.path.basename(origem)}: {exc}")
                    app_logger.error("[MIGRACAO] Falha ao mover '%s' para '%s': %s", origem, destino, exc)
        return movidos, erros

    def _atualizar_episodios(self, episodios: list[TrackedEpisode], movidos: dict[str, str]) -> None:
        for ep in episodios:
            proc_final = (
                movidos.get(os.path.normcase(os.path.abspath(ep.processed_file_path))) if ep.processed_file_path else None
            ) or ep.processed_file_path
            raw_final = (
                movidos.get(os.path.normcase(os.path.abspath(ep.raw_file_path))) if ep.raw_file_path else None
            ) or ep.raw_file_path
            if proc_final != ep.processed_file_path or raw_final != ep.raw_file_path:
                self._repo.salvar_episodio(replace(ep, processed_file_path=proc_final, raw_file_path=raw_final))
