"""Testes de regressao para suporte a Batches no dominio e ReleaseParser (caso Clevatess II)."""
from __future__ import annotations

from omnime.domain.models import ReleaseCandidate, SearchProfile, TorrentFileEntry
from omnime.domain.release_parser import ReleaseParser
from omnime.services.seletor_releases import SeletorReleasesService


def test_modelos_dominio_batch_e_retrocompatibilidade() -> None:
    """Valida novos campos opcionais de ReleaseCandidate, TorrentFileEntry e SearchProfile."""
    entry = TorrentFileEntry(
        index=2,
        relative_path="Clevatess S02/S02E03.mkv",
        full_path="D:/Animes/_temp_downloads/Clevatess II/S02E03.mkv",
        size_bytes=1_200_000_000,
        progress=0.75,
        priority=1,
    )
    assert entry.index == 2
    assert entry.progress == 0.75
    assert entry.priority == 1

    perfil_legado = SearchProfile.from_dict({"resolution": "1080p", "modo_download": "PADRAO"})
    assert perfil_legado.preferir_batch is None
    assert perfil_legado.to_dict()["preferir_batch"] is None

    perfil_explicito = SearchProfile(modo_download="ON_DEMAND", preferir_batch=True)
    reconstruido = SearchProfile.from_dict(perfil_explicito.to_dict())
    assert reconstruido.preferir_batch is True

    cand_legado = ReleaseCandidate(
        raw_title="[SubsPlease] Anime - 01 (1080p).mkv",
        parsed_title="Anime",
        episode_number=1.0,
        is_recap=False,
        group="SubsPlease",
        resolution="1080p",
        codec="x264",
        magnet_url="magnet:?xt=urn:btih:0123456789abcdef0123456789abcdef01234567",
        torrent_hash="0123456789abcdef0123456789abcdef01234567",
        pub_date_utc="",
    )
    assert cand_legado.is_batch is False
    assert cand_legado.episode_start is None
    assert cand_legado.episode_end is None
    assert cand_legado.season_number is None


def test_regressao_clevatess_ii_nao_confunde_ddp_2_0_nem_range_com_episodio() -> None:
    """Bug #1: DDP 2.0, AAC 2.0, H.264, anos, aliases pos-| e ranges nao viram episodio unico."""
    titulo_anozu = (
        "[AnoZu] Clevatess S02 1080p CR WEB-DL Dual-Audio DDP 2.0 H.264 "
        "| Clevatess II: Majuu no Ou to Itsuwari no Yuusha Denshou"
    )
    assert ReleaseParser.extrair_numero_episodio(titulo_anozu) is None
    cand_anozu = ReleaseParser.parse_release(titulo_anozu)
    assert cand_anozu is not None
    assert cand_anozu.is_batch is True
    assert cand_anozu.season_number == 2
    assert cand_anozu.codec == "x264"
    assert cand_anozu.resolution == "1080p"

    titulo_subsplease_batch = "[SubsPlease] Anime - 01-12 [Batch] (1080p) [1234ABCD]"
    assert ReleaseParser.extrair_numero_episodio(titulo_subsplease_batch) is None
    cand_sp = ReleaseParser.parse_release(titulo_subsplease_batch)
    assert cand_sp is not None
    assert cand_sp.is_batch is True
    assert cand_sp.episode_start == 1.0
    assert cand_sp.episode_end == 12.0

    # Outros numeros tecnicos isolados sem episodio nao devem gerar episodio falso
    sem_ep = "[Group] Serie Completa (2025) 2160p WEB-DL AAC 2.0 5.1 7.1 2ch 10bit H.265 Complete"
    assert ReleaseParser.extrair_numero_episodio(sem_ep) is None
    cand_complete = ReleaseParser.parse_release(sem_ep)
    assert cand_complete is not None and cand_complete.is_batch is True


def test_deteccao_variantes_batches_e_bloqueio_em_ranquear_melhor_release() -> None:
    """Valida todas as variantes de batch e impede que casem como episodio individual."""
    variantes = [
        ("[Group] Clevatess S02E01-E13 1080p WEB-DL Multi-Sub", 1.0, 13.0, 2),
        ("[Group] Clevatess - 01 ~ 12 (1080p) [HEVC]", 1.0, 12.0, None),
        ("[Group] Clevatess S01-S02 Complete 1080p Dual-Audio", None, None, None),
    ]
    for raw, ini_esp, fim_esp, season_esp in variantes:
        cand = ReleaseParser.parse_release(raw, magnet_url="magnet:?xt=urn:btih:" + "a" * 40)
        assert cand is not None, f"Falhou parse de batch: {raw}"
        assert cand.is_batch is True
        assert cand.episode_start == ini_esp
        assert cand.episode_end == fim_esp
        assert cand.season_number == season_esp

    cand_batch_anozu = ReleaseParser.parse_release(
        "[AnoZu] Clevatess S02 1080p CR WEB-DL Dual-Audio DDP 2.0 H.264 | Clevatess II: Majuu no Ou",
        magnet_url="magnet:?xt=urn:btih:" + "b" * 40,
    )
    assert cand_batch_anozu is not None
    melhor_unico, _ = SeletorReleasesService.ranquear_melhor_release(
        [cand_batch_anozu],
        canonical_title="Clevatess II: Majuu no Ou",
        aliases=("Clevatess Season 2",),
        episode_number=2.0,
        profile=SearchProfile(),
    )
    assert melhor_unico is None


def test_validacao_temporada_em_corresponde_ao_anime() -> None:
    """Rejeita S01 isolado quando a obra e Temporada 2 (II / Season 2 / 2nd Season), aceitando S02 e S01-S02."""
    canonical = "Clevatess II: Majuu no Ou to Itsuwari no Yuusha Denshou"
    aliases = ("Clevatess Season 2", "Clevatess 2nd Season", "Clevatess II")

    cand_s01 = ReleaseParser.parse_release("[AnoZu] Clevatess S01 1080p CR WEB-DL DDP 2.0 H.264")
    cand_s01_ep = ReleaseParser.parse_release("[AnoZu] Clevatess S01E02 1080p CR WEB-DL DDP 2.0 H.264")
    cand_s02 = ReleaseParser.parse_release("[AnoZu] Clevatess S02 1080p CR WEB-DL DDP 2.0 H.264")
    cand_s02_ep = ReleaseParser.parse_release("[AnoZu] Clevatess S02E02 1080p CR WEB-DL DDP 2.0 H.264")
    cand_multi = ReleaseParser.parse_release("[Group] Clevatess S01-S02 Complete 1080p H.265")

    assert cand_s01 is not None and not ReleaseParser.corresponde_ao_anime(
        cand_s01.parsed_title, canonical, aliases, raw_title=cand_s01.raw_title
    )
    assert cand_s01_ep is not None and not ReleaseParser.corresponde_ao_anime(
        cand_s01_ep.parsed_title, canonical, aliases, raw_title=cand_s01_ep.raw_title
    )
    assert cand_s02 is not None and ReleaseParser.corresponde_ao_anime(
        cand_s02.parsed_title, canonical, aliases, raw_title=cand_s02.raw_title
    )
    assert cand_s02_ep is not None and ReleaseParser.corresponde_ao_anime(
        cand_s02_ep.parsed_title, "Clevatess II", (), raw_title=cand_s02_ep.raw_title
    )
    assert cand_multi is not None and ReleaseParser.corresponde_ao_anime(
        cand_multi.parsed_title, canonical, aliases, raw_title=cand_multi.raw_title
    )


def test_pontuacao_idioma_legenda_clevatess_ii() -> None:
    """Bug #3: PT-BR (+35) > Multi-Sub (+25) > Dual-Audio sem Multi-Sub (+3) > Neutro > English-Sub (-10) > English Dub (-30)."""
    perfil = SearchProfile(preferred_groups=(), resolution="1080p", codec="Qualquer", target_subtitle_lang="pt-br")

    c_pt = ReleaseParser.parse_release("[FansubBR] Clevatess S02E03 1080p WEB-DL PT-BR H.264")
    c_multi = ReleaseParser.parse_release("[AnoZu] Clevatess S02E03 1080p CR WEB-DL Multi-Sub DDP 2.0 H.264")
    c_dual = ReleaseParser.parse_release("[Group] Clevatess S02E03 1080p WEB-DL Dual-Audio DDP 2.0 H.264")
    c_neutro = ReleaseParser.parse_release("[SubsPlease] Clevatess S02E03 (1080p) [ABCD1234].mkv")
    c_toonshub_eng = ReleaseParser.parse_release("[ToonsHub] Clevatess S02E03 1080p WEB-DL DUAL English-Sub H.264")
    c_yameii_dub = ReleaseParser.parse_release("[Yameii] Clevatess - S02E03 [English Dub] [CR WEB-DL 1080p]")

    assert all([c_pt, c_multi, c_dual, c_neutro, c_toonshub_eng, c_yameii_dub])
    assert c_pt.has_pt_sub is True
    assert c_multi.has_multi_sub is True
    assert c_yameii_dub.is_english_dub_only is True

    s_pt = ReleaseParser.calcular_pontuacao_perfil(c_pt, perfil)
    s_multi = ReleaseParser.calcular_pontuacao_perfil(c_multi, perfil)
    s_dual = ReleaseParser.calcular_pontuacao_perfil(c_dual, perfil)
    s_neutro = ReleaseParser.calcular_pontuacao_perfil(c_neutro, perfil)
    s_eng = ReleaseParser.calcular_pontuacao_perfil(c_toonshub_eng, perfil)
    s_dub = ReleaseParser.calcular_pontuacao_perfil(c_yameii_dub, perfil)

    assert s_pt - s_neutro == 35
    assert s_multi - s_neutro == 25
    assert s_dual - s_neutro == 3
    assert s_pt > s_multi > s_dual > s_neutro > s_eng > s_dub
