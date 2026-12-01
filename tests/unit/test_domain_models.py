"""Testes unitarios para os Value Objects e Entidades do dominio do Omnime."""
from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest

from omnime.domain.enums import EpisodeStatus, MediaType, RecapPolicy
from omnime.domain.models import (
    MediaIdentity,
    SearchProfile,
    TrackedEpisode,
)


def test_media_identity_imutabilidade_e_colecoes():
    ext_ids = {"anilist": 139587, "mal": 50000}
    aliases = ["TenKen", "Reincarnated as a Sword"]

    media = MediaIdentity(
        media_id="139587",
        canonical_title="Tensei Shitara Ken Deshita",
        media_type=MediaType.ANIME_TV,
        external_ids=ext_ids,
        aliases=aliases,
    )

    # Verifica imutabilidade basica
    with pytest.raises(FrozenInstanceError):
        media.canonical_title = "Outro Titulo"

    # Verifica que colecoes foram convertidas para tipos imutaveis
    with pytest.raises(TypeError):
        media.external_ids["anilist"] = 999999

    with pytest.raises(AttributeError):
        media.aliases.append("Novo Alias")

    assert media.external_ids["anilist"] == 139587
    assert len(media.aliases) == 2


def test_search_profile_defaults_e_imutabilidade():
    profile = SearchProfile(
        preferred_groups=["SubsPlease", "Erai-raws"],
        resolution="1080p",
        recap_policy=RecapPolicy.IGNORAR,
    )

    assert isinstance(profile.preferred_groups, tuple)
    assert profile.recap_policy == RecapPolicy.IGNORAR

    with pytest.raises(FrozenInstanceError):
        profile.preferred_groups += ("OutroGrupo",)


def test_tracked_episode_playback_ratio_e_transicoes():
    ep = TrackedEpisode(
        episode_id="139587:ep05",
        anilist_id=139587,
        episode_number=5.0,
        airing_at_utc="2026-11-14T12:00:00Z",
        status=EpisodeStatus.PRONTO_PARA_ASSISTIR,
    )

    assert ep.playback_ratio == 0.0
    assert not ep.is_watched

    # Simula progresso de 50%
    ep_progresso = ep.com_reproducao(position_ms=600000, duration_ms=1200000)
    assert ep_progresso.playback_ratio == 0.5
    assert ep_progresso.status == EpisodeStatus.EM_ANDAMENTO
    assert not ep_progresso.is_watched

    # Simula progresso >= 85% -> deve marcar assistido automaticamente
    ep_assistido = ep.com_reproducao(position_ms=1050000, duration_ms=1200000)
    assert ep_assistido.playback_ratio >= 0.85
    assert ep_assistido.status == EpisodeStatus.ASSISTIDO
    assert ep_assistido.is_watched
