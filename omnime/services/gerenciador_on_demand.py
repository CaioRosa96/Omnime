"""Gerenciador do modo On Demand e controle de janela deslizante de episodios."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any

from ..domain.enums import EpisodeStatus
from ..domain.formatadores import CARENCIA_POS_EXIBICAO_MINUTOS, episodio_liberado_para_busca
from ..domain.models import SearchProfile, TrackedEpisode
from ..logger import app_logger
from ..ports.downloader_port import DownloaderPort
from ..ports.repository_port import RepositoryPort
from .coordenador_batches import CoordenadorBatchesService
from .inicializacao_episodios import (
    eh_modo_on_demand as _eh_modo_on_demand,
    inicializar_episodios_obra as _inicializar_episodios_obra,
)

_STATUS_ATIVOS_JANELA = frozenset({
    EpisodeStatus.NA_JANELA_DE_BUSCA,
    EpisodeStatus.BAIXANDO,
    EpisodeStatus.TRADUZINDO_LEGENDA,
    EpisodeStatus.PRONTO_PARA_ASSISTIR,
    EpisodeStatus.EM_ANDAMENTO,
})


class GerenciadorOnDemand:
    """Controla a ingestao em janela deslizante (max 3 episodios ativos) respeitando exibicoes."""

    @staticmethod
    def eh_modo_on_demand(profile: SearchProfile) -> bool:
        return _eh_modo_on_demand(profile)

    @staticmethod
    def contar_ativos(episodios: Sequence[TrackedEpisode]) -> int:
        """Conta episodios atualmente ativos na fila ou prontos nao assistidos."""
        return sum(1 for e in episodios if not e.is_watched and e.status in _STATUS_ATIVOS_JANELA)

    @classmethod
    def inicializar_episodios_obra(
        cls,
        anilist_id: int,
        total_episodes: int | None,
        profile: SearchProfile,
        repo: RepositoryPort,
        airing_schedule: Sequence[Mapping[str, Any]] | None = None,
        media_status: str | None = None,
        next_episode_number: int | None = None,
        next_airing_at_utc: str | None = None,
        agora_utc: datetime | None = None,
    ) -> list[TrackedEpisode]:
        """Cria os episodios iniciais conforme modo escolhido, sem enfileirar episodios futuros."""
        return _inicializar_episodios_obra(
            anilist_id=anilist_id,
            total_episodes=total_episodes,
            profile=profile,
            repo=repo,
            airing_schedule=airing_schedule,
            media_status=media_status,
            next_episode_number=next_episode_number,
            next_airing_at_utc=next_airing_at_utc,
            agora_utc=agora_utc,
        )

    @classmethod
    def verificar_e_avancar_janela(
        cls,
        anilist_id: int,
        repo: RepositoryPort,
        agora_utc: datetime | None = None,
        downloader: DownloaderPort | None = None,
    ) -> list[TrackedEpisode]:
        """Avanca a janela On Demand ate o limite, sem promover nem fabricar episodios futuros."""
        obra = repo.obter_obra(anilist_id)
        if not obra or not cls.eh_modo_on_demand(obra.profile):
            return []

        eps = repo.listar_episodios(anilist_id=anilist_id)
        if not eps:
            return []

        janela = max(1, int(obra.profile.on_demand_janela or 3))
        deficit = janela - cls.contar_ativos(eps)
        if deficit <= 0:
            return []

        ref = agora_utc or datetime.now(UTC)
        novos = cls._promover_aguardando_liberados(anilist_id, eps, deficit, ref, repo)
        deficit_restante = deficit - len(novos)
        if deficit_restante > 0:
            liberado_iso = (ref - timedelta(minutes=CARENCIA_POS_EXIBICAO_MINUTOS)).isoformat()
            novos.extend(
                cls._enfileirar_novos_episodios_janela(
                    anilist_id=anilist_id,
                    eps=eps,
                    total=obra.total_episodes,
                    deficit=deficit_restante,
                    liberado_iso=liberado_iso,
                    ref=ref,
                    repo=repo,
                )
            )

        if downloader is not None and novos:
            return CoordenadorBatchesService.vincular_novos_on_demand_ao_batch(
                repo, downloader, anilist_id, novos
            )
        return novos

    @staticmethod
    def _promover_aguardando_liberados(
        anilist_id: int,
        eps: Sequence[TrackedEpisode],
        deficit: int,
        ref: datetime,
        repo: RepositoryPort,
    ) -> list[TrackedEpisode]:
        aguardando_liberados = sorted(
            (
                e
                for e in eps
                if e.status == EpisodeStatus.AGUARDANDO_EXIBICAO
                and episodio_liberado_para_busca(e.airing_at_utc, ref)
            ),
            key=lambda e: e.episode_number,
        )
        promovidos: list[TrackedEpisode] = []
        for ep_aguardando in aguardando_liberados[:deficit]:
            promovido = replace(ep_aguardando, status=EpisodeStatus.NA_JANELA_DE_BUSCA, error_message=None)
            repo.salvar_episodio(promovido)
            promovidos.append(promovido)
            app_logger.info("[ON_DEMAND] Liberando ep. %g ja exibido para %d.", promovido.episode_number, anilist_id)
        return promovidos

    @staticmethod
    def _enfileirar_novos_episodios_janela(
        *,
        anilist_id: int,
        eps: Sequence[TrackedEpisode],
        total: int | None,
        deficit: int,
        liberado_iso: str,
        ref: datetime,
        repo: RepositoryPort,
    ) -> list[TrackedEpisode]:
        futuros = [
            e
            for e in eps
            if e.status == EpisodeStatus.AGUARDANDO_EXIBICAO
            and not episodio_liberado_para_busca(e.airing_at_utc, ref)
        ]
        nao_futuros = [e for e in eps if e not in futuros]
        if not nao_futuros:
            return []

        max_nao_futuro = max(int(e.episode_number) for e in nao_futuros)
        menor_futuro = min(int(e.episode_number) for e in futuros) if futuros else None
        criados: list[TrackedEpisode] = []
        for offset in range(1, deficit + 1):
            prox_num = max_nao_futuro + offset
            if (total and prox_num > int(total)) or (menor_futuro is not None and prox_num >= menor_futuro):
                break
            ep_id = TrackedEpisode.gerar_id(anilist_id, prox_num)
            if repo.obter_episodio(ep_id) is not None:
                continue
            novo_ep = TrackedEpisode(
                episode_id=ep_id,
                anilist_id=anilist_id,
                episode_number=float(prox_num),
                airing_at_utc=liberado_iso,
                status=EpisodeStatus.NA_JANELA_DE_BUSCA,
            )
            repo.salvar_episodio(novo_ep)
            criados.append(novo_ep)
            app_logger.info("[ON_DEMAND] Avancando janela: enfileirado ep. %d para %d.", prox_num, anilist_id)
        return criados
