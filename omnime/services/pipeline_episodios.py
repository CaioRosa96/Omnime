"""Maquina de estados do pipeline de busca, download e legendagem de episodios."""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
import os
from typing import Mapping, Optional, Sequence

from ..domain.enums import EpisodeStatus
from ..domain.formatadores import episodio_liberado_para_busca
from ..domain.models import ReleaseCandidate, TorrentStatus, TrackedEpisode
from ..infra.paths import obter_library_dir_padrao
from ..logger import app_logger
from ..ports.downloader_port import DownloaderPort
from ..ports.indexer_port import IndexerPort
from ..ports.post_processor_port import PostProcessorPort
from ..ports.repository_port import RepositoryPort
from .auditoria_biblioteca import AuditoriaBibliotecaService
from .caminhos_pipeline import (
    NOME_PASTA_TEMP_DOWNLOADS as NOME_PASTA_TEMP_DOWNLOADS,
    gerar_caminho_legenda_errada,
    limpar_nome_pos_retraducao,
    obter_pasta_temp_downloads as obter_pasta_temp_downloads,
    parse_iso_utc,
    sanitizar_nome_pasta as sanitizar_nome_pasta,
)
from .gerenciador_on_demand import GerenciadorOnDemand
from .processador_legendas import ProcessadorLegendasService
from .retradutor_legendas import RetradutorLegendasService
from .seletor_releases import SeletorReleasesService

# Re-exportacoes para compatibilidade retroativa
_parse_iso_utc = parse_iso_utc
_gerar_caminho_legenda_errada = gerar_caminho_legenda_errada
_limpar_nome_pos_retraducao = limpar_nome_pos_retraducao


class PipelineEpisodiosService:
    """Coordena transicoes de estado entre janela RSS, qBittorrent e TradutorLegendas26."""

    def __init__(
        self,
        repo: RepositoryPort,
        indexer: IndexerPort,
        downloader: DownloaderPort,
        post_processor: PostProcessorPort,
        library_dir: Optional[str] = None,
        max_busca_retries: int = 10,
    ) -> None:
        self._repo = repo
        self._indexer = indexer
        self._downloader = downloader
        self._post_processor = post_processor
        self._library_dir = library_dir or obter_library_dir_padrao()
        self._max_retries = max(1, max_busca_retries)
        self._processador_legendas = ProcessadorLegendasService(
            repo=self._repo, post_processor=self._post_processor,
            library_dir=self._library_dir, max_retries=self._max_retries,
        )
        self._retradutor = RetradutorLegendasService(
            repo=self._repo, downloader=self._downloader, library_dir=self._library_dir,
            executor_pos_processamento=self._processador_legendas.executar,
            marcador_erro_fatal=self._processador_legendas.marcar_erro_fatal,
        )
        self._auditoria = AuditoriaBibliotecaService(repo=self._repo, downloader=self._downloader)

    def definir_library_dir(self, novo_dir: str) -> None:
        """Propaga o novo diretorio da biblioteca para o pipeline e sub-servicos."""
        self._library_dir = novo_dir
        self._processador_legendas.definir_library_dir(novo_dir)
        self._retradutor.definir_library_dir(novo_dir)

    def definir_downloader(self, downloader: DownloaderPort) -> None:
        """Propaga o novo adaptador de downloads para o pipeline e retradutor."""
        self._downloader = downloader
        self._retradutor.definir_downloader(downloader)
        self._auditoria.definir_downloader(downloader)

    def definir_post_processor(self, post_processor: PostProcessorPort) -> None:
        """Propaga o novo adaptador de legendas para o pipeline e processador."""
        self._post_processor = post_processor
        self._processador_legendas.definir_post_processor(post_processor)

    def obter_progresso_download(self, ep: TrackedEpisode) -> float:
        """Consulta no downloader o progresso (0.0 a 1.0) de um episodio em BAIXANDO."""
        if ep.status != EpisodeStatus.BAIXANDO or not ep.torrent_hash:
            return 0.0
        try:
            st = self._downloader.obter_status_torrent(ep.torrent_hash)
            if isinstance(st, TorrentStatus):
                return max(0.0, min(1.0, float(st.progress)))
            if isinstance(st, Mapping) and "progress" in st:
                return max(0.0, min(1.0, float(st["progress"])))
        except Exception:
            pass
        return 0.0

    def obter_progressos_download(self, episodios: Sequence[TrackedEpisode]) -> dict[str, float]:
        """Consulta progressos de episodios em BAIXANDO usando lote quando suportado."""
        baixando = [ep for ep in episodios if ep.status == EpisodeStatus.BAIXANDO and ep.torrent_hash]
        if not baixando:
            return {}
        consulta_lote = getattr(self._downloader, "obter_status_torrents_em_lote", None)
        if callable(consulta_lote):
            try:
                mapa = consulta_lote([str(ep.torrent_hash) for ep in baixando]) or {}
                resultado: dict[str, float] = {}
                for ep in baixando:
                    info = mapa.get(str(ep.torrent_hash).strip().lower())
                    if isinstance(info, TorrentStatus):
                        prog = float(info.progress)
                    elif isinstance(info, Mapping) and "progress" in info:
                        prog = float(info["progress"])
                    else:
                        prog = 0.0
                    resultado[ep.episode_id] = max(0.0, min(1.0, prog))
                return resultado
            except Exception:
                pass
        return {ep.episode_id: self.obter_progresso_download(ep) for ep in baixando}

    def _rebaixar_para_aguardando(self, ep: TrackedEpisode) -> TrackedEpisode:
        if ep.status != EpisodeStatus.AGUARDANDO_EXIBICAO or ep.retry_count != 0 or ep.error_message is not None:
            rebaixado = replace(
                ep,
                status=EpisodeStatus.AGUARDANDO_EXIBICAO,
                retry_count=0,
                error_message=None,
            )
            self._repo.salvar_episodio(rebaixado)
            return rebaixado
        return ep

    def resetar_erro_episodio(
        self, ep: TrackedEpisode, agora_utc: Optional[datetime] = None
    ) -> TrackedEpisode:
        """Zera tentativas/erro do episodio e restaura seu estado adequado no pipeline."""
        ref = agora_utc or datetime.now(timezone.utc)
        if ep.status in (
            EpisodeStatus.AGUARDANDO_EXIBICAO,
            EpisodeStatus.NA_JANELA_DE_BUSCA,
            EpisodeStatus.ATRASADO_OU_ERRO,
        ):
            novo_status = (
                EpisodeStatus.NA_JANELA_DE_BUSCA
                if episodio_liberado_para_busca(ep.airing_at_utc, ref)
                else EpisodeStatus.AGUARDANDO_EXIBICAO
            )
        else:
            novo_status = ep.status
        resetado = replace(ep, status=novo_status, retry_count=0, error_message=None)
        self._repo.salvar_episodio(resetado)
        return resetado

    def promover_episodios_exibidos(self, agora_utc: Optional[datetime] = None) -> list[TrackedEpisode]:
        """Promove episodios cujo horario oficial + carencia ja passou, respeitando janela On Demand."""
        ref = agora_utc or datetime.now(timezone.utc)
        promovidos: list[TrackedEpisode] = []
        aguardando = sorted(
            self._repo.listar_episodios(status=EpisodeStatus.AGUARDANDO_EXIBICAO),
            key=lambda e: (e.anilist_id, e.episode_number),
        )
        estado_on_demand: dict[int, tuple[bool, int, int]] = {}
        for ep in aguardando:
            if not episodio_liberado_para_busca(ep.airing_at_utc, ref):
                continue
            aid = ep.anilist_id
            if aid not in estado_on_demand:
                obra = self._repo.obter_obra(aid)
                profile = obra.profile if obra else None
                if profile is not None and GerenciadorOnDemand.eh_modo_on_demand(profile):
                    ativos = GerenciadorOnDemand.contar_ativos(self._repo.listar_episodios(anilist_id=aid))
                    janela = max(1, int(profile.on_demand_janela or 3))
                    estado_on_demand[aid] = (True, ativos, janela)
                else:
                    estado_on_demand[aid] = (False, 0, 0)
            eh_od, ativos, janela = estado_on_demand[aid]
            if eh_od:
                if ativos >= janela:
                    continue
                estado_on_demand[aid] = (True, ativos + 1, janela)
            atualizado = ep.com_status(EpisodeStatus.NA_JANELA_DE_BUSCA, error_message=None)
            self._repo.salvar_episodio(atualizado)
            promovidos.append(atualizado)
        return promovidos

    def buscar_e_enfileirar_episodio(
        self,
        ep: TrackedEpisode,
        lancamentos_cache: Optional[list[ReleaseCandidate]] = None,
        agora_utc: Optional[datetime] = None,
        forcar_futuro: bool = False,
    ) -> TrackedEpisode:
        """Busca release compativel para um episodio ja exibido e o envia ao qBittorrent."""
        ref = agora_utc or datetime.now(timezone.utc)
        liberado = episodio_liberado_para_busca(ep.airing_at_utc, ref)
        if not forcar_futuro and not liberado:
            return self._rebaixar_para_aguardando(ep)
        if forcar_futuro and not liberado:
            app_logger.warning("[DEV] Busca forcada de episodio nao exibido: %s", ep.episode_id)

        obra = self._repo.obter_obra(ep.anilist_id)
        if obra is None:
            return ep

        canonical, profile = obra.canonical_title, obra.profile
        aliases = SeletorReleasesService.combinar_aliases(obra, self._repo.obter_aliases(ep.anilist_id), profile)
        candidato, melhor_score = SeletorReleasesService.ranquear_melhor_release(
            lancamentos_cache or [], canonical, aliases, ep.episode_number, profile
        )

        if not SeletorReleasesService.eh_release_ideal(candidato, profile):
            acumulados: list[ReleaseCandidate] = list(lancamentos_cache or [])
            for termo in SeletorReleasesService.gerar_termos_busca(canonical, aliases):
                resultados = self._indexer.buscar_por_termo(termo, limit=50)
                app_logger.info(
                    "[BUSCA] %s | termo=%r -> %d release(s)", ep.episode_id, termo, len(resultados)
                )
                acumulados = SeletorReleasesService.acumular_candidatos_unicos(acumulados, resultados)
                candidato, melhor_score = SeletorReleasesService.ranquear_melhor_release(
                    acumulados, canonical, aliases, ep.episode_number, profile
                )
                if SeletorReleasesService.eh_release_ideal(candidato, profile):
                    break

        if candidato is None or not candidato.magnet_url:
            return self._registrar_tentativa_ou_erro(
                ep, EpisodeStatus.NA_JANELA_DE_BUSCA, "Nenhum release compativel encontrado ate o momento."
            )

        app_logger.info(
            "[BUSCA] Release selecionado para %s: %s (score=%d)", ep.episode_id, candidato.raw_title, melhor_score
        )
        caminho_temp = obter_pasta_temp_downloads(self._library_dir, canonical)
        os.makedirs(caminho_temp, exist_ok=True)
        info_hash = self._downloader.adicionar_torrent(candidato.magnet_url, save_path=caminho_temp)
        if not info_hash:
            return self._registrar_tentativa_ou_erro(
                ep, EpisodeStatus.NA_JANELA_DE_BUSCA, "Falha ao enviar torrent para o qBittorrent."
            )

        ep_baixando = replace(
            ep, status=EpisodeStatus.BAIXANDO, torrent_hash=info_hash, retry_count=0, error_message=None
        )
        self._repo.salvar_episodio(ep_baixando)
        return ep_baixando

    def processar_janela_de_busca(self, agora_utc: Optional[datetime] = None) -> list[TrackedEpisode]:
        """Executa varredura em lote para episodios liberados, rebaixando eventuais futuros."""
        ref = agora_utc or datetime.now(timezone.utc)
        pendentes = self._repo.listar_episodios(status=EpisodeStatus.NA_JANELA_DE_BUSCA)
        if not pendentes:
            return []
        liberados: list[TrackedEpisode] = []
        rebaixados: list[TrackedEpisode] = []
        for ep in pendentes:
            if episodio_liberado_para_busca(ep.airing_at_utc, ref):
                liberados.append(ep)
            else:
                rebaixados.append(self._rebaixar_para_aguardando(ep))
        if not liberados:
            return rebaixados
        cache_rss = self._indexer.obter_ultimos_lancamentos(limit=75)
        app_logger.info("[BUSCA] Janela de busca: %d pendente(s), %d itens no RSS.", len(liberados), len(cache_rss))
        return rebaixados + [
            self.buscar_e_enfileirar_episodio(ep, lancamentos_cache=cache_rss, agora_utc=ref)
            for ep in liberados
        ]

    def processar_downloads_e_legendas(self) -> list[TrackedEpisode]:
        """Verifica downloads concluidos em seed, audita biblioteca e aciona traducao."""
        processados_ids: set[str] = set()
        processados = self._auditoria.auditar_e_reprocessar(
            processados_ids,
            self._executar_pos_processamento,
        )

        pendentes_trad = self._repo.listar_episodios(status=EpisodeStatus.TRADUZINDO_LEGENDA)
        for ep in pendentes_trad:
            if ep.episode_id in processados_ids:
                continue
            if ep.raw_file_path and os.path.isfile(ep.raw_file_path):
                processados_ids.add(ep.episode_id)
                processados.append(self._executar_pos_processamento(ep, ep.raw_file_path))

        for ep in self._repo.listar_episodios(status=EpisodeStatus.BAIXANDO):
            if ep.episode_id in processados_ids:
                continue
            if not ep.torrent_hash or not self._downloader.esta_concluido_para_processamento(ep.torrent_hash):
                continue
            raw_path = self._downloader.obter_arquivo_principal(ep.torrent_hash)
            if not raw_path:
                continue
            app_logger.info("[TRADUTOR] Download em seed concluido para %s: %s", ep.episode_id, raw_path)
            ep_trad = replace(ep, status=EpisodeStatus.TRADUZINDO_LEGENDA, raw_file_path=raw_path, error_message=None)
            self._repo.salvar_episodio(ep_trad)
            processados_ids.add(ep.episode_id)
            processados.append(self._executar_pos_processamento(ep_trad, raw_path))
        return processados

    def forcar_traducao_episodio(self, ep: TrackedEpisode) -> TrackedEpisode:
        """Forca nova traducao de legenda renomeando o arquivo antigo e removendo-o apos sucesso."""
        return self._retradutor.forcar_traducao_episodio(ep)

    def _executar_pos_processamento(
        self, ep: TrackedEpisode, raw_path: str,
        skip_if_target_exists: bool = True, preservar_raw_existente: bool = False,
    ) -> TrackedEpisode:
        return self._processador_legendas.executar(
            ep, raw_path, skip_if_target_exists=skip_if_target_exists, preservar_raw_existente=preservar_raw_existente
        )

    def _salvar_pronto(self, ep: TrackedEpisode, raw_path: Optional[str], processed_path: str) -> TrackedEpisode:
        return self._processador_legendas.salvar_pronto(ep, raw_path, processed_path)

    def _registrar_tentativa_ou_erro(
        self, ep: TrackedEpisode, status_continuacao: EpisodeStatus, mensagem: str
    ) -> TrackedEpisode:
        return self._processador_legendas.registrar_tentativa_ou_erro(ep, status_continuacao, mensagem)

    def _marcar_erro_fatal(self, ep: TrackedEpisode, mensagem: str) -> TrackedEpisode:
        return self._processador_legendas.marcar_erro_fatal(ep, mensagem)

    # Delegacoes estaticas para retrocompatibilidade
    _combinar_aliases = staticmethod(SeletorReleasesService.combinar_aliases)
    _gerar_termos_busca = staticmethod(SeletorReleasesService.gerar_termos_busca)
    _eh_release_ideal = staticmethod(SeletorReleasesService.eh_release_ideal)
    _ranquear_melhor_release = staticmethod(SeletorReleasesService.ranquear_melhor_release)
    _selecionar_melhor_release = staticmethod(SeletorReleasesService.selecionar_melhor_release)
