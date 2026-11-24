"""Testes unitarios para o gerenciador de modo On Demand e controle de janela deslizante."""
from __future__ import annotations

from unittest.mock import MagicMock

from omnime.domain.enums import EpisodeStatus, ModoDownload
from omnime.domain.models import SearchProfile, TrackedEpisode, TrackedMedia
from omnime.services.gerenciador_on_demand import GerenciadorOnDemand


def test_eh_modo_on_demand():
    prof_on = SearchProfile(modo_download=ModoDownload.ON_DEMAND)
    prof_padrao = SearchProfile(modo_download=ModoDownload.PADRAO)
    prof_faixa = SearchProfile(modo_download=ModoDownload.FAIXA)

    assert GerenciadorOnDemand.eh_modo_on_demand(prof_on) is True
    assert GerenciadorOnDemand.eh_modo_on_demand(prof_padrao) is False
    assert GerenciadorOnDemand.eh_modo_on_demand(prof_faixa) is False


def test_inicializar_episodios_obra_on_demand():
    repo = MagicMock()
    profile = SearchProfile(
        modo_download=ModoDownload.ON_DEMAND,
        start_from_episode=1,
        on_demand_janela=3,
    )

    eps = GerenciadorOnDemand.inicializar_episodios_obra(
        anilist_id=21, total_episodes=1100, profile=profile, repo=repo
    )

    assert len(eps) == 2
    assert eps[0].episode_number == 1.0
    assert eps[1].episode_number == 2.0
    assert eps[0].status == EpisodeStatus.NA_JANELA_DE_BUSCA
    assert repo.salvar_episodio.call_count == 2


def test_inicializar_episodios_obra_faixa():
    repo = MagicMock()
    profile = SearchProfile(
        modo_download=ModoDownload.FAIXA,
        faixa_inicio=10,
        faixa_fim=13,
    )

    eps = GerenciadorOnDemand.inicializar_episodios_obra(
        anilist_id=21, total_episodes=1100, profile=profile, repo=repo
    )

    assert len(eps) == 4
    nums = [e.episode_number for e in eps]
    assert nums == [10.0, 11.0, 12.0, 13.0]
    assert repo.salvar_episodio.call_count == 4


def test_verificar_e_avancar_janela_deslizante():
    repo = MagicMock()
    profile = SearchProfile(
        modo_download=ModoDownload.ON_DEMAND,
        on_demand_janela=3,
    )
    repo.obter_obra.return_value = TrackedMedia(
        anilist_id=21,
        canonical_title="One Piece",
        profile=profile,
        total_episodes=1100,
    )

    # Episodio 1 ja assistido, episodio 2 em andamento (1 ativo, janela 3 -> faltam 2)
    ep1 = TrackedEpisode(
        episode_id="21:ep01", anilist_id=21, episode_number=1.0,
        airing_at_utc="2026-11-18T10:00:00Z", status=EpisodeStatus.ASSISTIDO, is_watched=True
    )
    ep2 = TrackedEpisode(
        episode_id="21:ep02", anilist_id=21, episode_number=2.0,
        airing_at_utc="2026-11-18T10:00:00Z", status=EpisodeStatus.EM_ANDAMENTO, is_watched=False
    )
    repo.listar_episodios.return_value = [ep1, ep2]
    repo.obter_episodio.return_value = None

    novos = GerenciadorOnDemand.verificar_e_avancar_janela(21, repo)

    assert len(novos) == 2
    assert novos[0].episode_number == 3.0
    assert novos[1].episode_number == 4.0
    assert repo.salvar_episodio.call_count == 2


def test_verificar_e_avancar_janela_nao_ultrapassa_total():
    repo = MagicMock()
    profile = SearchProfile(
        modo_download=ModoDownload.ON_DEMAND,
        on_demand_janela=3,
    )
    repo.obter_obra.return_value = TrackedMedia(
        anilist_id=99,
        canonical_title="Anime Curto",
        profile=profile,
        total_episodes=2,
    )

    ep1 = TrackedEpisode(
        episode_id="99:ep01", anilist_id=99, episode_number=1.0,
        airing_at_utc="2026-11-18T10:00:00Z", status=EpisodeStatus.ASSISTIDO, is_watched=True
    )
    ep2 = TrackedEpisode(
        episode_id="99:ep02", anilist_id=99, episode_number=2.0,
        airing_at_utc="2026-11-18T10:00:00Z", status=EpisodeStatus.PRONTO_PARA_ASSISTIR, is_watched=False
    )
    repo.listar_episodios.return_value = [ep1, ep2]

    novos = GerenciadorOnDemand.verificar_e_avancar_janela(99, repo)
    assert len(novos) == 0


def test_reproduzir_episodio_dispara_avanco_janela_on_demand():
    from omnime.services.gerenciador_player import GerenciadorPlayerService

    repo = MagicMock()
    player = MagicMock()
    emitir = MagicMock()
    service = GerenciadorPlayerService(repo=repo, player=player, library_dir="C:\\Lib", emitir_evento=emitir)

    ep1 = TrackedEpisode(
        episode_id="21:ep01", anilist_id=21, episode_number=1.0,
        airing_at_utc="2026-11-18T10:00:00Z", status=EpisodeStatus.PRONTO_PARA_ASSISTIR,
        processed_file_path="C:\\Lib\\ep01.mkv",
    )
    repo.obter_episodio.return_value = ep1
    player.reproduzir.return_value = True

    # Obra com janela On Demand
    profile = SearchProfile(modo_download=ModoDownload.ON_DEMAND, on_demand_janela=3)
    repo.obter_obra.return_value = TrackedMedia(
        anilist_id=21, canonical_title="One Piece", profile=profile, total_episodes=100
    )
    # Apenas ep1 e ep2 no banco
    ep2 = TrackedEpisode(
        episode_id="21:ep02", anilist_id=21, episode_number=2.0,
        airing_at_utc="2026-11-18T10:00:00Z", status=EpisodeStatus.NA_JANELA_DE_BUSCA,
    )
    repo.listar_episodios.return_value = [ep1, ep2]
    # ep3 ainda nao existe
    repo.obter_episodio.side_effect = lambda eid: ep1 if eid == "21:ep01" else (ep2 if eid == "21:ep02" else None)

    sucesso = service.reproduzir_episodio("21:ep01")
    assert sucesso is True
    # Ao iniciar reproducao, o deficit de janela (2 ativos < janela 3) cria e enfileira o ep 3
    eventos = [call[0] for call in emitir.call_args_list]
    assert any(args[0] == "episodio_atualizado" and getattr(args[1], "episode_number", None) == 3.0 for args in eventos)

