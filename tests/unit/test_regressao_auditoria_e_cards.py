"""Testes de regressao para auditoria unica, limpeza de erro em assistidos, traceback CLI e QFont."""
from __future__ import annotations

import logging
from unittest.mock import MagicMock, patch

from PySide6.QtCore import qInstallMessageHandler
from PySide6.QtWidgets import QApplication
import pytest

from omnime.adapters.tradutor_cli_adapter import TradutorLegendasCliAdapter
from omnime.domain.enums import EpisodeStatus
from omnime.domain.models import PostProcessRequest, SearchProfile, TrackedEpisode
from omnime.presentation.contracts import EpisodeViewDTO
from omnime.presentation.episode_card_presenter import apresentar_card_episodio
from omnime.presentation.theme_tokens import TEMAS
from omnime.services.auditoria_biblioteca import AuditoriaBibliotecaService
from omnime.services.gerenciador_player import GerenciadorPlayerService
from omnime.ui.factory import criar_interface
from omnime.ui.pyside6.app import InterfaceGraficaQt
from tests.fakes import FakeDownloader, FakePlayer, FakeRepository


def test_auditoria_biblioteca_rebaixa_pronto_sem_arquivo_evitando_loop_eterno(
    tmp_path, caplog: pytest.LogCaptureFixture
) -> None:
    """Episodio PRONTO sem arquivo local nem bruto transita uma vez para ATRASADO_OU_ERRO."""
    repo = FakeRepository()
    repo.salvar_obra(185756, "Tensei Kizoku S3", SearchProfile())
    repo.salvar_episodio(
        TrackedEpisode(
            episode_id="185756:ep06",
            anilist_id=185756,
            episode_number=6.0,
            airing_at_utc="2026-11-10T12:00:00Z",
            status=EpisodeStatus.PRONTO_PARA_ASSISTIR,
            raw_file_path=str(tmp_path / "inexistente_raw.mkv"),
            processed_file_path=str(tmp_path / "inexistente_bib.mkv"),
            torrent_hash="hash_sumido",
        )
    )
    downloader = FakeDownloader()
    downloader.obter_arquivo_episodio = MagicMock(return_value=None)  # type: ignore[method-assign]
    auditoria = AuditoriaBibliotecaService(repo=repo, downloader=downloader)

    with caplog.at_level(logging.WARNING, logger="Omnime"):
        alterados_1 = auditoria.auditar_e_reprocessar(set(), MagicMock())
        ep_depois = repo.obter_episodio("185756:ep06")
        assert len(alterados_1) == 1
        assert ep_depois is not None
        assert ep_depois.status == EpisodeStatus.ATRASADO_OU_ERRO
        assert ep_depois.processed_file_path is None
        assert ep_depois.raw_file_path is None
        assert ep_depois.torrent_hash is None
        assert ep_depois.error_message is not None

        caplog.clear()
        alterados_2 = auditoria.auditar_e_reprocessar(set(), MagicMock())
        assert alterados_2 == []
        assert not any("[AUDITORIA]" in rec.message for rec in caplog.records)


def test_gerenciador_player_limpa_error_message_ao_concluir_ou_marcar_assistido(tmp_path) -> None:
    """Concluir ou marcar episodio manualmente limpa erro residual salvo no repositorio."""
    repo = FakeRepository()
    repo.salvar_obra(50, "Magical Explorer", SearchProfile())
    repo.salvar_episodio(
        TrackedEpisode(
            episode_id="50:ep09",
            anilist_id=50,
            episode_number=9.0,
            airing_at_utc="2026-11-21T12:00:00Z",
            status=EpisodeStatus.ATRASADO_OU_ERRO,
            error_message="Traceback antigo...",
        )
    )
    repo.salvar_episodio(
        TrackedEpisode(
            episode_id="50:ep10",
            anilist_id=50,
            episode_number=10.0,
            airing_at_utc="2026-11-21T12:00:00Z",
            status=EpisodeStatus.ATRASADO_OU_ERRO,
            error_message="Erro ao buscar",
        )
    )

    mgr = GerenciadorPlayerService(
        repo=repo,
        player=FakePlayer(),
        library_dir=str(tmp_path),
        emitir_evento=lambda _ev, _payload: None,
    )
    res_concluir = mgr.concluir_episodio("50:ep09", excluir_video=False)
    res_toggle = mgr.alternar_episodio_assistido("50:ep10", watched=True)

    assert res_concluir is not None and res_concluir.error_message is None
    assert res_toggle is not None and res_toggle.error_message is None


def test_presenter_oculta_erro_e_retraducao_em_assistido_e_resume_traceback_longo() -> None:
    """Presenter oculta erro/retraduzir em ASSISTIDO e compacta tracebacks sem quebrar layout."""
    dto_assistido = EpisodeViewDTO(
        episode_id="180136:ep21",
        anilist_id=180136,
        episode_number=21.0,
        title="Episodio 21",
        airing_at_local_str="Qui 19/11 23:52",
        status="ASSISTIDO",
        is_watched=True,
        processed_file_path=None,
        raw_file_path="D:/temp/ep21.mkv",
        fonte_legenda="ORIGINAL_PT",
        error_message="Traceback antigo que nao deve aparecer",
    )
    vm_assistido = apresentar_card_episodio(dto_assistido, TEMAS["escuro"])
    assert vm_assistido.erro_texto is None
    assert vm_assistido.mostrar_retraduzir is False
    assert vm_assistido.primario_texto == "Vídeo Excluído"

    traceback_longo = (
        "Traceback (most recent call last):\n"
        '  File "tradutor\\cli.py", line 94, in responder\n'
        "    ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^\n"
        "UnicodeEncodeError: 'charmap' codec can't encode character '\\u2605' in position 129"
    )
    dto_erro = EpisodeViewDTO(
        episode_id="99:ep09",
        anilist_id=99,
        episode_number=9.0,
        title="Episodio 09",
        airing_at_local_str="Sab 21/11 12:00",
        status="ERRO",
        error_message=traceback_longo,
    )
    vm_erro = apresentar_card_episodio(dto_erro, TEMAS["escuro"])
    assert vm_erro.erro_texto is not None
    assert "UnicodeEncodeError" in vm_erro.erro_texto
    assert "^" * 10 not in vm_erro.erro_texto
    assert len(vm_erro.erro_texto) <= 230


def test_tradutor_cli_adapter_resume_traceback_de_stderr_no_error_message() -> None:
    """Tracebacks grandes no stderr geram error_message compacto mantendo a causa raiz."""
    adapter = TradutorLegendasCliAdapter(executable_path="fake.exe")
    req = PostProcessRequest(
        input_mkv_path="in.mkv",
        output_dir="out",
        canonical_anime_title="Magical★Explorer",
    )
    stderr_traceback = (
        "Analisando estrutura...\n"
        "Traceback (most recent call last):\n"
        '  File "cli.py", line 94, in responder\n'
        "    ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^\n"
        "UnicodeEncodeError: 'charmap' codec can't encode character '\\u2605'"
    )
    proc_mock = MagicMock(returncode=1, stdout="", stderr=stderr_traceback)
    with patch("subprocess.run", return_value=proc_mock):
        res = adapter.processar_episodio(req)

    assert res.success is False
    assert res.error_message is not None
    assert res.error_message.startswith("UnicodeEncodeError:")
    assert "^" * 5 not in res.error_message


def test_qcombobox_show_popup_nao_emite_warning_qfont_setpointsize() -> None:
    """Abrir combo da UI PySide6 nao deve disparar QFont::setPointSize (-1)."""
    mensagens: list[str] = []
    anterior = qInstallMessageHandler(lambda _tipo, _ctx, msg: mensagens.append(msg))
    view = criar_interface("pyside6", tema_inicial="escuro")
    try:
        assert isinstance(view, InterfaceGraficaQt)
        view.show()
        QApplication.processEvents()
        view.painel_grade.combo_estacao.showPopup()
        QApplication.processEvents()
        view.painel_grade.combo_estacao.hidePopup()
        QApplication.processEvents()
    finally:
        view.close()
        QApplication.processEvents()
        qInstallMessageHandler(anterior)

    assert not any("QFont::setPointSize" in m for m in mensagens)
