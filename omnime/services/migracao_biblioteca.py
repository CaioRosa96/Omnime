"""Servico de verificacao de espaco em disco e migracao da pasta da Biblioteca."""
from __future__ import annotations

import os
import shutil
from dataclasses import replace

from ..domain.formatadores import formatar_tamanho_bytes
from ..domain.models import ResultadoMigracaoBiblioteca, TrackedEpisode
from ..logger import app_logger
from ..ports.downloader_port import DownloaderPort
from ..ports.repository_port import RepositoryPort
from .caminhos_pipeline import (
    esta_dentro_de,
    obter_pasta_temp_downloads,
    obter_pasta_temp_downloads_legada,
    sanitizar_nome_pasta,
)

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


def _remover_pastas_vazias(raiz: str, ignorar: str | None = None) -> None:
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


def _obter_dispositivo_ancestral(caminho: str) -> int | None:
    atual = os.path.abspath(caminho)
    while atual and not os.path.exists(atual):
        pai = os.path.dirname(atual)
        if pai == atual:
            break
        atual = pai
    if not atual or not os.path.exists(atual):
        return None
    try:
        return int(os.stat(atual).st_dev)
    except OSError:
        return None


def _mesmo_volume(caminho_a: str, caminho_b: str) -> bool:
    dev_a = _obter_dispositivo_ancestral(caminho_a)
    dev_b = _obter_dispositivo_ancestral(caminho_b)
    if dev_a is not None and dev_b is not None:
        return dev_a == dev_b
    drive_a = os.path.splitdrive(os.path.abspath(caminho_a))[0].lower()
    drive_b = os.path.splitdrive(os.path.abspath(caminho_b))[0].lower()
    return bool(drive_a and drive_b and drive_a == drive_b)


def _calcular_bytes_necessarios(
    plano: list[tuple[str, str, int]], antigo_abs: str, novo_abs: str
) -> int:
    """Soma bytes necessarios deduplicando hardlinks do mesmo volume."""
    if not _mesmo_volume(antigo_abs, novo_abs):
        return sum(tam for _, _, tam in plano)
    inodes_vistos: set[tuple[int, int]] = set()
    total = 0
    for origem, _, tam in plano:
        try:
            st = os.stat(origem)
            if st.st_ino != 0:
                chave_inode = (int(st.st_dev), int(st.st_ino))
                if chave_inode in inodes_vistos:
                    continue
                inodes_vistos.add(chave_inode)
        except OSError:
            pass
        total += tam
    return total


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

    def __init__(
        self,
        repo: RepositoryPort,
        downloader: DownloaderPort | None = None,
        temp_downloads_dir: str | None = None,
    ) -> None:
        self._repo = repo
        self._downloader = downloader
        self._temp_downloads_dir = temp_downloads_dir

    def definir_downloader(self, downloader: DownloaderPort | None) -> None:
        """Atualiza a referencia do adaptador de downloads apos alteracao de configuracoes."""
        self._downloader = downloader

    def definir_temp_downloads_dir(self, novo_dir: str | None) -> None:
        """Atualiza o diretorio customizado de downloads temporarios."""
        self._temp_downloads_dir = novo_dir

    def _mapa_titulos_obras(self) -> dict[int, str]:
        return {
            int(obra.anilist_id): sanitizar_nome_pasta(obra.canonical_title)
            for obra in self._repo.listar_obras()
        }

    def _planejar_movimentacoes(
        self,
        antigo_abs: str,
        novo_abs: str,
        episodios: list[TrackedEpisode],
        titulos_por_id: dict[int, str],
        antigo_temp_opt: str | None = None,
        novo_temp_opt: str | None = None,
    ) -> list[tuple[str, str, int]]:
        plano: list[tuple[str, str, int]] = []
        vistos: set[str] = set()
        eps_por_arq = {
            os.path.normcase(os.path.abspath(c)): ep
            for ep in episodios
            for c in (ep.processed_file_path, ep.raw_file_path)
            if c
        }
        temp_antigo = os.path.abspath(
            obter_pasta_temp_downloads(antigo_abs, temp_downloads_dir=antigo_temp_opt)
        )
        temp_novo = os.path.abspath(
            obter_pasta_temp_downloads(novo_abs, temp_downloads_dir=novo_temp_opt)
        )
        legada_antiga = os.path.abspath(obter_pasta_temp_downloads_legada(antigo_abs))

        self._coletar_movimentacoes_biblioteca(
            antigo_abs, novo_abs, temp_novo, legada_antiga, eps_por_arq, titulos_por_id, vistos, plano
        )
        self._coletar_movimentacoes_temp(temp_antigo, temp_novo, vistos, plano)
        self._coletar_movimentacoes_processados_externos(episodios, novo_abs, titulos_por_id, vistos, plano)
        return plano

    @staticmethod
    def _coletar_movimentacoes_biblioteca(
        antigo_abs: str,
        novo_abs: str,
        temp_novo: str,
        legada_antiga: str,
        eps_por_arq: dict[str, TrackedEpisode],
        titulos_por_id: dict[int, str],
        vistos: set[str],
        plano: list[tuple[str, str, int]],
    ) -> None:
        mesmo_dir = os.path.normcase(antigo_abs) == os.path.normcase(novo_abs)
        if mesmo_dir or not os.path.isdir(antigo_abs):
            return
        novo_dentro_antigo = _esta_dentro_de(novo_abs, antigo_abs)
        for raiz, _, arquivos in os.walk(antigo_abs):
            if (novo_dentro_antigo and _esta_dentro_de(raiz, novo_abs)) or _esta_dentro_de(raiz, temp_novo):
                continue
            rel_dir = os.path.relpath(raiz, antigo_abs)
            dentro_legada = _esta_dentro_de(raiz, legada_antiga) and (
                os.path.normcase(legada_antiga) != os.path.normcase(temp_novo)
            )
            for nome in arquivos:
                origem = os.path.abspath(os.path.join(raiz, nome))
                chave = os.path.normcase(origem)
                if chave in vistos:
                    continue
                destino = MigradorBibliotecaService._resolver_destino_arquivo_biblioteca(
                    raiz, nome, rel_dir, dentro_legada, legada_antiga, temp_novo, novo_abs, chave, eps_por_arq, titulos_por_id
                )
                vistos.add(chave)
                plano.append((origem, os.path.abspath(destino), os.path.getsize(origem)))

    @staticmethod
    def _resolver_destino_arquivo_biblioteca(
        raiz: str,
        nome: str,
        rel_dir: str,
        dentro_legada: bool,
        legada_antiga: str,
        temp_novo: str,
        novo_abs: str,
        chave: str,
        eps_por_arq: dict[str, TrackedEpisode],
        titulos_por_id: dict[int, str],
    ) -> str:
        if dentro_legada:
            rel_temp = os.path.relpath(raiz, legada_antiga)
            return os.path.join(temp_novo, nome) if rel_temp == "." else os.path.join(temp_novo, rel_temp, nome)
        if rel_dir == ".":
            ep_ref = eps_por_arq.get(chave)
            pasta = titulos_por_id.get(ep_ref.anilist_id) if ep_ref else None
            return os.path.join(novo_abs, pasta, nome) if pasta else os.path.join(novo_abs, nome)
        return os.path.join(novo_abs, rel_dir, nome)

    @staticmethod
    def _coletar_movimentacoes_temp(
        temp_antigo: str,
        temp_novo: str,
        vistos: set[str],
        plano: list[tuple[str, str, int]],
    ) -> None:
        if not os.path.isdir(temp_antigo) or os.path.normcase(temp_antigo) == os.path.normcase(temp_novo):
            return
        for raiz, _, arquivos in os.walk(temp_antigo):
            if _esta_dentro_de(raiz, temp_novo):
                continue
            rel_temp = os.path.relpath(raiz, temp_antigo)
            for nome in arquivos:
                origem = os.path.abspath(os.path.join(raiz, nome))
                chave = os.path.normcase(origem)
                if chave in vistos:
                    continue
                destino = os.path.join(temp_novo, nome) if rel_temp == "." else os.path.join(temp_novo, rel_temp, nome)
                vistos.add(chave)
                plano.append((origem, os.path.abspath(destino), os.path.getsize(origem)))

    @staticmethod
    def _coletar_movimentacoes_processados_externos(
        episodios: list[TrackedEpisode],
        novo_abs: str,
        titulos_por_id: dict[int, str],
        vistos: set[str],
        plano: list[tuple[str, str, int]],
    ) -> None:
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
            plano.append(
                (proc_abs, os.path.abspath(os.path.join(novo_abs, pasta, os.path.basename(proc_abs))), os.path.getsize(proc_abs))
            )

    def possui_arquivos_para_migrar(
        self,
        antigo_dir: str,
        novo_dir: str,
        antigo_temp_dir: str | None = None,
        novo_temp_dir: str | None = None,
    ) -> bool:
        """Indica se existem arquivos na pasta antiga ou processados fora do novo destino."""
        temp_ant = self._temp_downloads_dir if antigo_temp_dir is None else antigo_temp_dir
        temp_nov = temp_ant if novo_temp_dir is None else novo_temp_dir
        return bool(
            self._planejar_movimentacoes(
                os.path.abspath(antigo_dir),
                os.path.abspath(novo_dir),
                self._repo.listar_episodios(),
                self._mapa_titulos_obras(),
                antigo_temp_opt=temp_ant,
                novo_temp_opt=temp_nov,
            )
        )

    def migrar_biblioteca(
        self,
        antigo_dir: str,
        novo_dir: str,
        antigo_temp_dir: str | None = None,
        novo_temp_dir: str | None = None,
    ) -> ResultadoMigracaoBiblioteca:
        """Verifica espaco livre no destino, move arquivos preservando pastas por anime e atualiza banco."""
        antigo_abs, novo_abs = os.path.abspath(antigo_dir), os.path.abspath(novo_dir)
        temp_ant_opt = self._temp_downloads_dir if antigo_temp_dir is None else antigo_temp_dir
        temp_nov_opt = temp_ant_opt if novo_temp_dir is None else novo_temp_dir
        temp_antigo = os.path.abspath(obter_pasta_temp_downloads(antigo_abs, temp_downloads_dir=temp_ant_opt))
        temp_novo = os.path.abspath(obter_pasta_temp_downloads(novo_abs, temp_downloads_dir=temp_nov_opt))
        titulos = self._mapa_titulos_obras()
        episodios = self._repo.listar_episodios()
        plano = self._planejar_movimentacoes(
            antigo_abs,
            novo_abs,
            episodios,
            titulos,
            antigo_temp_opt=temp_ant_opt,
            novo_temp_opt=temp_nov_opt,
        )

        required_bytes = _calcular_bytes_necessarios(plano, antigo_abs, novo_abs)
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
        delegados = self._delegar_torrents_qbit(
            episodios, antigo_abs, novo_abs, titulos, temp_ant_opt=temp_ant_opt, temp_nov_opt=temp_nov_opt
        )
        movidos, erros = self._executar_movimentacoes(plano, delegados)
        self._atualizar_episodios(episodios, movidos)
        ignorar_ant = novo_abs if _esta_dentro_de(novo_abs, antigo_abs) else (
            temp_novo if _esta_dentro_de(temp_novo, antigo_abs) else None
        )
        _remover_pastas_vazias(antigo_abs, ignorar=ignorar_ant)
        if os.path.isdir(temp_antigo) and os.path.normcase(temp_antigo) != os.path.normcase(temp_novo):
            _remover_pastas_vazias(
                temp_antigo, ignorar=temp_novo if _esta_dentro_de(temp_novo, temp_antigo) else None
            )

        sucesso = len(erros) == 0
        msg = _mensagem_resultado(novo_abs, temp_novo, len(movidos), required_bytes, len(erros))
        app_logger.info("[MIGRACAO] %s", msg)
        return ResultadoMigracaoBiblioteca(
            sucesso, True, antigo_abs, novo_abs, len(movidos), required_bytes, available_bytes, temp_novo, msg, tuple(erros)
        )

    def migrar_temp_downloads_legado(
        self, library_dir: str, temp_downloads_dir: str | None = None
    ) -> ResultadoMigracaoBiblioteca:
        """Move _temp_downloads legado de dentro da Biblioteca para a pasta irma ou customizada."""
        lib_abs = os.path.abspath(library_dir)
        legada = os.path.abspath(obter_pasta_temp_downloads_legada(lib_abs))
        temp_opt = self._temp_downloads_dir if temp_downloads_dir is None else temp_downloads_dir
        temp_novo = os.path.abspath(obter_pasta_temp_downloads(lib_abs, temp_downloads_dir=temp_opt))
        available_bytes = obter_espaco_livre_destino(temp_novo)

        if os.path.normcase(legada) == os.path.normcase(temp_novo) or not os.path.isdir(legada):
            return ResultadoMigracaoBiblioteca(
                True,
                True,
                legada,
                temp_novo,
                0,
                0,
                available_bytes,
                temp_novo,
                "Nenhuma pasta _temp_downloads legada pendente dentro da Biblioteca.",
            )

        plano: list[tuple[str, str, int]] = []
        for raiz, _, arquivos in os.walk(legada):
            if _esta_dentro_de(raiz, temp_novo):
                continue
            rel = os.path.relpath(raiz, legada)
            for nome in arquivos:
                origem = os.path.abspath(os.path.join(raiz, nome))
                destino = os.path.join(temp_novo, nome) if rel == "." else os.path.join(temp_novo, rel, nome)
                plano.append((origem, os.path.abspath(destino), os.path.getsize(origem)))

        if not plano:
            _remover_pastas_vazias(legada)
            return ResultadoMigracaoBiblioteca(
                True,
                True,
                legada,
                temp_novo,
                0,
                0,
                available_bytes,
                temp_novo,
                "Nenhuma pasta _temp_downloads legada pendente dentro da Biblioteca.",
            )

        required_bytes = _calcular_bytes_necessarios(plano, legada, temp_novo)
        if required_bytes > available_bytes:
            msg = (
                f"Espaco insuficiente em '{temp_novo}'. "
                f"Necessario: {formatar_tamanho_bytes(required_bytes)} | Disponivel: {formatar_tamanho_bytes(available_bytes)}."
            )
            return ResultadoMigracaoBiblioteca(
                False, False, legada, temp_novo, 0, required_bytes, available_bytes, temp_novo, msg
            )

        os.makedirs(temp_novo, exist_ok=True)
        titulos = self._mapa_titulos_obras()
        episodios = self._repo.listar_episodios()
        eps_legado = [
            ep
            for ep in episodios
            if (ep.raw_file_path and _esta_dentro_de(ep.raw_file_path, legada))
            or os.path.isdir(os.path.join(legada, titulos.get(ep.anilist_id, "")))
        ]
        delegados = self._delegar_torrents_qbit(
            eps_legado, lib_abs, lib_abs, titulos, temp_ant_opt=None, temp_nov_opt=temp_opt
        )
        movidos, erros = self._executar_movimentacoes(plano, delegados)
        self._atualizar_episodios(episodios, movidos)
        _remover_pastas_vazias(legada, ignorar=temp_novo if _esta_dentro_de(temp_novo, legada) else None)
        sucesso = len(erros) == 0
        msg = (
            f"{len(movidos)} arquivo(s) temporario(s) movido(s) para '{temp_novo}'."
            if sucesso
            else f"{len(movidos)} arquivo(s) movido(s) com {len(erros)} falha(s) ao mover _temp_downloads."
        )
        app_logger.info("[MIGRACAO] %s", msg)
        return ResultadoMigracaoBiblioteca(
            sucesso, True, legada, temp_novo, len(movidos), required_bytes, available_bytes, temp_novo, msg, tuple(erros)
        )

    def _delegar_torrents_qbit(
        self,
        episodios: list[TrackedEpisode],
        antigo_abs: str,
        novo_abs: str,
        titulos_por_id: dict[int, str],
        temp_ant_opt: str | None = None,
        temp_nov_opt: str | None = None,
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
            pasta_temp = obter_pasta_temp_downloads(novo_abs, nome_anime, temp_downloads_dir=temp_nov_opt)
            legada_ep = obter_pasta_temp_downloads_legada(antigo_abs, nome_anime)
            irma_ant_ep = obter_pasta_temp_downloads(antigo_abs, nome_anime, temp_downloads_dir=temp_ant_opt)
            mudou_local_temp = (
                os.path.normcase(os.path.abspath(irma_ant_ep)) != os.path.normcase(os.path.abspath(pasta_temp))
                or bool(ep.raw_file_path and _esta_dentro_de(ep.raw_file_path, legada_ep))
            )
            if not mudou_local_temp:
                continue
            if ep.torrent_hash not in hashes_ok:
                os.makedirs(pasta_temp, exist_ok=True)
                hashes_ok[ep.torrent_hash] = bool(dl.mover_torrent(ep.torrent_hash, pasta_temp))
            if hashes_ok[ep.torrent_hash]:
                if ep.raw_file_path:
                    delegados.add(os.path.normcase(os.path.abspath(ep.raw_file_path)))
                delegados.add(os.path.normcase(os.path.abspath(irma_ant_ep)))
                delegados.add(os.path.normcase(os.path.abspath(legada_ep)))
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
