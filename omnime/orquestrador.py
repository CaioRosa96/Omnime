"""Nucleo de orquestracao (OrquestradorOmnime) composto por coordenadores de contexto."""
from __future__ import annotations

import os
import threading
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime
from typing import Any, TypeVar

from .domain.downloader_diagnostics import DiagnosticoConexaoDownloader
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
    LogEmitido,
    WatchlistAlterada,
    adaptar_callback_legado,
    para_evento_tipado,
)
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
    SeasonCachePort,
    SynopsisCachePort,
    SynopsisTranslatorPort,
)
from .services import (
    AgendadorCiclos,
    CatalogoWatchlistService,
    CoordenadorBibliotecaService,
    CoordenadorCicloPipelineService,
    GerenciadorPlayerService,
    GerenciadorQBittorrentService,
    LimpezaOrfaosService,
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

_T = TypeVar("_T")


def _resolver_ou_criar(valor: _T | None, fabrica: Callable[[], _T]) -> _T:
    return valor if valor is not None else fabrica()


class OrquestradorOmnime:
    """Fachada composta por contextos de Catalogo, Pipeline, Biblioteca, Player e qBittorrent."""

    def __init__(
        self,
        repo: RepositoryPort | None = None,
        metadata: MetadataPort | None = None,
        indexer: IndexerPort | None = None,
        downloader: DownloaderPort | None = None,
        post_processor: PostProcessorPort | None = None,
        player: PlayerPort | None = None,
        library_dir: str | None = None,
        on_event_callback: Callable[[str, Any], None] | None = None,
        capas_dir: str | None = None,
        config_store: ConfigStorePort | None = None,
        adapter_factory: AdapterFactoryPort | None = None,
        on_event: Callable[[AppEvent], None] | None = None,
        temp_downloads_dir: str | None = None,
        synopsis_translator: SynopsisTranslatorPort | None = None,
        managed_qbittorrent: ManagedQBittorrentPort | None = None,
        season_cache: SeasonCachePort | None = None,
        synopsis_cache: SynopsisCachePort | None = None,
    ) -> None:
        self._config_store: ConfigStorePort = _resolver_ou_criar(
            config_store, self._criar_config_store_padrao
        )
        self._adapter_factory: AdapterFactoryPort = _resolver_ou_criar(
            adapter_factory, self._criar_fabrica_padrao
        )
        self._inicializar_portas(
            repo=repo,
            metadata=metadata,
            indexer=indexer,
            downloader=downloader,
            post_processor=post_processor,
            player=player,
            library_dir=library_dir,
            capas_dir=capas_dir,
            temp_downloads_dir=temp_downloads_dir,
            synopsis_translator=synopsis_translator,
        )
        self._on_event_tipado: Callable[[AppEvent], None] | None = (
            on_event
            if on_event is not None
            else (adaptar_callback_legado(on_event_callback) if on_event_callback is not None else None)
        )
        self._managed_qbittorrent: ManagedQBittorrentPort | None = managed_qbittorrent
        self._ciclo_lock = threading.Lock()
        self._inicializar_servicos(season_cache=season_cache, synopsis_cache=synopsis_cache)
        self._scheduler = AgendadorCiclos(lambda: self.executar_ciclo_scheduler())

    @staticmethod
    def _criar_config_store_padrao() -> ConfigStorePort:
        from .bootstrap import criar_config_store

        return criar_config_store()

    @staticmethod
    def _criar_fabrica_padrao() -> AdapterFactoryPort:
        from .bootstrap import criar_fabrica_adaptadores

        return criar_fabrica_adaptadores()

    def _inicializar_portas(
        self,
        *,
        repo: RepositoryPort | None,
        metadata: MetadataPort | None,
        indexer: IndexerPort | None,
        downloader: DownloaderPort | None,
        post_processor: PostProcessorPort | None,
        player: PlayerPort | None,
        library_dir: str | None,
        capas_dir: str | None,
        temp_downloads_dir: str | None,
        synopsis_translator: SynopsisTranslatorPort | None,
    ) -> None:
        cfg_cache: list[Any] = []

        def _cfg() -> Any:
            if not cfg_cache:
                cfg_cache.append(self._config_store.carregar())
            return cfg_cache[0]

        def _criar_repo() -> RepositoryPort:
            from .bootstrap import criar_repositorio_padrao

            return criar_repositorio_padrao(_cfg())

        def _criar_meta() -> MetadataPort:
            c = _cfg()
            return self._adapter_factory.criar_metadata(c, self._adapter_factory.criar_cover_cache(c))

        self.repo: RepositoryPort = _resolver_ou_criar(repo, _criar_repo)
        self.metadata: MetadataPort = _resolver_ou_criar(metadata, _criar_meta)
        self.indexer: IndexerPort = _resolver_ou_criar(
            indexer, lambda: self._adapter_factory.criar_indexer(_cfg())
        )
        self.downloader: DownloaderPort = _resolver_ou_criar(
            downloader, lambda: self._adapter_factory.criar_downloader(_cfg())
        )
        self.post_processor: PostProcessorPort = _resolver_ou_criar(
            post_processor, lambda: self._adapter_factory.criar_post_processor(_cfg())
        )
        self.player: PlayerPort = _resolver_ou_criar(
            player, lambda: self._adapter_factory.criar_player(_cfg())
        )
        self.synopsis_translator: SynopsisTranslatorPort = _resolver_ou_criar(
            synopsis_translator, lambda: self._adapter_factory.criar_synopsis_translator(_cfg())
        )
        self.library_dir = (library_dir or "").strip() or _cfg().library_dir
        self._temp_downloads_dir = str(
            temp_downloads_dir if temp_downloads_dir is not None else _cfg().temp_downloads_dir
        ).strip()
        self._capas_dir = capas_dir or _cfg().capas_dir or self._config_store.obter_capas_dir()

    def _inicializar_servicos(
        self,
        *,
        season_cache: SeasonCachePort | None,
        synopsis_cache: SynopsisCachePort | None,
    ) -> None:
        def _criar_season() -> SeasonCachePort:
            from .bootstrap import criar_season_cache

            return criar_season_cache(capas_dir=self._capas_dir)

        def _criar_synopsis() -> SynopsisCachePort:
            from .bootstrap import criar_synopsis_cache

            return criar_synopsis_cache(capas_dir=self._capas_dir)

        self.qbittorrent_mgr = GerenciadorQBittorrentService(
            config_store=self._config_store,
            adapter_factory_provider=lambda: self._adapter_factory,
            downloader_provider=lambda: self.downloader,
            recarregar_adaptadores=self.recarregar_adaptadores_da_config,
            managed_qbittorrent_provider=lambda: self._managed_qbittorrent,
        )
        self.catalogo = CatalogoWatchlistService(
            self.repo,
            self.metadata,
            season_cache=_resolver_ou_criar(season_cache, _criar_season),
            downloader=self.downloader,
            library_dir=self.library_dir,
            temp_downloads_dir=self._temp_downloads_dir,
        )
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
            cache_store=_resolver_ou_criar(synopsis_cache, _criar_synopsis),
        )
        self.storage_stats = StorageStatsService(
            self.repo,
            self.downloader,
            self.library_dir,
            temp_downloads_dir=self._temp_downloads_dir,
        )
        self.limpeza_orfaos = LimpezaOrfaosService(
            self.repo,
            self.downloader,
            self.library_dir,
            temp_downloads_dir=self._temp_downloads_dir,
        )
        self.biblioteca_mgr = CoordenadorBibliotecaService(
            repo=self.repo,
            migrador=self.migrador,
            otimizador=self.otimizador,
            reconciliador_batch=self.reconciliador_batch,
            storage_stats=self.storage_stats,
            player_mgr=self.player_mgr,
            ciclo_lock=self._ciclo_lock,
            emitir_evento=self._emitir_evento,
            library_dir_provider=lambda: self.library_dir,
            temp_downloads_dir_provider=lambda: self._temp_downloads_dir,
            definir_library_dir_cb=self.definir_library_dir,
            definir_temp_downloads_dir_cb=self.definir_temp_downloads_dir,
            limpeza_orfaos=self.limpeza_orfaos,
        )
        self.ciclo_mgr = CoordenadorCicloPipelineService(
            repo=self.repo,
            pipeline=self.pipeline,
            substituicao_pt=self.substituicao_pt,
            player_mgr=self.player_mgr,
            ciclo_lock=self._ciclo_lock,
            emitir_evento=self._emitir_evento,
        )

    @property
    def config_store(self) -> ConfigStorePort:
        """Expoe o provedor de configuracoes associado ao nucleo."""
        return self._config_store

    @property
    def temp_downloads_dir(self) -> str:
        """Retorna a configuracao customizada de pasta temporaria (vazio = irma automatica)."""
        return self._temp_downloads_dir

    @property
    def active_player_episode_id(self) -> str | None:
        """Retorna o ID do episodio atualmente em reproducao no player."""
        return self.player_mgr.active_player_episode_id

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

    def _assegurar_downloader_para_pipeline(self) -> bool:
        return self.qbittorrent_mgr.assegurar_downloader_para_pipeline(
            garantir_pronto=self.garantir_qbittorrent_pronto
        )

    def definir_callback_eventos(self, callback: Callable[[str, Any], None] | None) -> None:
        """Atualiza o callback legado de eventos sem acesso a atributo privado."""
        self._on_event_tipado = adaptar_callback_legado(callback) if callback is not None else None

    def definir_ouvinte_eventos(self, callback: Callable[[AppEvent], None] | None) -> None:
        """Atualiza o ouvinte de eventos tipados AppEvent."""
        self._on_event_tipado = callback

    def definir_capas_dir(self, capas_dir: str) -> None:
        """Atualiza o diretorio de cache de capas e temporada no catalogo e diagnostico."""
        self._capas_dir = capas_dir
        self.catalogo.definir_capas_dir(capas_dir)
        self.tradutor_sinopses.definir_capas_dir(capas_dir)

    def obter_episodio(self, episode_id: str) -> TrackedEpisode | None:
        return self.repo.obter_episodio(episode_id)

    def obter_obra(self, anilist_id: int) -> TrackedMedia | None:
        return self.repo.obter_obra(anilist_id)

    def episodio_esta_em_batch(self, ep: TrackedEpisode) -> bool:
        return self.ciclo_mgr.episodio_esta_em_batch(ep)

    def reconciliar_batch_local(self, anilist_id: int) -> ResultadoReconciliacaoBatch:
        return self.biblioteca_mgr.reconciliar_batch_local(anilist_id)

    def obter_progresso_download(self, ep: TrackedEpisode) -> float:
        return self.ciclo_mgr.obter_progresso_download(ep)

    def obter_progressos_download(self, episodios: Sequence[TrackedEpisode]) -> dict[str, float]:
        return self.ciclo_mgr.obter_progressos_download(episodios)

    def carregar_temporada_cache(self) -> list[SeasonCatalogEntry]:
        return self.catalogo.carregar_temporada_cache()

    def baixar_capa(self, anilist_id: int, cover_url: str | None) -> str | None:
        return self.metadata.baixar_capa(anilist_id, cover_url)

    def possui_arquivos_para_migrar(
        self,
        antigo_dir: str,
        novo_dir: str,
        antigo_temp_dir: str | None = None,
        novo_temp_dir: str | None = None,
    ) -> bool:
        return self.biblioteca_mgr.possui_arquivos_para_migrar(
            antigo_dir, novo_dir, antigo_temp_dir=antigo_temp_dir, novo_temp_dir=novo_temp_dir
        )

    def esta_reproduzindo_episodio(self, episode_id: str) -> bool:
        return self.player_mgr.active_player_episode_id == episode_id

    def recarregar_adaptadores_da_config(self) -> Any:
        """Recria adaptadores concretos a partir do ConfigStorePort mantendo dubles intactos."""
        cfg = self._config_store.carregar()
        dl, pp, pl = self._adapter_factory.recarregar_se_concreto(
            cfg, self.downloader, self.post_processor, self.player
        )
        self.atualizar_adaptadores(downloader=dl, post_processor=pp, player=pl)
        return cfg

    def sincronizar_temporada(
        self,
        season: str | None = None,
        year: int | None = None,
        usar_cache_se_disponivel: bool = False,
    ) -> list[SeasonCatalogEntry]:
        """Consulta a grade da temporada no AniList (ou cache) e atualiza obras seguidas."""
        resultado = self.catalogo.sincronizar_temporada(
            season=season, year=year, usar_cache_se_disponivel=usar_cache_se_disponivel
        )
        self._emitir_evento(LogEmitido(f"Temporada sincronizada ({len(resultado)} obras encontradas)."))
        return resultado

    def obter_sinopse_traduzida_cache(self, anilist_id: int, texto_original: str) -> str | None:
        return self.tradutor_sinopses.obter_traducao_cache(anilist_id, texto_original)

    def traduzir_sinopse(self, anilist_id: int, texto_original: str) -> str | None:
        return self.tradutor_sinopses.traduzir_sinopse(anilist_id, texto_original)

    def calcular_espaco_watchlist(
        self, episodios_por_obra: Mapping[int, Sequence[TrackedEpisode]]
    ) -> SnapshotEspacoWatchlist:
        return self.biblioteca_mgr.calcular_espaco_watchlist(episodios_por_obra)

    def limpar_assistidos_obra(self, anilist_id: int) -> ResultadoLimpezaAssistidos:
        return self.biblioteca_mgr.limpar_assistidos_obra(anilist_id)

    def adicionar_a_watchlist(
        self,
        anilist_id: int,
        profile: SearchProfile,
        dados_obra: SeasonCatalogEntry | Mapping[str, Any] | None = None,
    ) -> None:
        self.catalogo.adicionar_a_watchlist(anilist_id, profile, dados_obra=dados_obra)
        self._emitir_evento(WatchlistAlterada(anilist_id))

    def atualizar_perfil_busca(self, anilist_id: int, profile: SearchProfile) -> bool:
        return self.catalogo.atualizar_perfil_busca(anilist_id, profile)

    def remover_da_watchlist(self, anilist_id: int, remover_torrents_temp: bool = True) -> bool:
        for ep in self.repo.listar_episodios(anilist_id=anilist_id):
            self.player_mgr.encerrar_player_ativo_se_episodio(ep.episode_id)
        return self.catalogo.remover_da_watchlist(anilist_id, remover_torrents_temp=remover_torrents_temp)

    def obter_watchlist_dados(self) -> tuple[list[TrackedMedia], dict[int, list[TrackedEpisode]]]:
        return self.repo.listar_obras(), self.repo.listar_episodios_agrupados()

    def definir_temp_downloads_dir(self, novo_dir: str | None) -> None:
        """Atualiza e cria (se necessario) a pasta temporaria de downloads configurada."""
        self._temp_downloads_dir = str(novo_dir or "").strip()
        if self.library_dir:
            try:
                os.makedirs(
                    obter_pasta_temp_downloads(
                        os.path.abspath(self.library_dir), temp_downloads_dir=self._temp_downloads_dir
                    ),
                    exist_ok=True,
                )
            except OSError:
                pass
        for servico in (
            self.catalogo,
            self.pipeline,
            self.migrador,
            self.player_mgr,
            self.substituicao_pt,
            self.reconciliador_batch,
            self.otimizador,
            self.storage_stats,
            self.limpeza_orfaos,
        ):
            servico.definir_temp_downloads_dir(self._temp_downloads_dir)

    def definir_library_dir(self, novo_dir: str) -> None:
        """Atualiza o diretorio raiz da Biblioteca em todos os subservicos."""
        novo_abs = os.path.abspath(novo_dir)
        self.library_dir = novo_abs
        try:
            os.makedirs(
                obter_pasta_temp_downloads(novo_abs, temp_downloads_dir=self._temp_downloads_dir),
                exist_ok=True,
            )
        except OSError:
            pass
        for servico in (
            self.catalogo,
            self.pipeline,
            self.player_mgr,
            self.substituicao_pt,
            self.reconciliador_batch,
            self.otimizador,
            self.storage_stats,
            self.limpeza_orfaos,
        ):
            servico.definir_library_dir(novo_abs)

    def atualizar_adaptadores(
        self,
        downloader: DownloaderPort | None = None,
        post_processor: PostProcessorPort | None = None,
        player: PlayerPort | None = None,
    ) -> None:
        """Propaga novos adaptadores para todos os servicos dependentes."""
        if downloader is not None:
            self.downloader = downloader
            for servico in (
                self.catalogo,
                self.pipeline,
                self.migrador,
                self.substituicao_pt,
                self.player_mgr,
                self.reconciliador_batch,
                self.storage_stats,
                self.limpeza_orfaos,
            ):
                servico.definir_downloader(downloader)
        if post_processor is not None:
            self.post_processor = post_processor
            self.pipeline.definir_post_processor(post_processor)
            self.reconciliador_batch.definir_post_processor(post_processor)
        if player is not None:
            self.player = player
            self.player_mgr.definir_player(player)

    def migrar_biblioteca(
        self, novo_library_dir: str, novo_temp_downloads_dir: str | None = None
    ) -> ResultadoMigracaoBiblioteca:
        return self.biblioteca_mgr.migrar_biblioteca(
            novo_library_dir, novo_temp_downloads_dir=novo_temp_downloads_dir
        )

    def migrar_temp_downloads_legado(self) -> ResultadoMigracaoBiblioteca:
        return self.biblioteca_mgr.migrar_temp_downloads_legado()

    def otimizar_hardlinks_biblioteca(self) -> ResultadoOtimizacaoBiblioteca:
        return self.biblioteca_mgr.otimizar_hardlinks_biblioteca()

    def executar_ciclo_scheduler(self, agora_utc: datetime | None = None) -> dict[str, int]:
        return self.ciclo_mgr.executar_ciclo_scheduler(agora_utc=agora_utc)

    def iniciar_scheduler(
        self, intervalo_segundos: float = 60.0, atraso_inicial_segundos: float = 5.0
    ) -> None:
        self._scheduler.iniciar(intervalo_segundos, atraso_inicial_segundos)

    def parar_scheduler(self) -> None:
        self._scheduler.parar()

    def alternar_scheduler(self, ativo: bool) -> None:
        self._scheduler.alternar(ativo)

    def buscar_episodio_manual(
        self, episode_id: str, forcar_futuro: bool = False
    ) -> TrackedEpisode | None:
        return self.ciclo_mgr.buscar_episodio_manual(episode_id, forcar_futuro=forcar_futuro)

    def resetar_erro_episodio(self, episode_id: str) -> TrackedEpisode | None:
        return self.ciclo_mgr.resetar_erro_episodio(episode_id)

    def forcar_traducao_episodio(self, episode_id: str) -> TrackedEpisode | None:
        return self.ciclo_mgr.forcar_traducao_episodio(episode_id)

    def buscar_release_pt(self, episode_id: str) -> tuple[ReleaseCandidate | None, str | None]:
        return self.ciclo_mgr.buscar_release_pt(episode_id)

    def iniciar_substituicao_pt(self, episode_id: str, release: ReleaseCandidate) -> TrackedEpisode | None:
        return self.ciclo_mgr.iniciar_substituicao_pt(episode_id, release)

    def cancelar_substituicao_pt(self, episode_id: str) -> TrackedEpisode | None:
        return self.ciclo_mgr.cancelar_substituicao_pt(episode_id)

    def finalizar_substituicao_pt(self, episode_id: str, novo_path: str) -> TrackedEpisode | None:
        return self.ciclo_mgr.finalizar_substituicao_pt(episode_id, novo_path)

    def buscar_animes_por_texto(self, query: str, page: int = 1) -> list[SeasonCatalogEntry]:
        itens = self.metadata.buscar_animes_por_texto(query, page=page)
        self.catalogo.registrar_itens_cache(itens)
        return itens

    def reproduzir_episodio(self, episode_id: str, from_beginning: bool = False) -> bool:
        return self.player_mgr.reproduzir_episodio(episode_id, from_beginning=from_beginning)

    def monitorar_sessao_player_ativa(self) -> TrackedEpisode | None:
        return self.player_mgr.monitorar_sessao_player_ativa()

    def concluir_episodio(self, episode_id: str, excluir_video: bool = False) -> TrackedEpisode | None:
        return self.player_mgr.concluir_episodio(episode_id, excluir_video=excluir_video)

    def alternar_episodio_assistido(self, episode_id: str, watched: bool) -> TrackedEpisode | None:
        return self.player_mgr.alternar_episodio_assistido(episode_id, watched=watched)

    def diagnosticar_qbittorrent(
        self,
        url: str | None = None,
        usuario: str | None = None,
        senha: str | None = None,
        modo: str | None = None,
        exe_path: str | None = None,
    ) -> DiagnosticoConexaoDownloader:
        return self.qbittorrent_mgr.diagnosticar_qbittorrent(
            url=url, usuario=usuario, senha=senha, modo=modo, exe_path=exe_path
        )

    def garantir_qbittorrent_pronto(
        self,
        forcar_inicio: bool = False,
        caminho_env: str | None = None,
    ) -> DiagnosticoConexaoDownloader:
        return self.qbittorrent_mgr.garantir_qbittorrent_pronto(
            forcar_inicio=forcar_inicio, caminho_env=caminho_env
        )

    def obter_status_sistema(self) -> dict[str, Any]:
        cfg = self._config_store.carregar()
        diag_qb = self.diagnosticar_qbittorrent()
        fn_mkv = getattr(self.post_processor, "mkvtoolnix_disponivel", None)
        mkv_ok = bool(fn_mkv()) if callable(fn_mkv) else bool(self.post_processor.esta_disponivel())
        return {
            "qbittorrent_online": bool(diag_qb.ok),
            "qbittorrent_status_codigo": diag_qb.codigo.value,
            "qbittorrent_status_detalhe": diag_qb.mensagem,
            "qbittorrent_modo": cfg.qb_modo,
            "tradutor_disponivel": self.post_processor.esta_disponivel(),
            "mkvtoolnix_disponivel": mkv_ok,
            "mpchc_disponivel": self.player.esta_disponivel(),
            "scheduler_ativo": self._scheduler.ativo,
            "active_player_episode_id": self.player_mgr.active_player_episode_id,
        }

    def testar_conexao_qbittorrent(
        self, url: str, usuario: str, senha: str
    ) -> tuple[bool, str]:
        return self.qbittorrent_mgr.testar_conexao_qbittorrent(url, usuario, senha)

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
        """Encerra scheduler, qBittorrent gerenciado, sessoes HTTP e banco SQLite."""
        self.parar_scheduler()
        self.qbittorrent_mgr.encerrar_se_gerenciado()
        for recurso in (self.metadata, self.synopsis_translator):
            try:
                recurso.fechar()
            except Exception:
                pass
        self.repo.encerrar()
