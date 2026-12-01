"""Duble em memoria de InterfaceGraficaPort para testes sem GUI."""
from __future__ import annotations

import threading
from collections.abc import Callable, Mapping
from typing import Any

from omnime.presentation.contracts import (
    AnimeSeasonCardDTO,
    ControladorViewPort,
    EpisodeViewDTO,
    LibraryMigrationResultDTO,
    SystemStatusDTO,
    TrackedAnimeDTO,
    UpdateInfoDTO,
)


class FakeView:
    """View falsa sincrona para validar ControladorApp e MockControladorApp sem Tk."""

    def __init__(self) -> None:
        self.controller: ControladorViewPort | None = None
        self.season_cards: list[AnimeSeasonCardDTO] = []
        self.watchlist: list[TrackedAnimeDTO] = []
        self.episode_updates: list[EpisodeViewDTO] = []
        self.covers: dict[int, str] = {}
        self.synopses: dict[int, str] = {}
        self.shortcuts: dict[str, str] = {}
        self.statuses: list[SystemStatusDTO] = []
        self.logs: list[str] = []
        self.progress: list[tuple[int, int, str | None]] = []
        self.migration_notices: list[LibraryMigrationResultDTO] = []
        self.update_notices: list[UpdateInfoDTO] = []
        self.dev_mode: bool = False
        self.destroyed: bool = False
        self.closed: bool = False
        self.running: bool = False
        self.player_missing_prompts: int = 0
        self.evento_ep = threading.Event()

    def set_controller(self, controller: ControladorViewPort) -> None:
        self.controller = controller

    def render_season_schedule(self, cards: list[AnimeSeasonCardDTO]) -> None:
        self.season_cards = list(cards)

    def render_watchlist(self, animes: list[TrackedAnimeDTO]) -> None:
        self.watchlist = list(animes)

    def update_episode_card(self, episode: EpisodeViewDTO) -> None:
        self.episode_updates.append(episode)
        self.evento_ep.set()

    def update_cover_image(self, anilist_id: int, image_path: str) -> None:
        self.covers[anilist_id] = image_path

    def update_synopsis(self, anilist_id: int, synopsis_pt: str) -> None:
        self.synopses[anilist_id] = synopsis_pt

    def apply_shortcuts(self, shortcuts: Mapping[str, str]) -> None:
        self.shortcuts = dict(shortcuts)

    def update_system_status(self, status: SystemStatusDTO) -> None:
        self.statuses.append(status)

    def log(self, msg: str) -> None:
        self.logs.append(msg)

    def update_progress(self, current: int, total: int, status_msg: str | None = None) -> None:
        self.progress.append((current, total, status_msg))

    def show_library_migration_notice(self, result: LibraryMigrationResultDTO) -> None:
        self.migration_notices.append(result)

    def show_update_available(self, info: UpdateInfoDTO) -> None:
        self.update_notices.append(info)

    def set_dev_mode(self, enabled: bool) -> None:
        self.dev_mode = bool(enabled)

    def show_player_missing_prompt(self) -> None:
        self.player_missing_prompts += 1

    def dispatch(self, callback: Callable[[], None]) -> None:
        callback()

    def schedule(self, delay_ms: int, callback: Callable[[], None]) -> Any:
        return callback()

    def run(self) -> None:
        self.running = True

    def close(self) -> None:
        self.destroyed = True
        self.closed = True
