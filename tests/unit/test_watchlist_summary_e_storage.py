"""Testes unitarios de resumo de bloco recolhido, ordenacao e espaco em disco deduplicado."""
from __future__ import annotations

import os
from pathlib import Path

from omnime.domain.enums import EpisodeStatus
from omnime.domain.models import SearchProfile, TrackedEpisode
from omnime.presentation.contracts import EpisodeViewDTO, SearchProfileDTO, TrackedAnimeDTO
from omnime.presentation.watchlist_state import montar_plano_watchlist
from omnime.presentation.watchlist_summary import (
    calcular_resumo_bloco_watchlist,
    formatar_chips_perfil_watchlist,
    formatar_tooltip_perfil,
    ordenar_animes_watchlist,
)
from omnime.repositories.sqlite_repository import RepositorioSqlite
from omnime.services.storage_stats_service import StorageStatsService


def test_calcular_resumo_bloco_e_plano_recolhido_em_andamento() -> None:
    eps = (
        EpisodeViewDTO("10:ep01", 10, 1.0, "Episodio 01", "Seg 10:00", "ASSISTIDO", is_watched=True, processed_file_path="a.mkv"),
        EpisodeViewDTO(
            "10:ep02",
            10,
            2.0,
            "Episodio 02",
            "Seg 10:00",
            "EM_ANDAMENTO",
            playback_position_ms=500,
            duration_ms=1000,
            processed_file_path="b.mkv",
        ),
        EpisodeViewDTO("10:ep03", 10, 3.0, "Episodio 03", "Seg 10:00", "AGUARDANDO"),
    )
    anime = TrackedAnimeDTO(
        anilist_id=10,
        canonical_title="Anime Resumo",
        cover_local_path=None,
        total_episodes=12,
        profile=SearchProfileDTO(),
        episodes=eps,
        disk_usage_bytes=2 * 1024 * 1024,
        watched_disk_usage_bytes=1 * 1024 * 1024,
    )

    resumo = calcular_resumo_bloco_watchlist(anime)
    assert resumo.baixados_count == 2
    assert resumo.total_episodios == 12
    assert resumo.texto_baixados == "2/12 baixados"
    assert resumo.texto_posicao == "Atual: Ep. 02 (50%)"
    assert resumo.episodio_continuar_id == "10:ep02"
    assert resumo.botao_continuar_texto == "Continuar Ep. 02"
    assert resumo.assistidos_com_video_count == 1
    assert resumo.assistidos_count == 1
    assert resumo.tem_espaco_disco is True
    assert "1.00 MB" in (resumo.botao_limpar_assistidos_texto or "")

    chips = formatar_chips_perfil_watchlist(anime, total_filtrados=3, incluir_espaco=False)
    textos_chips = [t for t, _ in chips]
    assert "Padrão" in textos_chips
    assert "1080p" in textos_chips
    assert "3 ep." in textos_chips
    assert "Qualquer" not in textos_chips
    assert "2.00 MB" not in textos_chips
    assert "Grupos preferidos:" in formatar_tooltip_perfil(anime)

    anime_zero = TrackedAnimeDTO(11, "Anime Zero", None, 12, SearchProfileDTO(), (), disk_usage_bytes=0)
    resumo_zero = calcular_resumo_bloco_watchlist(anime_zero)
    assert resumo_zero.tem_espaco_disco is False
    assert "0 B" not in resumo_zero.texto_resumo_completo

    planos, _ = montar_plano_watchlist(
        [anime],
        modo_filtro="em_andamento",
        termo_busca="",
        animes_expandidos=set(),
        animes_recolhidos={10},
    )
    assert len(planos) == 1
    assert planos[0].recolhido is True
    assert planos[0].episodios == ()
    assert planos[0].total_filtrados == 1


def test_ordenacao_watchlist_por_espaco_e_alfabetica() -> None:
    a = TrackedAnimeDTO(1, "Zeta", None, 12, SearchProfileDTO(), (), disk_usage_bytes=100)
    b = TrackedAnimeDTO(2, "Alpha", None, 12, SearchProfileDTO(), (), disk_usage_bytes=500)
    assert [x.canonical_title for x in ordenar_animes_watchlist([a, b], "alfabetica")] == ["Alpha", "Zeta"]
    assert [x.anilist_id for x in ordenar_animes_watchlist([a, b], "espaco")] == [2, 1]


def test_storage_stats_deduplica_hardlinks_e_limpa_assistidos_protegendo_batch(tmp_path: Path) -> None:
    lib_dir = tmp_path / "Biblioteca"
    temp_dir = tmp_path / "Biblioteca_temp_downloads"
    anime_lib = lib_dir / "Anime Teste"
    anime_temp = temp_dir / "Anime Teste"
    anime_lib.mkdir(parents=True)
    anime_temp.mkdir(parents=True)

    arq_temp_1 = anime_temp / "ep01_batch.mkv"
    arq_temp_1.write_bytes(b"A" * 4096)
    arq_lib_1 = anime_lib / "ep01_batch.mkv"
    try:
        os.link(arq_temp_1, arq_lib_1)
    except OSError:
        arq_lib_1.write_bytes(b"A" * 4096)

    # Segundo link apontando para o mesmo inode dentro da Biblioteca nao deve somar em dobro
    arq_lib_1_dup = anime_lib / "ep01_dup.mkv"
    try:
        os.link(arq_lib_1, arq_lib_1_dup)
    except OSError:
        arq_lib_1_dup.write_bytes(b"A" * 4096)

    arq_lib_2 = anime_lib / "ep02_batch.mkv"
    arq_lib_2.write_bytes(b"B" * 2048)

    repo = RepositorioSqlite(str(tmp_path / "omnime.db"))
    try:
        repo.salvar_obra(100, "Anime Teste", SearchProfile())
        ep1 = TrackedEpisode(
            episode_id="100:ep01",
            anilist_id=100,
            episode_number=1.0,
            airing_at_utc="2026-11-15T10:00:00Z",
            status=EpisodeStatus.ASSISTIDO,
            is_watched=True,
            torrent_hash="hashbatch1",
            raw_file_path=str(arq_temp_1),
            processed_file_path=str(arq_lib_1),
        )
        ep1_dup = TrackedEpisode(
            episode_id="100:ep01.5",
            anilist_id=100,
            episode_number=1.5,
            airing_at_utc="2026-11-15T10:00:00Z",
            status=EpisodeStatus.PRONTO_PARA_ASSISTIR,
            is_watched=False,
            torrent_hash="hashbatch1",
            raw_file_path=str(arq_temp_1),
            processed_file_path=str(arq_lib_1_dup),
        )
        ep2 = TrackedEpisode(
            episode_id="100:ep02",
            anilist_id=100,
            episode_number=2.0,
            airing_at_utc="2026-11-15T10:00:00Z",
            status=EpisodeStatus.PRONTO_PARA_ASSISTIR,
            is_watched=False,
            torrent_hash="hashbatch1",
            raw_file_path=str(arq_temp_1),
            processed_file_path=str(arq_lib_2),
        )
        for ep in (ep1, ep1_dup, ep2):
            repo.salvar_episodio(ep)

        class _DlFake:
            def __init__(self) -> None:
                self.removidos: list[str] = []

            def remover_torrent(self, h: str, apagar_dados: bool = True) -> bool:
                self.removidos.append(h)
                return True

        dl = _DlFake()
        svc = StorageStatsService(repo, dl, str(lib_dir), str(temp_dir))
        snap = svc.calcular_espaco_obras({100: [ep1, ep1_dup, ep2]})
        assert snap.bytes_por_obra[100] == 4096 + 2048
        assert snap.bytes_assistidos_por_obra[100] == 4096

        res = svc.limpar_assistidos_obra(100)
        assert res.arquivos_removidos == 1
        assert res.bytes_liberados == 4096
        assert not arq_lib_1.exists()
        assert arq_temp_1.exists()
        assert arq_lib_2.exists()
        assert dl.removidos == []

        ep1_pos = repo.obter_episodio("100:ep01")
        assert ep1_pos is not None
        assert ep1_pos.is_watched is True
        assert ep1_pos.processed_file_path is None
        assert ep1_pos.raw_file_path == str(arq_temp_1)
    finally:
        repo.encerrar()
