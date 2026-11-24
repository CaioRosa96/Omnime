"""Testes unitarios para o parser deterministico de releases do Nyaa."""
from __future__ import annotations

from omnime.domain.enums import RecapPolicy
from omnime.domain.models import SearchProfile
from omnime.domain.release_parser import ReleaseParser


def test_extrair_grupo():
    assert ReleaseParser.extrair_grupo("[SubsPlease] Anime - 01 (1080p).mkv") == "SubsPlease"
    assert ReleaseParser.extrair_grupo("[Erai-raws] Anime 2 - 05 [1080p].mkv") == "Erai-raws"
    assert ReleaseParser.extrair_grupo("Anime Sem Grupo - 01.mkv") is None


def test_extrair_resolucao_e_codec():
    assert ReleaseParser.extrair_resolucao("[SubsPlease] Anime - 01 (1080p).mkv") == "1080p"
    assert ReleaseParser.extrair_resolucao("[Judas] Anime - 01 (720p) [HEVC].mkv") == "720p"
    assert ReleaseParser.extrair_codec("[Judas] Anime - 01 [HEVC x265].mkv") == "x265"
    assert ReleaseParser.extrair_codec("[SubsPlease] Anime - 01 (1080p) [x264].mkv") == "x264"


def test_extrair_numero_episodio_variacoes():
    # Simples
    assert ReleaseParser.extrair_numero_episodio("[SubsPlease] Anime - 05 (1080p).mkv") == 5.0
    # Com versao v2
    assert ReleaseParser.extrair_numero_episodio("[Erai-raws] Anime - 14v2 (1080p).mkv") == 14.0
    # Recap decimal (.5)
    assert ReleaseParser.extrair_numero_episodio("[SubsPlease] Sousou no Frieren - 06.5 (1080p).mkv") == 6.5
    # Notacao ocidental S02E07
    assert ReleaseParser.extrair_numero_episodio("[Group] Anime S02E07 (1080p).mkv") == 7.0


def test_is_recap():
    assert ReleaseParser.is_recap("[SubsPlease] Frieren - 06.5 (1080p).mkv", 6.5) is True
    assert ReleaseParser.is_recap("[SubsPlease] Anime - 06 Recap (1080p).mkv", 6.0) is True
    assert ReleaseParser.is_recap("[SubsPlease] Anime - 07 (1080p).mkv", 7.0) is False


def test_parse_release_completo():
    raw = "[SubsPlease] Tensei Shitara Ken Deshita - 05 (1080p) [A1B2C3D4].mkv"
    candidate = ReleaseParser.parse_release(
        raw_title=raw,
        magnet_url="magnet:?xt=urn:btih:TESTHASH",
        torrent_hash="TESTHASH",
        pub_date_utc="2026-11-14T10:00:00Z",
    )
    assert candidate is not None
    assert candidate.group == "SubsPlease"
    assert candidate.episode_number == 5.0
    assert candidate.resolution == "1080p"
    assert not candidate.is_recap
    assert "Tensei Shitara Ken Deshita" in candidate.parsed_title


def test_corresponde_ao_anime_com_aliases():
    canonical = "Tensei Shitara Ken Deshita"
    aliases = ["Reincarnated as a Sword", "TenKen"]

    # Match pelo canônico
    assert ReleaseParser.corresponde_ao_anime("Tensei Shitara Ken Deshita", canonical, aliases)
    # Match por Romaji com pontuação diferente
    assert ReleaseParser.corresponde_ao_anime("tensei shitara ken deshita - 05", canonical, aliases)
    # Match pelo alias em ingles
    assert ReleaseParser.corresponde_ao_anime("Reincarnated as a Sword - 05", canonical, aliases)
    # Match pela sigla/abreviação
    assert ReleaseParser.corresponde_ao_anime("TenKen - 05", canonical, aliases)
    # Não match de anime diferente
    assert not ReleaseParser.corresponde_ao_anime("Bleach - Ssur - 05", canonical, aliases)


def test_atende_perfil_qualidade_e_recap():
    profile = SearchProfile(
        preferred_groups=["SubsPlease"],
        resolution="1080p",
        codec="x264",
        recap_policy=RecapPolicy.IGNORAR,
    )

    candidato_ok = ReleaseParser.parse_release("[SubsPlease] Anime - 05 (1080p) [x264].mkv")
    assert candidato_ok and ReleaseParser.atende_perfil(candidato_ok, profile)

    candidato_grupo_errado = ReleaseParser.parse_release("[Erai-raws] Anime - 05 (1080p) [x264].mkv")
    assert candidato_grupo_errado and not ReleaseParser.atende_perfil(candidato_grupo_errado, profile)

    candidato_res_errada = ReleaseParser.parse_release("[SubsPlease] Anime - 05 (720p) [x264].mkv")
    assert candidato_res_errada and not ReleaseParser.atende_perfil(candidato_res_errada, profile)

    candidato_recap = ReleaseParser.parse_release("[SubsPlease] Anime - 05.5 (1080p) [x264].mkv")
    assert candidato_recap and not ReleaseParser.atende_perfil(candidato_recap, profile)


def test_extrair_e_normalizar_codec_h264_h265() -> None:
    """Garante reconhecimento e normalizacao de H.264/H265/AVC/HEVC para x264/x265."""
    assert ReleaseParser.normalizar_codec("H.264") == "x264"
    assert ReleaseParser.normalizar_codec("H264") == "x264"
    assert ReleaseParser.normalizar_codec("H.265") == "x265"
    assert ReleaseParser.normalizar_codec("HEVC") == "x265"
    assert ReleaseParser.normalizar_codec("Qualquer") is None
    assert ReleaseParser.extrair_codec("[AnoZu] Anime S01E07 1080p WEB-DL H.264.mkv") == "x264"
    assert ReleaseParser.extrair_codec("[Yameii] Anime - S01E07 [1080p H264 AAC].mkv") == "x264"
    assert ReleaseParser.extrair_codec("[Group] Anime - 07 [1080p H.265].mkv") == "x265"


def test_pontuacao_preferencia_fansub_e_codec_com_fallback() -> None:
    """Fansub e codec funcionam como preferencia pontuada com fallback para alternativas."""
    profile = SearchProfile(
        preferred_groups=("SubsPlease", "Erai-raws"),
        resolution="1080p",
        codec="H.264",
        recap_policy=RecapPolicy.IGNORAR,
    )
    cand_preferido = ReleaseParser.parse_release("[SubsPlease] Anime - 07 (1080p) [H.264].mkv")
    cand_outro_fansub = ReleaseParser.parse_release("[AnoZu] Anime - 07 1080p H.264.mkv")
    cand_outro_codec = ReleaseParser.parse_release("[SubsPlease] Anime - 07 (1080p) [x265].mkv")
    cand_fallback_duplo = ReleaseParser.parse_release("[ASW] Anime - 07 [1080p HEVC x265].mkv")
    cand_res_errada = ReleaseParser.parse_release("[SubsPlease] Anime - 07 (720p) [x264].mkv")
    cand_recap = ReleaseParser.parse_release("[SubsPlease] Anime - 07.5 (1080p) [x264].mkv")

    assert all([cand_preferido, cand_outro_fansub, cand_outro_codec, cand_fallback_duplo, cand_res_errada, cand_recap])
    score_pref = ReleaseParser.calcular_pontuacao_perfil(cand_preferido, profile)
    score_fansub = ReleaseParser.calcular_pontuacao_perfil(cand_outro_fansub, profile)
    score_codec = ReleaseParser.calcular_pontuacao_perfil(cand_outro_codec, profile)
    score_duplo = ReleaseParser.calcular_pontuacao_perfil(cand_fallback_duplo, profile)

    assert score_pref > score_codec > 0
    assert score_pref > score_fansub > 0
    assert score_duplo > 0
    assert ReleaseParser.calcular_pontuacao_perfil(cand_res_errada, profile) == -1
    assert ReleaseParser.calcular_pontuacao_perfil(cand_recap, profile) == -1


def test_corresponde_ao_anime_com_temporada_s03e08_e_raw_title() -> None:
    """Valida match quando o titulo contem S03E08 e o canonical/alias termina em Season 3."""
    raw = (
        "[AnoZu] As a Reincarnated Aristocrat, I'll Use My Appraisal Skill to Rise in the World "
        "S03E08 1080p CR WEB-DL AAC 2.0 H.264 | Tensei Kizoku, Kantei Skill de Nariagaru 3rd Season"
    )
    cand = ReleaseParser.parse_release(raw)
    assert cand is not None
    assert cand.episode_number == 8.0
    canonical = "Tensei Kizoku, Kantei Skill de Nariagaru 3rd Season"
    aliases = ("As a Reincarnated Aristocrat, I'll Use My Appraisal Skill to Rise in the World Season 3",)
    assert ReleaseParser.corresponde_ao_anime(cand.parsed_title, canonical, aliases, raw_title=cand.raw_title)


def test_seletor_releases_eh_release_ideal_exige_resolucao_e_codec() -> None:
    """Regressao MED-02: eh_release_ideal exige resolucao correspondente e codec explicito quando definido."""
    from omnime.services.seletor_releases import SeletorReleasesService

    perfil = SearchProfile(preferred_groups=("SubsPlease",), resolution="1080p", codec="x264")
    cand_sem_res = ReleaseParser.parse_release("[SubsPlease] Anime - 01 [x264].mkv")
    cand_res_errada = ReleaseParser.parse_release("[SubsPlease] Anime - 01 (720p) [x264].mkv")
    cand_sem_codec = ReleaseParser.parse_release("[SubsPlease] Anime - 01 (1080p).mkv")
    cand_ideal = ReleaseParser.parse_release("[SubsPlease] Anime - 01 (1080p) [x264].mkv")

    assert SeletorReleasesService.eh_release_ideal(cand_sem_res, perfil) is False
    assert SeletorReleasesService.eh_release_ideal(cand_res_errada, perfil) is False
    assert SeletorReleasesService.eh_release_ideal(cand_sem_codec, perfil) is False
    assert SeletorReleasesService.eh_release_ideal(cand_ideal, perfil) is True
