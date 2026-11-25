"""Servico especializado em recuperacao e retraducao forcada de legendas."""
from __future__ import annotations

from dataclasses import replace
import os
from typing import Callable, Optional

from ..domain.enums import EpisodeStatus
from ..domain.models import TrackedEpisode
from ..logger import app_logger
from ..ports.downloader_port import DownloaderPort
from ..ports.repository_port import RepositoryPort
from .caminhos_pipeline import (
    gerar_caminho_legenda_errada,
    limpar_nome_pos_retraducao,
    pode_modificar_arquivo_biblioteca,
)
from .coordenador_batches import CoordenadorBatchesService
from .resolvedor_arquivos_batch import consultar_arquivo_episodio


class RetradutorLegendasService:
    """Isola a regra de retraducao de legendas, backup temporario e restauracao em falha."""

    def __init__(
        self,
        repo: RepositoryPort,
        downloader: DownloaderPort,
        library_dir: str,
        executor_pos_processamento: Callable[..., TrackedEpisode],
        marcador_erro_fatal: Callable[[TrackedEpisode, str], TrackedEpisode],
    ) -> None:
        self._repo = repo
        self._downloader = downloader
        self._library_dir = library_dir
        self._executar_pos_processamento = executor_pos_processamento
        self._marcar_erro_fatal = marcador_erro_fatal

    def definir_library_dir(self, novo_dir: str) -> None:
        """Atualiza a pasta da biblioteca associada ao servico."""
        self._library_dir = novo_dir

    def definir_downloader(self, downloader: DownloaderPort) -> None:
        """Atualiza a referencia do adaptador de downloads."""
        self._downloader = downloader

    def forcar_traducao_episodio(self, ep: TrackedEpisode) -> TrackedEpisode:
        """Forca nova traducao de legenda renomeando o arquivo antigo e removendo-o apos sucesso."""
        caminho_antigo = ep.processed_file_path
        caminho_renomeado: Optional[str] = None
        if caminho_antigo and os.path.isfile(caminho_antigo) and self._pode_renomear_arquivo_biblioteca(ep, caminho_antigo):
            candidato = gerar_caminho_legenda_errada(caminho_antigo)
            try:
                os.replace(caminho_antigo, candidato)
                caminho_renomeado = candidato
                app_logger.info("[BIBLIOTECA] Arquivo com legenda incorreta renomeado para %s", caminho_renomeado)
            except OSError as exc:
                app_logger.error("[BIBLIOTECA] Falha ao renomear %s: %s", caminho_antigo, exc)
                atualizado = replace(ep, error_message=f"Falha ao renomear arquivo atual: {exc}")
                self._repo.salvar_episodio(atualizado)
                return atualizado

        fonte_path, usou_renomeado = self._resolver_fonte_retraducao(ep, caminho_renomeado, caminho_antigo)
        if not fonte_path:
            self._restaurar_arquivo_renomeado(caminho_renomeado, caminho_antigo)
            return self._marcar_erro_fatal(ep, "Arquivo de video nao encontrado para retraduzir legenda.")

        ep_trad = replace(ep, status=EpisodeStatus.TRADUZINDO_LEGENDA, error_message=None)
        self._repo.salvar_episodio(ep_trad)
        resultado = self._executar_pos_processamento(
            ep_trad, fonte_path, skip_if_target_exists=False, preservar_raw_existente=usou_renomeado
        )

        if (
            resultado.status == EpisodeStatus.PRONTO_PARA_ASSISTIR
            and resultado.processed_file_path
            and os.path.isfile(resultado.processed_file_path)
        ):
            return self._concluir_substituicao_retraducao(resultado, caminho_renomeado)

        if caminho_renomeado and os.path.isfile(caminho_renomeado) and caminho_antigo and not os.path.exists(caminho_antigo):
            if self._restaurar_arquivo_renomeado(caminho_renomeado, caminho_antigo):
                resultado = replace(resultado, processed_file_path=caminho_antigo)
                self._repo.salvar_episodio(resultado)
        return resultado

    def _pode_renomear_arquivo_biblioteca(self, ep: TrackedEpisode, caminho_antigo: str) -> bool:
        pode, _ = pode_modificar_arquivo_biblioteca(caminho_antigo, ep.raw_file_path, self._library_dir)
        return pode

    def _resolver_fonte_retraducao(
        self, ep: TrackedEpisode, caminho_renomeado: Optional[str], caminho_antigo: Optional[str]
    ) -> tuple[Optional[str], bool]:
        if ep.raw_file_path and os.path.isfile(ep.raw_file_path):
            return ep.raw_file_path, False
        if ep.torrent_hash:
            obra = self._repo.obter_obra(ep.anilist_id)
            season_num = CoordenadorBatchesService.obter_temporada_obra(self._repo, obra)
            cand_raw = consultar_arquivo_episodio(
                self._downloader, ep.torrent_hash, ep.episode_number, season_number=season_num
            )
            if cand_raw and os.path.isfile(cand_raw):
                return cand_raw, False
        if caminho_renomeado and os.path.isfile(caminho_renomeado):
            return caminho_renomeado, True
        if caminho_antigo and os.path.isfile(caminho_antigo):
            return caminho_antigo, True
        return None, False

    @staticmethod
    def _restaurar_arquivo_renomeado(caminho_renomeado: Optional[str], caminho_antigo: Optional[str]) -> bool:
        if caminho_renomeado and os.path.isfile(caminho_renomeado) and caminho_antigo and not os.path.exists(caminho_antigo):
            try:
                os.replace(caminho_renomeado, caminho_antigo)
                app_logger.info("[BIBLIOTECA] Arquivo antigo restaurado para %s", caminho_antigo)
                return True
            except OSError as exc:
                app_logger.warning("[BIBLIOTECA] Falha ao restaurar %s: %s", caminho_antigo, exc)
        return False

    def _concluir_substituicao_retraducao(
        self, resultado: TrackedEpisode, caminho_renomeado: Optional[str]
    ) -> TrackedEpisode:
        caminho_final = str(resultado.processed_file_path)
        if (
            caminho_renomeado
            and os.path.isfile(caminho_renomeado)
            and os.path.abspath(caminho_renomeado) != os.path.abspath(caminho_final)
        ):
            try:
                os.remove(caminho_renomeado)
                app_logger.info("[BIBLIOTECA] Arquivo antigo com legenda incorreta excluido: %s", caminho_renomeado)
            except OSError as exc:
                app_logger.warning("[BIBLIOTECA] Falha ao excluir arquivo antigo %s: %s", caminho_renomeado, exc)

        if "_legenda_errada" in os.path.basename(caminho_final):
            caminho_limpo = limpar_nome_pos_retraducao(caminho_final)
            if os.path.abspath(caminho_limpo) != os.path.abspath(caminho_final):
                try:
                    os.replace(caminho_final, caminho_limpo)
                    caminho_final = caminho_limpo
                except OSError as exc:
                    app_logger.warning("[BIBLIOTECA] Falha ao limpar nome %s: %s", caminho_final, exc)

        if caminho_final != resultado.processed_file_path:
            resultado = replace(resultado, processed_file_path=caminho_final)
            self._repo.salvar_episodio(resultado)
        return resultado
