"""Coordenador de selecao, reuso, fan-out e prioridade seletiva de torrents Batch."""
from __future__ import annotations

from collections import Counter
from dataclasses import replace
import os
from typing import Callable, Optional, Sequence

from ..domain.enums import EpisodeStatus
from ..domain.models import ReleaseCandidate, SearchProfile, TrackedEpisode, TrackedMedia, resolver_preferir_batch
from ..domain.release_parser import ReleaseParser
from ..logger import app_logger
from ..ports.downloader_port import DownloaderPort
from ..ports.repository_port import RepositoryPort
from .caminhos_pipeline import obter_pasta_temp_downloads
from .resolvedor_arquivos_batch import ResolvedorArquivosBatchService
from .seletor_releases import SeletorReleasesService

_STATUS_ATIVOS_PRIORIDADE = frozenset({
    EpisodeStatus.NA_JANELA_DE_BUSCA,
    EpisodeStatus.BAIXANDO,
    EpisodeStatus.TRADUZINDO_LEGENDA,
    EpisodeStatus.PRONTO_PARA_ASSISTIR,
    EpisodeStatus.EM_ANDAMENTO,
})


class CoordenadorBatchesService:
    """Centraliza reuso de hashes compartilhados, enfileiramento de batch e prioridades seletivas."""

    @staticmethod
    def obter_temporada_obra(repo: RepositoryPort, obra: Optional[TrackedMedia]) -> Optional[int]:
        """Extrai o numero da temporada de uma obra acompanhada usando seus titulos e aliases."""
        if obra is None:
            return None
        aliases = SeletorReleasesService.combinar_aliases(
            obra, repo.obter_aliases(obra.anilist_id), obra.profile
        )
        return ReleaseParser.extrair_temporada_obra(obra.canonical_title, aliases)

    @classmethod
    def sincronizar_prioridades_seletivas(
        cls,
        repo: RepositoryPort,
        downloader: DownloaderPort,
        anilist_id: int,
        torrent_hash: str,
    ) -> None:
        """Aplica prioridade 1 aos arquivos da janela/faixa ativa e 0 aos demais (ON_DEMAND e FAIXA)."""
        obra = repo.obter_obra(anilist_id)
        if obra is None or not torrent_hash:
            return
        profile: SearchProfile = obra.profile
        modo = str(profile.modo_download).strip().upper()
        if modo not in ("ON_DEMAND", "FAIXA"):
            return

        listar_fn = getattr(downloader, "listar_arquivos_torrent", None)
        definir_fn = getattr(downloader, "definir_prioridade_arquivos", None)
        if not callable(listar_fn) or not callable(definir_fn):
            return
        arquivos = listar_fn(torrent_hash)
        if not isinstance(arquivos, list) or len(arquivos) < 2:
            return

        season_num = cls.obter_temporada_obra(repo, obra)
        mapa_eps = ResolvedorArquivosBatchService.mapear_episodios_do_batch(
            arquivos, season_number=season_num, recap_policy=profile.recap_policy
        )
        if len(mapa_eps) < 2:
            return

        eps_obra = repo.listar_episodios(anilist_id=anilist_id)
        if modo == "ON_DEMAND":
            nums_ativos = {
                float(e.episode_number)
                for e in eps_obra
                if not e.is_watched and e.status in _STATUS_ATIVOS_PRIORIDADE
            }
        else:
            ini = float(profile.faixa_inicio or 1)
            fim = float(profile.faixa_fim) if profile.faixa_fim is not None else float("inf")
            nums_ativos = {
                float(e.episode_number)
                for e in eps_obra
                if ini - 0.001 <= float(e.episode_number) <= fim + 0.001
                and not e.is_watched
                and e.status in _STATUS_ATIVOS_PRIORIDADE
            }

        ids_ativos = sorted({mapa_eps[num].index for num in nums_ativos if num in mapa_eps})
        set_ativos = set(ids_ativos)
        ids_inativos = sorted(
            f.index for f in arquivos if f.index not in set_ativos and f.progress < 1.0
        )
        if ids_ativos:
            definir_fn(torrent_hash, ids_ativos, 1)
        if ids_inativos:
            definir_fn(torrent_hash, ids_inativos, 0)

    @classmethod
    def encontrar_batch_existente_obra(
        cls,
        repo: RepositoryPort,
        downloader: DownloaderPort,
        anilist_id: int,
        episode_number: float,
    ) -> Optional[str]:
        """Localiza torrent_hash de batch ja ativo ou concluido na obra que cubra episode_number."""
        obra = repo.obter_obra(anilist_id)
        if obra is None:
            return None
        eps_obra = repo.listar_episodios(anilist_id=anilist_id)
        contagem = Counter(
            e.torrent_hash.strip().lower() for e in eps_obra if e.torrent_hash and e.torrent_hash.strip()
        )
        if not contagem:
            return None

        season_num = cls.obter_temporada_obra(repo, obra)
        listar_fn = getattr(downloader, "listar_arquivos_torrent", None)

        for th, qtd in contagem.most_common():
            st = downloader.obter_status_torrent(th)
            if st is None:
                continue
            arquivos = listar_fn(th) if callable(listar_fn) else []
            if isinstance(arquivos, list) and len(arquivos) >= 2:
                entry = ResolvedorArquivosBatchService.resolver_arquivo_episodio(
                    arquivos,
                    episode_number=episode_number,
                    season_number=season_num,
                    recap_policy=obra.profile.recap_policy,
                )
                if entry is not None:
                    return th
            elif qtd >= 2 and (not isinstance(arquivos, list) or len(arquivos) == 0):
                return th
        return None

    @classmethod
    def vincular_novos_on_demand_ao_batch(
        cls,
        repo: RepositoryPort,
        downloader: DownloaderPort,
        anilist_id: int,
        novos: list[TrackedEpisode],
    ) -> list[TrackedEpisode]:
        """Quando a janela On Demand avanca, reutiliza batch ativo e libera prioridade 1 nos novos eps."""
        if not novos:
            return novos
        resultado: list[TrackedEpisode] = []
        hashes_sincronizar: set[str] = set()
        for ep in novos:
            batch_hash = cls.encontrar_batch_existente_obra(repo, downloader, anilist_id, ep.episode_number)
            if batch_hash:
                vinculado = replace(
                    ep,
                    status=EpisodeStatus.BAIXANDO,
                    torrent_hash=batch_hash,
                    retry_count=0,
                    error_message=None,
                )
                repo.salvar_episodio(vinculado)
                resultado.append(vinculado)
                hashes_sincronizar.add(batch_hash)
            else:
                resultado.append(ep)

        for th in hashes_sincronizar:
            cls.sincronizar_prioridades_seletivas(repo, downloader, anilist_id, th)
        return resultado

    @classmethod
    def tentar_enfileirar_batch_para_obra(
        cls,
        repo: RepositoryPort,
        downloader: DownloaderPort,
        library_dir: str,
        obra: TrackedMedia,
        episodios_pendentes: Sequence[TrackedEpisode],
        lancamentos_rss: Sequence[ReleaseCandidate],
        buscar_termo_cacheado: Callable[[str], list[ReleaseCandidate]],
        temp_downloads_dir: Optional[str] = None,
    ) -> tuple[list[TrackedEpisode], list[TrackedEpisode]]:
        """Tenta selecionar e enfileirar um Batch para os episodios pendentes.

        Retorna (episodios_vinculados_ao_batch, episodios_restantes_para_busca_individual).
        """
        if not episodios_pendentes:
            return [], []

        profile = obra.profile
        modo = str(profile.modo_download).strip().upper()
        prefere_batch = resolver_preferir_batch(modo, profile.preferir_batch)
        deve_buscar_batch = prefere_batch and (
            len(episodios_pendentes) >= 2 or (modo in ("PADRAO", "FAIXA") and profile.preferir_batch is True)
        )
        if not deve_buscar_batch:
            return [], list(episodios_pendentes)

        aliases = SeletorReleasesService.combinar_aliases(obra, repo.obter_aliases(obra.anilist_id), profile)
        alvos_nums = [e.episode_number for e in episodios_pendentes]
        acumulados: list[ReleaseCandidate] = list(lancamentos_rss)
        melhor_batch, score = SeletorReleasesService.ranquear_melhor_batch(
            acumulados, obra.canonical_title, aliases, profile, episodios_desejados=alvos_nums
        )

        if not SeletorReleasesService.eh_release_ideal(melhor_batch, profile):
            for termo in SeletorReleasesService.gerar_termos_busca(obra.canonical_title, aliases):
                acumulados = SeletorReleasesService.acumular_candidatos_unicos(
                    acumulados, buscar_termo_cacheado(termo)
                )
                melhor_batch, score = SeletorReleasesService.ranquear_melhor_batch(
                    acumulados, obra.canonical_title, aliases, profile, episodios_desejados=alvos_nums
                )
                if SeletorReleasesService.eh_release_ideal(melhor_batch, profile):
                    break

        if melhor_batch is None or not melhor_batch.magnet_url:
            return [], list(episodios_pendentes)

        pasta_temp = obter_pasta_temp_downloads(
            library_dir, obra.canonical_title, temp_downloads_dir=temp_downloads_dir
        )
        os.makedirs(pasta_temp, exist_ok=True)
        info_hash = downloader.adicionar_torrent(melhor_batch.magnet_url, save_path=pasta_temp)
        if not info_hash:
            return [], list(episodios_pendentes)

        app_logger.info(
            "[BATCH] Selecionado pacote para %s (%d eps): %s (score=%d, hash=%s)",
            obra.canonical_title, len(episodios_pendentes), melhor_batch.raw_title, score, info_hash,
        )

        vinculados: list[TrackedEpisode] = []
        restantes: list[TrackedEpisode] = []
        for ep in episodios_pendentes:
            if SeletorReleasesService.batch_cobre_episodio(melhor_batch, ep.episode_number):
                ep_dl = replace(
                    ep,
                    status=EpisodeStatus.BAIXANDO,
                    torrent_hash=info_hash,
                    retry_count=0,
                    error_message=None,
                )
                repo.salvar_episodio(ep_dl)
                vinculados.append(ep_dl)
            else:
                restantes.append(ep)

        if vinculados:
            cls.sincronizar_prioridades_seletivas(repo, downloader, obra.anilist_id, info_hash)
        return vinculados, restantes
