"""Testes unitarios para busca global por texto no AniList e modal de busca."""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from omnime.adapters.anilist_adapter import AniListAdapter
from omnime.controlador_catalogo import ControladorCatalogo
from omnime.domain.models import SeasonCatalogEntry
from omnime.presentation.contracts import AnimeSeasonCardDTO


@pytest.fixture
def anilist_adapter(tmp_path):
    capas_dir = tmp_path / "capas"
    capas_dir.mkdir()
    return AniListAdapter(capas_dir=str(capas_dir))


def test_anilist_busca_por_texto_vazio(anilist_adapter):
    assert anilist_adapter.buscar_animes_por_texto("") == []
    assert anilist_adapter.buscar_animes_por_texto("   ") == []


def test_anilist_busca_por_texto_sucesso(anilist_adapter):
    payload_mock = {
        "Page": {
            "pageInfo": {"hasNextPage": False},
            "media": [
                {
                    "id": 21,
                    "idMal": 21,
                    "title": {
                        "romaji": "ONE PIECE",
                        "english": "ONE PIECE",
                        "native": "ONE PIECE",
                    },
                    "episodes": 1100,
                    "studios": {"nodes": [{"name": "Toei Animation"}]},
                    "coverImage": {"large": "https://example.com/onepiece.jpg"},
                    "description": "Luffy sets sail to become King of the Pirates.",
                    "nextAiringEpisode": {"airingAt": 1700000000, "episode": 1101},
                }
            ],
        }
    }

    with patch.object(anilist_adapter, "_executar_graphql", return_value=payload_mock) as mock_gql:
        resultados = anilist_adapter.buscar_animes_por_texto("One Piece", page=1)

        mock_gql.assert_called_once()
        query_usada, variaveis = mock_gql.call_args[0]
        assert variaveis == {"search": "One Piece", "page": 1}
        assert len(resultados) == 1
        assert resultados[0].anilist_id == 21
        assert resultados[0].canonical_title == "ONE PIECE"
        assert resultados[0].episodes == 1100
        assert resultados[0].studio == "Toei Animation"


def test_controlador_catalogo_busca_global():
    orquestrador = MagicMock()
    orquestrador.buscar_animes_por_texto.return_value = [
        SeasonCatalogEntry(
            anilist_id=21,
            canonical_title="ONE PIECE",
            subtitle_romaji="ONE PIECE",
            studio="Toei",
            weekday_index=6,
            airing_time_local="09:30",
            next_episode_number=1101,
            episodes=1100,
            cover_local_path="E:/capas/21.jpg",
            is_tracked=False,
            synopsis_short="Sinopse",
        )
    ]

    tarefas_executadas = []

    def fake_executar(func, desc):
        func()
        tarefas_executadas.append(desc)

    view_mock = MagicMock()
    view_mock.dispatch.side_effect = lambda fn: fn()

    controlador = ControladorCatalogo(
        orquestrador=orquestrador,
        view=view_mock,
        pool_capas=MagicMock(),
        executar_tarefa=fake_executar,
        renderizar_watchlist_ui=MagicMock(),
        log_ui=MagicMock(),
        refresh_system_status=MagicMock(),
    )

    resultados_recebidos = []
    controlador.buscar_animes_por_texto("One Piece", ao_concluir=lambda cards: resultados_recebidos.extend(cards))

    assert len(tarefas_executadas) == 1
    assert "buscar animes One Piece" in tarefas_executadas[0]
    assert len(resultados_recebidos) == 1
    assert isinstance(resultados_recebidos[0], AnimeSeasonCardDTO)
    assert resultados_recebidos[0].anilist_id == 21
    assert resultados_recebidos[0].canonical_title == "ONE PIECE"
    assert resultados_recebidos[0].total_episodes == 1100
