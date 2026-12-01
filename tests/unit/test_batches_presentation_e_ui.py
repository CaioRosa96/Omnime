"""Testes de regressao para apresentacao Zero-GUI e componentes CTk de Batches."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock

from omnime.controlador import ControladorApp
from omnime.domain.enums import EpisodeStatus
from omnime.domain.models import PostProcessResult, SearchProfile, TrackedEpisode, TrackedMedia
from omnime.orquestrador import OrquestradorOmnime
from omnime.presentation.contracts import BatchReconciliationResultDTO, EpisodeViewDTO, SearchProfileDTO
from omnime.presentation.episode_card_presenter import apresentar_card_episodio
from omnime.presentation.mappers import montar_watchlist_dtos
from omnime.presentation.profile_options import (
    construir_perfil_edicao,
    construir_perfil_selecao_download,
    preferir_batch_padrao_por_modo,
    resolver_preferir_batch_dto,
)
from omnime.presentation.theme_tokens import TEMAS
from omnime.repositories.sqlite_repository import RepositorioSqlite
from tests.fakes.fake_adapters import FakeDownloader, FakeIndexer, FakeMetadata, FakePlayer, FakePostProcessor
from tests.fakes.fake_view import FakeView


def test_profile_options_defaults_coerentes_por_modo() -> None:
    """Default coerente: ON_DEMAND -> False, FAIXA -> True, PADRAO -> True, respeitando escolha explicita."""
    assert preferir_batch_padrao_por_modo("ON_DEMAND") is False
    assert preferir_batch_padrao_por_modo("FAIXA") is True
    assert preferir_batch_padrao_por_modo("PADRAO") is True

    assert resolver_preferir_batch_dto(SearchProfileDTO(modo_download="ON_DEMAND")) is False
    assert resolver_preferir_batch_dto(SearchProfileDTO(modo_download="ON_DEMAND", preferir_batch=True)) is True
    assert resolver_preferir_batch_dto(SearchProfileDTO(modo_download="PADRAO", preferir_batch=False)) is False

    dto_sel_od = construir_perfil_selecao_download(None, "ON_DEMAND", "1", "12", "1080p", "Qualquer")
    assert dto_sel_od.preferir_batch is False
    dto_sel_faixa = construir_perfil_selecao_download(None, "FAIXA", "1", "12", "1080p", "Qualquer")
    assert dto_sel_faixa.preferir_batch is True

    dto_edit = construir_perfil_edicao(
        dto_sel_od, "SubsPlease", "1080p", "x264", "pt-br", "ignorar", False, "", "1", preferir_batch=True
    )
    assert dto_edit.preferir_batch is True


def test_montar_watchlist_dtos_marca_em_batch_e_presenter_exibe_rotulo_batch() -> None:
    """Marca em_batch=True quando >= 2 episodios da obra compartilham torrent_hash."""
    obra = TrackedMedia(anilist_id=8001, canonical_title="Clevatess II", profile=SearchProfile())
    h_batch = "a" * 40
    h_unico = "b" * 40
    eps = [
        TrackedEpisode("8001:ep01", 8001, 1.0, "2026-11-15T10:00:00Z", status=EpisodeStatus.BAIXANDO, torrent_hash=h_batch),
        TrackedEpisode("8001:ep02", 8001, 2.0, "2026-11-15T10:00:00Z", status=EpisodeStatus.BAIXANDO, torrent_hash=h_batch),
        TrackedEpisode("8001:ep03", 8001, 3.0, "2026-11-15T10:00:00Z", status=EpisodeStatus.BAIXANDO, torrent_hash=h_unico),
    ]
    watchlist = montar_watchlist_dtos([obra], {8001: eps}, progresso_por_episodio={"8001:ep01": 0.64, "8001:ep03": 0.30})
    ep1_dto, ep2_dto, ep3_dto = watchlist[0].episodes
    assert ep1_dto.em_batch is True and ep2_dto.em_batch is True
    assert ep3_dto.em_batch is False

    vm_batch = apresentar_card_episodio(ep1_dto, TEMAS["escuro"])
    vm_unico = apresentar_card_episodio(ep3_dto, TEMAS["escuro"])
    assert vm_batch.progresso_texto == "Baixando pacote (Batch) 64%"
    assert vm_unico.progresso_texto == "Baixando 30%"


def test_controlador_reconciliar_batch_obra_entrega_dto(tmp_path: Path) -> None:
    """ControladorApp expoe reconciliar_batch_obra e retorna BatchReconciliationResultDTO."""
    repo = RepositorioSqlite(str(tmp_path / "ctrl_reconcile.db"))
    lib_dir = tmp_path / "Bib"
    pp = FakePostProcessor()
    pp.processar_episodio = lambda req: PostProcessResult(True, 2, True, False, req.input_mkv_path)  # type: ignore[method-assign]
    orq = OrquestradorOmnime(
        repo=repo,
        metadata=FakeMetadata(),
        indexer=FakeIndexer(),
        downloader=FakeDownloader(),
        post_processor=pp,
        player=FakePlayer(),
        library_dir=str(lib_dir),
    )
    view = FakeView()
    ctrl = ControladorApp(view, orq, executor_assincrono=False, caminho_env=str(tmp_path / ".env"))

    pasta_batch = lib_dir / "_temp_downloads" / "Clevatess II" / "Clevatess S02 Batch Multi-Sub"
    pasta_batch.mkdir(parents=True)
    (pasta_batch / "Clevatess S02E01.mkv").write_bytes(b"ep1")
    (pasta_batch / "Clevatess S02E02.mkv").write_bytes(b"ep2")

    passado = (datetime.now(UTC) - timedelta(hours=3)).isoformat()
    repo.salvar_obra(8002, "Clevatess II", SearchProfile())
    repo.salvar_episodio(TrackedEpisode("8002:ep01", 8002, 1.0, passado, status=EpisodeStatus.NA_JANELA_DE_BUSCA))
    repo.salvar_episodio(TrackedEpisode("8002:ep02", 8002, 2.0, passado, status=EpisodeStatus.NA_JANELA_DE_BUSCA))

    resultados: list[BatchReconciliationResultDTO] = []
    ctrl.reconciliar_batch_obra(8002, resultados.append)
    assert len(resultados) == 1
    assert resultados[0].anilist_id == 8002
    assert resultados[0].episodios_vinculados == 2
    ctrl.on_closing()


def test_modais_e_bloco_watchlist_qt_switches_batch_e_feedback_inline(qapp_qt) -> None:
    """Valida switches preferir_batch nos modais Qt e acao Reconciliar Batch no BlocoAnimeWatchlistQt."""
    from omnime.presentation.contracts import TrackedAnimeDTO
    from omnime.ui.pyside6.bloco_anime_watchlist import BlocoAnimeWatchlistQt
    from omnime.ui.pyside6.modal_perfil_anime import ModalPerfilAnimeQt
    from omnime.ui.pyside6.modal_selecao_download import ModalSelecaoDownloadQt

    modal_sel = ModalSelecaoDownloadQt(None, "Clevatess II", total_episodes=13)
    try:
        assert modal_sel.chk_preferir_batch.isChecked() is False  # default ON_DEMAND -> False
        modal_sel.selecionar_modo("PADRAO")
        assert modal_sel.chk_preferir_batch.isChecked() is True  # ao mudar para PADRAO -> True
        dto_confirmado = modal_sel.obter_perfil_construido()
        assert dto_confirmado.preferir_batch is True
    finally:
        modal_sel.close()

    modal_perfil = ModalPerfilAnimeQt(
        None, 8003, "Clevatess II", SearchProfileDTO(modo_download="ON_DEMAND", preferir_batch=False)
    )
    try:
        assert modal_perfil.chk_preferir_batch.isChecked() is False
        modal_perfil.chk_preferir_batch.setChecked(True)
        assert modal_perfil.obter_perfil_construido().preferir_batch is True
    finally:
        modal_perfil.close()

    ctrl_mock = MagicMock()
    ctrl_mock.reconciliar_batch_obra.side_effect = lambda aid, cb: cb(
        BatchReconciliationResultDTO(aid, 3, 1, 2, 0, "Batch reconciliado: 1 corrigido, 2 TDL->PT.")
    )
    anime_dto = TrackedAnimeDTO(
        anilist_id=8003,
        canonical_title="Clevatess II",
        cover_local_path=None,
        total_episodes=13,
        profile=SearchProfileDTO(),
        episodes=(
            EpisodeViewDTO("8003:ep01", 8003, 1.0, "Episodio 01", "Dom 10:00", "BAIXANDO", 0.5, em_batch=True),
        ),
    )
    bloco = BlocoAnimeWatchlistQt(None, anime=anime_dto, on_reconcile_batch=ctrl_mock.reconciliar_batch_obra)
    try:
        bloco._acao_reconciliar_batch.trigger()
        ctrl_mock.reconciliar_batch_obra.assert_called_once()
        assert "Batch reconciliado" in bloco.lbl_feedback_batch.text()
    finally:
        bloco.close()


def test_bloco_watchlist_titulo_longo_mantem_acoes_visiveis(qapp_qt) -> None:
    """Regressao: titulo extenso nao pode empurrar menu Mais/Pasta/Editar para fora do bloco Qt."""
    from PySide6.QtWidgets import QVBoxLayout, QWidget

    from omnime.presentation.contracts import TrackedAnimeDTO
    from omnime.presentation.theme_tokens import TEMAS
    from omnime.ui.pyside6.bloco_anime_watchlist import BlocoAnimeWatchlistQt

    titulo_longo = (
        'Tsuihou Sareta Cheat Fuyo Majutsushi wa Kimama na Second Life wo Ouka Suru.: '
        'Ore wa Buki dake ja Naku, Arayuru Mono ni "Kyouka Point" wo Fuyo Dekiru node'
    )
    anime_longo = TrackedAnimeDTO(
        anilist_id=9901,
        canonical_title=titulo_longo,
        cover_local_path=None,
        total_episodes=12,
        profile=SearchProfileDTO(),
        episodes=(
            EpisodeViewDTO("9901:ep08", 9901, 8.0, "Episodio 08", "Ter 24/11 12:00", "BAIXANDO", 0.0),
        ),
    )

    container = QWidget()
    container.setFixedWidth(900)
    layout = QVBoxLayout(container)
    try:
        bloco = BlocoAnimeWatchlistQt(container, anime=anime_longo)
        layout.addWidget(bloco)
        bloco.atualizar_cabecalho(anime_longo, 12, True, False)
        container.show()
        qapp_qt.processEvents()

        limite_direito = container.width()
        for btn in (bloco.btn_mais, bloco.btn_editar, bloco.btn_expandir, bloco.btn_pasta_obra, bloco.btn_recolher):
            pos_dir = btn.mapTo(container, btn.rect().topRight()).x()
            assert btn.width() > 20
            assert pos_dir <= limite_direito
        assert bloco.lbl_titulo.wordWrap() is True

        bloco.aplicar_tema(TEMAS["claro"])
        assert bloco._paleta_atual == TEMAS["claro"]
    finally:
        container.close()
