"""Despachante de eventos tipados do nucleo para atualizacao reativa da View."""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .domain.enums import EpisodeStatus
from .domain.models import TrackedEpisode
from .events import (
    AppEvent,
    CicloConcluido,
    EpisodioAtualizado,
    LogEmitido,
    WatchlistAlterada,
    para_evento_tipado,
)
from .logger import app_logger
from .orquestrador import OrquestradorOmnime
from .presentation.contracts import InterfaceGraficaPort
from .presentation.cycle_status_formatter import formatar_status_ciclo_ui
from .presentation.mappers import converter_episodio_para_dto, montar_watchlist_dtos


class DespachanteEventosUI:
    """Converte eventos AppEvent do OrquestradorOmnime em comandos thread-safe na View."""

    def __init__(
        self,
        orquestrador: OrquestradorOmnime,
        view: InterfaceGraficaPort,
        log_ui: Callable[[str], None],
        esta_encerrando: Callable[[], bool],
    ) -> None:
        self._orquestrador = orquestrador
        self._view = view
        self._log_ui = log_ui
        self._esta_encerrando = esta_encerrando

    def renderizar_watchlist_ui(self) -> None:
        """Constroi e entrega o snapshot atualizado da Watchlist com progresso e uso de disco."""
        obras, eps = self._orquestrador.obter_watchlist_dados()
        eps_baixando = [
            ep
            for lista in eps.values()
            for ep in lista
            if ep.torrent_hash and ep.status == EpisodeStatus.BAIXANDO
        ]
        progs = self._orquestrador.obter_progressos_download(eps_baixando) if eps_baixando else {}
        espaco = self._orquestrador.calcular_espaco_watchlist(eps)
        self._view.render_watchlist(
            montar_watchlist_dtos(
                obras,
                eps,
                progresso_por_episodio=progs,
                bytes_por_obra=espaco.bytes_por_obra,
                bytes_assistidos_por_obra=espaco.bytes_assistidos_por_obra,
                bytes_por_episodio=espaco.bytes_por_episodio,
            )
        )

    def _calcular_espaco_episodio(
        self, ep: TrackedEpisode
    ) -> tuple[int, int | None, int | None]:
        try:
            _, eps_map = self._orquestrador.obter_watchlist_dados()
            eps_obra = list(eps_map.get(ep.anilist_id) or ())
            if not any(item.episode_id == ep.episode_id for item in eps_obra):
                eps_obra.append(ep)
            else:
                eps_obra = [ep if item.episode_id == ep.episode_id else item for item in eps_obra]
            espaco = self._orquestrador.calcular_espaco_watchlist({ep.anilist_id: eps_obra})
            return (
                espaco.bytes_por_episodio.get(ep.episode_id, 0),
                espaco.bytes_por_obra.get(ep.anilist_id),
                espaco.bytes_assistidos_por_obra.get(ep.anilist_id),
            )
        except Exception:
            return 0, None, None

    def ao_receber_evento_tipado(self, evento: AppEvent) -> None:
        """Trata eventos AppEvent emitidos pelo nucleo enquanto o aplicativo nao esta encerrando."""
        if self._esta_encerrando():
            return
        if isinstance(evento, LogEmitido):
            self._log_ui(f"[CORE] {evento.mensagem}")
        elif isinstance(evento, WatchlistAlterada):
            self.renderizar_watchlist_ui()
        elif isinstance(evento, EpisodioAtualizado):
            ep = evento.episodio
            prog = self._orquestrador.obter_progresso_download(ep)
            em_batch = self._orquestrador.episodio_esta_em_batch(ep)
            file_bytes, anime_bytes, watched_bytes = self._calcular_espaco_episodio(ep)
            self._view.update_episode_card(
                converter_episodio_para_dto(
                    ep,
                    download_progress=prog,
                    em_batch=em_batch,
                    file_size_bytes=file_bytes,
                    anime_disk_usage_bytes=anime_bytes,
                    anime_watched_disk_usage_bytes=watched_bytes,
                )
            )
        elif isinstance(evento, CicloConcluido):
            msg = formatar_status_ciclo_ui(
                int(evento.resumo.get("buscados", 0) or 0),
                int(evento.resumo.get("processados", 0) or 0),
            )
            app_logger.info("[CORE] %s", msg)
            self._view.update_progress(1, 1, msg)

    def ao_receber_evento(self, evento: str, payload: Any) -> None:
        """Compatibilidade para eventos no formato legado (nome, payload)."""
        tipado = para_evento_tipado(evento, payload)
        if tipado is not None:
            self.ao_receber_evento_tipado(tipado)
