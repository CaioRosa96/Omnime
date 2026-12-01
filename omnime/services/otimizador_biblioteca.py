"""Servico de deduplicacao segura NTFS via hardlinks para economia de disco na Biblioteca."""
from __future__ import annotations

import os

from ..domain.formatadores import formatar_tamanho_bytes
from ..domain.models import ResultadoOtimizacaoBiblioteca
from ..logger import app_logger
from ..ports.repository_port import RepositoryPort
from .caminhos_pipeline import (
    pode_modificar_arquivo_biblioteca,
    substituir_por_hardlink_se_identico,
)


class OtimizadorBibliotecaService:
    """Converte copias duplicadas ORIGINAL_PT na Biblioteca em hardlinks NTFS sem tocar em seeds."""

    def __init__(
        self,
        repo: RepositoryPort,
        library_dir: str,
        temp_downloads_dir: str | None = None,
    ) -> None:
        self._repo = repo
        self._library_dir = library_dir
        self._temp_downloads_dir = temp_downloads_dir

    def definir_library_dir(self, novo_dir: str) -> None:
        """Atualiza o diretorio base da biblioteca."""
        self._library_dir = novo_dir

    def definir_temp_downloads_dir(self, novo_dir: str | None) -> None:
        """Atualiza o diretorio customizado de downloads temporarios."""
        self._temp_downloads_dir = novo_dir

    def deduplicar_hardlinks(self) -> ResultadoOtimizacaoBiblioteca:
        """Valida pares (raw, processed) por tamanho e SHA-256 e cria hardlinks NTFS atomicos."""
        verificados = 0
        criados = 0
        economizados = 0
        ja_hardlinks = 0
        distintos = 0
        erros: list[str] = []

        for ep in self._repo.listar_episodios():
            raw = ep.raw_file_path
            proc = ep.processed_file_path
            if not raw or not proc:
                continue
            if not os.path.isfile(raw) or not os.path.isfile(proc):
                continue

            pode, _ = pode_modificar_arquivo_biblioteca(
                proc, raw, self._library_dir, self._temp_downloads_dir
            )
            if not pode:
                continue

            verificados += 1
            _, bytes_ep, status = substituir_por_hardlink_se_identico(raw, proc)
            if status == "hardlink_criado":
                criados += 1
                economizados += bytes_ep
                app_logger.info(
                    "[OTIMIZADOR] Hardlink criado para %s (%s): %s",
                    ep.episode_id,
                    formatar_tamanho_bytes(bytes_ep),
                    proc,
                )
            elif status == "ja_hardlink":
                ja_hardlinks += 1
            elif status == "diferente":
                distintos += 1
            else:
                erros.append(f"{ep.episode_id}: nao foi possivel substituir por hardlink ({proc}).")

        if criados > 0:
            msg = (
                f"Otimizacao concluida: {criados} arquivo(s) compartilhado(s) sem duplicar "
                f"({formatar_tamanho_bytes(economizados)} liberados em disco)."
            )
        else:
            msg = (
                f"Biblioteca verificada ({verificados} arquivo(s)): "
                f"{ja_hardlinks} ja compartilhado(s), {distintos} distinto(s)."
            )
        return ResultadoOtimizacaoBiblioteca(
            arquivos_verificados=verificados,
            hardlinks_criados=criados,
            bytes_economizados=economizados,
            ja_hardlinks=ja_hardlinks,
            ignorados_diferentes=distintos,
            erros=tuple(erros),
            mensagem=msg,
        )
