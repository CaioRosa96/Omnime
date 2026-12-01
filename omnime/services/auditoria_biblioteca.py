"""Servico de auditoria de integridade e reprocessamento de episodios prontos ausentes."""
from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import replace

from ..domain.enums import EpisodeStatus
from ..domain.models import TrackedEpisode
from ..logger import app_logger
from ..ports.downloader_port import DownloaderPort
from ..ports.repository_port import RepositoryPort
from .coordenador_batches import CoordenadorBatchesService
from .resolvedor_arquivos_batch import consultar_arquivo_episodio


class AuditoriaBibliotecaService:
    """Verifica episodios marcados como PRONTO_PARA_ASSISTIR cujo arquivo sumiu e os reprocessa."""

    def __init__(self, repo: RepositoryPort, downloader: DownloaderPort) -> None:
        self._repo = repo
        self._downloader = downloader

    def definir_downloader(self, downloader: DownloaderPort) -> None:
        """Atualiza a referencia do adaptador de downloads apos alteracao de configuracoes."""
        self._downloader = downloader

    def auditar_e_reprocessar(
        self,
        processados_ids: set[str],
        executar_pos_processamento: Callable[[TrackedEpisode, str], TrackedEpisode],
    ) -> list[TrackedEpisode]:
        """Recupera arquivos brutos originais quando o arquivo final da biblioteca foi apagado."""
        reprocessados: list[TrackedEpisode] = []
        for ep in self._repo.listar_episodios(status=EpisodeStatus.PRONTO_PARA_ASSISTIR):
            if ep.episode_id in processados_ids:
                continue
            if ep.processed_file_path and os.path.isfile(ep.processed_file_path):
                continue
            raw_rec = ep.raw_file_path if (ep.raw_file_path and os.path.isfile(ep.raw_file_path)) else None
            if raw_rec is None and ep.torrent_hash:
                obra = self._repo.obter_obra(ep.anilist_id)
                season_num = CoordenadorBatchesService.obter_temporada_obra(self._repo, obra)
                cand_raw = consultar_arquivo_episodio(
                    self._downloader, ep.torrent_hash, ep.episode_number, season_number=season_num
                )
                if cand_raw and os.path.isfile(cand_raw):
                    raw_rec = cand_raw
            if raw_rec:
                app_logger.warning(
                    "[AUDITORIA] %s estava PRONTO sem arquivo fisico (%s). Reprocessando %s.",
                    ep.episode_id,
                    ep.processed_file_path,
                    raw_rec,
                )
                ep_trad = replace(
                    ep,
                    status=EpisodeStatus.TRADUZINDO_LEGENDA,
                    raw_file_path=raw_rec,
                    error_message=None,
                )
                self._repo.salvar_episodio(ep_trad)
                processados_ids.add(ep.episode_id)
                reprocessados.append(executar_pos_processamento(ep_trad, raw_rec))
            else:
                app_logger.warning(
                    "[AUDITORIA] %s estava PRONTO sem arquivo fisico nem bruto localizado; movendo para ERRO.",
                    ep.episode_id,
                )
                ep_ausente = replace(
                    ep,
                    status=EpisodeStatus.ATRASADO_OU_ERRO,
                    processed_file_path=None,
                    raw_file_path=None,
                    torrent_hash=None,
                    error_message=(
                        "Arquivo de video nao encontrado no disco. "
                        "Clique em Buscar Agora ou Marcar Assistido."
                    ),
                )
                self._repo.salvar_episodio(ep_ausente)
                self._repo.limpar_arquivo_processado(ep.episode_id, limpar_raw=True)
                reprocessados.append(ep_ausente)
        return reprocessados
