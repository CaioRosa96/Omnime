"""Testes unitarios Zero-GUI dos Presenters de card de episodio e anime."""
from __future__ import annotations

from omnime.presentation.anime_card_presenter import apresentar_card_anime
from omnime.presentation.contracts import AnimeSeasonCardDTO, EpisodeViewDTO
from omnime.presentation.episode_card_presenter import (
    apresentar_card_episodio,
    formatar_titulo_episodio_card,
)
from omnime.presentation.theme_tokens import TEMAS


def test_apresentar_card_episodio_bloqueia_futuro_e_habilita_no_modo_dev() -> None:
    dto = EpisodeViewDTO(
        episode_id="100:ep01",
        anilist_id=100,
        episode_number=1.0,
        title="Episodio 01",
        airing_at_local_str="Dom 10:00",
        status="AGUARDANDO",
        airing_at_utc="2099-01-01T10:00:00Z",
    )
    vm_normal = apresentar_card_episodio(dto, TEMAS["escuro"], modo_dev=False)
    assert vm_normal.titulo_formatado == "Episódio 01"
    assert vm_normal.mostrar_barra_progresso is False
    assert vm_normal.progresso_texto == ""
    assert vm_normal.primario_texto == "Aguardando Exibição"
    assert vm_normal.primario_habilitado is False
    assert vm_normal.primario_acao == "nenhuma"
    assert vm_normal.dev_meta_texto is None

    vm_dev = apresentar_card_episodio(dto, TEMAS["escuro"], modo_dev=True)
    assert vm_dev.primario_texto == "Forçar Busca (Dev)"
    assert vm_dev.primario_habilitado is True
    assert vm_dev.primario_acao == "busca_forcada"
    assert vm_dev.dev_meta_texto is not None and "100:ep01" in vm_dev.dev_meta_texto


def test_apresentar_card_episodio_fluxos_download_reproducao_pt_e_erro() -> None:
    dto_dl = EpisodeViewDTO(
        episode_id="100:ep02",
        anilist_id=100,
        episode_number=2.0,
        title="Episodio 02",
        airing_at_local_str="Dom 10:00",
        status="BAIXANDO",
        download_progress=0.42,
    )
    vm_dl = apresentar_card_episodio(dto_dl, TEMAS["escuro"])
    assert vm_dl.progresso_texto == "Baixando 42%"
    assert vm_dl.primario_texto == "Em Processamento..."
    assert vm_dl.primario_habilitado is False

    dto_em_andamento = EpisodeViewDTO(
        episode_id="100:ep03",
        anilist_id=100,
        episode_number=3.0,
        title="Episodio 03",
        airing_at_local_str="Dom 10:00",
        status="EM_ANDAMENTO",
        playback_position_ms=600_000,
        duration_ms=1_400_000,
        processed_file_path="D:/Animes/ep03.mkv",
        fonte_legenda="TDL",
        pode_buscar_pt=True,
    )
    vm_play = apresentar_card_episodio(dto_em_andamento, TEMAS["escuro"], estado_busca_pt="BUSCANDO")
    assert vm_play.primario_texto == "Continuar (10:00)"
    assert vm_play.primario_habilitado is True
    assert vm_play.mostrar_recomecar is True
    assert vm_play.recomecar_texto == "Recomeçar do 00:00"
    assert vm_play.mostrar_barra_progresso is True
    assert vm_play.mostrar_retraduzir is True
    assert vm_play.mostrar_badge_pt is True and vm_play.badge_pt_texto == "[TDL PT]"
    assert vm_play.mostrar_btn_pt is True and vm_play.btn_pt_texto == "Buscando PT..."
    assert vm_play.btn_pt_habilitado is False

    dto_erro = EpisodeViewDTO(
        episode_id="100:ep04",
        anilist_id=100,
        episode_number=4.0,
        title="Episodio 04",
        airing_at_local_str="Dom 10:00",
        status="ERRO",
        error_message="Timeout no indexador",
        retry_count=2,
    )
    vm_erro = apresentar_card_episodio(dto_erro, TEMAS["escuro"], modo_dev=True)
    assert vm_erro.erro_texto == "Erro: Timeout no indexador"
    assert vm_erro.primario_texto == "Buscar Agora"
    assert vm_erro.mostrar_reset_erro is True
    assert vm_erro.reset_erro_habilitado is True


def test_apresentar_card_anime_variacoes() -> None:
    dto = AnimeSeasonCardDTO(
        anilist_id=200,
        canonical_title="Frieren",
        subtitle_romaji="Sousou no Frieren",
        studio="Madhouse",
        weekday_index=4,
        airing_time_local="12:00",
        next_episode_number=5,
        total_episodes=28,
        cover_local_path=None,
        is_tracked=True,
        is_delayed=False,
        synopsis_short="A" * 130,
    )
    vm = apresentar_card_anime(dto, TEMAS["claro"], modo_dev=True, dia_atual_idx=4)
    assert vm.titulo == "Frieren"
    assert vm.estudio_texto == "Madhouse"
    assert vm.exibe_hoje is True
    assert vm.horario_texto == "Hoje • 12:00"
    assert vm.badge_acompanhando == "Acompanhando"
    assert "Madhouse" in vm.meta_texto and "Sex 12:00" in vm.meta_texto
    assert vm.sinopse_texto.endswith("...") and len(vm.sinopse_texto) == 105
    assert vm.badge_texto == "Próx.: Ep. 05 / 28"
    assert vm.acao_texto == "Editar Perfil"
    assert vm.dev_id_texto == "AniList ID: 200"

    vm_atrasado = apresentar_card_anime(
        AnimeSeasonCardDTO(
            anilist_id=201,
            canonical_title="Obra Atrasada",
            subtitle_romaji=None,
            studio=None,
            weekday_index=9,
            airing_time_local="--:--",
            next_episode_number=None,
            total_episodes=None,
            cover_local_path=None,
            is_tracked=False,
            is_delayed=True,
            synopsis_short="",
        ),
        TEMAS["escuro"],
        modo_dev=False,
    )
    assert vm_atrasado.badge_texto == "Atrasado"
    assert vm_atrasado.acao_texto == "Acompanhar"
    assert vm_atrasado.badge_acompanhando is None
    assert vm_atrasado.sinopse_texto == "Sem sinopse disponível."
    assert vm_atrasado.dev_id_texto is None


def test_formatar_titulo_episodio_card_elimina_duplicacao() -> None:
    assert formatar_titulo_episodio_card(8.0, "Episodio 08") == "Episódio 08"
    assert formatar_titulo_episodio_card(8.0, "Episódio 8") == "Episódio 08"
    assert formatar_titulo_episodio_card(8.5, "Episode 8.5") == "Episódio 8.5"
    assert formatar_titulo_episodio_card(3.0, "O Inicio da Jornada") == "Ep. 03 — O Inicio da Jornada"
