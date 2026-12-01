"""Testes unitarios da blindagem v1.1.0 (ciclo de vida Qt, reuso in-place, concorrencia e UX inline)."""
from __future__ import annotations

import os
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from typing import Any
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication, QMessageBox, QWidget

from omnime.controlador import ControladorApp
from omnime.controlador_catalogo import ControladorCatalogo
from omnime.domain.enums import EpisodeStatus
from omnime.domain.models import SearchProfile, SeasonCatalogEntry, TrackedEpisode
from omnime.events import EpisodioAtualizado
from omnime.infra.config_store import EnvJsonConfigStore
from omnime.orquestrador import OrquestradorOmnime
from omnime.preferencias_portateis import PreferenciasPortateis
from omnime.presentation.contracts import (
    AnimeSeasonCardDTO,
    BatchReconciliationResultDTO,
    DiagnosticoSistemaDTO,
    EpisodeViewDTO,
    ReleaseCandidateDTO,
    SearchProfileDTO,
    TrackedAnimeDTO,
)
from omnime.presentation.theme_tokens import TEMAS
from omnime.repositories.sqlite_repository import RepositorioSqlite
from omnime.ui.factory import criar_interface
from omnime.ui.pyside6.app import InterfaceGraficaQt
from omnime.ui.pyside6.card_episodio import CardEpisodioQt
from omnime.ui.pyside6.modal_busca_global import ModalBuscaGlobalQt
from omnime.ui.pyside6.modal_ferramentas_dev import ModalFerramentasDevQt
from omnime.ui.pyside6.seguranca_qt import widget_qt_valido
from omnime.ui.pyside6.tema_qss import gerar_qss_tema
from prototipo_interface_omnime import MockControladorApp
from tests.fakes import FakeDownloader, FakeIndexer, FakeMetadata, FakePlayer, FakePostProcessor, FakeView


@pytest.fixture
def app_qt() -> InterfaceGraficaQt:
    """Instancia isolada de InterfaceGraficaQt para os testes da camada Qt."""
    view = criar_interface("pyside6", tema_inicial="escuro")
    assert isinstance(view, InterfaceGraficaQt)
    yield view
    view.close()
    QApplication.processEvents()


def test_boot_unico_run_nao_reagenda_load_initial_data(
    app_qt: InterfaceGraficaQt, monkeypatch: pytest.MonkeyPatch
) -> None:
    """InterfaceGraficaQt.run nao deve duplicar o agendamento feito por Omnime.py."""
    ctrl = MagicMock()
    app_qt.set_controller(ctrl)
    agendamentos: list[Any] = []
    monkeypatch.setattr(app_qt, "schedule", lambda delay, cb: agendamentos.append((delay, cb)))
    monkeypatch.setattr(app_qt, "show", lambda: None)
    monkeypatch.setattr(app_qt._app_qt, "exec", lambda: 0)

    app_qt.run()

    assert agendamentos == []
    ctrl.load_initial_data.assert_not_called()


def test_watchlist_reuso_inplace_e_atualizacao_bloco_recolhido(app_qt: InterfaceGraficaQt) -> None:
    """Re-renderizar watchlist preserva blocos/cards vivos, feedback de batch e atualiza bloco recolhido."""
    ep1 = EpisodeViewDTO("500:ep01", 500, 1.0, "Episodio 01", "Seg 10:00", "PRONTO", 1.0, processed_file_path="E:/ep01.mkv", file_size_bytes=512)
    ep2 = EpisodeViewDTO("500:ep02", 500, 2.0, "Episodio 02", "Seg 10:00", "BAIXANDO", 0.5)
    anime = TrackedAnimeDTO(
        anilist_id=500,
        canonical_title="Anime Reuso Teste",
        cover_local_path=None,
        total_episodes=12,
        profile=SearchProfileDTO(),
        episodes=(ep1, ep2),
        disk_usage_bytes=512,
        watched_disk_usage_bytes=0,
    )

    painel = app_qt.painel_watchlist
    painel._on_reconcile_batch = lambda aid, cb: cb(
        BatchReconciliationResultDTO(aid, 1, 1, 0, 1, "Batch reconciliado com sucesso.")
    )
    painel.renderizar_watchlist([anime])
    QApplication.processEvents()

    bloco_inicial = painel._blocos_anime[0]
    card_inicial = painel._cards_episodios["500:ep02"]
    bloco_inicial._acao_reconciliar_batch.trigger()
    assert "Batch reconciliado com sucesso." in bloco_inicial.lbl_feedback_batch.text()

    # Nova renderizacao com progresso atualizado preserva instancia e feedback
    ep2_prog = replace(ep2, download_progress=0.8)
    anime_prog = replace(anime, episodes=(ep1, ep2_prog))
    painel.renderizar_watchlist([anime_prog])
    QApplication.processEvents()

    assert painel._blocos_anime[0] is bloco_inicial
    assert painel._cards_episodios["500:ep02"] is card_inicial
    assert card_inicial.dto.download_progress == pytest.approx(0.8)
    assert "Batch reconciliado com sucesso." in bloco_inicial.lbl_feedback_batch.text()

    # Recolhe bloco e atualiza episodio -> resumo e espaco em disco atualizam ao vivo
    bloco_inicial.btn_recolher.click()
    QApplication.processEvents()
    assert bloco_inicial.recolhido is True
    assert bloco_inicial.frame_limpeza.isHidden() is True

    ep1_assistido = replace(
        ep1,
        status="ASSISTIDO",
        is_watched=True,
        anime_disk_usage_bytes=2048,
        anime_watched_disk_usage_bytes=2048,
    )
    painel.atualizar_episodio_card(ep1_assistido)
    QApplication.processEvents()

    assert bloco_inicial.anime is not None
    assert bloco_inicial.anime.disk_usage_bytes == 2048
    assert "2.00 KB" in bloco_inicial.lbl_resumo_metricas.text()
    assert not any("2.00 KB" in c.text() for c in bloco_inicial._chips_perfil)
    assert not bloco_inicial.frame_limpeza.isHidden()


def test_confirmacoes_inline_remover_e_buscar_pt_sem_qmessagebox(
    app_qt: InterfaceGraficaQt, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Remover anime e Buscar PT operam 100% inline sem popups QMessageBox bloqueantes."""
    for fn in ("question", "warning"):
        monkeypatch.setattr(
            QMessageBox,
            fn,
            lambda *a, _fn=fn, **kw: pytest.fail(f"QMessageBox.{_fn} nao deve ser aberto no fluxo inline"),
        )

    removidos: list[int] = []
    anime = TrackedAnimeDTO(
        anilist_id=777,
        canonical_title="Anime Inline",
        cover_local_path=None,
        total_episodes=12,
        profile=SearchProfileDTO(),
        episodes=(),
    )
    painel = app_qt.painel_watchlist
    painel._on_remove_anime = lambda a: removidos.append(a.anilist_id)
    painel.renderizar_watchlist([anime])
    QApplication.processEvents()

    bloco = painel._blocos_anime[0]
    bloco._acao_remover.trigger()
    assert not bloco.frame_confirma_remocao.isHidden()
    assert removidos == []

    bloco.btn_cancelar_remocao.click()
    assert bloco.frame_confirma_remocao.isHidden()
    assert removidos == []

    bloco._acao_remover.trigger()
    bloco.btn_confirmar_remocao.click()
    assert removidos == [777]

    # Fluxo inline de Buscar PT no CardEpisodioQt
    cand = ReleaseCandidateDTO(
        raw_title="[FansubBR] Anime - 01 [PT-BR] [1080p].mkv",
        parsed_title="Anime",
        episode_number=1.0,
        is_recap=False,
        group="FansubBR",
        resolution="1080p",
        codec="x264",
        magnet_url="magnet:?xt=urn:btih:1234",
        torrent_hash="1234",
        pub_date_utc="",
        has_pt_sub=True,
    )
    confirmados: list[tuple[str, ReleaseCandidateDTO]] = []
    cancelados: list[str] = []
    modo_resultado: dict[str, Any] = {"cand": None, "erro": "Sem conexao Nyaa"}

    def _buscar_pt(eid: str, cb: Any) -> None:
        cb(modo_resultado["cand"], modo_resultado["erro"])

    dto_ep = EpisodeViewDTO(
        episode_id="777:ep01",
        anilist_id=777,
        episode_number=1.0,
        title="Episodio 01",
        airing_at_local_str="Hoje",
        status="PRONTO",
        fonte_legenda="TDL",
        pode_buscar_pt=True,
    )
    card = CardEpisodioQt(
        app_qt,
        dto=dto_ep,
        on_search_pt=_buscar_pt,
        on_confirm_pt=lambda eid, c: confirmados.append((eid, c)),
        on_cancel_pt=cancelados.append,
    )
    # 1) Erro exibido inline sem QMessageBox.warning
    card.btn_pt.click()
    gestor = card._gestor_pt
    assert not gestor.frame_confirmacao.isHidden()
    assert "Sem conexao Nyaa" in gestor.lbl_mensagem_pt.text()
    assert gestor.btn_confirmar_pt.isHidden()
    gestor.btn_cancelar_pt.click()
    assert cancelados == []

    # 2) Candidato encontrado -> cancelar chama on_cancel_pt
    card.btn_pt.click()  # restaura estado neutro apos erro
    modo_resultado = {"cand": cand, "erro": None}
    card.btn_pt.click()
    assert not gestor.frame_confirmacao.isHidden()
    assert "FansubBR" in gestor.lbl_mensagem_pt.text()
    assert not gestor.btn_confirmar_pt.isHidden()
    gestor.btn_cancelar_pt.click()
    assert cancelados == ["777:ep01"]

    # 3) Confirmar chama on_confirm_pt
    card.btn_pt.click()
    gestor.btn_confirmar_pt.click()
    assert confirmados == [("777:ep01", cand)]
    card.close()


def test_sync_season_descarta_resposta_fora_de_ordem_com_sync_seq() -> None:
    """Respostas antigas de sync_season nao sobrescrevem a temporada mais recente."""
    orq = MagicMock()
    entrou_primeira = threading.Event()
    liberar_primeira = threading.Event()
    item_antigo = SeasonCatalogEntry(anilist_id=10, canonical_title="Temporada Antiga")
    item_novo = SeasonCatalogEntry(anilist_id=20, canonical_title="Temporada Nova")

    def _sincronizar_temporada(
        season: str | None = None,
        year: int | None = None,
        usar_cache_se_disponivel: bool = False,
    ) -> list[SeasonCatalogEntry]:
        _ = usar_cache_se_disponivel
        if season == "WINTER":
            entrou_primeira.set()
            liberar_primeira.wait(timeout=3.0)
            return [item_antigo]
        return [item_novo]

    orq.sincronizar_temporada.side_effect = _sincronizar_temporada
    orq.obter_sinopse_traduzida_cache.return_value = None
    view = FakeView()
    with ThreadPoolExecutor(max_workers=2) as pool_io, ThreadPoolExecutor(max_workers=1) as pool_capas:
        ctrl = ControladorCatalogo(
            orquestrador=orq,
            view=view,
            pool_capas=pool_capas,
            executar_tarefa=lambda fn, _ctx: pool_io.submit(fn),
            renderizar_watchlist_ui=lambda: None,
            log_ui=lambda _m: None,
            refresh_system_status=lambda: None,
            assincrono=False,
        )
        ctrl.sync_season("WINTER", 2024, forcar_rede=True)
        assert entrou_primeira.wait(timeout=2.0)
        ctrl.sync_season("SPRING", 2026, forcar_rede=True)
        liberar_primeira.set()

    assert [c.anilist_id for c in ctrl.season_cards_cache] == [20]
    assert [c.anilist_id for c in view.season_cards] == [20]


def test_busca_global_atualiza_tracked_e_parent_e_grade_poda_120_cards(
    app_qt: InterfaceGraficaQt,
) -> None:
    """ModalBuscaGlobal usa pai adequado, atualiza is_tracked ao vivo e Grade mantem <= 120 cards."""
    ctrl = MockControladorApp(app_qt)
    app_qt.set_controller(ctrl)
    dto_busca = AnimeSeasonCardDTO(
        anilist_id=888,
        canonical_title="Anime Busca Parent",
        subtitle_romaji=None,
        studio="Mappa",
        weekday_index=1,
        airing_time_local="12:00",
        next_episode_number=1,
        total_episodes=12,
        cover_local_path=None,
        is_tracked=False,
    )
    app_qt._modais.abrir_busca_global("Busca")
    modal_busca = app_qt._modais._modal_busca
    assert modal_busca is not None
    modal_busca.show()
    modal_busca._ao_receber_resultados([dto_busca])
    QApplication.processEvents()

    assert modal_busca._cards[0].btn_acao.text() == "Acompanhar"
    app_qt._modais.abrir_selecao_download(dto_busca, parent_override=modal_busca)
    modal_sel = app_qt._modais._modal_ativo
    assert modal_sel is not None
    assert modal_sel.parent() is modal_busca

    modal_sel._confirmar()
    assert modal_busca._cards[0].dto.is_tracked is True
    assert modal_busca._cards[0].btn_acao.text() == "Editar Perfil"

    # Poda LRU de Grade Semanal acima de 120 cards
    painel_grade = app_qt.painel_grade
    painel_grade.selecionar_dia("Todos")
    lote1 = [
        AnimeSeasonCardDTO(aid, f"Anime {aid}", None, None, 0, "10:00", 1, 12, None)
        for aid in range(1, 90)
    ]
    painel_grade.renderizar_grade(lote1)
    QApplication.processEvents()
    lote2 = [
        AnimeSeasonCardDTO(aid, f"Anime {aid}", None, None, 0, "10:00", 1, 12, None)
        for aid in range(100, 190)
    ]
    painel_grade.renderizar_grade(lote2)
    QApplication.processEvents()
    assert len(painel_grade._cards_por_id) <= 120


def test_seguranca_widget_qt_valido_config_store_sem_environ_e_qss_sem_pt(
    tmp_path, monkeypatch: pytest.MonkeyPatch, app_qt: InterfaceGraficaQt
) -> None:
    """Valida guard C++/Qt, salvar_tema sem os.environ, re-traducao ao ativar e QSS em px."""
    w = QWidget()
    assert widget_qt_valido(w) is True
    w.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert widget_qt_valido(w) is False

    # Callbacks em modais descartados nao levantam RuntimeError
    ctrl_mock = MagicMock()
    modal_dev = ModalFerramentasDevQt(app_qt, controller=ctrl_mock)
    modal_dev.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    modal_dev._ao_receber_diagnostico(DiagnosticoSistemaDTO())

    modal_busca = ModalBuscaGlobalQt(app_qt)
    modal_busca.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    modal_busca._ao_receber_resultados([])

    # EnvJsonConfigStore + ControladorConfiguracao.salvar_tema nao mutam os.environ
    monkeypatch.delenv("OMNIME_TEMA", raising=False)
    store = EnvJsonConfigStore(diretorio_execucao=str(tmp_path), diretorio_projeto=str(tmp_path))
    store.salvar_tema("ms_dos")
    assert "OMNIME_TEMA" not in os.environ
    assert PreferenciasPortateis.carregar(str(tmp_path / "preferencias.json")).get("OMNIME_TEMA") == "ms_dos"

    # Reativar auto_translate_synopses re-emite season_cards_cache para traducao imediata
    orq = OrquestradorOmnime(
        repo=RepositorioSqlite(str(tmp_path / "cfg_tr.db")),
        metadata=FakeMetadata(),
        indexer=FakeIndexer(),
        downloader=FakeDownloader(),
        post_processor=FakePostProcessor(),
        player=FakePlayer(),
        library_dir=str(tmp_path / "Bib"),
        config_store=store,
    )
    view = FakeView()
    ctrl_app = ControladorApp(view, orq, executor_assincrono=False, config_store=store)
    try:
        card_teste = AnimeSeasonCardDTO(
            anilist_id=321,
            canonical_title="Teste Sinopse",
            subtitle_romaji=None,
            studio=None,
            weekday_index=0,
            airing_time_local="10:00",
            next_episode_number=1,
            total_episodes=12,
            cover_local_path=None,
            synopsis_short="English synopsis.",
        )
        ctrl_app._season_cards_cache = [card_teste]
        view.season_cards.clear()

        cfg_off = replace(ctrl_app.get_current_settings(), auto_translate_synopses=False)
        ctrl_app.save_settings(cfg_off)
        assert view.season_cards == []

        cfg_on = replace(cfg_off, auto_translate_synopses=True)
        ctrl_app.save_settings(cfg_on)
        assert view.season_cards == [card_teste]
    finally:
        ctrl_app.on_closing()

    # EpisodioAtualizado no ControladorApp propaga espaco atualizado
    orq2 = OrquestradorOmnime(
        repo=RepositorioSqlite(str(tmp_path / "ev_esp.db")),
        metadata=FakeMetadata(),
        indexer=FakeIndexer(),
        downloader=FakeDownloader(),
        post_processor=FakePostProcessor(),
        player=FakePlayer(),
        library_dir=str(tmp_path / "Bib2"),
        config_store=store,
    )
    view2 = FakeView()
    ctrl2 = ControladorApp(view2, orq2, executor_assincrono=False, config_store=store)
    try:
        vid = tmp_path / "Bib2" / "Anime Espaco" / "ep01.mkv"
        vid.parent.mkdir(parents=True, exist_ok=True)
        vid.write_bytes(b"x" * 2048)
        orq2.repo.salvar_obra(901, "Anime Espaco", SearchProfile())
        ep_dom = TrackedEpisode(
            "901:ep01",
            901,
            1.0,
            "2026-11-15T15:00:00Z",
            status=EpisodeStatus.ASSISTIDO,
            is_watched=True,
            processed_file_path=str(vid),
        )
        orq2.repo.salvar_episodio(ep_dom)
        ctrl2._ao_receber_evento_tipado(EpisodioAtualizado(ep_dom))
        assert view2.episode_updates[-1].anime_disk_usage_bytes == 2048
        assert view2.episode_updates[-1].anime_watched_disk_usage_bytes == 2048
    finally:
        ctrl2.on_closing()

    # Todos os temas geram QSS sem unidade tipografica pt
    for tema in TEMAS:
        qss, _cores = gerar_qss_tema(tema)
        assert not re.search(r"\b\d+\s*pt\b", qss)
