"""Testes unitarios de Progressive Disclosure nos modais e recuperacao Just-in-Time."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QApplication

from omnime.controlador_episodios import ControladorEpisodios
from omnime.domain.enums import EpisodeStatus
from omnime.domain.models import SearchProfile, TrackedEpisode
from omnime.orquestrador import OrquestradorOmnime
from omnime.presentation.contracts import AppConfigDTO, EpisodeViewDTO, SystemStatusDTO
from omnime.presentation.episode_card_presenter import apresentar_card_episodio
from omnime.ui.pyside6.banner_onboarding_qt import BannerOnboardingQt
from omnime.ui.pyside6.card_episodio import CardEpisodioQt
from omnime.ui.pyside6.modal_config import ModalConfiguracoesQt
from omnime.ui.pyside6.modal_perfil_anime import ModalPerfilAnimeQt
from omnime.ui.pyside6.modal_selecao_download import ModalSelecaoDownloadQt
from prototipo_interface_omnime import MockControladorApp
from tests.fakes import (
    FakeDownloader,
    FakeIndexer,
    FakeMetadata,
    FakePlayer,
    FakePostProcessor,
    FakeRepository,
    FakeView,
)


def test_banner_onboarding_qt_e_alerta_player() -> None:
    _ = QApplication.instance() or QApplication(["Omnime"])
    eventos: list[str] = []
    banner = BannerOnboardingQt(
        on_prepare_all=lambda prog, fim: (
            eventos.append("preparar"),
            prog(0.5, "Instalando..."),
            fim(True, "Pronto"),
        ),
        on_open_integrations=lambda: eventos.append("config"),
        on_dismiss=lambda: eventos.append("ocultar"),
    )
    banner.atualizar_status(SystemStatusDTO(False, False, False, True), dispensado=False)
    assert banner.isHidden() is False
    assert banner.frame_onboarding.isHidden() is False

    banner.btn_config_manual.click()
    banner.btn_preparar_tudo.click()
    assert eventos == ["config", "preparar"]

    banner.atualizar_status(SystemStatusDTO(True, True, True, True), dispensado=False)
    assert banner.frame_onboarding.isHidden() is True
    assert banner.isHidden() is True

    banner.exibir_alerta_player_ausente()
    assert banner.isHidden() is False
    assert banner.frame_player_ausente.isHidden() is False

    banner.btn_ocultar.click()
    assert "ocultar" in eventos
    banner.close()


def test_progressive_disclosure_modais_geral_sidecar_selecao_e_perfil(tmp_path: Path) -> None:
    _ = QApplication.instance() or QApplication(["Omnime"])
    lib_sem_legado = tmp_path / "BibNova"
    lib_sem_legado.mkdir()

    cfg = AppConfigDTO(
        library_dir=str(lib_sem_legado),
        tradutor_exe_path="",
        mpchc_exe_path="",
        qb_url="http://127.0.0.1:18080",
        qb_username="omnime",
        qb_password="",
    )
    ctrl = MockControladorApp(FakeView())
    modal_cfg = ModalConfiguracoesQt(config_atual=cfg, controller=ctrl)
    try:
        assert modal_cfg.secao_avancada_geral.expandida is False
        assert modal_cfg.secao_avancada_geral.conteudo.isHidden() is True
        modal_cfg.secao_avancada_geral.alternar()
        assert modal_cfg.secao_avancada_geral.expandida is True
        assert modal_cfg.secao_avancada_geral.conteudo.isHidden() is False
    finally:
        modal_cfg.close()

    modal_sel = ModalSelecaoDownloadQt(anime_title="Frieren", total_episodes=28)
    try:
        assert "Econômico" in modal_sel.radio_on_demand.text()
        assert modal_sel.secao_avancada.expandida is False
        assert "1080p" in modal_sel.secao_avancada.lbl_resumo.text()
        modal_sel.secao_avancada.alternar()
        assert modal_sel.secao_avancada.expandida is True
    finally:
        modal_sel.close()

    modal_perf = ModalPerfilAnimeQt(anilist_id=1, title="Frieren")
    try:
        assert modal_perf.secao_avancada.expandida is False
        modal_perf.secao_avancada.alternar()
        assert modal_perf.secao_avancada.expandida is True
    finally:
        modal_perf.close()


def test_recuperacao_just_in_time_erro_comum_e_player_ausente(tmp_path: Path) -> None:
    _ = QApplication.instance() or QApplication(["Omnime"])
    dto_erro = EpisodeViewDTO(
        episode_id="500:ep01",
        anilist_id=500,
        episode_number=1.0,
        title="Episódio 01",
        airing_at_local_str="Dom 10:00",
        status="ERRO",
        error_message="Timeout no Nyaa",
    )
    vm_comum = apresentar_card_episodio(dto_erro, modo_dev=False)
    assert vm_comum.primario_texto == "Tentar Novamente"
    assert vm_comum.primario_acao == "tentar_novamente"

    chamadas: list[str] = []
    card = CardEpisodioQt(
        dto=dto_erro,
        on_reset_error=lambda eid: chamadas.append(f"reset:{eid}"),
        on_trigger_search=lambda eid, ff: chamadas.append(f"busca:{eid}:{ff}"),
        modo_desenvolvedor=False,
    )
    card.btn_primario.click()
    assert chamadas == ["reset:500:ep01", "busca:500:ep01:False"]
    card.close()

    repo = FakeRepository()
    repo.salvar_obra(500, "Obra", SearchProfile())
    repo.salvar_episodio(
        TrackedEpisode("500:ep01", 500, 1.0, "2020-01-01T00:00:00Z", status=EpisodeStatus.PRONTO_PARA_ASSISTIR)
    )
    player_ausente = FakePlayer()
    player_ausente.esta_disponivel = lambda: False  # type: ignore[method-assign]
    orq = OrquestradorOmnime(
        repo=repo,
        metadata=FakeMetadata(),
        indexer=FakeIndexer(),
        downloader=FakeDownloader(),
        post_processor=FakePostProcessor(),
        player=player_ausente,
        library_dir=str(tmp_path / "Bib"),
    )
    view = FakeView()
    ctrl_ep = ControladorEpisodios(
        orquestrador=orq,
        view=view,
        executar_tarefa=lambda fn, _ctx: fn(),
        log_ui=view.log,
        get_settings=lambda: AppConfigDTO("", "", "", "", "", ""),
        caminho_env=str(tmp_path / ".env"),
        assincrono=False,
    )
    ctrl_ep.play_episode("500:ep01")
    assert view.player_missing_prompts == 1
