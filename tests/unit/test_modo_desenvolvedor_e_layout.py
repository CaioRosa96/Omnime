"""Testes para layout corrigido, aba Integracoes e recursos do Modo Desenvolvedor."""
from __future__ import annotations

import ast
import logging
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from omnime.controlador import ControladorApp
from omnime.domain.enums import EpisodeStatus
from omnime.domain.models import SearchProfile, TrackedEpisode
from omnime.infra.config_store import EnvJsonConfigStore
from omnime.logger import (
    HandlerArquivoComTeto,
    definir_nivel_log,
    obter_nivel_log,
    setup_logger,
)
from omnime.orquestrador import OrquestradorOmnime
from omnime.ports.repository_port import RepositoryPort
from omnime.preferencias_portateis import PreferenciasPortateis
from omnime.presentation.contracts import (
    AnimeSeasonCardDTO,
    AppConfigDTO,
    EpisodeViewDTO,
    InterfaceGraficaPort,
    SearchProfileDTO,
    TrackedAnimeDTO,
)
from omnime.presentation.geometria import calcular_geometria_janela_principal
from omnime.presentation.mappers import converter_episodio_para_dto
from omnime.repositories.sqlite_repository import RepositorioSqlite
from omnime.services.pipeline_episodios import PipelineEpisodiosService
from omnime.ui.carregador_capas import CarregadorCapas
from omnime.ui.formatador_diagnostico import formatar_relatorio_diagnostico
from omnime.ui.geometria import calcular_geometria_janela_principal as calc_geom_pura
from omnime.ui.pyside6.bloco_anime_watchlist import BlocoAnimeWatchlistQt
from omnime.ui.pyside6.card_anime import CardAnimeQt
from omnime.ui.pyside6.card_episodio import CardEpisodioQt
from omnime.ui.pyside6.footer import FooterQt
from omnime.ui.pyside6.modal_config import ModalConfiguracoesQt
from omnime.ui.pyside6.modal_ferramentas_dev import ModalFerramentasDevQt


def test_persistencia_dev_mode_env_e_preferencias(tmp_path: Path) -> None:
    """OMNIME_DEV_MODE deve iniciar False por padrao e persistir em .env e preferencias.json."""
    store = EnvJsonConfigStore(diretorio_execucao=str(tmp_path), diretorio_projeto=str(tmp_path))
    assert store.carregar().dev_mode is False
    assert "OMNIME_DEV_MODE" in PreferenciasPortateis.CHAVES_PERMITIDAS

    caminho_env = str(tmp_path / ".env")
    cfg_true = AppConfigDTO(
        library_dir=str(tmp_path / "Bib"),
        tradutor_exe_path="",
        mpchc_exe_path="",
        qb_url="http://127.0.0.1:8080",
        qb_username="admin",
        qb_password="123",
        dev_mode=True,
    )
    store.salvar(caminho_env, cfg_true)

    assert "OMNIME_DEV_MODE" not in os.environ
    assert store.carregar().dev_mode is True
    assert EnvJsonConfigStore(diretorio_execucao=str(tmp_path), diretorio_projeto=str(tmp_path)).carregar().dev_mode is True

    pref = PreferenciasPortateis.carregar(str(tmp_path / PreferenciasPortateis.NOME_ARQUIVO))
    assert pref.get("OMNIME_DEV_MODE") == "true"
    assert "QBITTORRENT_PASSWORD" not in pref

    store.salvar(
        caminho_env,
        AppConfigDTO(
            library_dir=cfg_true.library_dir,
            tradutor_exe_path="",
            mpchc_exe_path="",
            qb_url=cfg_true.qb_url,
            qb_username=cfg_true.qb_username,
            qb_password=cfg_true.qb_password,
            dev_mode=False,
        ),
    )
    assert store.carregar().dev_mode is False
    assert EnvJsonConfigStore(diretorio_execucao=str(tmp_path), diretorio_projeto=str(tmp_path)).carregar().dev_mode is False


def test_geometria_inicial_janela_cabe_em_diferentes_resolucoes_e_dpi() -> None:
    """Garante calculo Zero-GUI sem tkinter/ctk e que o rodape caiba em qualquer tela."""
    arq_geom = Path(__file__).resolve().parents[2] / "omnime" / "ui" / "geometria.py"
    arvore = ast.parse(arq_geom.read_text(encoding="utf-8"))
    for no in ast.walk(arvore):
        if isinstance(no, ast.Import):
            for alias in no.names:
                assert alias.name.split(".")[0] not in ("customtkinter", "tkinter")
        elif isinstance(no, ast.ImportFrom) and no.module:
            assert no.module.split(".")[0] not in ("customtkinter", "tkinter")

    assert calc_geom_pura is calcular_geometria_janela_principal

    w1, h1, _, _, mw1, mh1 = calc_geom_pura(1366, 768, 1.0)
    assert (w1, h1) == (1180, 658)
    assert h1 + 110 <= 768
    assert mw1 <= w1 and mh1 <= h1

    w2, h2, _, _, _, _ = calc_geom_pura(1920, 1080, 1.25)
    assert (w2, h2) == (1180, 700)
    assert h2 + 110 <= 1080 / 1.25

    w3, h3, _, _, _, _ = calc_geom_pura(1920, 1080, 1.5)
    assert (w3, h3) == (1180, 610)
    assert h3 + 110 <= 1080 / 1.5


def test_definir_nivel_log_alterna_info_debug_e_preserva_console_error(tmp_path: Path) -> None:
    """Troca de nivel em tempo real atualiza logger e file handler sem alterar StreamHandler."""
    logger = setup_logger(str(tmp_path / "logs"))
    nivel_anterior = obter_nivel_log()
    try:
        assert definir_nivel_log("DEBUG") == "DEBUG"
        assert obter_nivel_log() == "DEBUG"
        assert logger.level == logging.DEBUG
        for h in logger.handlers:
            if isinstance(h, HandlerArquivoComTeto):
                assert h.level == logging.DEBUG
            elif isinstance(h, logging.StreamHandler):
                assert h.level == logging.ERROR

        assert definir_nivel_log("DESCONHECIDO") == "INFO"
        assert obter_nivel_log() == "INFO"
        assert logger.level == logging.INFO
        for h in logger.handlers:
            if isinstance(h, HandlerArquivoComTeto):
                assert h.level == logging.INFO
    finally:
        definir_nivel_log(nivel_anterior)


def test_diagnostico_exclui_segredos_e_limpar_cache_remove_arquivos(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Diagnostico nunca vaza credenciais e limpeza de cache remove json e capas."""
    monkeypatch.setenv("QBITTORRENT_PASSWORD", "senha123")
    monkeypatch.setenv("ANIMESCHEDULE_API_KEY", "chave_super_secreta_999")
    monkeypatch.setenv("OMNIME_DEV_MODE", "true")

    repo = RepositorioSqlite(str(tmp_path / "diag.db"))
    repo.salvar_obra(101, "Anime Diag", SearchProfile(), total_episodes=12)
    repo.salvar_episodio(
        TrackedEpisode(
            "101:ep01",
            101,
            1.0,
            datetime.now(UTC).isoformat(),
            status=EpisodeStatus.ATRASADO_OU_ERRO,
            retry_count=3,
            error_message="Erro teste",
        )
    )

    capas_dir = Path(EnvJsonConfigStore().obter_capas_dir())
    (capas_dir / "101.jpg").write_bytes(b"jpg-bytes")
    (capas_dir / "102.png").write_bytes(b"png-bytes")
    (capas_dir / "temporada_cache.json").write_text("[]", encoding="utf-8")

    metadata = MagicMock()
    orq = OrquestradorOmnime(
        repo=repo,
        metadata=metadata,
        indexer=MagicMock(),
        downloader=MagicMock(),
        post_processor=MagicMock(),
        player=MagicMock(),
        library_dir=str(tmp_path / "Biblioteca"),
        capas_dir=str(capas_dir),
    )
    try:
        dados = orq.obter_diagnostico_sistema()
        texto_bruto = str(dados)
        assert "senha123" not in texto_bruto
        assert "chave_super_secreta_999" not in texto_bruto
        assert dados["banco"]["total_obras"] == 1
        assert dados["banco"]["total_episodios"] == 1
        assert dados["banco"]["episodios_por_status"][EpisodeStatus.ATRASADO_OU_ERRO.value] == 1

        carregador = CarregadorCapas(limite_cache=10, max_workers=1)
        stats = carregador.obter_estatisticas_cache()
        assert stats["limite"] == 10
        relatorio = formatar_relatorio_diagnostico(dados, stats_cache=stats)
        assert "senha123" not in relatorio
        assert "chave_super_secreta_999" not in relatorio
        assert "Anime" not in relatorio or "Obras seguidas" in relatorio
        assert "Cache LRU capas" in relatorio

        resumo = orq.limpar_cache_temporada_e_capas()
        assert resumo["capas_removidas"] == 2
        assert resumo["cache_temporada_removido"] == 1
        assert not (capas_dir / "temporada_cache.json").exists()
        assert not (capas_dir / "101.jpg").exists()
        assert not (capas_dir / "102.png").exists()
    finally:
        orq.encerrar()


def test_resetar_erro_e_busca_forcada_dev_respeitam_regra_de_exibicao(tmp_path: Path) -> None:
    """resetar_erro_episodio restaura status adequado e forcar_futuro libera busca apenas em Dev."""
    repo = RepositorioSqlite(str(tmp_path / "dev_acoes.db"))
    indexer = MagicMock()
    indexer.buscar_por_termo.return_value = []
    downloader = MagicMock()

    orq = OrquestradorOmnime(
        repo=repo,
        metadata=MagicMock(),
        indexer=indexer,
        downloader=downloader,
        post_processor=MagicMock(),
        player=MagicMock(),
        library_dir=str(tmp_path / "Biblioteca"),
    )
    try:
        agora = datetime.now(UTC)
        passado_iso = (agora - timedelta(hours=2)).isoformat()
        futuro_iso = (agora + timedelta(days=3)).isoformat()

        repo.salvar_obra(555, "Anime Teste Dev", SearchProfile(), total_episodes=12)
        ep_lib = TrackedEpisode(
            "555:ep01",
            555,
            1.0,
            passado_iso,
            status=EpisodeStatus.ATRASADO_OU_ERRO,
            retry_count=10,
            error_message="Nenhum release encontrado",
        )
        ep_fut = TrackedEpisode(
            "555:ep02",
            555,
            2.0,
            futuro_iso,
            status=EpisodeStatus.ATRASADO_OU_ERRO,
            retry_count=4,
            error_message="Erro antigo",
            torrent_hash="abcdef1234567890",
        )
        repo.salvar_episodio(ep_lib)
        repo.salvar_episodio(ep_fut)

        dto_fut = converter_episodio_para_dto(ep_fut)
        assert dto_fut.retry_count == 4
        assert dto_fut.torrent_hash == "abcdef1234567890"
        assert dto_fut.airing_at_utc == futuro_iso

        res_lib = orq.resetar_erro_episodio("555:ep01")
        assert res_lib is not None
        assert res_lib.status == EpisodeStatus.NA_JANELA_DE_BUSCA
        assert res_lib.retry_count == 0
        assert res_lib.error_message is None

        res_fut = orq.resetar_erro_episodio("555:ep02")
        assert res_fut is not None
        assert res_fut.status == EpisodeStatus.AGUARDANDO_EXIBICAO
        assert res_fut.retry_count == 0
        assert res_fut.error_message is None

        # Modo normal bloqueia busca de episodio futuro
        bloqueado = orq.buscar_episodio_manual("555:ep02", forcar_futuro=False)
        assert bloqueado is not None and bloqueado.status == EpisodeStatus.AGUARDANDO_EXIBICAO
        indexer.buscar_por_termo.assert_not_called()

        # Modo Dev explicitamente forcado executa a busca mesmo antes da exibicao
        forcado = orq.buscar_episodio_manual("555:ep02", forcar_futuro=True)
        assert forcado is not None
        assert indexer.buscar_por_termo.called
    finally:
        orq.encerrar()


def test_controlador_aplica_dev_mode_ao_salvar_configuracao(tmp_path: Path) -> None:
    """ControladorApp deve propagar dev_mode live para a view e restaurar log INFO ao desligar."""
    view = MagicMock(spec=InterfaceGraficaPort)
    view.dispatch.side_effect = lambda cb: cb()
    orq = OrquestradorOmnime(
        repo=RepositorioSqlite(str(tmp_path / "ctrl_dev.db")),
        metadata=MagicMock(),
        indexer=MagicMock(),
        downloader=MagicMock(),
        post_processor=MagicMock(),
        player=MagicMock(),
        library_dir=str(tmp_path / "Bib"),
    )
    ctrl_app = ControladorApp(
        view=view,
        orquestrador=orq,
        executor_assincrono=False,
        caminho_env=str(tmp_path / ".env"),
    )
    try:
        ctrl_app.load_initial_data()
        view.set_dev_mode.assert_called_with(False)

        cfg_dev = AppConfigDTO(
            library_dir=str(tmp_path / "Bib"),
            tradutor_exe_path="",
            mpchc_exe_path="",
            qb_url="http://127.0.0.1:8080",
            qb_username="admin",
            qb_password="",
            dev_mode=True,
        )
        ctrl_app.definir_nivel_log("DEBUG")
        assert obter_nivel_log() == "DEBUG"

        ctrl_app.save_settings(cfg_dev)
        view.set_dev_mode.assert_called_with(True)

        diag_recebido: list[Any] = []
        ctrl_app.obter_diagnostico_sistema(diag_recebido.append)
        assert len(diag_recebido) == 1
        assert diag_recebido[0].dev_mode is True

        ctrl_app.save_settings(AppConfigDTO(
            library_dir=cfg_dev.library_dir,
            tradutor_exe_path="",
            mpchc_exe_path="",
            qb_url=cfg_dev.qb_url,
            qb_username=cfg_dev.qb_username,
            qb_password="",
            dev_mode=False,
        ))
        view.set_dev_mode.assert_called_with(False)
        assert obter_nivel_log() == "INFO"
    finally:
        definir_nivel_log("INFO")
        ctrl_app._orquestrador.encerrar()


def test_modal_config_aba_integracoes_e_botoes_contextuais(qapp_qt, tmp_path: Path) -> None:
    """ModalConfiguracoesQt expoe abas Geral, Integracoes, Atalhos e Sobre com chk_dev_mode."""
    cfg = AppConfigDTO(
        library_dir=str(tmp_path / "Bib"),
        tradutor_exe_path="",
        mpchc_exe_path="",
        qb_url="http://127.0.0.1:8080",
        qb_username="admin",
        qb_password="pwd",
        dev_mode=True,
    )
    modal = ModalConfiguracoesQt(None, cfg)
    try:
        abas = [modal.tabview.tabText(i) for i in range(modal.tabview.count())]
        assert abas == ["Geral", "Integrações", "Atalhos", "Sobre"]
        assert "Integrações Sidecar" not in abas
        assert modal.obter_config_construida().dev_mode is True

        modal.chk_dev_mode.setChecked(False)
        assert modal.obter_config_construida().dev_mode is False
    finally:
        modal.close()


def test_footer_modo_desenvolvedor_e_limpeza_console(qapp_qt) -> None:
    """FooterQt oculta botoes dev inicialmente, alterna nivel e limpa console."""
    niveis: list[str] = []
    footer = FooterQt(
        None,
        on_open_dev_tools=MagicMock(),
        on_change_log_level=niveis.append,
        dev_mode=False,
    )
    try:
        assert footer._grupo_dev.isHidden() is True
        assert footer.frame_gaveta.isHidden() is True

        footer.definir_modo_desenvolvedor(True)
        assert footer._grupo_dev.isHidden() is False
        assert footer.btn_logs.isHidden() is False
        assert footer.btn_pasta_logs.isHidden() is False
        assert footer.btn_ferramentas_dev.isHidden() is False

        footer.toggle_logs()
        assert footer._logs_visiveis is True
        assert footer.frame_gaveta.isHidden() is False
        footer.escrever_log("linha de teste dev")
        assert "linha de teste dev" in footer.txt_console.toPlainText()

        footer.limpar_console()
        assert footer.txt_console.toPlainText().strip() == ""

        footer._ao_alterar_nivel_log("DEBUG")
        assert niveis == ["DEBUG"]

        footer.definir_modo_desenvolvedor(False)
        assert footer._logs_visiveis is False
        assert footer._grupo_dev.isHidden() is True
        assert footer.frame_gaveta.isHidden() is True
    finally:
        footer.close()


def test_cards_metadados_e_acoes_dev_vs_modo_normal(qapp_qt) -> None:
    """Cards Qt exibem ID, metadados e acoes dev apenas quando o Modo Desenvolvedor esta ativo."""
    season_dto = AnimeSeasonCardDTO(
        anilist_id=199999,
        canonical_title="Anime Grade Teste",
        subtitle_romaji=None,
        studio="Studio X",
        weekday_index=1,
        airing_time_local="12:00",
        next_episode_number=3,
        total_episodes=12,
        cover_local_path=None,
    )
    card_anime = CardAnimeQt(None, season_dto, modo_desenvolvedor=False)
    try:
        assert card_anime.lbl_dev_id.isHidden() is True
        card_anime.definir_modo_desenvolvedor(True)
        assert card_anime.lbl_dev_id.isHidden() is False
        assert "199999" in card_anime.lbl_dev_id.text()
        card_anime.definir_modo_desenvolvedor(False)
        assert card_anime.lbl_dev_id.isHidden() is True
    finally:
        card_anime.close()

    ep_aguardando = EpisodeViewDTO(
        episode_id="199999:ep03",
        anilist_id=199999,
        episode_number=3.0,
        title="Episodio 03",
        airing_at_local_str="Ter 12:00",
        status="AGUARDANDO_EXIBICAO",
        retry_count=2,
        torrent_hash="1234567890abcdef",
        airing_at_utc="2026-12-01T15:00:00+00:00",
        error_message="Erro simulado",
    )
    anime_dto = TrackedAnimeDTO(
        anilist_id=199999,
        canonical_title="Anime Watchlist Dev",
        cover_local_path=None,
        total_episodes=12,
        profile=SearchProfileDTO(modo_download="ON_DEMAND"),
        episodes=(ep_aguardando,),
    )

    on_force = MagicMock()
    on_reset = MagicMock()
    bloco = BlocoAnimeWatchlistQt(None, anime=anime_dto)
    try:
        assert "[ID 199999]" not in bloco.lbl_titulo.text()
        chips_txt = [chip.text() for chip in bloco._chips_perfil]
        assert "1080p" in chips_txt
        bloco.definir_modo_desenvolvedor(True)
        assert bloco.lbl_titulo.text().startswith("[ID 199999]")
    finally:
        bloco.close()

    card_ep = CardEpisodioQt(
        None,
        dto=ep_aguardando,
        on_trigger_search=lambda eid, forcar: on_force(eid) if forcar else None,
        on_reset_error=on_reset,
        modo_desenvolvedor=False,
    )
    try:
        assert card_ep.btn_primario.text() == "Aguardando Exibição"
        assert card_ep.btn_primario.isEnabled() is False
        assert card_ep.lbl_dev_meta.isHidden() is True
        assert card_ep.btn_reset_erro.isHidden() is True

        card_ep.definir_modo_desenvolvedor(True)
        assert card_ep.lbl_dev_meta.isHidden() is False
        assert "199999:ep03" in card_ep.lbl_dev_meta.text()
        assert "Retries: 2" in card_ep.lbl_dev_meta.text()
        assert "Hash: 12345678" in card_ep.lbl_dev_meta.text()
        assert card_ep.btn_primario.text() == "Forçar Busca (Dev)"
        assert card_ep.btn_primario.isEnabled() is True
        assert card_ep.btn_reset_erro.isHidden() is False

        card_ep.btn_primario.click()
        on_force.assert_called_once_with("199999:ep03")
        card_ep.btn_reset_erro.click()
        on_reset.assert_called_once_with("199999:ep03")

        # Sem erro/retries, Resetar Erro permanece oculto mesmo em Dev Mode
        card_ep.atualizar_dados(
            EpisodeViewDTO(
                episode_id="199999:ep03",
                anilist_id=199999,
                episode_number=3.0,
                title="Episodio 03",
                airing_at_local_str="Ter 12:00",
                status="AGUARDANDO_EXIBICAO",
            )
        )
        assert card_ep.btn_reset_erro.isHidden() is True
    finally:
        card_ep.close()


def test_modal_ferramentas_dev_confirmacao_inline_limpeza(qapp_qt) -> None:
    """ModalFerramentasDevQt exige confirmacao inline em dois cliques e cancela sem disparar."""
    from omnime.presentation.contracts import DiagnosticoSistemaDTO

    ctrl = MagicMock()
    ctrl.obter_diagnostico_sistema.side_effect = lambda cb: cb(DiagnosticoSistemaDTO(versao_app="1.3.0"))
    modal = ModalFerramentasDevQt(None, ctrl)
    try:
        assert modal.btn_limpar_cache.text() == "Limpar Cache Temporada e Capas"
        assert modal.btn_cancelar_limpeza.isHidden() is True

        modal._ao_clicar_limpar_cache()
        assert modal.btn_limpar_cache.text() == "Confirmar Limpeza de Cache"
        assert modal.btn_cancelar_limpeza.isHidden() is False
        ctrl.limpar_cache_temporada_e_capas.assert_not_called()

        modal._cancelar_confirmacao_limpeza()
        assert modal.btn_limpar_cache.text() == "Limpar Cache Temporada e Capas"
        assert modal.btn_cancelar_limpeza.isHidden() is True
    finally:
        modal.close()


def test_resetar_erro_episodio_com_airing_ausente_ou_invalido(tmp_path: Path) -> None:
    """resetar_erro_episodio nao falha com airing_at_utc vazio, None ou malformado."""
    repo = RepositorioSqlite(str(tmp_path / "reset_fallback.db"))
    orq = OrquestradorOmnime(
        repo=repo,
        metadata=MagicMock(),
        indexer=MagicMock(),
        downloader=MagicMock(),
        post_processor=MagicMock(),
        player=MagicMock(),
        library_dir=str(tmp_path / "Biblioteca"),
    )
    try:
        repo.salvar_obra(777, "Anime Sem Data", SearchProfile(), total_episodes=12)
        for idx, airing in enumerate(("", "data-invalida"), start=1):
            eid = f"777:ep{idx:02d}"
            repo.salvar_episodio(
                TrackedEpisode(
                    eid,
                    777,
                    float(idx),
                    airing,
                    status=EpisodeStatus.ATRASADO_OU_ERRO,
                    retry_count=5,
                    error_message="Erro anterior",
                )
            )
            res = orq.resetar_erro_episodio(eid)
            assert res is not None
            assert res.status == EpisodeStatus.NA_JANELA_DE_BUSCA
            assert res.retry_count == 0
            assert res.error_message is None

        repo_mock = MagicMock(spec=RepositoryPort)
        pipeline = PipelineEpisodiosService(
            repo_mock,
            MagicMock(),
            MagicMock(),
            MagicMock(),
            library_dir=str(tmp_path / "Biblioteca"),
        )
        ep_none = TrackedEpisode(
            "777:ep03",
            777,
            3.0,
            None,  # type: ignore[arg-type]
            status=EpisodeStatus.ATRASADO_OU_ERRO,
            retry_count=2,
            error_message="Falha",
        )
        res_none = pipeline.resetar_erro_episodio(ep_none)
        assert res_none.status == EpisodeStatus.NA_JANELA_DE_BUSCA
        assert res_none.retry_count == 0
        assert res_none.error_message is None
        repo_mock.salvar_episodio.assert_called_once_with(res_none)
    finally:
        orq.encerrar()


def test_limpar_cache_tolera_permission_error_em_arquivo_travado(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Falha PermissionError em uma capa nao impede a remocao dos demais arquivos de cache."""
    capas_dir = Path(EnvJsonConfigStore().obter_capas_dir())
    capa_travada = capas_dir / "101.jpg"
    capa_livre = capas_dir / "102.jpg"
    cache_json = capas_dir / "temporada_cache.json"
    capa_travada.write_bytes(b"locked")
    capa_livre.write_bytes(b"free")
    cache_json.write_text("[]", encoding="utf-8")

    metadata = MagicMock()
    orq = OrquestradorOmnime(
        repo=RepositorioSqlite(str(tmp_path / "lock_cache.db")),
        metadata=metadata,
        indexer=MagicMock(),
        downloader=MagicMock(),
        post_processor=MagicMock(),
        player=MagicMock(),
        library_dir=str(tmp_path / "Biblioteca"),
        capas_dir=str(capas_dir),
    )
    remove_original = os.remove

    def _remove_com_lock(caminho: str | os.PathLike[str], *args, **kwargs) -> None:
        if os.path.basename(os.fspath(caminho)) == "101.jpg":
            raise PermissionError("Arquivo em uso")
        remove_original(caminho, *args, **kwargs)

    monkeypatch.setattr(os, "remove", _remove_com_lock)
    try:
        resumo = orq.limpar_cache_temporada_e_capas()
        assert resumo == {"capas_removidas": 1, "cache_temporada_removido": 1, "sinopses_removidas": 0}
        assert capa_travada.exists()
        assert not capa_livre.exists()
        assert not cache_json.exists()
    finally:
        orq.encerrar()

