"""Testes de contrato de InterfaceGraficaPort e fabrica plugavel de UI."""
from __future__ import annotations

import pytest

from omnime.contratos_ui import (
    AnimeSeasonCardDTO,
    EpisodeViewDTO,
    InterfaceGraficaPort,
    LibraryMigrationResultDTO,
    SearchProfileDTO,
    SystemStatusDTO,
    TrackedAnimeDTO,
)
from omnime.ui.factory import BACKENDS_UI_SUPORTADOS, criar_interface
from tests.fakes.fake_view import FakeView


def _validar_contrato_view(view: InterfaceGraficaPort) -> None:
    assert isinstance(view, InterfaceGraficaPort)
    executados: list[str] = []
    view.dispatch(lambda: executados.append("dispatch"))
    view.schedule(0, lambda: executados.append("schedule"))
    view.render_season_schedule([
        AnimeSeasonCardDTO(
            anilist_id=10,
            canonical_title="Anime Contrato",
            subtitle_romaji=None,
            studio="Studio",
            weekday_index=0,
            airing_time_local="10:00",
            next_episode_number=1,
            total_episodes=12,
            cover_local_path=None,
        )
    ])
    view.render_watchlist([
        TrackedAnimeDTO(
            anilist_id=10,
            canonical_title="Anime Contrato",
            cover_local_path=None,
            total_episodes=12,
            profile=SearchProfileDTO(),
            episodes=(
                EpisodeViewDTO(
                    episode_id="10:ep01",
                    anilist_id=10,
                    episode_number=1.0,
                    title="Episodio 01",
                    airing_at_local_str="Seg 10:00",
                    status="PRONTO",
                ),
            ),
        )
    ])
    view.update_episode_card(
        EpisodeViewDTO(
            episode_id="10:ep01",
            anilist_id=10,
            episode_number=1.0,
            title="Episodio 01",
            airing_at_local_str="Seg 10:00",
            status="ASSISTIDO",
            is_watched=True,
        )
    )
    view.update_cover_image(10, "")
    view.update_synopsis(10, "Sinopse traduzida.")
    view.apply_shortcuts({"aba_grade": "Ctrl+1"})
    view.update_system_status(SystemStatusDTO(True, True, True, True))
    view.log("[CONTRATO] Teste OK")
    view.update_progress(1, 2, "Testando")
    view.show_library_migration_notice(
        LibraryMigrationResultDTO(
            success=True,
            has_enough_space=True,
            old_library_dir="D:/A",
            new_library_dir="D:/B",
            moved_files_count=0,
            required_bytes=0,
            available_bytes=1024,
            temp_downloads_dir="D:/B/_tmp",
            message="OK",
        )
    )
    view.set_dev_mode(True)
    view.set_dev_mode(False)


def test_fake_view_cumpre_contrato_interface_grafica_port() -> None:
    view = FakeView()
    _validar_contrato_view(view)
    view.run()
    assert view.running is True
    view.close()
    assert view.closed is True


def test_ctk_interface_cumpre_contrato_interface_grafica_port(shared_app_gui) -> None:
    if shared_app_gui is None:
        pytest.skip("Ambiente sem servidor grafico disponivel para CustomTkinter")
    from tests.conftest import resetar_estado_app_gui

    resetar_estado_app_gui(shared_app_gui)
    _validar_contrato_view(shared_app_gui)
    shared_app_gui.update_idletasks()
    resetar_estado_app_gui(shared_app_gui)


def test_fabrica_ui_backends_suportados_e_erros() -> None:
    assert BACKENDS_UI_SUPORTADOS == ("ctk", "pyside6")
    with pytest.raises(ValueError, match="Backend UI desconhecido"):
        criar_interface("desconhecido")


def test_pyside6_interface_cumpre_contrato_interface_grafica_port() -> None:
    from PySide6.QtWidgets import QApplication
    from omnime.ui.pyside6.app import InterfaceGraficaQt

    view = criar_interface("pyside6")
    try:
        assert isinstance(view, InterfaceGraficaQt)
        _validar_contrato_view(view)
        QApplication.processEvents()
    finally:
        view.close()
