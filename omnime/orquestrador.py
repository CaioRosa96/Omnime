"""Nucleo de orquestracao (OrquestradorOmnime), scheduler e controle de sessao."""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime
import os
import threading
from typing import Any, Callable, Mapping, Optional, Sequence

from .domain.downloader_diagnostics import DiagnosticoConexaoDownloader
from .domain.enums import EpisodeStatus, StatusConexaoDownloader
from .domain.models import (
    ReleaseCandidate,
    ResultadoMigracaoBiblioteca,
    ResultadoOtimizacaoBiblioteca,
    ResultadoReconciliacaoBatch,
    SearchProfile,
    SeasonCatalogEntry,
    TrackedEpisode,
    TrackedMedia,
)
from .events import (
    AppEvent,
    CicloConcluido,
    EpisodioAtualizado,
    LogEmitido,
    WatchlistAlterada,
    adaptar_callback_legado,
    para_evento_tipado,
)
from .infra.config_store import ConfiguracaoSistema, EnvJsonConfigStore
from .ports import (
    AdapterFactoryPort,
    ConfigStorePort,
    DownloaderPort,
    IndexerPort,
    ManagedQBittorrentPort,
    MetadataPort,
    PlayerPort,
    PostProcessorPort,
    RepositoryPort,
    SynopsisTranslatorPort,
)
from .services import (
    AgendadorCiclos,
    CatalogoWatchlistService,
    GerenciadorPlayerService,
    MigradorBibliotecaService,
    OtimizadorBibliotecaService,
    PipelineEpisodiosService,
    ReconciliadorBatchLocalService,
    ResultadoLimpezaAssistidos,
    SnapshotEspacoWatchlist,
    StorageStatsService,
    SubstituicaoPtService,
    TradutorSinopsesService,
    coletar_diagnostico_sistema,
)
from .services.caminhos_pipeline import obter_pasta_temp_downloads


class OrquestradorOmnime:
    """Coordena catalogo, Watchlist, scheduler autonomo e reproducao no MPC-HC."""

    def __init__(
        self,
        repo: Optional[RepositoryPort] = None,
        metadata: Optional[MetadataPort] = None,
        indexer: Optional[IndexerPort] = None,
        downloader: Optional[DownloaderPort] = None,
        post_processor: Optional[PostProcessorPort] = None,
        player: Optional[PlayerPort] = None,
        library_dir: Optional[str] = None,
        on_event_callback: Optional[Callable[[str, Any], None]] = None,
        capas_dir: Optional[str] = None,
        config_store: Optional[ConfigStorePort] = None,
        adapter_factory: Optional[AdapterFactoryPort] = None,
        on_event: Optional[Callable[[AppEvent], None]] = None,
        temp_downloads_dir: Optional[str] = None,
        synopsis_translator: Optional[SynopsisTranslatorPort] = None,
        managed_qbittorrent: Optional[ManagedQBittorrentPort] = None,
    ) -> None:
        self._config_store: ConfigStorePort = config_store or EnvJsonConfigStore()
        if adapter_factory is not None:
            self._adapter_factory: AdapterFactoryPort = adapter_factory
        else:
            from .bootstrap import criar_fabrica_adaptadores

            self._adapter_factory = criar_fabrica_adaptadores()

        precisa_cfg = any(
            x is None
            for x in (
                repo,
                metadata,
                indexer,
                downloader,
                post_processor,
                player,
                library_dir,
                capas_dir,
                synopsis_translator,
            )
        )
        cfg = self._config_store.carregar() if precisa_cfg else None

        if repo is None:
            from .bootstrap import criar_repositorio_padrao

            assert cfg is not None
            self.repo: RepositoryPort = criar_repositorio_padrao(cfg)
        else:
            self.repo = repo

        if metadata is None:
            assert cfg is not None
            cover_cache = self._adapter_factory.criar_cover_cache(cfg)
            self.metadata: MetadataPort = self._adapter_factory.criar_metadata(cfg, cover_cache)
        else:
            self.metadata = metadata

        if indexer is None:
            assert cfg is not None
            self.indexer: IndexerPort = self._adapter_factory.criar_indexer(cfg)
        else:
            self.indexer = indexer

        if downloader is None:
            assert cfg is not None
            self.downloader: DownloaderPort = self._adapter_factory.criar_downloader(cfg)
        else:
            self.downloader = downloader

        if post_processor is None:
            assert cfg is not None
            self.post_processor: PostProcessorPort = self._adapter_factory.criar_post_processor(cfg)
        else:
            self.post_processor = post_processor

        if player is None:
            assert cfg is not None
            self.player: PlayerPort = self._adapter_factory.criar_player(cfg)
        else:
            self.player = player

        if synopsis_translator is None:
            assert cfg is not None
            self.synopsis_translator: SynopsisTranslatorPort = self._adapter_factory.criar_synopsis_translator(cfg)
        else:
            self.synopsis_translator = synopsis_translator

        self.library_dir = library_dir or (cfg.library_dir if cfg is not None else "")
        self._temp_downloads_dir = str(
            temp_downloads_dir
            if temp_downloads_dir is not None
            else (cfg.temp_downloads_dir if cfg is not None else "")
        ).strip()
        self._capas_dir = capas_dir or (cfg.capas_dir if cfg is not None else self._config_store.obter_capas_dir())

        self._on_event_tipado: Optional[Callable[[AppEvent], None]] = on_event
        if self._on_event_tipado is None and on_event_callback is not None:
            self._on_event_tipado = adaptar_callback_legado(on_event_callback)

        self.catalogo = CatalogoWatchlistService(
            self.repo,
            self.metadata,
            capas_dir=self._capas_dir,
            downloader=self.downloader,
            library_dir=self.library_dir,
            temp_downloads_dir=self._temp_downloads_dir,
        )
        self._managed_qbittorrent: Optional[ManagedQBittorrentPort] = managed_qbittorrent
        self.pipeline = PipelineEpisodiosService(
            self.repo,
            self.indexer,
            self.downloader,
            self.post_processor,
            self.library_dir,
            temp_downloads_dir=self._temp_downloads_dir,
            assegurar_downloader_online=self._assegurar_downloader_para_pipeline,
        )
        self.migrador = MigradorBibliotecaService(
            self.repo, self.downloader, temp_downloads_dir=self._temp_downloads_dir
        )
        self.player_mgr = GerenciadorPlayerService(
            self.repo,
            self.player,
            self.library_dir,
            emitir_evento=self._emitir,
            auto_delete_provider=lambda: bool(self._config_store.carregar().auto_delete_watched_video),
            downloader=self.downloader,
            temp_downloads_dir=self._temp_downloads_dir,
        )
        self.substituicao_pt = SubstituicaoPtService(
            self.repo,
            self.indexer,
            self.downloader,
            self.library_dir,
            temp_downloads_dir=self._temp_downloads_dir,
        )
        self.reconciliador_batch = ReconciliadorBatchLocalService(
            self.repo,
            self.downloader,
            self.post_processor,
            self.library_dir,
            temp_downloads_dir=self._temp_downloads_dir,
        )
        self.otimizador = OtimizadorBibliotecaService(
            self.repo,
            self.library_dir,
            temp_downloads_dir=self._temp_downloads_dir,
        )
        self.tradutor_sinopses = TradutorSinopsesService(
            self.synopsis_translator,
            capas_dir=self._capas_dir,
        )
        self.storage_stats = StorageStatsService(
            self.repo,
            self.downloader,
            self.library_dir,
            temp_downloads_dir=self._temp_downloads_dir,
        )
        self._scheduler = AgendadorCiclos(lambda: self.executar_ciclo_scheduler())
        self._ciclo_lock = threading.Lock()

    @property
    def config_store(self) -> ConfigStorePort:
        """Expoe o provedor de configuracoes associado ao nucleo."""
        return self._config_store

    def _emitir_evento(self, evento: AppEvent) -> None:
        if self._on_event_tipado is not None:
            try:
                self._on_event_tipado(evento)
            except Exception:
                pass

    def _emitir(self, evento: str, payload: Any = None) -> None:
        tipado = para_evento_tipado(evento, payload)
        if tipado is not None:
            self._emitir_evento(tipado)

    def definir_callback_eventos(self, callback: Optional[Callable[[str, Any], None]]) -> None:
        """Atualiza o callback legado de eventos sem acesso a atributo privado."""
        self._on_event_tipado = adaptar_callback_legado(callback) if callback is not None else None

    def definir_ouvinte_eventos(self, callback: Optional[Callable[[AppEvent], None]]) -> None:
        """Atualiza o ouvinte de eventos tipados AppEvent."""
        self._on_event_tipado = callback

    def definir_capas_dir(self, capas_dir: str) -> None:
        """Atualiza o diretorio de cache de capas e temporada no catalogo e diagnostico."""
        self._capas_dir = capas_dir
        self.catalogo.definir_capas_dir(capas_dir)
        self.tradutor_sinopses.definir_capas_dir(capas_dir)

    @property
    def temp_downloads_dir(self) -> str:
        """Retorna a configuracao customizada de pasta temporaria (vazio = irma automatica)."""
        return self._temp_downloads_dir

    def obter_episodio(self, episode_id: str) -> Optional[TrackedEpisode]:
        """Consulta um episodio no repositorio via fachada do orquestrador."""
        return self.repo.obter_episodio(episode_id)

    def obter_obra(self, anilist_id: int) -> Optional[TrackedMedia]:
        """Consulta uma obra acompanhada no repositorio via fachada do orquestrador."""
        return self.repo.obter_obra(anilist_id)

    def episodio_esta_em_batch(self, ep: TrackedEpisode) -> bool:
        """Indica se >= 2 episodios da mesma obra compartilham o torrent_hash de ep."""
        th = (ep.torrent_hash or "").strip().lower()
        if not th:
            return False
        eps_obra = self.repo.listar_episodios(anilist_id=ep.anilist_id)
        return sum(1 for item in eps_obra if (item.torrent_hash or "").strip().lower() == th) >= 2

    def reconciliar_batch_local(self, anilist_id: int) -> ResultadoReconciliacaoBatch:
        """Reconcilia arquivos de Batch locais para uma obra da Watchlist com seguranca."""
        with self._ciclo_lock:
            for ep in self.repo.listar_episodios(anilist_id=anilist_id):
                self.player_mgr.encerrar_player_ativo_se_episodio(ep.episode_id)
            resultado = self.reconciliador_batch.reconciliar_obra(anilist_id)
            self._emitir_evento(WatchlistAlterada(anilist_id))
            self._emitir_evento(LogEmitido(resultado.mensagem))
            return resultado

    def obter_progresso_download(self, ep: TrackedEpisode) -> float:
        """Consulta o progresso de download (0.0 a 1.0) de um episodio."""
        return self.pipeline.obter_progresso_download(ep)

    def obter_progressos_download(self, episodios: Sequence[TrackedEpisode]) -> dict[str, float]:
        """Consulta progressos de multiplos episodios em BAIXANDO em lote."""
        return self.pipeline.obter_progressos_download(episodios)

    def carregar_temporada_cache(self) -> list[SeasonCatalogEntry]:
        """Carrega rapidamente a grade da temporada em cache local."""
        return self.catalogo.carregar_temporada_cache()

    def baixar_capa(self, anilist_id: int, cover_url: Optional[str]) -> Optional[str]:
        """Baixa e faz cache da imagem de capa via porta de metadados."""
        return self.metadata.baixar_capa(anilist_id, cover_url)

    def possui_arquivos_para_migrar(
        self,
        antigo_dir: str,
        novo_dir: str,
        antigo_temp_dir: Optional[str] = None,
        novo_temp_dir: Optional[str] = None,
    ) -> bool:
        """Indica se ha arquivos na biblioteca antiga ou temporaria pendentes de migracao."""
        return self.migrador.possui_arquivos_para_migrar(
            antigo_dir,
            novo_dir,
            antigo_temp_dir=self._temp_downloads_dir if antigo_temp_dir is None else antigo_temp_dir,
            novo_temp_dir=self._temp_downloads_dir if novo_temp_dir is None else novo_temp_dir,
        )

    def esta_reproduzindo_episodio(self, episode_id: str) -> bool:
        """Indica se o episodio especificado esta em reproducao no player."""
        return self.player_mgr.active_player_episode_id == episode_id

    def recarregar_adaptadores_da_config(self) -> ConfiguracaoSistema:
        """Recria adaptadores concretos a partir do ConfigStorePort mantendo dubles intactos."""
        cfg = self._config_store.carregar()
        dl, pp, pl = self._adapter_factory.recarregar_se_concreto(
            cfg, self.downloader, self.post_processor, self.player
        )
        self.atualizar_adaptadores(downloader=dl, post_processor=pp, player=pl)
        return cfg

    def sincronizar_temporada(
        self,
        season: Optional[str] = None,
        year: Optional[int] = None,
        usar_cache_se_disponivel: bool = False,
    ) -> list[SeasonCatalogEntry]:
        """Consulta a grade da temporada no AniList (ou cache) e atualiza obras seguidas."""
        resultado = self.catalogo.sincronizar_temporada(
            season=season,
            year=year,
            usar_cache_se_disponivel=usar_cache_se_disponivel,
        )
        self._emitir_evento(LogEmitido(f"Temporada sincronizada ({len(resultado)} obras encontradas)."))
        return resultado

    def obter_sinopse_traduzida_cache(self, anilist_id: int, texto_original: str) -> Optional[str]:
        """Consulta traducao de sinopse ja armazenada no cache local."""
        return self.tradutor_sinopses.obter_traducao_cache(anilist_id, texto_original)

    def traduzir_sinopse(self, anilist_id: int, texto_original: str) -> Optional[str]:
        """Traduz a sinopse via servico resiliente e persiste em cache local."""
        return self.tradutor_sinopses.traduzir_sinopse(anilist_id, texto_original)

    def calcular_espaco_watchlist(
        self, episodios_por_obra: Mapping[int, Sequence[TrackedEpisode]]
    ) -> SnapshotEspacoWatchlist:
        """Calcula espaco ocupado na Biblioteca por obra e episodio deduplicando hardlinks."""
        return self.storage_stats.calcular_espaco_obras(episodios_por_obra)

    def limpar_assistidos_obra(self, anilist_id: int) -> ResultadoLimpezaAssistidos:
        """Remove videos na Biblioteca de episodios assistidos da obra com protecao a seeding."""
        with self._ciclo_lock:
            resultado = self.storage_stats.limpar_assistidos_obra(
                anilist_id,
                encerrar_player_cb=self.player_mgr.encerrar_player_ativo_se_episodio,
            )
            self._emitir_evento(WatchlistAlterada(anilist_id))
            self._emitir_evento(LogEmitido(resultado.mensagem))
            return resultado

    def adicionar_a_watchlist(
        self,
        anilist_id: int,
        profile: SearchProfile,
        dados_obra: Optional[SeasonCatalogEntry | Mapping[str, Any]] = None,
    ) -> None:
        """Registra um anime acompanhado e seus episodios iniciais no SQLite."""
        self.catalogo.adicionar_a_watchlist(anilist_id, profile, dados_obra=dados_obra)
        self._emitir_evento(WatchlistAlterada(anilist_id))

    def atualizar_perfil_busca(self, anilist_id: int, profile: SearchProfile) -> bool:
        """Atualiza o perfil de qualidade e aliases de um anime acompanhado."""
        return self.catalogo.atualizar_perfil_busca(anilist_id, profile)

    def remover_da_watchlist(self, anilist_id: int, remover_torrents_temp: bool = True) -> bool:
        """Remove a obra da Watchlist e limpa torrents/_temp_downloads exclusivos preservando a Biblioteca."""
        for ep in self.repo.listar_episodios(anilist_id=anilist_id):
            self.player_mgr.encerrar_player_ativo_se_episodio(ep.episode_id)
        return self.catalogo.remover_da_watchlist(anilist_id, remover_torrents_temp=remover_torrents_temp)

    def obter_watchlist_dados(self) -> tuple[list[TrackedMedia], dict[int, list[TrackedEpisode]]]:
        obras = self.repo.listar_obras()
        eps = self.repo.listar_episodios_agrupados()
        return obras, eps

    def definir_temp_downloads_dir(self, novo_dir: Optional[str]) -> None:
        """Atualiza e cria (se necessario) a pasta temporaria de downloads configurada."""
        self._temp_downloads_dir = str(novo_dir or "").strip()
        if self.library_dir:
            try:
                os.makedirs(
                    obter_pasta_temp_downloads(
                        os.path.abspath(self.library_dir),
                        temp_downloads_dir=self._temp_downloads_dir,
                    ),
                    exist_ok=True,
                )
            except OSError:
                pass
        for s in (
            self.catalogo,
            self.pipeline,
            self.migrador,
            self.player_mgr,
            self.substituicao_pt,
            self.reconciliador_batch,
            self.otimizador,
            self.storage_stats,
        ):
            s.definir_temp_downloads_dir(self._temp_downloads_dir)

    def definir_library_dir(self, novo_dir: str) -> None:
        novo_abs = os.path.abspath(novo_dir)
        self.library_dir = novo_abs
        try:
            os.makedirs(
                obter_pasta_temp_downloads(novo_abs, temp_downloads_dir=self._temp_downloads_dir),
                exist_ok=True,
            )
        except OSError:
            pass
        for s in (
            self.catalogo,
            self.pipeline,
            self.player_mgr,
            self.substituicao_pt,
            self.reconciliador_batch,
            self.otimizador,
            self.storage_stats,
        ):
            s.definir_library_dir(novo_abs)

    def atualizar_adaptadores(
        self,
        downloader: Optional[DownloaderPort] = None,
        post_processor: Optional[PostProcessorPort] = None,
        player: Optional[PlayerPort] = None,
    ) -> None:
        if downloader is not None:
            self.downloader = downloader
            for s in (
                self.catalogo,
                self.pipeline,
                self.migrador,
                self.substituicao_pt,
                self.player_mgr,
                self.reconciliador_batch,
                self.storage_stats,
            ):
                s.definir_downloader(downloader)
        if post_processor is not None:
            self.post_processor = post_processor
            self.pipeline.definir_post_processor(post_processor)
            self.reconciliador_batch.definir_post_processor(post_processor)
        if player is not None:
            self.player = player
            self.player_mgr.definir_player(player)

    def migrar_biblioteca(
        self,
        novo_library_dir: str,
        novo_temp_downloads_dir: Optional[str] = None,
    ) -> ResultadoMigracaoBiblioteca:
        """Verifica espaco livre no destino, migra arquivos por pasta de anime e atualiza biblioteca."""
        with self._ciclo_lock:
            temp_destino = self._temp_downloads_dir if novo_temp_downloads_dir is None else novo_temp_downloads_dir
            resultado = self.migrador.migrar_biblioteca(
                self.library_dir,
                novo_library_dir,
                antigo_temp_dir=self._temp_downloads_dir,
                novo_temp_dir=temp_destino,
            )
            if resultado.has_enough_space and resultado.success:
                if novo_temp_downloads_dir is not None:
                    self.definir_temp_downloads_dir(novo_temp_downloads_dir)
                self.definir_library_dir(novo_library_dir)
                self._emitir_evento(WatchlistAlterada(None))
                self._emitir_evento(LogEmitido(resultado.message))
            return resultado

    def migrar_temp_downloads_legado(self) -> ResultadoMigracaoBiblioteca:
        """Move a pasta _temp_downloads legada de dentro da Biblioteca para a pasta irma ou configurada."""
        with self._ciclo_lock:
            resultado = self.migrador.migrar_temp_downloads_legado(
                self.library_dir, temp_downloads_dir=self._temp_downloads_dir
            )
            self._emitir_evento(LogEmitido(resultado.message))
            if resultado.moved_files_count > 0:
                self._emitir_evento(WatchlistAlterada(None))
            return resultado

    def otimizar_hardlinks_biblioteca(self) -> ResultadoOtimizacaoBiblioteca:
        """Deduplica copias identicas ORIGINAL_PT para hardlinks NTFS sem alterar arquivos em seeding."""
        with self._ciclo_lock:
            resultado = self.otimizador.deduplicar_hardlinks()
            self._emitir_evento(LogEmitido(resultado.mensagem))
            return resultado

    def executar_ciclo_scheduler(self, agora_utc: Optional[datetime] = None) -> dict[str, int]:
        """Executa um ciclo atomico completo de promocao, busca, legendagem e player."""
        if not self._ciclo_lock.acquire(blocking=False):
            return {"promovidos": 0, "buscados": 0, "processados": 0}
        try:
            promovidos = self.pipeline.promover_episodios_exibidos(agora_utc=agora_utc)
            buscados = self.pipeline.processar_janela_de_busca(agora_utc=agora_utc)
            processados = self.pipeline.processar_downloads_e_legendas()
            substituidos = self.substituicao_pt.processar_substituicoes_ativas()
            ep_player = self.monitorar_sessao_player_ativa()
            ids = {ep.episode_id for ep in (*promovidos, *buscados, *processados, *substituidos)}
            em_dl = [e for e in self.repo.listar_episodios(status=EpisodeStatus.BAIXANDO) if e.episode_id not in ids]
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

    def iniciar_scheduler(
        self, intervalo_segundos: float = 60.0, atraso_inicial_segundos: float = 5.0
    ) -> None:
        """Inicia o scheduler em thread daemon sem duplicar execucoes simultaneas."""
        self._scheduler.iniciar(intervalo_segundos, atraso_inicial_segundos)

    def parar_scheduler(self) -> None:
        """Sinaliza parada do loop em background."""
        self._scheduler.parar()

    def alternar_scheduler(self, ativo: bool) -> None:
        """Pausa ou retoma o disparo de novos ciclos do scheduler."""
        self._scheduler.alternar(ativo)

    def buscar_episodio_manual(
        self, episode_id: str, forcar_futuro: bool = False
    ) -> Optional[TrackedEpisode]:
        """Forca busca imediata para um episodio especifico."""
        ep = self.repo.obter_episodio(episode_id)
        if ep is None:
            return None
        atualizado = self.pipeline.buscar_e_enfileirar_episodio(ep, forcar_futuro=forcar_futuro)
        self._emitir_evento(EpisodioAtualizado(atualizado))
        return atualizado

    def resetar_erro_episodio(self, episode_id: str) -> Optional[TrackedEpisode]:
        """Zera erro/tentativas de um episodio e restaura seu status no pipeline."""
        ep = self.repo.obter_episodio(episode_id)
        if ep is None:
            return None
        atualizado = self.pipeline.resetar_erro_episodio(ep)
        self._emitir_evento(EpisodioAtualizado(atualizado))
        return atualizado

    def forcar_traducao_episodio(self, episode_id: str) -> Optional[TrackedEpisode]:
        """Forca nova traducao de legenda de um episodio substituindo o arquivo antigo."""
        with self._ciclo_lock:
            ep = self.repo.obter_episodio(episode_id)
            if ep is None:
                return None
            self.player_mgr.encerrar_player_ativo_se_episodio(ep.episode_id)
            self._emitir_evento(
                EpisodioAtualizado(replace(ep, status=EpisodeStatus.TRADUZINDO_LEGENDA, error_message=None))
            )
            atualizado = self.pipeline.forcar_traducao_episodio(ep)
            self._emitir_evento(EpisodioAtualizado(atualizado))
            return atualizado

    def buscar_release_pt(self, episode_id: str) -> tuple[Optional[ReleaseCandidate], Optional[str]]:
        res = self.substituicao_pt.buscar_release_pt(episode_id)
        self._notificar_ep(self.repo.obter_episodio(episode_id))
        return res

    def _notificar_ep(self, ep: Optional[TrackedEpisode]) -> Optional[TrackedEpisode]:
        if ep:
            self._emitir_evento(EpisodioAtualizado(ep))
        return ep

    def iniciar_substituicao_pt(self, episode_id: str, release: ReleaseCandidate) -> Optional[TrackedEpisode]:
        return self._notificar_ep(self.substituicao_pt.iniciar_substituicao(episode_id, release))

    def cancelar_substituicao_pt(self, episode_id: str) -> Optional[TrackedEpisode]:
        return self._notificar_ep(self.substituicao_pt.cancelar_substituicao(episode_id))

    def finalizar_substituicao_pt(self, episode_id: str, novo_path: str) -> Optional[TrackedEpisode]:
        return self._notificar_ep(self.substituicao_pt.finalizar_substituicao(episode_id, novo_path))

    def buscar_animes_por_texto(self, query: str, page: int = 1) -> list[SeasonCatalogEntry]:
        itens = self.metadata.buscar_animes_por_texto(query, page=page)
        self.catalogo.registrar_itens_cache(itens)
        return itens

    @property
    def active_player_episode_id(self) -> Optional[str]:
        return self.player_mgr.active_player_episode_id

    def reproduzir_episodio(self, episode_id: str, from_beginning: bool = False) -> bool:
        return self.player_mgr.reproduzir_episodio(episode_id, from_beginning=from_beginning)

    def monitorar_sessao_player_ativa(self) -> Optional[TrackedEpisode]:
        return self.player_mgr.monitorar_sessao_player_ativa()

    def concluir_episodio(self, episode_id: str, excluir_video: bool = False) -> Optional[TrackedEpisode]:
        return self.player_mgr.concluir_episodio(episode_id, excluir_video=excluir_video)

    def alternar_episodio_assistido(self, episode_id: str, watched: bool) -> Optional[TrackedEpisode]:
        return self.player_mgr.alternar_episodio_assistido(episode_id, watched=watched)

    def _diagnosticar_downloader_alvo(
        self, downloader: DownloaderPort, url_padrao: str = ""
    ) -> DiagnosticoConexaoDownloader:
        diag_fn = getattr(downloader, "diagnosticar_conexao", None)
        if callable(diag_fn):
            res = diag_fn()
            if type(res) is DiagnosticoConexaoDownloader:
                return res
        online = bool(downloader.esta_online())
        return DiagnosticoConexaoDownloader(
            ok=online,
            codigo=StatusConexaoDownloader.CONECTADO if online else StatusConexaoDownloader.OFFLINE_RECUSADO,
            mensagem="Conexão estabelecida com sucesso!" if online else "qBittorrent offline ou inacessível.",
            url_testada=url_padrao,
        )

    def _assegurar_downloader_para_pipeline(self) -> bool:
        if self.downloader.esta_online():
            return True
        if self._managed_qbittorrent is None:
            return False
        cfg = self._config_store.carregar()
        if cfg.qb_modo != "gerenciado":
            return False
        diag = self.garantir_qbittorrent_pronto(forcar_inicio=False)
        return diag.ok

    def diagnosticar_qbittorrent(
        self,
        url: Optional[str] = None,
        usuario: Optional[str] = None,
        senha: Optional[str] = None,
        modo: Optional[str] = None,
        exe_path: Optional[str] = None,
    ) -> DiagnosticoConexaoDownloader:
        """Executa diagnostico passivo do qBittorrent sem disparar novos processos."""
        cfg = self._config_store.carregar()
        modo_efetivo = str(modo or cfg.qb_modo or "gerenciado").strip().lower()
        exe_efetivo = str(exe_path if exe_path is not None else cfg.qb_exe_path or "").strip()
        if not exe_efetivo and self._managed_qbittorrent is not None:
            exe_efetivo = self._managed_qbittorrent.detectar_executavel("")

        if modo_efetivo == "gerenciado" and not exe_efetivo:
            return DiagnosticoConexaoDownloader(
                ok=False,
                codigo=StatusConexaoDownloader.NAO_INSTALADO,
                mensagem="qBittorrent não encontrado. Instale com 1 clique ou selecione o executável.",
                url_testada=str(url or cfg.qb_url),
            )

        if url is None and usuario is None and senha is None:
            return self._diagnosticar_downloader_alvo(self.downloader, cfg.qb_url)

        cfg_teste = replace(
            cfg,
            qb_url=str(url or cfg.qb_url).strip(),
            qb_username=str(usuario if usuario is not None else cfg.qb_username).strip(),
            qb_password=str(senha if senha is not None else cfg.qb_password),
        )
        dl_teste = self._adapter_factory.criar_downloader(cfg_teste)
        return self._diagnosticar_downloader_alvo(dl_teste, cfg_teste.qb_url)

    def garantir_qbittorrent_pronto(
        self,
        forcar_inicio: bool = False,
        caminho_env: Optional[str] = None,
    ) -> DiagnosticoConexaoDownloader:
        """Provisiona perfil isolado no modo gerenciado e inicia o qBittorrent se necessario."""
        cfg = self._config_store.carregar()
        if cfg.qb_modo != "gerenciado":
            return self.diagnosticar_qbittorrent()
        if self._managed_qbittorrent is None:
            return self.diagnosticar_qbittorrent()

        exe = self._managed_qbittorrent.detectar_executavel(cfg.qb_exe_path)
        if not exe:
            return DiagnosticoConexaoDownloader(
                ok=False,
                codigo=StatusConexaoDownloader.NAO_INSTALADO,
                mensagem="qBittorrent não encontrado. Instale com 1 clique ou informe o executável.",
                url_testada=cfg.qb_url,
            )

        diag_atual = self._diagnosticar_downloader_alvo(self.downloader, cfg.qb_url)
        if diag_atual.ok:
            return diag_atual

        prep = self._managed_qbittorrent.garantir_perfil_e_credenciais(
            profile_dir=cfg.qb_profile_dir,
            url_atual=cfg.qb_url,
            usuario_atual=cfg.qb_username,
            senha_atual=cfg.qb_password,
        )
        precisou_salvar = (
            prep.alterou_credenciais
            or prep.url != cfg.qb_url
            or prep.usuario != cfg.qb_username
            or prep.senha != cfg.qb_password
            or exe != cfg.qb_exe_path
        )
        if precisou_salvar:
            nova_cfg = replace(
                cfg,
                qb_url=prep.url,
                qb_username=prep.usuario,
                qb_password=prep.senha,
                qb_exe_path=exe,
            )
            env_alvo = caminho_env or os.path.join(self._config_store.obter_diretorio_projeto(), ".env")
            self._config_store.salvar(env_alvo, nova_cfg)
            self.recarregar_adaptadores_da_config()

        iniciou, msg_inicio = self._managed_qbittorrent.garantir_em_execucao(
            exe_path=exe,
            profile_dir=cfg.qb_profile_dir,
            url=prep.url,
            testar_online=lambda: self.downloader.esta_online(),
            forcar=forcar_inicio,
        )
        diag_final = self._diagnosticar_downloader_alvo(self.downloader, prep.url)
        if not diag_final.ok and not iniciou and msg_inicio:
            return DiagnosticoConexaoDownloader(
                ok=False,
                codigo=diag_final.codigo,
                mensagem=msg_inicio,
                versao_app=diag_final.versao_app,
                url_testada=prep.url,
            )
        return diag_final

    def obter_status_sistema(self) -> dict[str, Any]:
        cfg = self._config_store.carregar()
        diag_qb = self.diagnosticar_qbittorrent()
        return {
            "qbittorrent_online": bool(diag_qb.ok),
            "qbittorrent_status_codigo": diag_qb.codigo.value,
            "qbittorrent_status_detalhe": diag_qb.mensagem,
            "qbittorrent_modo": cfg.qb_modo,
            "tradutor_disponivel": self.post_processor.esta_disponivel(),
            "mpchc_disponivel": self.player.esta_disponivel(),
            "scheduler_ativo": self._scheduler.ativo,
            "active_player_episode_id": self.player_mgr.active_player_episode_id,
        }

    def testar_conexao_qbittorrent(
        self, url: str, usuario: str, senha: str
    ) -> tuple[bool, str]:
        """Testa conectividade WebUI do qBittorrent em memoria sem persistir ou logar senha."""
        url_limpa = str(url or "").strip()
        if not url_limpa:
            return False, "Informe a URL do qBittorrent WebUI."
        try:
            diag = self.diagnosticar_qbittorrent(
                url=url_limpa,
                usuario=str(usuario or "").strip(),
                senha=str(senha or ""),
                modo="avancado",
            )
            return diag.ok, diag.mensagem
        except Exception:
            return (
                False,
                "Não foi possível conectar. Verifique URL, usuário, senha e se a WebUI está ativa.",
            )

    def limpar_cache_temporada_e_capas(self) -> dict[str, int]:
        """Limpa os caches de temporada, capas e sinopses armazenados em disco."""
        resumo = dict(self.catalogo.limpar_cache_disco())
        resumo["sinopses_removidas"] = self.tradutor_sinopses.limpar_cache_disco()
        return resumo

    def obter_diagnostico_sistema(self) -> dict[str, Any]:
        """Consolida metricas tecnicas e caminhos do sistema sem expor credenciais."""
        return coletar_diagnostico_sistema(
            repo=self.repo,
            status_sistema=self.obter_status_sistema(),
            library_dir=self.library_dir,
            capas_dir_override=self._capas_dir,
            config_store=self._config_store,
        )

    def encerrar(self) -> None:
        self.parar_scheduler()
        if self._managed_qbittorrent is not None:
            try:
                cfg = self._config_store.carregar()
                if cfg.qb_modo == "gerenciado" and cfg.qb_encerrar_ao_sair:
                    encerrar_fn = getattr(self.downloader, "encerrar_aplicacao", None)
                    if callable(encerrar_fn):
                        self._managed_qbittorrent.encerrar_se_gerenciado(lambda: bool(encerrar_fn()))
            except Exception:
                pass
        try:
            self.metadata.fechar()
        except Exception:
            pass
        try:
            self.synopsis_translator.fechar()
        except Exception:
            pass
        self.repo.encerrar()
