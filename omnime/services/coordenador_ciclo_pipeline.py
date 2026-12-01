"""Coordenador de ciclos do pipeline, busca/retraducao manual e substituicao PT."""
from __future__ import annotations

import threading
from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import datetime

from ..domain.enums import EpisodeStatus
from ..domain.models import ReleaseCandidate, TrackedEpisode
from ..events import AppEvent, CicloConcluido, EpisodioAtualizado
from ..ports.repository_port import RepositoryPort
from .gerenciador_player import GerenciadorPlayerService
from .pipeline_episodios import PipelineEpisodiosService
from .substituicao_pt_service import SubstituicaoPtService


class CoordenadorCicloPipelineService:
    """Executa ciclos atomicos do pipeline de episodios, substituicoes PT e monitoramento."""

    def __init__(
        self,
        repo: RepositoryPort,
        pipeline: PipelineEpisodiosService,
        substituicao_pt: SubstituicaoPtService,
        player_mgr: GerenciadorPlayerService,
        ciclo_lock: threading.Lock,
        emitir_evento: Callable[[AppEvent], None],
    ) -> None:
        self._repo = repo
        self._pipeline = pipeline
        self._substituicao_pt = substituicao_pt
        self._player_mgr = player_mgr
        self._ciclo_lock = ciclo_lock
        self._emitir_evento = emitir_evento

    def _notificar_ep(self, ep: TrackedEpisode | None) -> TrackedEpisode | None:
        if ep is not None:
            self._emitir_evento(EpisodioAtualizado(ep))
        return ep

    def episodio_esta_em_batch(self, ep: TrackedEpisode) -> bool:
        """Indica se >= 2 episodios da mesma obra compartilham o torrent_hash de ep."""
        th = (ep.torrent_hash or "").strip().lower()
        if not th:
            return False
        eps_obra = self._repo.listar_episodios(anilist_id=ep.anilist_id)
        return sum(1 for item in eps_obra if (item.torrent_hash or "").strip().lower() == th) >= 2

    def obter_progresso_download(self, ep: TrackedEpisode) -> float:
        """Consulta o progresso de download (0.0 a 1.0) de um episodio."""
        return self._pipeline.obter_progresso_download(ep)

    def obter_progressos_download(self, episodios: Sequence[TrackedEpisode]) -> dict[str, float]:
        """Consulta progressos de multiplos episodios em BAIXANDO em lote."""
        return self._pipeline.obter_progressos_download(episodios)

    def executar_ciclo_scheduler(self, agora_utc: datetime | None = None) -> dict[str, int]:
        """Executa um ciclo atomico completo de promocao, busca, legendagem e player."""
        if not self._ciclo_lock.acquire(blocking=False):
            return {"promovidos": 0, "buscados": 0, "processados": 0}
        try:
            promovidos = self._pipeline.promover_episodios_exibidos(agora_utc=agora_utc)
            buscados = self._pipeline.processar_janela_de_busca(agora_utc=agora_utc)
            processados = self._pipeline.processar_downloads_e_legendas()
            substituidos = self._substituicao_pt.processar_substituicoes_ativas()
            ep_player = self._player_mgr.monitorar_sessao_player_ativa()
            ids = {ep.episode_id for ep in (*promovidos, *buscados, *processados, *substituidos)}
            em_dl = [
                e for e in self._repo.listar_episodios(status=EpisodeStatus.BAIXANDO)
                if e.episode_id not in ids
            ]
            for ep in (*promovidos, *buscados, *processados, *substituidos, *em_dl, ep_player):
                if ep is not None:
                    self._emitir_evento(EpisodioAtualizado(ep))
            qtd_buscados = sum(1 for ep in buscados if ep.status != EpisodeStatus.AGUARDANDO_EXIBICAO)
            resumo = {
                "promovidos": len(promovidos),
                "buscados": qtd_buscados,
                "processados": len(processados),
                "substituidos": len(substituidos),
            }
            self._emitir_evento(CicloConcluido(resumo))
            return resumo
        finally:
            self._ciclo_lock.release()

    def buscar_episodio_manual(
        self, episode_id: str, forcar_futuro: bool = False
    ) -> TrackedEpisode | None:
        """Forca busca imediata para um episodio especifico."""
        ep = self._repo.obter_episodio(episode_id)
        if ep is None:
            return None
        atualizado = self._pipeline.buscar_e_enfileirar_episodio(ep, forcar_futuro=forcar_futuro)
        return self._notificar_ep(atualizado)

    def resetar_erro_episodio(self, episode_id: str) -> TrackedEpisode | None:
        """Zera erro/tentativas de um episodio e restaura seu status no pipeline."""
        ep = self._repo.obter_episodio(episode_id)
        if ep is None:
            return None
        return self._notificar_ep(self._pipeline.resetar_erro_episodio(ep))

    def forcar_traducao_episodio(self, episode_id: str) -> TrackedEpisode | None:
        """Forca nova traducao de legenda de um episodio substituindo o arquivo antigo."""
        with self._ciclo_lock:
            ep = self._repo.obter_episodio(episode_id)
            if ep is None:
                return None
            self._player_mgr.encerrar_player_ativo_se_episodio(ep.episode_id)
            self._emitir_evento(
                EpisodioAtualizado(replace(ep, status=EpisodeStatus.TRADUZINDO_LEGENDA, error_message=None))
            )
            return self._notificar_ep(self._pipeline.forcar_traducao_episodio(ep))

    def buscar_release_pt(self, episode_id: str) -> tuple[ReleaseCandidate | None, str | None]:
        """Busca release alternativo com legenda em portugues nativa."""
        res = self._substituicao_pt.buscar_release_pt(episode_id)
        self._notificar_ep(self._repo.obter_episodio(episode_id))
        return res

    def iniciar_substituicao_pt(self, episode_id: str, release: ReleaseCandidate) -> TrackedEpisode | None:
        """Inicia o download do release PT selecionado."""
        return self._notificar_ep(self._substituicao_pt.iniciar_substituicao(episode_id, release))

    def cancelar_substituicao_pt(self, episode_id: str) -> TrackedEpisode | None:
        """Cancela a substituicao PT em andamento e restaura o estado anterior."""
        return self._notificar_ep(self._substituicao_pt.cancelar_substituicao(episode_id))

    def finalizar_substituicao_pt(self, episode_id: str, novo_path: str) -> TrackedEpisode | None:
        """Conclui a substituicao PT atualizando o caminho final do episodio."""
        return self._notificar_ep(self._substituicao_pt.finalizar_substituicao(episode_id, novo_path))
