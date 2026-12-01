"""Testes unitarios da interface grafica nativa em PySide6 (Qt 6)."""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
from PIL import Image
from PySide6.QtWidgets import QApplication

from omnime.presentation.contracts import (
    AnimeSeasonCardDTO,
    BatchReconciliationResultDTO,
    EpisodeViewDTO,
    InterfaceGraficaPort,
    LibraryMigrationResultDTO,
    SearchProfileDTO,
    TrackedAnimeDTO,
)
from omnime.presentation.theme_tokens import TEMAS
from omnime.ui.factory import criar_interface
from omnime.ui.pyside6.app import InterfaceGraficaQt
from omnime.ui.pyside6.bloco_anime_watchlist import BlocoAnimeWatchlistQt
from omnime.ui.pyside6.carregador_capas_qt import CarregadorCapasQt
from omnime.ui.pyside6.modal_aviso_migracao import ModalAvisoMigracaoQt
from omnime.ui.pyside6.modal_busca_global import ModalBuscaGlobalQt
from omnime.ui.pyside6.modal_config import ModalConfiguracoesQt
from omnime.ui.pyside6.modal_confirmacao_conclusao import ModalConfirmacaoConclusaoQt
from omnime.ui.pyside6.modal_ferramentas_dev import ModalFerramentasDevQt
from omnime.ui.pyside6.modal_perfil_anime import ModalPerfilAnimeQt
from omnime.ui.pyside6.modal_selecao_download import ModalSelecaoDownloadQt
from omnime.ui.pyside6.modal_temas import ModalTemasQt
from prototipo_interface_omnime import MockControladorApp


@pytest.fixture
def app_qt() -> InterfaceGraficaQt:
    """Instancia InterfaceGraficaQt isolada para cada teste e encerra com seguranca."""
    view = criar_interface("pyside6", tema_inicial="escuro")
    assert isinstance(view, InterfaceGraficaQt)
    assert isinstance(view, InterfaceGraficaPort)
    yield view
    view.close()
    QApplication.processEvents()


def test_pyside6_temas_navegacao_capa_e_dispatch_entre_threads(
    app_qt: InterfaceGraficaQt, tmp_path: Path
) -> None:
    """Valida carga inicial, troca de abas lazy, capas Pillow, temas QSS e dispatch cross-thread."""
    ctrl = MockControladorApp(app_qt)
    ctrl.load_initial_data()
    QApplication.processEvents()

    assert app_qt._watchlist_render_pendente is True
    assert app_qt.painel_watchlist._blocos_anime == []

    capa_tmp = tmp_path / "capa_frieren_qt.png"
    Image.new("RGB", (60, 90), color=(40, 120, 200)).save(capa_tmp)
    app_qt.update_cover_image(154587, str(capa_tmp))
    QApplication.processEvents()

    for aba in ("em_andamento", "downloads", "grade", "watchlist"):
        app_qt.sidebar.selecionar_aba(aba)
        app_qt._ao_selecionar_aba(aba)
        QApplication.processEvents()

    assert "139587:ep05" in app_qt.painel_watchlist._cards_episodios
    card_ep05 = app_qt.painel_watchlist._cards_episodios["139587:ep05"]
    assert card_ep05.btn_retraduzir.text() == "Retraduzir Legenda"
    assert not card_ep05.btn_retraduzir.isHidden()
    assert app_qt.painel_watchlist._cards_episodios["139587:ep06"].btn_retraduzir.isHidden()

    ctrl.toggle_episode_watched("139587:ep05", True)
    QApplication.processEvents()
    assert app_qt.painel_watchlist._cards_episodios["139587:ep05"]._dto.is_watched is True
    assert app_qt.painel_watchlist._cards_episodios["139587:ep05"].btn_primario.text() == "Reassistir"

    for tema in TEMAS:
        assert app_qt.alternar_tema(tema) == tema
        QApplication.processEvents()
        assert app_qt.tema_ativo == tema

    chamadas_ui: list[int] = []
    evento = threading.Event()

    def _worker() -> None:
        app_qt.dispatch(lambda: (chamadas_ui.append(threading.get_ident()), evento.set()))

    t = threading.Thread(target=_worker)
    t.start()
    t.join(timeout=2.0)
    for _ in range(30):
        QApplication.processEvents()
        if evento.is_set():
            break
    assert evento.is_set()
    assert chamadas_ui == [threading.main_thread().ident]


def test_pyside6_bloco_watchlist_titulo_longo_e_reconciliacao(app_qt: InterfaceGraficaQt) -> None:
    """Garante que titulo extenso quebra linha sem cortar btn_remover e aciona reconciliacao."""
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
            EpisodeViewDTO("9901:ep08", 9901, 8.0, "Episodio 08", "Ter 24/11 12:00", "BAIXANDO", 0.5),
        ),
    )
    res_mock = BatchReconciliationResultDTO(9901, 3, 1, 2, 0, "Batch reconciliado: 1 corrigido.")
    chamadas_rec: list[int] = []

    def _reconciliar(aid: int, cb: Any) -> None:
        chamadas_rec.append(aid)
        cb(res_mock)

    bloco = BlocoAnimeWatchlistQt(app_qt, anime=anime_longo, on_reconcile_batch=_reconciliar)
    bloco.resize(900, 180)
    bloco.show()
    bloco.atualizar_cabecalho(anime_longo, 12, True, False)
    QApplication.processEvents()

    assert bloco.lbl_titulo.wordWrap() is True
    assert bloco.btn_mais.width() > 20
    assert (bloco.btn_mais.x() + bloco.btn_mais.width()) <= bloco.width()
    chips_texto = [c.text() for c in bloco._chips_perfil]
    assert "Padrão" in chips_texto
    assert "1080p" in chips_texto
    assert "Qualquer" not in chips_texto
    bloco._acao_reconciliar_batch.trigger()
    assert chamadas_rec == [9901]
    assert "Batch reconciliado" in bloco.lbl_feedback_batch.text()
    bloco._acao_remover.trigger()
    assert not bloco.frame_confirma_remocao.isHidden()
    bloco.close()


def test_pyside6_carregador_capas_cache_lru_e_conversao(tmp_path: Path) -> None:
    """Valida decodificacao e cache LRU QPixmap de CarregadorCapasQt na UI thread."""
    _ = QApplication.instance() or QApplication(["Omnime"])
    arq = tmp_path / "capa_cache.png"
    img = Image.new("RGB", (110, 155), color=(15, 180, 90))
    img.save(arq)

    carregador = CarregadorCapasQt(limite_cache=2, max_workers=1)
    try:
        pm1 = carregador.converter_pil_para_pixmap(str(arq), (110, 155), img)
        assert pm1 is not None and not pm1.isNull()
        assert carregador.obter_pixmap_cache(str(arq), (110, 155)) is pm1
        stats = carregador.obter_estatisticas_cache()
        assert stats["qt_entradas"] == 1
        carregador.limpar_caches()
        assert carregador.obter_estatisticas_cache()["qt_entradas"] == 0
    finally:
        carregador.encerrar()


def test_pyside6_modais_fase_2_fluxos_e_dtos(app_qt: InterfaceGraficaQt) -> None:
    """Valida ModalSelecaoDownloadQt, ModalPerfilAnimeQt, ModalConfirmacaoConclusaoQt e ModalBuscaGlobalQt."""
    sel_res: list[SearchProfileDTO] = []
    modal_sel = ModalSelecaoDownloadQt(
        app_qt, "Clevatess II", total_episodes=13, on_confirm=sel_res.append
    )
    assert modal_sel.chk_preferir_batch.isChecked() is False
    modal_sel.selecionar_modo("PADRAO")
    assert modal_sel.chk_preferir_batch.isChecked() is True
    modal_sel.selecionar_modo("FAIXA")
    modal_sel.entry_inicio.setText("3")
    modal_sel.entry_fim.setText("9")
    modal_sel._confirmar()
    assert len(sel_res) == 1
    assert sel_res[0].modo_download == "FAIXA"
    assert sel_res[0].faixa_inicio == 3
    assert sel_res[0].faixa_fim == 9
    assert sel_res[0].preferir_batch is True
    modal_sel.close()

    perf_res: list[tuple[int, SearchProfileDTO]] = []
    modal_perf = ModalPerfilAnimeQt(
        app_qt,
        139587,
        "TenKen",
        SearchProfileDTO(enable_whisper=True, start_from_episode=7, preferir_batch=False),
        on_save=lambda aid, p: perf_res.append((aid, p)),
    )
    assert modal_perf.combo_start_ep.currentText() == "7"
    modal_perf.combo_start_ep.setCurrentText("12")
    modal_perf.chk_preferir_batch.setChecked(True)
    modal_perf._salvar()
    assert len(perf_res) == 1
    assert perf_res[0][0] == 139587
    assert perf_res[0][1].enable_whisper is True
    assert perf_res[0][1].start_from_episode == 12
    assert perf_res[0][1].preferir_batch is True
    modal_perf.close()

    conf_res: list[tuple[bool, bool]] = []
    modal_conf = ModalConfirmacaoConclusaoQt(
        app_qt,
        titulo_episodio="Ep. 04",
        possui_arquivo_video=True,
        sempre_excluir_padrao=False,
        on_confirm=lambda exc, sem: conf_res.append((exc, sem)),
    )
    assert modal_conf.chk_excluir_atual.isChecked() is True
    assert modal_conf.chk_sempre_excluir.isChecked() is False
    modal_conf._confirmar()
    assert conf_res == [(True, False)]
    modal_conf.close()

    conf_res.clear()
    modal_sem_video = ModalConfirmacaoConclusaoQt(
        app_qt,
        titulo_episodio="Ep. 05",
        possui_arquivo_video=False,
        on_confirm=lambda exc, sem: conf_res.append((exc, sem)),
    )
    modal_sem_video._confirmar()
    assert conf_res == [(False, False)]
    modal_sem_video.close()

    selecionados: list[AnimeSeasonCardDTO] = []
    dto_busca = AnimeSeasonCardDTO(
        anilist_id=555,
        canonical_title="Anime Global Teste",
        subtitle_romaji=None,
        studio="Wit Studio",
        weekday_index=0,
        airing_time_local="10:00",
        next_episode_number=1,
        total_episodes=12,
        cover_local_path=None,
    )
    busca_mock = MagicMock(side_effect=lambda termo, cb: cb([dto_busca]))
    modal_busca = ModalBuscaGlobalQt(
        app_qt,
        query_inicial="Global",
        on_search=busca_mock,
        on_select_anime=selecionados.append,
    )
    busca_mock.assert_called_once()
    assert len(modal_busca._cards) == 1
    modal_busca._cards[0].btn_acao.click()
    assert selecionados == [dto_busca]
    modal_busca.close()


def test_pyside6_modais_fase_3_config_temas_migracao_e_dev(app_qt: InterfaceGraficaQt) -> None:
    """Valida ModalTemasQt, ModalConfiguracoesQt, ModalAvisoMigracaoQt e ModalFerramentasDevQt."""
    ctrl = MockControladorApp(app_qt)
    ctrl.load_initial_data()
    QApplication.processEvents()

    chamadas_tema: list[str] = []
    orig_salvar = ctrl.salvar_tema
    ctrl.salvar_tema = lambda t: (chamadas_tema.append(t), orig_salvar(t))[-1]  # type: ignore[method-assign]

    modal_temas = ModalTemasQt(app_qt, on_select_theme=app_qt.alternar_tema, tema_atual=app_qt.tema_ativo)
    assert set(modal_temas._botoes_tema.keys()) == {"escuro", "claro", "alto_contraste", "ms_dos"}
    modal_temas._selecionar_tema("ms_dos")
    assert app_qt.tema_ativo == "ms_dos"
    assert chamadas_tema[-1] == "ms_dos"
    app_qt.alternar_tema("escuro")
    modal_temas.close()

    modal_cfg = ModalConfiguracoesQt(app_qt, ctrl.get_current_settings(), controller=ctrl)
    titulos_abas = [modal_cfg.tabview.tabText(i) for i in range(modal_cfg.tabview.count())]
    assert titulos_abas == ["Geral", "Integrações", "Atalhos", "Sobre"]
    assert modal_cfg.obter_config_construida().qb_url == "http://127.0.0.1:8080"
    assert modal_cfg.chk_traduzir_sinopses.isChecked() is True
    modal_cfg.chk_traduzir_sinopses.setChecked(False)
    assert modal_cfg.obter_config_construida().auto_translate_synopses is False
    assert modal_cfg.chk_dev_mode.isChecked() is False
    modal_cfg.chk_dev_mode.setChecked(True)
    assert modal_cfg.obter_config_construida().dev_mode is True

    assert modal_cfg._gestor_sidecar is not None
    modal_cfg.entry_library.setText("Z:\\EdicaoPendenteNaoSalva")
    modal_cfg._gestor_sidecar._persistir_caminho("tradutor", "C:\\Novo\\TradutorLegendas.exe")
    modal_cfg._gestor_sidecar._persistir_caminho("mpchc", "C:\\Novo\\mpc-hc64.exe")
    assert ctrl.get_current_settings().tradutor_exe_path == "C:\\Novo\\TradutorLegendas.exe"
    assert ctrl.get_current_settings().mpchc_exe_path == "C:\\Novo\\mpc-hc64.exe"
    assert ctrl.get_current_settings().library_dir == "Biblioteca"
    modal_cfg.close()

    modal_ok = ModalAvisoMigracaoQt(
        app_qt,
        LibraryMigrationResultDTO(
            success=True,
            has_enough_space=True,
            old_library_dir="D:\\Antiga",
            new_library_dir="E:\\Nova",
            moved_files_count=2,
            required_bytes=2 * 1024 * 1024,
            available_bytes=20 * 1024 * 1024,
            temp_downloads_dir="E:\\Nova_temp_downloads",
            message="Migrado com sucesso.",
        ),
    )
    assert "Biblioteca Atualizada" in modal_ok.lbl_titulo.text()
    modal_ok.close()

    modal_err = ModalAvisoMigracaoQt(
        app_qt,
        LibraryMigrationResultDTO(
            success=False,
            has_enough_space=False,
            old_library_dir="D:\\Antiga",
            new_library_dir="E:\\Nova",
            moved_files_count=0,
            required_bytes=10 * 1024**3,
            available_bytes=1 * 1024**3,
            temp_downloads_dir="E:\\Nova_temp_downloads",
            message="Sem espaco.",
        ),
    )
    assert "Espaco Insuficiente" in modal_err.lbl_titulo.text()
    modal_err.close()

    app_qt.set_dev_mode(True)
    QApplication.processEvents()
    assert not app_qt.footer.btn_ferramentas_dev.isHidden()

    limpezas: list[bool] = []
    modal_dev = ModalFerramentasDevQt(
        app_qt,
        controller=ctrl,
        on_clear_visual_cache=lambda: limpezas.append(True),
        get_visual_cache_stats=lambda: {"pil_entradas": 3, "qt_entradas": 2},
    )
    assert "=== APLICACAO ===" in modal_dev.txt_diagnostico.toPlainText()
    assert "Versao" in modal_dev.txt_diagnostico.toPlainText()
    assert "PASS123" not in modal_dev.txt_diagnostico.toPlainText()
    modal_dev.btn_limpar_cache.click()
    assert not modal_dev.btn_cancelar_limpeza.isHidden()
    assert limpezas == []
    modal_dev.btn_limpar_cache.click()
    assert limpezas == [True]
    modal_dev.close()

    app_qt.show_library_migration_notice(
        LibraryMigrationResultDTO(
            success=True,
            has_enough_space=True,
            old_library_dir="A",
            new_library_dir="B",
            moved_files_count=0,
            required_bytes=0,
            available_bytes=100,
            temp_downloads_dir="B_temp",
            message="Aviso via gerenciador.",
        )
    )
    QApplication.processEvents()
    assert isinstance(app_qt._modais._modal_aviso, ModalAvisoMigracaoQt)


def test_pyside6_qol_v1_1_grade_sinopse_watchlist_busca_e_atalhos(app_qt: InterfaceGraficaQt) -> None:
    """Valida QoL v1.1.0: filtro/temporadas na Grade, sinopse clicavel, Watchlist recolhivel, busca e atalhos."""
    from PySide6.QtGui import QKeySequence

    from omnime.presentation.contracts import WatchedCleanupResultDTO
    from omnime.ui.pyside6.card_anime import CardAnimeQt

    # 1. Grade Semanal: seletores de estacao PT-BR/ano (1970+) e filtro local ignorando dia
    estacoes_ui = [
        app_qt.painel_grade.combo_estacao.itemText(i)
        for i in range(app_qt.painel_grade.combo_estacao.count())
    ]
    assert estacoes_ui == ["Jan–Mar", "Abr–Jun", "Jul–Set", "Out–Dez"]
    assert app_qt.painel_grade.btn_sync.text() == "Atualizar"
    assert "1970" in [
        app_qt.painel_grade.combo_ano.itemText(i)
        for i in range(app_qt.painel_grade.combo_ano.count())
    ]
    dto_longo = AnimeSeasonCardDTO(
        anilist_id=701,
        canonical_title="Anime Sabado Longo",
        subtitle_romaji=None,
        studio="Studio X",
        weekday_index=5,
        airing_time_local="22:00",
        next_episode_number=2,
        total_episodes=12,
        cover_local_path=None,
        synopsis_short="A" * 160,
    )
    app_qt.painel_grade.selecionar_dia("Seg")
    app_qt.render_season_schedule([dto_longo])
    QApplication.processEvents()
    assert app_qt.painel_grade._ids_renderizados_ordem == []
    app_qt.painel_grade.filtrar_por_texto("sabado")
    assert app_qt.painel_grade._ids_renderizados_ordem == [701]
    app_qt.painel_grade.combo_estacao.setCurrentIndex(1)
    assert app_qt.painel_grade.obter_temporada_selecionada()[0] == "SPRING"

    # 2. CardAnimeQt: clique para expandir sinopse in-place + atualizacao PT-BR
    expansoes: list[int] = []
    card = CardAnimeQt(
        app_qt, dto=dto_longo, on_expand_synopsis=lambda d: expansoes.append(d.anilist_id)
    )
    assert card.lbl_sinopse.text().endswith("...")
    card.alternar_sinopse()
    assert card.lbl_sinopse.text() == "A" * 160
    assert expansoes == [701]
    card.atualizar_sinopse("Sinopse traduzida completa em portugues para o teste.")
    assert "portugues" in card.lbl_sinopse.text()
    card.close()

    # 3. Watchlist: recolher bloco em Prontos/Continuar, play rapido e limpeza inline
    plays: list[tuple[str, bool]] = []
    limpezas: list[int] = []
    recolhidos_salvos: list[set[int]] = []
    ctrl = MockControladorApp(app_qt)
    ctrl.load_initial_data()
    QApplication.processEvents()
    app_qt.painel_watchlist._on_change_collapsed_ids = recolhidos_salvos.append
    app_qt.painel_watchlist._on_play = lambda eid, fb: plays.append((eid, fb))
    app_qt.painel_watchlist._on_clean_watched = lambda aid, cb: (
        limpezas.append(aid),
        cb(WatchedCleanupResultDTO(aid, 1, 1024, "Limpo")),
    )
    app_qt.sidebar.selecionar_aba("em_andamento")
    app_qt._ao_selecionar_aba("em_andamento")
    QApplication.processEvents()

    assert len(app_qt.painel_watchlist._blocos_anime) == 1
    bloco = app_qt.painel_watchlist._blocos_anime[0]
    assert not bloco.frame_limpeza.isHidden()
    bloco.btn_limpar_assistidos.click()
    assert not bloco.btn_confirmar_limpeza.isHidden()
    bloco.btn_confirmar_limpeza.click()
    assert limpezas == [139587]

    bloco.btn_recolher.click()
    QApplication.processEvents()
    assert recolhidos_salvos[-1] == {139587}
    bloco_rec = app_qt.painel_watchlist._blocos_anime[0]
    assert bloco_rec._recolhido is True
    assert not bloco_rec.frame_resumo.isHidden()
    assert bloco_rec.container_episodios.isHidden()
    assert not bloco_rec.btn_continuar_rapido.isHidden()
    bloco_rec.btn_continuar_rapido.click()
    assert plays == [("139587:ep05", False)]

    # 4. ModalBuscaGlobalQt: debounce auto-busca + descarte de resposta obsoleta
    callbacks_pendentes: list[tuple[str, Any]] = []
    modal_busca = ModalBuscaGlobalQt(
        app_qt,
        on_search=lambda t, cb: callbacks_pendentes.append((t, cb)),
    )
    modal_busca.entry_busca.setText("Fri")
    modal_busca._disparar_busca_automatica()
    modal_busca.entry_busca.setText("Frieren")
    modal_busca.executar_busca()
    assert len(callbacks_pendentes) == 2
    # Entrega resposta antiga primeiro -> deve ser ignorada
    callbacks_pendentes[0][1]([dto_longo])
    assert modal_busca._cards == []
    callbacks_pendentes[1][1]([dto_longo])
    assert len(modal_busca._cards) == 1
    modal_busca.close()

    # 5. Aba Atalhos: conflito bloqueia salvar e GestorAtalhosQt aplica ao vivo
    modal_cfg = ModalConfiguracoesQt(app_qt, ctrl.get_current_settings(), controller=ctrl)
    modal_cfg.editor_atalhos._editores["busca_global"].setKeySequence(QKeySequence("Ctrl+1"))
    assert not modal_cfg.editor_atalhos.lbl_conflito.isHidden()
    assert modal_cfg.btn_salvar.isEnabled() is False
    modal_cfg.editor_atalhos.restaurar_padroes()
    assert modal_cfg.btn_salvar.isEnabled() is True
    modal_cfg.close()

    app_qt.apply_shortcuts({"aba_grade": "Ctrl+Alt+1"})
    QApplication.processEvents()
    assert app_qt._gestor_atalhos.obter_mapa_ativo()["aba_grade"] == "Ctrl+Alt+1"


def test_pyside6_ux_v1_2_rodape_vazio_integracoes_e_teste_qb(app_qt: InterfaceGraficaQt) -> None:
    """Valida polimento v1.2.0: rodape ocioso limpo, estado vazio CTA, aba Integracoes e Testar Conexao."""
    ctrl = MockControladorApp(app_qt)
    ctrl.load_initial_data()
    QApplication.processEvents()

    # Rodape inicia ocultando barra/porcentagem; exibe somente em operacao ativa e oculta ao concluir
    assert app_qt.footer.progressbar.isHidden()
    assert app_qt.footer.lbl_porcentagem.isHidden()
    app_qt.update_progress(1, 3, "Sincronizando...")
    QApplication.processEvents()
    assert not app_qt.footer.progressbar.isHidden()
    assert app_qt.footer.lbl_porcentagem.text() == "33%"
    app_qt.update_progress(1, 1, "Última verificação às 18:00 • Nenhuma novidade")
    QApplication.processEvents()
    assert app_qt.footer.progressbar.isHidden()
    assert app_qt.footer.lbl_porcentagem.isHidden()

    # Estado vazio da Watchlist exibe card orientativo com CTA de explorar grade
    app_qt.render_watchlist([])
    app_qt.sidebar.selecionar_aba("watchlist")
    app_qt._ao_selecionar_aba("watchlist")
    QApplication.processEvents()
    cont = app_qt.painel_watchlist._containers["todos"]
    assert not cont.card_vazio.isHidden()
    assert not cont.btn_vazio_acao.isHidden()
    cont.btn_vazio_acao.click()
    assert app_qt._aba_atual == "grade"

    # ModalConfiguracoesQt abre direto em Integracoes, oculta Python quando .exe e testa qBittorrent
    modal_cfg = ModalConfiguracoesQt(
        app_qt,
        ctrl.get_current_settings(),
        controller=ctrl,
        aba_inicial=1,
    )
    assert modal_cfg.tabview.currentIndex() == 1
    assert modal_cfg.entry_tradutor_python.isHidden()
    modal_cfg.entry_tradutor.setText("C:\\Tools\\TradutorLegendas26.py")
    assert not modal_cfg.entry_tradutor_python.isHidden()

    modal_cfg.btn_testar_qb.click()
    QApplication.processEvents()
    assert "Conexão simulada estabelecida com sucesso!" in modal_cfg.lbl_status_qb.text()
    modal_cfg.close()


