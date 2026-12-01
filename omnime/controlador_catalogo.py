"""Subcontrolador responsavel pela grade de animes da temporada, Watchlist e download de capas."""
from __future__ import annotations

import threading
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime
from typing import Any

from .domain.models import SeasonCatalogEntry
from .orquestrador import OrquestradorOmnime
from .presentation.contracts import (
    AnimeSeasonCardDTO,
    AppConfigDTO,
    BatchReconciliationResultDTO,
    InterfaceGraficaPort,
    SearchProfileDTO,
    WatchedCleanupResultDTO,
)
from .presentation.mappers import (
    converter_item_temporada_para_dto,
    converter_perfil_dto_para_dominio,
    mapear_resultado_limpeza_assistidos_para_dto,
    mapear_resultado_reconciliacao_para_dto,
)


class ControladorCatalogo:
    """Gerencia a sincronizacao da grade da temporada, capas, sinopses e Watchlist."""

    def __init__(
        self,
        orquestrador: OrquestradorOmnime,
        view: InterfaceGraficaPort,
        pool_capas: ThreadPoolExecutor,
        executar_tarefa: Callable[[Callable[[], None], str], None],
        renderizar_watchlist_ui: Callable[[], None],
        log_ui: Callable[[str], None],
        refresh_system_status: Callable[[], None],
        assincrono: bool = True,
        esta_encerrando: Callable[[], bool] | None = None,
        pool_sinopses: ThreadPoolExecutor | None = None,
        get_settings: Callable[[], AppConfigDTO] | None = None,
        garantir_qbittorrent_boot: Callable[[], None] | None = None,
        abrir_pasta_obra_cb: Callable[[int], None] | None = None,
        dispatch_ui: Callable[[Callable[[], None]], None] | None = None,
    ) -> None:
        self._orquestrador = orquestrador
        self._view = view
        self._pool_capas = pool_capas
        self._pool_sinopses = pool_sinopses
        self._get_settings = get_settings
        self._garantir_qbittorrent_boot = garantir_qbittorrent_boot
        self._abrir_pasta_obra_cb = abrir_pasta_obra_cb
        self._dispatch_ui = dispatch_ui or self._view.dispatch
        self._executar_tarefa = executar_tarefa
        self._renderizar_watchlist_ui = renderizar_watchlist_ui
        self._log_ui = log_ui
        self._refresh_system_status = refresh_system_status
        self._assincrono = assincrono
        self._esta_encerrando = esta_encerrando or (lambda: False)
        self.season_cards_cache: list[AnimeSeasonCardDTO] = []
        self._cache_lock = threading.Lock()
        self._sync_seq: int = 0
        self._sync_seq_lock = threading.Lock()
        self._capas_em_download: set[int] = set()
        self._capas_lock = threading.Lock()
        self._sinopses_em_traducao: set[int] = set()
        self._sinopses_lock = threading.Lock()

    def _para_card_dto(self, item: SeasonCatalogEntry | Mapping[str, Any]) -> AnimeSeasonCardDTO:
        entry = item if isinstance(item, SeasonCatalogEntry) else SeasonCatalogEntry.from_dict(item)
        synopsis_pt = self._orquestrador.obter_sinopse_traduzida_cache(
            entry.anilist_id, entry.synopsis_short
        )
        return converter_item_temporada_para_dto(entry, synopsis_pt=synopsis_pt)

    def atualizar_flag_card(self, anilist_id: int, **alteracoes: Any) -> list[AnimeSeasonCardDTO]:
        """Atualiza campos de um card no cache em memoria de forma thread-safe."""
        with self._cache_lock:
            self.season_cards_cache = [
                replace(c, **alteracoes) if c.anilist_id == anilist_id else c for c in self.season_cards_cache
            ]
            return list(self.season_cards_cache)

    def agendar_download_capas(
        self,
        itens: Sequence[SeasonCatalogEntry | Mapping[str, Any]],
        dia_prioritario: int | None = None,
    ) -> None:
        """Enfileira o download assincrono de capas priorizando titulos seguidos e do dia, sem duplicar."""
        dia_hoje = datetime.now().weekday() if dia_prioritario is None else dia_prioritario
        normalizados = [
            item if isinstance(item, SeasonCatalogEntry) else SeasonCatalogEntry.from_dict(item)
            for item in itens
        ]
        itens_ordenados = sorted(
            normalizados,
            key=lambda i: (0 if i.is_tracked else 1, 0 if i.weekday_index == dia_hoje else 1),
        )
        for item in itens_ordenados:
            url = item.cover_url
            if item.cover_local_path or not url:
                continue
            aid = item.anilist_id
            with self._capas_lock:
                if aid in self._capas_em_download:
                    continue
                self._capas_em_download.add(aid)

            def _baixar(anime_id: int = aid, cover_url: str = str(url)) -> None:
                try:
                    if self._esta_encerrando():
                        return
                    caminho = self._orquestrador.baixar_capa(anime_id, cover_url)
                    if caminho:
                        self.atualizar_flag_card(anime_id, cover_local_path=caminho)
                        self._view.update_cover_image(anime_id, caminho)
                finally:
                    with self._capas_lock:
                        self._capas_em_download.discard(anime_id)

            if not self._assincrono:
                _baixar()
            elif self._esta_encerrando():
                with self._capas_lock:
                    self._capas_em_download.discard(aid)
            else:
                try:
                    self._pool_capas.submit(_baixar)
                except RuntimeError:
                    with self._capas_lock:
                        self._capas_em_download.discard(aid)

    def _dependencias_prontas_no_boot(self) -> bool:
        try:
            st = self._orquestrador.obter_status_sistema()
        except Exception:
            return False
        return bool(
            st.get("qbittorrent_online")
            and st.get("tradutor_disponivel")
            and st.get("mpchc_disponivel")
            and st.get("mkvtoolnix_disponivel", True)
        )

    def load_initial_data(self) -> None:
        """Verifica dependencias no boot; libera scheduler, grade e watchlist apenas se 4/4 prontos."""
        def _iniciar_fluxo_boot() -> None:
            if self._garantir_qbittorrent_boot is not None:
                self._garantir_qbittorrent_boot()
            self._refresh_system_status()
            if not self._dependencias_prontas_no_boot():
                return
            self._orquestrador.iniciar_scheduler()
            self._renderizar_watchlist_ui()
            cache_itens = self._orquestrador.carregar_temporada_cache()
            if cache_itens:
                cards_cache = [self._para_card_dto(i) for i in cache_itens]
                renderizar_cache = False
                with self._cache_lock:
                    if not self.season_cards_cache:
                        self.season_cards_cache = cards_cache
                        renderizar_cache = True
                if renderizar_cache:
                    self._view.render_season_schedule(cards_cache)
                    self.agendar_download_capas(cache_itens)
            self.sync_season()

        self._executar_tarefa(_iniciar_fluxo_boot, "carga inicial local")

    def sync_season(
        self, season: str | None = None, year: int | None = None, forcar_rede: bool = True
    ) -> None:
        """Consulta a grade da temporada no AniList (ou cache) em background descartando respostas antigas."""
        with self._sync_seq_lock:
            self._sync_seq += 1
            seq_esperada = self._sync_seq

        def _tarefa() -> None:
            with self._sync_seq_lock:
                if seq_esperada != self._sync_seq:
                    return
            self._view.update_progress(0, 1, f"Sincronizando temporada {season or 'atual'} {year or ''}...")
            itens = self._orquestrador.sincronizar_temporada(
                season=season,
                year=year,
                usar_cache_se_disponivel=not forcar_rede,
            )
            with self._sync_seq_lock:
                if seq_esperada != self._sync_seq:
                    return
            cards = [self._para_card_dto(i) for i in itens]
            obsoleta = False
            mudou = False
            with self._cache_lock:
                with self._sync_seq_lock:
                    if seq_esperada != self._sync_seq:
                        obsoleta = True
                if not obsoleta:
                    mudou = cards != self.season_cards_cache
                    if mudou:
                        self.season_cards_cache = cards
            if obsoleta:
                return
            if mudou:
                self._view.render_season_schedule(cards)
            self._renderizar_watchlist_ui()
            self._view.update_progress(1, 1, f"Grade atualizada ({len(cards)} obras)")
            self.agendar_download_capas(itens)

        self._executar_tarefa(_tarefa, "sincronizar temporada")

    def add_to_watchlist(self, anilist_id: int, profile: SearchProfileDTO) -> None:
        """Adiciona um anime a Watchlist com perfil de busca e atualiza grade/lista."""
        def _tarefa() -> None:
            self._orquestrador.adicionar_a_watchlist(anilist_id, converter_perfil_dto_para_dominio(profile))
            self._view.render_season_schedule(self.atualizar_flag_card(anilist_id, is_tracked=True))
            self._log_ui(f"[INFO] Obra {anilist_id} adicionada a Watchlist ({profile.resolution}).")

        self._executar_tarefa(_tarefa, "adicionar a watchlist")

    def update_search_profile(self, anilist_id: int, profile: SearchProfileDTO) -> None:
        """Atualiza o perfil de qualidade/aliases de um anime acompanhado."""
        def _tarefa() -> None:
            if self._orquestrador.atualizar_perfil_busca(anilist_id, converter_perfil_dto_para_dominio(profile)):
                self._renderizar_watchlist_ui()
                self._log_ui(f"[INFO] Perfil da obra {anilist_id} atualizado ({profile.resolution}).")

        self._executar_tarefa(_tarefa, "atualizar perfil de busca")

    def remove_from_watchlist(self, anilist_id: int) -> None:
        """Remove a obra do banco mantendo arquivos ja baixados na biblioteca."""
        def _tarefa() -> None:
            if self._orquestrador.remover_da_watchlist(anilist_id):
                self._view.render_season_schedule(self.atualizar_flag_card(anilist_id, is_tracked=False))
                self._renderizar_watchlist_ui()
                self._log_ui(f"[INFO] Obra {anilist_id} removida da Watchlist.")

        self._executar_tarefa(_tarefa, "remover da watchlist")

    def buscar_animes_por_texto(
        self, query: str, ao_concluir: Callable[[list[AnimeSeasonCardDTO]], None] | None = None
    ) -> None:
        """Busca animes por texto livre no AniList em qualquer epoca (temporada, concluidos, classicos)."""
        def _tarefa() -> None:
            self._log_ui(f"[INFO] Buscando obras no AniList por termo: {query}...")
            itens = self._orquestrador.buscar_animes_por_texto(query)
            cards = [self._para_card_dto(i) for i in itens]
            self.agendar_download_capas(itens)
            if callable(ao_concluir):
                cb = ao_concluir
                self._dispatch_ui(lambda: cb(cards))

        self._executar_tarefa(_tarefa, f"buscar animes {query}")

    def solicitar_traducao_sinopses(
        self, itens: Sequence[tuple[int, str]], forcar: bool = False
    ) -> None:
        """Enfileira traducao sob demanda de sinopses visiveis respeitando configuracao."""
        if not itens:
            return
        if not forcar and self._get_settings is not None:
            if not getattr(self._get_settings(), "auto_translate_synopses", True):
                return

        executor = self._pool_sinopses or self._pool_capas
        for aid_raw, texto_orig in itens:
            aid = int(aid_raw)
            texto = (texto_orig or "").strip()
            if texto:
                self._enfileirar_traducao_sinopse(aid, texto, executor)

    def _enfileirar_traducao_sinopse(
        self, aid: int, texto: str, executor: ThreadPoolExecutor
    ) -> None:
        with self._sinopses_lock:
            if aid in self._sinopses_em_traducao:
                return
            self._sinopses_em_traducao.add(aid)

        if not self._assincrono:
            self._executar_traducao_sinopse(aid, texto)
            return
        if self._esta_encerrando():
            self._liberar_traducao_sinopse(aid)
            return
        try:
            executor.submit(self._executar_traducao_sinopse, aid, texto)
        except RuntimeError:
            self._liberar_traducao_sinopse(aid)

    def _executar_traducao_sinopse(self, anime_id: int, original: str) -> None:
        try:
            if self._esta_encerrando():
                return
            traduzida = self._orquestrador.traduzir_sinopse(anime_id, original)
            if traduzida:
                self.atualizar_flag_card(anime_id, synopsis_pt=traduzida)
                self._view.update_synopsis(anime_id, traduzida)
        finally:
            self._liberar_traducao_sinopse(anime_id)

    def _liberar_traducao_sinopse(self, anime_id: int) -> None:
        with self._sinopses_lock:
            self._sinopses_em_traducao.discard(anime_id)

    def limpar_assistidos_obra(
        self,
        anilist_id: int,
        ao_concluir: Callable[[WatchedCleanupResultDTO], None] | None = None,
    ) -> None:
        """Remove videos assistidos da obra em background e atualiza a Watchlist."""
        def _tarefa() -> None:
            self._log_ui(f"[INFO] Limpando episodios assistidos da obra {anilist_id}...")
            res = self._orquestrador.limpar_assistidos_obra(anilist_id)
            dto = mapear_resultado_limpeza_assistidos_para_dto(res)
            self._renderizar_watchlist_ui()
            if callable(ao_concluir):
                cb = ao_concluir
                self._dispatch_ui(lambda: cb(dto))

        self._executar_tarefa(_tarefa, f"limpar assistidos {anilist_id}")

    def reconciliar_batch_obra(
        self,
        anilist_id: int,
        ao_concluir: Callable[[BatchReconciliationResultDTO], None] | None = None,
    ) -> None:
        """Reconcilia arquivos de Batch locais ja baixados para a obra sem tocar em seeding."""
        def _tarefa() -> None:
            self._log_ui(f"[INFO] Reconciliando pacote Batch local para obra {anilist_id}...")
            res = self._orquestrador.reconciliar_batch_local(anilist_id)
            dto = mapear_resultado_reconciliacao_para_dto(res)
            self._renderizar_watchlist_ui()
            if callable(ao_concluir):
                cb = ao_concluir
                self._dispatch_ui(lambda: cb(dto))

        self._executar_tarefa(_tarefa, f"reconciliar batch {anilist_id}")

    def abrir_pasta_obra(self, anilist_id: int) -> None:
        """Abre a pasta da obra dentro da Biblioteca delegando ao handler configurado."""
        if callable(self._abrir_pasta_obra_cb):
            self._abrir_pasta_obra_cb(anilist_id)
