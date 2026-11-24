"""Testes de regressao garantindo compatibilidade real de Enum/StrEnum na Presentation e UI."""
from __future__ import annotations

import pytest

from omnime.contratos_ui import EpisodeUiStatus, SearchProfileDTO, TrackedAnimeDTO
from omnime.domain.enums import (
    EpisodeStatus,
    FonteLegenda,
    MediaType,
    ModoDownload,
    RecapPolicy,
)
from omnime.domain.formatadores import LIMIAR_ASSISTIDO_RATIO
from omnime.domain.models import TrackedEpisode
from omnime.mapeadores_ui import converter_episodio_para_dto
from omnime.presentation.episode_card_presenter import apresentar_card_episodio
from omnime.presentation.sidebar_counters import calcular_contadores_sidebar
from omnime.presentation.watchlist_state import filtrar_episodios_watchlist


def _ep(
    ep_id: str,
    status: EpisodeStatus,
    airing_utc: str = "2020-01-01T12:00:00Z",
    pos_ms: int = 0,
    dur_ms: int = 0,
    is_watched: bool = False,
) -> TrackedEpisode:
    return TrackedEpisode(
        episode_id=ep_id,
        anilist_id=101,
        episode_number=1.0,
        airing_at_utc=airing_utc,
        status=status,
        playback_position_ms=pos_ms,
        duration_ms=dur_ms,
        is_watched=is_watched,
    )


def test_enums_de_dominio_e_ui_serializam_como_valor_puro() -> None:
    """Garante que str(enum) e f-strings retornam o valor puro sem prefixo de classe."""
    for membro in (
        *EpisodeUiStatus,
        *MediaType,
        *EpisodeStatus,
        *RecapPolicy,
        *FonteLegenda,
        *ModoDownload,
    ):
        assert str(membro) == membro.value
        assert f"{membro}" == membro.value
        assert isinstance(membro, str)


@pytest.mark.parametrize(
    ("status_dominio", "airing_utc", "pos_ms", "dur_ms", "badge_esperado", "texto_esperado", "habilitado_esperado"),
    [
        (EpisodeStatus.BAIXANDO, "2020-01-01T12:00:00Z", 0, 0, "BAIXANDO", "Em Processamento...", False),
        (EpisodeStatus.TRADUZINDO_LEGENDA, "2020-01-01T12:00:00Z", 0, 0, "TRADUZINDO", "Em Processamento...", False),
        (EpisodeStatus.NA_JANELA_DE_BUSCA, "2020-01-01T12:00:00Z", 0, 0, "BUSCANDO", "Buscar Agora", True),
        (EpisodeStatus.AGUARDANDO_EXIBICAO, "2099-01-01T12:00:00Z", 0, 0, "AGUARDANDO", "Aguardando Exibição", False),
        (EpisodeStatus.PRONTO_PARA_ASSISTIR, "2020-01-01T12:00:00Z", 0, 0, "PRONTO", "Assistir", True),
        (EpisodeStatus.EM_ANDAMENTO, "2020-01-01T12:00:00Z", 65000, 1200000, "EM_ANDAMENTO", "Continuar (01:05)", True),
        (EpisodeStatus.ATRASADO_OU_ERRO, "2020-01-01T12:00:00Z", 0, 0, "ERRO", "Buscar Agora", True),
    ],
)
def test_roundtrip_converter_para_presenter_com_enum_real(
    status_dominio: EpisodeStatus,
    airing_utc: str,
    pos_ms: int,
    dur_ms: int,
    badge_esperado: str,
    texto_esperado: str,
    habilitado_esperado: bool,
) -> None:
    dto = converter_episodio_para_dto(
        _ep("101:ep01", status_dominio, airing_utc=airing_utc, pos_ms=pos_ms, dur_ms=dur_ms),
        0.5,
    )
    vm = apresentar_card_episodio(dto)

    assert isinstance(dto.status, EpisodeUiStatus)
    assert vm.status_texto == badge_esperado
    assert "EPISODEUISTATUS" not in vm.status_texto
    assert vm.primario_texto == texto_esperado
    assert vm.primario_habilitado is habilitado_esperado


def test_presenter_arredondamento_limiar_assistido_respeita_constante() -> None:
    dur = 100000
    pos_abaixo = int(dur * (LIMIAR_ASSISTIDO_RATIO - 0.002))
    dto = converter_episodio_para_dto(
        _ep("101:ep02", EpisodeStatus.ASSISTIDO, pos_ms=pos_abaixo, dur_ms=dur, is_watched=True),
    )
    vm = apresentar_card_episodio(dto)
    assert dto.playback_ratio < LIMIAR_ASSISTIDO_RATIO
    assert vm.progresso_valor == pytest.approx(dto.playback_ratio)


def test_watchlist_state_e_contadores_sidebar_com_dtos_reais() -> None:
    dto_dl = converter_episodio_para_dto(_ep("101:ep01", EpisodeStatus.BAIXANDO), 0.4)
    dto_futuro = converter_episodio_para_dto(
        _ep("101:ep02", EpisodeStatus.AGUARDANDO_EXIBICAO, airing_utc="2099-01-01T12:00:00Z")
    )
    dto_pronto = converter_episodio_para_dto(_ep("101:ep03", EpisodeStatus.PRONTO_PARA_ASSISTIR))
    dto_em_and = converter_episodio_para_dto(_ep("101:ep04", EpisodeStatus.EM_ANDAMENTO))

    anime = TrackedAnimeDTO(
        anilist_id=101,
        canonical_title="Anime Enum",
        cover_local_path=None,
        total_episodes=12,
        profile=SearchProfileDTO(),
        episodes=(dto_dl, dto_futuro, dto_pronto, dto_em_and),
    )

    contadores = calcular_contadores_sidebar(24, [anime])
    assert contadores.total_grade == 24
    assert contadores.total_watchlist == 1
    assert contadores.downloads == 1
    assert contadores.em_andamento == 2

    filtrados_dl = filtrar_episodios_watchlist(anime, "downloads", "")
    assert [e.episode_id for e in filtrados_dl] == ["101:ep01"]

    filtrados_and = filtrar_episodios_watchlist(anime, "em_andamento", "")
    assert [e.episode_id for e in filtrados_and] == ["101:ep03", "101:ep04"]


def test_card_episodio_widget_renderiza_enum_baixando_e_futuro(shared_tk_root) -> None:
    if shared_tk_root is None:
        pytest.skip("Tk indisponivel neste ambiente.")

    from omnime.ui.ctk.card_episodio import CardEpisodio

    dto_dl = converter_episodio_para_dto(_ep("101:ep01", EpisodeStatus.BAIXANDO), 0.25)
    card_dl = CardEpisodio(shared_tk_root, dto_dl)
    assert card_dl.lbl_badge.cget("text") == "BAIXANDO"
    assert card_dl.btn_primario.cget("text") == "Em Processamento..."
    assert str(card_dl.btn_primario.cget("state")) == "disabled"
    assert card_dl._gestor_pt.estado_busca == "NEUTRO"
    assert card_dl._gestor_pt.texto_vermelho == "Nao Encontrado"

    dto_futuro = converter_episodio_para_dto(
        _ep("101:ep02", EpisodeStatus.AGUARDANDO_EXIBICAO, airing_utc="2099-01-01T12:00:00Z")
    )
    card_dl.atualizar_dados(dto_futuro, forcar=True)
    assert card_dl.lbl_badge.cget("text") == "AGUARDANDO"
    assert card_dl.btn_primario.cget("text") == "Aguardando Exibição"
    assert str(card_dl.btn_primario.cget("state")) == "disabled"
    card_dl.destroy()
