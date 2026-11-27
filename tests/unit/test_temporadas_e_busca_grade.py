"""Testes unitarios de amplitude de anos, temporadas antigas e filtro local da Grade."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from omnime.adapters.anilist_adapter import AniListAdapter
from omnime.contratos_ui import AnimeSeasonCardDTO
from omnime.domain.models import SeasonCatalogEntry
from omnime.infra.season_cache_store import SeasonCacheStore
from omnime.presentation.profile_options import ANO_MINIMO_TEMPORADA, gerar_opcoes_anos, temporada_eh_atual
from omnime.presentation.season_grid_state import (
    escolher_dia_inicial_temporada,
    filtrar_animes_grade,
)


def test_gerar_opcoes_anos_e_temporada_atual() -> None:
    anos = gerar_opcoes_anos(ano_referencia=2026)
    assert anos[0] == "2027"
    assert anos[-1] == str(ANO_MINIMO_TEMPORADA)
    assert "2011" in anos

    ref = datetime(2026, 11, 26, tzinfo=timezone.utc)
    assert temporada_eh_atual("FALL", 2026, referencia=ref) is True
    assert temporada_eh_atual("SPRING", 2022, referencia=ref) is False


def test_anilist_converter_temporada_antiga_usa_schedule_ou_menos_um(tmp_path: Path) -> None:
    adapter = AniListAdapter(capas_dir=str(tmp_path))
    try:
        ts = 1650000000  # 2022
        com_schedule = adapter._converter_item_temporada({
            "id": 101,
            "title": {"romaji": "Spy x Family"},
            "airingSchedule": {"nodes": [{"episode": 1, "airingAt": ts}]},
        })
        assert com_schedule.weekday_index == datetime.fromtimestamp(ts, tz=timezone.utc).astimezone().weekday()
        assert com_schedule.next_airing_at_utc is None

        sem_schedule = adapter._converter_item_temporada({
            "id": 102,
            "title": {"romaji": "Classico Sem Agenda"},
        })
        assert sem_schedule.weekday_index == -1
        assert sem_schedule.airing_time_local == "--:--"
    finally:
        adapter.fechar()


def test_filtrar_grade_ignora_dia_com_texto_e_seleciona_todos_em_passadas() -> None:
    cards = [
        AnimeSeasonCardDTO(1, "Frieren", None, "Madhouse", 4, "12:00", None, 28, None, is_tracked=True),
        AnimeSeasonCardDTO(2, "Bocchi", None, "CloverWorks", 5, "18:00", None, 12, None, is_tracked=False),
        AnimeSeasonCardDTO(3, "Akira", None, "TMS", -1, "--:--", None, 1, None, is_tracked=False),
    ]
    # Mesmo estando em 'Seg', busca textual encontra 'Bocchi' (Sab) e 'Akira' (-1)
    assert [c.anilist_id for c in filtrar_animes_grade(cards, "Seg", "bocchi")] == [2]
    assert [c.anilist_id for c in filtrar_animes_grade(cards, "Seg", "akira")] == [3]

    # Ocultar acompanhados e ordenacao A-Z
    sem_tracked = filtrar_animes_grade(cards, "Todos", "", ocultar_acompanhados=True, ordenacao="alfabetica")
    assert [c.anilist_id for c in sem_tracked] == [3, 2]

    # Temporada antiga muda dia inicial para Todos
    assert escolher_dia_inicial_temporada(
        cards, "SPRING", 2022, "Seg", referencia=datetime(2026, 11, 26, tzinfo=timezone.utc)
    ) == "Todos"


def test_season_cache_store_salva_e_limpa_multiplas_temporadas(tmp_path: Path) -> None:
    store = SeasonCacheStore(capas_dir=str(tmp_path))
    itens_2022 = [SeasonCatalogEntry(anilist_id=99, canonical_title="Obra 2022")]
    store.salvar(itens_2022, season="SPRING", year=2022)

    assert (tmp_path / "temporada_cache_SPRING_2022.json").is_file()
    store_disco = SeasonCacheStore(capas_dir=str(tmp_path))
    carregados = store_disco.carregar({99}, season="SPRING", year=2022)
    assert len(carregados) == 1
    assert carregados[0].is_tracked is True

    resumo = store_disco.limpar_disco()
    assert resumo["cache_temporada_removido"] >= 1
    assert not (tmp_path / "temporada_cache_SPRING_2022.json").exists()
