"""Servico de sincronizacao de temporada AniList e gerenciamento da Watchlist."""
from __future__ import annotations

import os
from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

from ..domain.enums import EpisodeStatus, RecapPolicy
from ..domain.formatadores import episodio_liberado_para_busca
from ..domain.models import SearchProfile, SeasonCatalogEntry, TrackedEpisode, TrackedMedia
from ..ports.downloader_port import DownloaderPort
from ..ports.metadata_port import MetadataPort
from ..ports.repository_port import RepositoryPort
from ..ports.season_cache_port import SeasonCachePort
from .caminhos_pipeline import listar_raizes_temp_downloads, sanitizar_nome_pasta
from .gerenciador_on_demand import GerenciadorOnDemand
from .limpeza_downloads import limpar_pastas_vazias_temp, remover_torrent_e_temp_se_exclusivo


class _SeasonCacheEmMemoria:
    """Fallback em memoria sem I/O quando nenhum SeasonCachePort persistente e injetado."""

    def __init__(self) -> None:
        self._itens: dict[int, SeasonCatalogEntry] = {}
        self._temporadas: dict[tuple[str, int], list[SeasonCatalogEntry]] = {}
        self._ultima_temporada: list[SeasonCatalogEntry] = []

    def definir_capas_dir(self, capas_dir: str) -> None:
        _ = capas_dir

    def obter(self, anilist_id: int) -> SeasonCatalogEntry | None:
        return self._itens.get(anilist_id)

    def registrar(self, itens: Sequence[SeasonCatalogEntry | Mapping[str, Any]]) -> None:
        for item in itens:
            if isinstance(item, SeasonCatalogEntry):
                self._itens[item.anilist_id] = item
            elif isinstance(item, Mapping) and "anilist_id" in item:
                entry = SeasonCatalogEntry.from_dict(item)
                self._itens[entry.anilist_id] = entry

    def salvar(
        self,
        itens: Sequence[SeasonCatalogEntry],
        season: str | None = None,
        year: int | None = None,
    ) -> None:
        lista = list(itens)
        self.registrar(lista)
        self._ultima_temporada = lista
        if season and year is not None:
            self._temporadas[(season.strip().upper(), int(year))] = lista

    def carregar(
        self,
        ids_seguidos: set[int],
        season: str | None = None,
        year: int | None = None,
    ) -> list[SeasonCatalogEntry]:
        if season and year is not None:
            base = self._temporadas.get((season.strip().upper(), int(year)), [])
        else:
            base = self._ultima_temporada
        return [item.com_tracked(item.anilist_id in ids_seguidos) for item in base]

    def limpar_disco(self) -> dict[str, int]:
        self._itens.clear()
        self._temporadas.clear()
        self._ultima_temporada.clear()
        return {"capas_removidas": 0, "cache_temporada_removido": 0}


class CatalogoWatchlistService:
    """Gerencia grade da temporada, obras acompanhadas e episodios do calendario."""

    def __init__(
        self,
        repo: RepositoryPort,
        metadata: MetadataPort,
        season_cache: SeasonCachePort | None = None,
        downloader: DownloaderPort | None = None,
        library_dir: str = "",
        temp_downloads_dir: str | None = None,
    ) -> None:
        self._repo = repo
        self._metadata = metadata
        self._downloader = downloader
        self._library_dir = library_dir
        self._temp_downloads_dir = temp_downloads_dir
        self._season_cache: SeasonCachePort = season_cache or _SeasonCacheEmMemoria()

    def definir_downloader(self, downloader: DownloaderPort | None) -> None:
        """Atualiza a referencia do cliente de downloads."""
        self._downloader = downloader

    def definir_library_dir(self, novo_dir: str) -> None:
        """Atualiza o diretorio da biblioteca."""
        self._library_dir = novo_dir

    def definir_temp_downloads_dir(self, novo_dir: str | None) -> None:
        """Atualiza o diretorio customizado de downloads temporarios."""
        self._temp_downloads_dir = novo_dir

    def definir_capas_dir(self, capas_dir: str) -> None:
        """Atualiza o diretorio de cache de capas e temporada em disco."""
        self._season_cache.definir_capas_dir(capas_dir)

    def carregar_temporada_cache(self) -> list[SeasonCatalogEntry]:
        """Carrega rapidamente a ultima grade salva em disco com flags de watchlist atualizadas."""
        seguidos = {o.anilist_id for o in self._repo.listar_obras()}
        return self._season_cache.carregar(seguidos)

    def registrar_itens_cache(self, itens: Sequence[SeasonCatalogEntry | Mapping[str, Any]]) -> None:
        """Registra itens de anime no cache em memoria de temporada."""
        self._season_cache.registrar(itens)

    def _atualizar_metadados_obra_se_necessario(
        self, aid: int, obra_atual: TrackedMedia, info: SeasonCatalogEntry | Mapping[str, Any]
    ) -> None:
        if isinstance(info, SeasonCatalogEntry):
            novo_total = info.episodes
            english_title = info.english_title
            studio = info.studio
            cover_url = info.cover_url
            cover_local_path = info.cover_local_path
        else:
            novo_total = info.get("episodes")
            english_title = info.get("english_title")
            studio = info.get("studio")
            cover_url = info.get("cover_url")
            cover_local_path = info.get("cover_local_path")

        if novo_total is not None and novo_total != obra_atual.total_episodes:
            self._repo.salvar_obra(
                anilist_id=aid,
                canonical_title=obra_atual.canonical_title,
                profile=obra_atual.profile,
                title_romaji=obra_atual.title_romaji,
                title_english=obra_atual.title_english or english_title,
                title_native=obra_atual.title_native,
                total_episodes=int(novo_total),
                studio=obra_atual.studio or studio,
                cover_url=obra_atual.cover_url or cover_url,
                cover_local_path=obra_atual.cover_local_path or cover_local_path,
            )

    def _reconciliar_obras_fora_da_temporada(
        self, seguidos: dict[int, TrackedMedia], ids_sincronizados: set[int]
    ) -> None:
        obter_cal = getattr(self._metadata, "obter_calendario_obra", None)
        if not callable(obter_cal):
            return
        estados_pendentes = {
            EpisodeStatus.AGUARDANDO_EXIBICAO,
            EpisodeStatus.NA_JANELA_DE_BUSCA,
            EpisodeStatus.ATRASADO_OU_ERRO,
        }
        for aid, obra_atual in seguidos.items():
            if aid in ids_sincronizados:
                continue
            eps_obra = self._repo.listar_episodios(anilist_id=aid)
            precisa_reconciliar = any(
                e.status in estados_pendentes and not e.processed_file_path and not e.torrent_hash
                for e in eps_obra
            )
            if not precisa_reconciliar:
                continue
            cal = obter_cal(aid)
            if isinstance(cal, dict) and isinstance(cal.get("airing_schedule"), list) and cal["airing_schedule"]:
                self._atualizar_metadados_obra_se_necessario(aid, obra_atual, cal)
                self._sincronizar_episodios_calendario(aid, cal["airing_schedule"], obra_atual.profile)

    def sincronizar_temporada(
        self,
        season: str | None = None,
        year: int | None = None,
        usar_cache_se_disponivel: bool = False,
    ) -> list[SeasonCatalogEntry]:
        """Consulta a grade da temporada no provedor (ou cache se permitido) e atualiza obras seguidas."""
        seguidos = {o.anilist_id: o for o in self._repo.listar_obras()}
        if usar_cache_se_disponivel and season and year is not None:
            em_cache = self._season_cache.carregar(set(seguidos), season=season, year=year)
            if em_cache:
                return em_cache

        itens = self._metadata.buscar_temporada(season=season, year=year)
        resultado: list[SeasonCatalogEntry] = []
        ids_sincronizados: set[int] = set()
        for raw_item in itens:
            entry = raw_item if isinstance(raw_item, SeasonCatalogEntry) else SeasonCatalogEntry.from_dict(raw_item)
            aid = entry.anilist_id
            ids_sincronizados.add(aid)
            entry_flag = entry.com_tracked(aid in seguidos)
            self._season_cache.registrar((entry_flag,))
            resultado.append(entry_flag)
            if aid in seguidos:
                obra_atual = seguidos[aid]
                self._atualizar_metadados_obra_se_necessario(aid, obra_atual, entry_flag)
                self._sincronizar_episodios_calendario(
                    aid, entry_flag.airing_schedule, obra_atual.profile
                )
        self._reconciliar_obras_fora_da_temporada(seguidos, ids_sincronizados)
        if resultado:
            self._season_cache.salvar(resultado, season=season, year=year)
        return resultado

    def adicionar_a_watchlist(
        self,
        anilist_id: int,
        profile: SearchProfile,
        dados_obra: SeasonCatalogEntry | Mapping[str, Any] | None = None,
    ) -> None:
        """Registra um anime acompanhado e seus episodios iniciais no SQLite."""
        info: SeasonCatalogEntry | None
        if isinstance(dados_obra, SeasonCatalogEntry):
            info = dados_obra
        elif isinstance(dados_obra, Mapping):
            info = SeasonCatalogEntry.from_dict(dados_obra, default_id=anilist_id)
        else:
            info = self._season_cache.obter(anilist_id)

        if info is None:
            ident = self._metadata.obter_detalhes_obra(anilist_id)
            cal_dados: dict[str, Any] = {}
            obter_cal = getattr(self._metadata, "obter_calendario_obra", None)
            if callable(obter_cal):
                cal = obter_cal(anilist_id)
                if isinstance(cal, dict):
                    cal_dados = cal
            info = SeasonCatalogEntry(
                anilist_id=anilist_id,
                canonical_title=ident.canonical_title if ident else f"AniList {anilist_id}",
                aliases=ident.aliases if ident else (),
                episodes=cal_dados.get("episodes"),
                status=cal_dados.get("status"),
                next_episode_number=cal_dados.get("next_episode_number"),
                next_airing_at_utc=cal_dados.get("next_airing_at_utc"),
                airing_schedule=tuple(cal_dados.get("airing_schedule") or ()),
            )

        obra_antiga = self._repo.obter_obra(anilist_id)
        ini_ant = obra_antiga.profile.start_from_episode if obra_antiga is not None else 1
        canonical = info.canonical_title or f"AniList {anilist_id}"
        self._repo.salvar_obra(
            anilist_id=anilist_id, canonical_title=canonical, profile=profile,
            title_romaji=canonical, title_english=info.english_title,
            total_episodes=info.episodes, studio=info.studio,
            cover_url=info.cover_url, cover_local_path=info.cover_local_path,
        )
        if info.aliases:
            self._repo.adicionar_aliases(anilist_id, info.aliases)

        schedule = info.airing_schedule
        eh_on_demand = GerenciadorOnDemand.eh_modo_on_demand(profile)
        eh_faixa = str(profile.modo_download).upper() == "FAIXA"
        if schedule and not eh_on_demand and not eh_faixa:
            self._sincronizar_episodios_calendario(anilist_id, schedule, profile)
        else:
            GerenciadorOnDemand.inicializar_episodios_obra(
                anilist_id,
                info.episodes,
                profile,
                self._repo,
                airing_schedule=schedule,
                media_status=info.status,
                next_episode_number=info.next_episode_number,
                next_airing_at_utc=info.next_airing_at_utc,
            )
        self._marcar_anteriores_como_assistidos(anilist_id, profile.start_from_episode, inicio_anterior=ini_ant)

    def _marcar_anteriores_como_assistidos(
        self, anilist_id: int, start_from_episode: int, inicio_anterior: int = 1
    ) -> None:
        agora_utc = datetime.now(UTC)
        estados_pendentes = {
            EpisodeStatus.AGUARDANDO_EXIBICAO, EpisodeStatus.NA_JANELA_DE_BUSCA, EpisodeStatus.ATRASADO_OU_ERRO,
        }
        for ep in self._repo.listar_episodios(anilist_id=anilist_id):
            if ep.episode_number < start_from_episode and ep.status in estados_pendentes:
                self._repo.salvar_episodio(
                    replace(ep, status=EpisodeStatus.ASSISTIDO, is_watched=True, error_message=None)
                )
            elif (
                start_from_episode < inicio_anterior
                and start_from_episode <= ep.episode_number < inicio_anterior
                and ep.status == EpisodeStatus.ASSISTIDO
                and ep.processed_file_path is None
                and ep.playback_position_ms <= 0
            ):
                novo_st = (
                    EpisodeStatus.NA_JANELA_DE_BUSCA
                    if episodio_liberado_para_busca(ep.airing_at_utc, agora_utc)
                    else EpisodeStatus.AGUARDANDO_EXIBICAO
                )
                self._repo.salvar_episodio(replace(ep, status=novo_st, is_watched=False, error_message=None))

    @staticmethod
    def _extrair_nodo_calendario(
        node: Mapping[str, Any], recap_policy: RecapPolicy
    ) -> tuple[float, datetime] | None:
        num, ts = node.get("episode"), node.get("airingAt")
        if num is None or ts is None:
            return None
        ep_num = float(num)
        if (ep_num % 1.0) == 0.5 and recap_policy == RecapPolicy.IGNORAR:
            return None
        return ep_num, datetime.fromtimestamp(float(ts), tz=UTC)

    @staticmethod
    def _episodio_fora_da_faixa(ep_num: float, profile: SearchProfile) -> bool:
        ini = max(1, int(profile.faixa_inicio or 1))
        fim = int(profile.faixa_fim) if profile.faixa_fim else None
        return ep_num < ini or (fim is not None and ep_num > fim)

    def _reconciliar_episodio_existente(
        self,
        existente: TrackedEpisode,
        iso_airing: str,
        liberado: bool,
    ) -> None:
        estados_reversao = {
            EpisodeStatus.AGUARDANDO_EXIBICAO,
            EpisodeStatus.NA_JANELA_DE_BUSCA,
            EpisodeStatus.ATRASADO_OU_ERRO,
        }
        sem_midia = not (
            existente.torrent_hash
            or existente.raw_file_path
            or existente.processed_file_path
            or existente.is_watched
        )
        if not liberado and sem_midia and existente.status in estados_reversao:
            precisa_reverter = (
                existente.airing_at_utc != iso_airing
                or existente.status != EpisodeStatus.AGUARDANDO_EXIBICAO
                or existente.retry_count != 0
                or existente.error_message is not None
            )
            if precisa_reverter:
                self._repo.salvar_episodio(
                    replace(
                        existente,
                        airing_at_utc=iso_airing,
                        status=EpisodeStatus.AGUARDANDO_EXIBICAO,
                        retry_count=0,
                        error_message=None,
                    )
                )
        elif existente.status == EpisodeStatus.AGUARDANDO_EXIBICAO and existente.airing_at_utc != iso_airing:
            self._repo.salvar_episodio(replace(existente, airing_at_utc=iso_airing))

    def _sincronizar_episodios_calendario(
        self,
        anilist_id: int,
        schedule_nodes: Sequence[Mapping[str, Any]],
        profile: SearchProfile,
        agora_utc: datetime | None = None,
    ) -> None:
        ref = agora_utc or datetime.now(UTC)
        eh_on_demand = GerenciadorOnDemand.eh_modo_on_demand(profile)
        eh_faixa = str(profile.modo_download).upper() == "FAIXA"
        janela = max(1, int(profile.on_demand_janela or 3))
        ativos_atuais = (
            GerenciadorOnDemand.contar_ativos(self._repo.listar_episodios(anilist_id=anilist_id))
            if eh_on_demand
            else 0
        )
        for node in schedule_nodes:
            extraido = self._extrair_nodo_calendario(node, profile.recap_policy)
            if extraido is None:
                continue
            ep_num, dt_airing = extraido
            ep_id = TrackedEpisode.gerar_id(anilist_id, ep_num)
            iso_airing = dt_airing.isoformat()
            liberado = episodio_liberado_para_busca(dt_airing, ref)
            existente = self._repo.obter_episodio(ep_id)
            if existente is not None:
                self._reconciliar_episodio_existente(existente, iso_airing, liberado)
                continue
            if eh_faixa and self._episodio_fora_da_faixa(ep_num, profile):
                continue

            ja_assistido = ep_num < profile.start_from_episode
            if eh_on_demand and not ja_assistido and liberado:
                if ativos_atuais >= janela:
                    continue
                ativos_atuais += 1

            st = (
                EpisodeStatus.ASSISTIDO
                if ja_assistido
                else (EpisodeStatus.NA_JANELA_DE_BUSCA if liberado else EpisodeStatus.AGUARDANDO_EXIBICAO)
            )
            self._repo.salvar_episodio(
                TrackedEpisode(
                    episode_id=ep_id,
                    anilist_id=anilist_id,
                    episode_number=ep_num,
                    airing_at_utc=iso_airing,
                    status=st,
                    is_watched=ja_assistido,
                )
            )

    def atualizar_perfil_busca(self, anilist_id: int, profile: SearchProfile) -> bool:
        """Atualiza o perfil de qualidade e aliases de um anime acompanhado."""
        obra = self._repo.obter_obra(anilist_id)
        if obra is None:
            return False
        inicio_anterior = obra.profile.start_from_episode
        self._repo.salvar_obra(
            anilist_id=anilist_id, canonical_title=obra.canonical_title, profile=profile,
            title_romaji=obra.title_romaji, title_english=obra.title_english,
            title_native=obra.title_native, total_episodes=obra.total_episodes,
            studio=obra.studio, cover_url=obra.cover_url,
            cover_local_path=obra.cover_local_path,
        )
        self._marcar_anteriores_como_assistidos(
            anilist_id, profile.start_from_episode, inicio_anterior=inicio_anterior
        )
        return True

    def remover_da_watchlist(self, anilist_id: int, remover_torrents_temp: bool = True) -> bool:
        """Remove a obra do banco e limpa torrents/_temp_downloads exclusivos preservando a Biblioteca."""
        obra = self._repo.obter_obra(anilist_id)
        if remover_torrents_temp and self._library_dir:
            hashes_removidos: set[str] = set()
            raws_processados: set[str] = set()
            for ep in self._repo.listar_episodios(anilist_id=anilist_id):
                th_norm = (ep.torrent_hash or "").strip().lower()
                raw_norm = os.path.normcase(os.path.abspath(ep.raw_file_path)) if ep.raw_file_path else ""
                th_para_limpar = ep.torrent_hash if (th_norm and th_norm not in hashes_removidos) else None
                raw_para_limpar = ep.raw_file_path if (raw_norm and raw_norm not in raws_processados) else None
                if not th_para_limpar and not raw_para_limpar:
                    continue
                limpou, bloqueado = remover_torrent_e_temp_se_exclusivo(
                    self._repo,
                    self._downloader,
                    th_para_limpar or ep.torrent_hash,
                    raw_para_limpar,
                    self._library_dir,
                    self._temp_downloads_dir,
                    ignorar_anilist_id=anilist_id,
                    downloader_ja_acionado=th_norm in hashes_removidos,
                )
                if not bloqueado and limpou:
                    if th_norm:
                        hashes_removidos.add(th_norm)
                    if raw_norm:
                        raws_processados.add(raw_norm)
            if obra is not None:
                raizes_temp = listar_raizes_temp_downloads(self._library_dir, self._temp_downloads_dir)
                pasta_sanitizada = sanitizar_nome_pasta(obra.canonical_title)
                for raiz in raizes_temp:
                    limpar_pastas_vazias_temp(os.path.join(raiz, pasta_sanitizada), raizes_temp)
        return self._repo.remover_obra(anilist_id)

    def limpar_cache_disco(self) -> dict[str, int]:
        """Remove temporada_cache.json e arquivos de capa em disco sem recursao."""
        return self._season_cache.limpar_disco()
