"""Testes unitarios para o repositorio SQLite WAL concorrente do Omnime."""
from __future__ import annotations

import concurrent.futures

from omnime.domain.enums import EpisodeStatus, RecapPolicy
from omnime.domain.models import SearchProfile, TrackedEpisode
from omnime.repositories.sqlite_repository import RepositorioSqlite


def test_sqlite_repository_crud_media(tmp_path):
    db_file = str(tmp_path / "test_repo.db")
    repo = RepositorioSqlite(db_file)

    profile = SearchProfile(
        preferred_groups=["SubsPlease", "Erai-raws"],
        resolution="1080p",
        recap_policy=RecapPolicy.IGNORAR,
        custom_aliases=["TenKen"],
    )

    repo.salvar_obra(
        anilist_id=139587,
        canonical_title="Tensei Shitara Ken Deshita",
        profile=profile,
        title_romaji="Tensei Shitara Ken Deshita",
        title_english="Reincarnated as a Sword",
        total_episodes=12,
        studio="C2C",
    )

    obra = repo.obter_obra(139587)
    assert obra is not None
    assert obra.canonical_title == "Tensei Shitara Ken Deshita"
    assert obra.studio == "C2C"
    assert obra.profile.resolution == "1080p"

    aliases = repo.obter_aliases(139587)
    assert "TenKen" in aliases

    obras = repo.listar_obras()
    assert len(obras) == 1


def test_sqlite_repository_crud_episodios_e_reproducao(tmp_path):
    db_file = str(tmp_path / "test_episodes.db")
    repo = RepositorioSqlite(db_file)

    profile = SearchProfile()
    repo.salvar_obra(anilist_id=100, canonical_title="Anime Teste", profile=profile)

    ep = TrackedEpisode(
        episode_id="100:ep01",
        anilist_id=100,
        episode_number=1.0,
        airing_at_utc="2026-11-14T12:00:00Z",
        status=EpisodeStatus.PRONTO_PARA_ASSISTIR,
        processed_file_path="E:\\Biblioteca\\Animes\\Anime_01.mkv",
    )
    repo.salvar_episodio(ep)

    recuperado = repo.obter_episodio("100:ep01")
    assert recuperado is not None
    assert recuperado.status == EpisodeStatus.PRONTO_PARA_ASSISTIR

    # Atualiza reproducao para 50%
    repo.atualizar_reproducao("100:ep01", position_ms=600000, duration_ms=1200000)
    ep_andamento = repo.obter_episodio("100:ep01")
    assert ep_andamento.playback_position_ms == 600000
    assert ep_andamento.duration_ms == 1200000
    assert not ep_andamento.is_watched
    # Garante que status original nao foi sobrescrito pela reproducao
    assert ep_andamento.status == EpisodeStatus.PRONTO_PARA_ASSISTIR

    # Atualiza reproducao para 90%
    repo.atualizar_reproducao("100:ep01", position_ms=1080000, duration_ms=1200000)
    ep_assistido = repo.obter_episodio("100:ep01")
    assert ep_assistido.is_watched
    assert ep_assistido.last_watched_at_utc is not None
    assert ep_assistido.playback_position_ms == 1080000


def test_sqlite_repository_cascade_delete(tmp_path):
    db_file = str(tmp_path / "test_cascade.db")
    repo = RepositorioSqlite(db_file)

    repo.salvar_obra(anilist_id=200, canonical_title="Anime Cascata", profile=SearchProfile())
    repo.adicionar_aliases(200, ["Alias1", "Alias2"])
    repo.salvar_episodio(TrackedEpisode(
        episode_id="200:ep01",
        anilist_id=200,
        episode_number=1.0,
        airing_at_utc="2026-11-14T12:00:00Z",
    ))

    assert repo.obter_obra(200) is not None
    assert len(repo.obter_aliases(200)) == 2
    assert repo.obter_episodio("200:ep01") is not None

    # Remove a obra e verifica cascade
    assert repo.remover_obra(200) is True
    assert repo.obter_obra(200) is None
    assert len(repo.obter_aliases(200)) == 0
    assert repo.obter_episodio("200:ep01") is None


def test_sqlite_repository_alta_concorrencia(tmp_path):
    db_file = str(tmp_path / "test_concorrencia.db")
    repo = RepositorioSqlite(db_file)

    profile = SearchProfile()
    repo.salvar_obra(anilist_id=300, canonical_title="Anime Concorrente", profile=profile)

    def worker(i: int):
        ep_id = f"300:ep{i:02d}"
        ep = TrackedEpisode(
            episode_id=ep_id,
            anilist_id=300,
            episode_number=float(i),
            airing_at_utc="2026-11-14T12:00:00Z",
            status=EpisodeStatus.BAIXANDO,
        )
        repo.salvar_episodio(ep)
        repo.atualizar_reproducao(ep_id, position_ms=i * 1000, duration_ms=100000)
        return repo.obter_episodio(ep_id)

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as executor:
        futures = [executor.submit(worker, i) for i in range(1, 21)]
        resultados = [f.result() for f in concurrent.futures.as_completed(futures)]

    assert len(resultados) == 20
    assert all(r is not None for r in resultados)
    assert all(r.status == EpisodeStatus.BAIXANDO for r in resultados)
    eps = repo.listar_episodios(anilist_id=300)
    assert len(eps) == 20


def test_atualizar_reproducao_atomica_preserva_campos_concorrentes(tmp_path):
    db_file = str(tmp_path / "test_atomico.db")
    repo = RepositorioSqlite(db_file)
    repo.salvar_obra(anilist_id=400, canonical_title="Anime Atomico", profile=SearchProfile())

    ep = TrackedEpisode(
        episode_id="400:ep01",
        anilist_id=400,
        episode_number=1.0,
        airing_at_utc="2026-11-14T12:00:00Z",
        status=EpisodeStatus.TRADUZINDO_LEGENDA,
        retry_count=3,
        error_message="Erro temporario",
    )
    repo.salvar_episodio(ep)

    # Executa atualizar_reproducao atomico
    sucesso = repo.atualizar_reproducao("400:ep01", position_ms=50000, duration_ms=100000)
    assert sucesso is True

    atualizado = repo.obter_episodio("400:ep01")
    assert atualizado is not None
    assert atualizado.playback_position_ms == 50000
    assert atualizado.duration_ms == 100000
    # Status, retry_count e error_message continuam intactos
    assert atualizado.status == EpisodeStatus.TRADUZINDO_LEGENDA
    assert atualizado.retry_count == 3
    assert atualizado.error_message == "Erro temporario"


def test_sqlite_schema_pragma_user_version(tmp_path):
    from contextlib import closing

    from omnime.repositories.sqlite_schema import SCHEMA_VERSION

    db_file = str(tmp_path / "test_version.db")
    repo = RepositorioSqlite(db_file)
    with closing(repo._get_connection()) as conn:
        versao = int(conn.execute("PRAGMA user_version;").fetchone()[0])
    assert versao == SCHEMA_VERSION == 1
    repo.encerrar()


def test_obter_watchlist_dados_consulta_episodios_em_o1(tmp_path):
    """Garante que obter_watchlist_dados elimina queries N+1 com uma consulta unica de episodios."""
    from unittest.mock import MagicMock

    from omnime.orquestrador import OrquestradorOmnime

    db_file = str(tmp_path / "test_nplus1.db")
    repo = RepositorioSqlite(db_file)
    for i in range(1, 26):
        aid = 1000 + i
        repo.salvar_obra(anilist_id=aid, canonical_title=f"Anime {i:02d}", profile=SearchProfile())
        repo.salvar_episodio(
            TrackedEpisode(
                episode_id=f"{aid}:ep01",
                anilist_id=aid,
                episode_number=1.0,
                airing_at_utc="2026-11-14T12:00:00Z",
                status=EpisodeStatus.NA_JANELA_DE_BUSCA,
            )
        )
        repo.salvar_episodio(
            TrackedEpisode(
                episode_id=f"{aid}:ep02",
                anilist_id=aid,
                episode_number=2.0,
                airing_at_utc="2026-11-21T12:00:00Z",
                status=EpisodeStatus.AGUARDANDO_EXIBICAO,
            )
        )

    orq = OrquestradorOmnime(
        repo=repo,
        metadata=MagicMock(),
        indexer=MagicMock(),
        downloader=MagicMock(),
        post_processor=MagicMock(),
        player=MagicMock(),
        library_dir=str(tmp_path / "Bib"),
    )

    consultas_episodios = 0
    original_listar_eps = repo.listar_episodios
    original_agrupados = repo.listar_episodios_agrupados
    consultas_agrupadas = 0

    def contar_listar(*args, **kwargs):
        nonlocal consultas_episodios
        consultas_episodios += 1
        return original_listar_eps(*args, **kwargs)

    def contar_agrupados():
        nonlocal consultas_agrupadas
        consultas_agrupadas += 1
        return original_agrupados()

    repo.listar_episodios = contar_listar  # type: ignore[method-assign]
    repo.listar_episodios_agrupados = contar_agrupados  # type: ignore[method-assign]

    obras, eps = orq.obter_watchlist_dados()

    assert len(obras) == 25
    assert len(eps) == 25
    assert all(len(eps[o.anilist_id]) == 2 for o in obras)
    assert consultas_agrupadas == 1
    assert consultas_episodios == 0
    orq.encerrar()

