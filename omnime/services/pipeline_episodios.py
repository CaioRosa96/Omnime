"""Maquina de estados do pipeline de busca, download e legendagem de episodios."""
from __future__ import annotations

import os
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from datetime import UTC, datetime

from ..domain.enums import EpisodeStatus
from ..domain.formatadores import episodio_liberado_para_busca
from ..domain.models import ReleaseCandidate, TorrentStatus, TrackedEpisode
from ..domain.release_parser import ReleaseParser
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
from .coordenador_batches import CoordenadorBatchesService
from .gerenciador_on_demand import GerenciadorOnDemand
from .processador_legendas import ProcessadorLegendasService
from .resolvedor_arquivos_batch import consultar_arquivo_episodio, consultar_conclusao_episodio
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
        library_dir: str | None = None,
        max_busca_retries: int = 10,
        temp_downloads_dir: str | None = None,
        assegurar_downloader_online: Callable[[], bool] | None = None,
    ) -> None:
        lib_limpo = (library_dir or "").strip()
        if not lib_limpo:
            raise ValueError("library_dir e obrigatorio para PipelineEpisodiosService.")
        self._repo = repo
        self._indexer = indexer
        self._downloader = downloader
        self._post_processor = post_processor
        self._library_dir = lib_limpo
        self._temp_downloads_dir = temp_downloads_dir
        self._assegurar_downloader_online = assegurar_downloader_online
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
        limpo = (novo_dir or "").strip()
        if not limpo:
            raise ValueError("library_dir nao pode ser vazio em PipelineEpisodiosService.")
        self._library_dir = limpo
        self._processador_legendas.definir_library_dir(limpo)
        self._retradutor.definir_library_dir(limpo)

    def definir_temp_downloads_dir(self, novo_dir: str | None) -> None:
        """Atualiza o diretorio customizado de downloads temporarios."""
        self._temp_downloads_dir = novo_dir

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
                ep, status=EpisodeStatus.AGUARDANDO_EXIBICAO, retry_count=0, error_message=None
            )
            self._repo.salvar_episodio(rebaixado)
            return rebaixado
        return ep

    def resetar_erro_episodio(
        self, ep: TrackedEpisode, agora_utc: datetime | None = None
    ) -> TrackedEpisode:
        """Zera tentativas/erro do episodio e restaura seu estado adequado no pipeline."""
        ref = agora_utc or datetime.now(UTC)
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

    def promover_episodios_exibidos(self, agora_utc: datetime | None = None) -> list[TrackedEpisode]:
        """Promove episodios cujo horario oficial + carencia ja passou, respeitando janela On Demand."""
        ref = agora_utc or datetime.now(UTC)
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

    def _downloader_disponivel(self) -> bool:
        try:
            if self._downloader.esta_online():
                return True
        except Exception:
            pass
        if self._assegurar_downloader_online is not None:
            try:
                if self._assegurar_downloader_online():
                    return True
            except Exception:
                pass
        return False

    def _marcar_aguardando_downloader(self, ep: TrackedEpisode) -> TrackedEpisode:
        msg = "Aguardando qBittorrent ficar online para iniciar o download."
        if ep.status != EpisodeStatus.NA_JANELA_DE_BUSCA or ep.error_message != msg:
            atualizado = replace(
                ep,
                status=EpisodeStatus.NA_JANELA_DE_BUSCA,
                error_message=msg,
            )
            self._repo.salvar_episodio(atualizado)
            return atualizado
        return ep

    def _criar_buscador_cacheado(
        self, cache_ciclo: dict[str, list[ReleaseCandidate]] | None = None
    ) -> Callable[[str], list[ReleaseCandidate]]:
        memoria = cache_ciclo if cache_ciclo is not None else {}

        def _buscar(termo: str) -> list[ReleaseCandidate]:
            chave = termo.strip().lower()
            if chave not in memoria:
                resultados = self._indexer.buscar_por_termo(termo, limit=50)
                app_logger.info("[BUSCA] termo=%r -> %d release(s)", termo, len(resultados))
                memoria[chave] = resultados
            return memoria[chave]

        return _buscar

    def buscar_e_enfileirar_episodio(
        self,
        ep: TrackedEpisode,
        lancamentos_cache: list[ReleaseCandidate] | None = None,
        agora_utc: datetime | None = None,
        forcar_futuro: bool = False,
        cache_busca_ciclo: dict[str, list[ReleaseCandidate]] | None = None,
    ) -> TrackedEpisode:
        """Busca release compativel (reaproveitando batch ativo ou query direcionada) e envia ao qBittorrent."""
        ref = agora_utc or datetime.now(UTC)
        liberado = episodio_liberado_para_busca(ep.airing_at_utc, ref)
        if not forcar_futuro and not liberado:
            return self._rebaixar_para_aguardando(ep)
        if forcar_futuro and not liberado:
            app_logger.warning("[DEV] Busca forcada de episodio nao exibido: %s", ep.episode_id)

        obra = self._repo.obter_obra(ep.anilist_id)
        if obra is None:
            return ep

        batch_existente = CoordenadorBatchesService.encontrar_batch_existente_obra(
            self._repo, self._downloader, ep.anilist_id, ep.episode_number
        )
        if batch_existente:
            ep_reuso = replace(
                ep, status=EpisodeStatus.BAIXANDO, torrent_hash=batch_existente, retry_count=0, error_message=None
            )
            self._repo.salvar_episodio(ep_reuso)
            CoordenadorBatchesService.sincronizar_prioridades_seletivas(
                self._repo, self._downloader, ep.anilist_id, batch_existente
            )
            return ep_reuso

        canonical, profile = obra.canonical_title, obra.profile
        aliases = SeletorReleasesService.combinar_aliases(obra, self._repo.obter_aliases(ep.anilist_id), profile)
        season_num = ReleaseParser.extrair_temporada_obra(canonical, aliases)
        buscar_termo = self._criar_buscador_cacheado(cache_busca_ciclo)

        acumulados: list[ReleaseCandidate] = list(lancamentos_cache or [])
        candidato, melhor_score = SeletorReleasesService.ranquear_melhor_release(
            acumulados, canonical, aliases, ep.episode_number, profile
        )

        if not SeletorReleasesService.eh_release_ideal(candidato, profile):
            termos_gerais = SeletorReleasesService.gerar_termos_busca(canonical, aliases)
            termos_ep = SeletorReleasesService.gerar_termos_busca_episodio(
                canonical, aliases, ep.episode_number, season_number=season_num
            )
            for termo in (*termos_gerais, *termos_ep):
                acumulados = SeletorReleasesService.acumular_candidatos_unicos(
                    acumulados, buscar_termo(termo)
                )
                candidato, melhor_score = SeletorReleasesService.ranquear_melhor_release(
                    acumulados, canonical, aliases, ep.episode_number, profile
                )
                if SeletorReleasesService.eh_release_ideal(candidato, profile):
                    break

        if candidato is None or not candidato.magnet_url:
            return self._registrar_tentativa_ou_erro(
                ep, EpisodeStatus.NA_JANELA_DE_BUSCA, "Nenhum release compativel encontrado ate o momento."
            )

        if not self._downloader_disponivel():
            return self._marcar_aguardando_downloader(ep)

        app_logger.info(
            "[BUSCA] Release selecionado para %s: %s (score=%d)", ep.episode_id, candidato.raw_title, melhor_score
        )
        caminho_temp = obter_pasta_temp_downloads(
            self._library_dir, canonical, temp_downloads_dir=self._temp_downloads_dir
        )
        os.makedirs(caminho_temp, exist_ok=True)
        info_hash = self._downloader.adicionar_torrent(candidato.magnet_url, save_path=caminho_temp)
        if not info_hash:
            if not self._downloader_disponivel():
                return self._marcar_aguardando_downloader(ep)
            return self._registrar_tentativa_ou_erro(
                ep, EpisodeStatus.NA_JANELA_DE_BUSCA, "Falha ao enviar torrent para o qBittorrent."
            )

        ep_baixando = replace(
            ep, status=EpisodeStatus.BAIXANDO, torrent_hash=info_hash, retry_count=0, error_message=None
        )
        self._repo.salvar_episodio(ep_baixando)
        return ep_baixando

    def processar_janela_de_busca(self, agora_utc: datetime | None = None) -> list[TrackedEpisode]:
        """Executa varredura agrupada por obra com cache intra-ciclo e suporte a Batches."""
        ref = agora_utc or datetime.now(UTC)
        pendentes = self._repo.listar_episodios(status=EpisodeStatus.NA_JANELA_DE_BUSCA)
        if not pendentes:
            return []
        liberados, rebaixados = self._separar_liberados_e_rebaixados(pendentes, ref)
        if not liberados:
            return rebaixados

        if not self._downloader_disponivel():
            app_logger.warning(
                "[BUSCA] qBittorrent indisponivel neste ciclo; %d episodio(s) aguardam sem consumir tentativas.",
                len(liberados),
            )
            return rebaixados + [self._marcar_aguardando_downloader(ep) for ep in liberados]

        cache_rss = self._indexer.obter_ultimos_lancamentos(limit=75)
        cache_ciclo: dict[str, list[ReleaseCandidate]] = {}
        buscar_termo = self._criar_buscador_cacheado(cache_ciclo)
        app_logger.info("[BUSCA] Janela de busca: %d pendente(s), %d itens no RSS.", len(liberados), len(cache_rss))

        por_obra: dict[int, list[TrackedEpisode]] = {}
        for ep in sorted(liberados, key=lambda item: (item.anilist_id, item.episode_number)):
            por_obra.setdefault(ep.anilist_id, []).append(ep)

        processados_busca: list[TrackedEpisode] = []
        for aid, eps_obra in por_obra.items():
            processados_busca.extend(
                self._processar_busca_obra(aid, eps_obra, cache_rss, cache_ciclo, buscar_termo, ref)
            )
        return rebaixados + processados_busca

    def _separar_liberados_e_rebaixados(
        self, pendentes: list[TrackedEpisode], ref: datetime
    ) -> tuple[list[TrackedEpisode], list[TrackedEpisode]]:
        liberados: list[TrackedEpisode] = []
        rebaixados: list[TrackedEpisode] = []
        for ep in pendentes:
            if episodio_liberado_para_busca(ep.airing_at_utc, ref):
                liberados.append(ep)
            else:
                rebaixados.append(self._rebaixar_para_aguardando(ep))
        return liberados, rebaixados

    def _processar_busca_obra(
        self,
        aid: int,
        eps_obra: list[TrackedEpisode],
        cache_rss: list[ReleaseCandidate],
        cache_ciclo: dict[str, list[ReleaseCandidate]],
        buscar_termo: Callable[[str], list[ReleaseCandidate]],
        ref: datetime,
    ) -> list[TrackedEpisode]:
        obra = self._repo.obter_obra(aid)
        processados: list[TrackedEpisode] = []
        eps_sem_reuso: list[TrackedEpisode] = []
        for ep in eps_obra:
            batch_ativo = CoordenadorBatchesService.encontrar_batch_existente_obra(
                self._repo, self._downloader, aid, ep.episode_number
            )
            if batch_ativo:
                ep_vinc = replace(
                    ep, status=EpisodeStatus.BAIXANDO, torrent_hash=batch_ativo, retry_count=0, error_message=None
                )
                self._repo.salvar_episodio(ep_vinc)
                CoordenadorBatchesService.sincronizar_prioridades_seletivas(
                    self._repo, self._downloader, aid, batch_ativo
                )
                processados.append(ep_vinc)
            else:
                eps_sem_reuso.append(ep)

        if obra is not None and eps_sem_reuso:
            vinculados_batch, eps_restantes = CoordenadorBatchesService.tentar_enfileirar_batch_para_obra(
                repo=self._repo,
                downloader=self._downloader,
                library_dir=self._library_dir,
                obra=obra,
                episodios_pendentes=eps_sem_reuso,
                lancamentos_rss=cache_rss,
                buscar_termo_cacheado=buscar_termo,
                temp_downloads_dir=self._temp_downloads_dir,
            )
            processados.extend(vinculados_batch)
        else:
            eps_restantes = eps_sem_reuso

        for ep in eps_restantes:
            processados.append(
                self.buscar_e_enfileirar_episodio(
                    ep, lancamentos_cache=cache_rss, agora_utc=ref, cache_busca_ciclo=cache_ciclo
                )
            )
        return processados

    def processar_downloads_e_legendas(self) -> list[TrackedEpisode]:
        """Verifica downloads concluidos em seed, sincroniza prioridades e faz fan-out por episodio."""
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

        hashes_prio_vistos: set[tuple[int, str]] = set()
        for ep in sorted(
            self._repo.listar_episodios(status=EpisodeStatus.BAIXANDO),
            key=lambda item: (item.anilist_id, item.episode_number),
        ):
            if ep.episode_id in processados_ids or not ep.torrent_hash:
                continue
            chave_prio = (ep.anilist_id, ep.torrent_hash)
            if chave_prio not in hashes_prio_vistos:
                hashes_prio_vistos.add(chave_prio)
                CoordenadorBatchesService.sincronizar_prioridades_seletivas(
                    self._repo, self._downloader, ep.anilist_id, ep.torrent_hash
                )

            obra = self._repo.obter_obra(ep.anilist_id)
            season_num = CoordenadorBatchesService.obter_temporada_obra(self._repo, obra)
            if not consultar_conclusao_episodio(
                self._downloader, ep.torrent_hash, ep.episode_number, season_number=season_num
            ):
                continue
            raw_path = consultar_arquivo_episodio(
                self._downloader, ep.torrent_hash, ep.episode_number, season_number=season_num
            )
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

    def _salvar_pronto(self, ep: TrackedEpisode, raw_path: str | None, processed_path: str) -> TrackedEpisode:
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
