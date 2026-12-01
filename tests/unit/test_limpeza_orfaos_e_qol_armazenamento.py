"""Testes unitarios de limpeza seletiva de orfaos, presenter de disco e QoL de Config -> Geral."""
from __future__ import annotations

import os
from pathlib import Path
from unittest.mock import MagicMock, patch

from PySide6.QtWidgets import QApplication

from omnime.controlador import ControladorApp
from omnime.domain.enums import EpisodeStatus
from omnime.domain.models import SearchProfile, TrackedEpisode
from omnime.infra.config_store import EnvJsonConfigStore
from omnime.orquestrador import OrquestradorOmnime
from omnime.presentation.contracts import (
    AppConfigDTO,
    DiskStorageSummaryDTO,
    LibraryOptimizationResultDTO,
    OrphanCleanupResultDTO,
)
from omnime.presentation.storage_presenter import (
    formatar_previa_limpeza_sobras,
    formatar_resultado_limpeza_sobras,
    formatar_resultado_otimizacao,
    formatar_resumo_armazenamento,
)
from omnime.repositories.sqlite_repository import RepositorioSqlite
from omnime.services.caminhos_pipeline import (
    obter_pasta_temp_downloads,
    obter_pasta_temp_downloads_legada,
    vincular_ou_copiar_video_para_biblioteca,
)
from omnime.services.limpeza_orfaos import LimpezaOrfaosService
from omnime.ui.pyside6.bloco_anime_watchlist import BlocoAnimeWatchlistQt
from omnime.ui.pyside6.modal_config import ModalConfiguracoesQt
from omnime.ui.pyside6.modal_perfil_anime import ModalPerfilAnimeQt
from omnime.ui.pyside6.modal_selecao_download import ModalSelecaoDownloadQt
from tests.fakes.fake_adapters import FakeIndexer, FakeMetadata, FakePlayer, FakePostProcessor
from tests.fakes.fake_view import FakeView


def _garantir_qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        return QApplication([])
    assert isinstance(app, QApplication)
    return app


def _criar_ep(
    episode_id: str,
    anilist_id: int,
    numero: float,
    status: EpisodeStatus,
    *,
    raw_file_path: str | None = None,
    processed_file_path: str | None = None,
    torrent_hash: str | None = None,
    is_watched: bool = False,
) -> TrackedEpisode:
    return TrackedEpisode(
        episode_id=episode_id,
        anilist_id=anilist_id,
        episode_number=numero,
        airing_at_utc="2026-01-01T12:00:00Z",
        status=status,
        raw_file_path=raw_file_path,
        processed_file_path=processed_file_path,
        torrent_hash=torrent_hash,
        is_watched=is_watched,
    )


def test_inspecionar_armazenamento_deduplica_hardlinks_e_separa_sobras(tmp_path: Path) -> None:
    """Mede biblioteca/downloads sem duplicar hardlinks e separa sobras temp e orfaos da biblioteca."""
    repo = RepositorioSqlite(str(tmp_path / "omnime.db"))
    try:
        lib_dir = tmp_path / "BibliotecaOmnime"
        lib_dir.mkdir()
        temp_dir = Path(obter_pasta_temp_downloads(str(lib_dir)))
        temp_dir.mkdir(parents=True, exist_ok=True)

        repo.salvar_obra(101, "Anime Ativo", SearchProfile())

        # Episodio 1 ativo com hardlink entre Biblioteca e temp
        raw_ep1 = temp_dir / "Anime Ativo" / "ep01.mkv"
        raw_ep1.parent.mkdir(parents=True, exist_ok=True)
        raw_ep1.write_bytes(b"A" * 1024)
        bib_ep1 = lib_dir / "Anime Ativo" / "Ep 01.mkv"
        vincular_ou_copiar_video_para_biblioteca(str(raw_ep1), str(bib_ep1))
        repo.salvar_episodio(
            _criar_ep(
                "101:1",
                101,
                1.0,
                EpisodeStatus.PRONTO_PARA_ASSISTIR,
                raw_file_path=str(raw_ep1),
                processed_file_path=str(bib_ep1),
                torrent_hash="hash_ep1",
            )
        )

        # Episodio 2 assistido com sobra exclusiva no temp
        raw_ep2 = temp_dir / "Anime Ativo" / "ep02.mkv"
        raw_ep2.write_bytes(b"B" * 2048)
        repo.salvar_episodio(
            _criar_ep(
                "101:2",
                101,
                2.0,
                EpisodeStatus.ASSISTIDO,
                raw_file_path=str(raw_ep2),
                processed_file_path=None,
                torrent_hash="hash_ep2",
                is_watched=True,
            )
        )

        # Sobra orfa no temp + parcial .!qB (deve ser ignorado)
        orf_temp = temp_dir / "Avulso" / "sobra.mkv"
        orf_temp.parent.mkdir(parents=True, exist_ok=True)
        orf_temp.write_bytes(b"C" * 512)
        parcial = temp_dir / "Avulso" / "baixando.mkv.!qB"
        parcial.write_bytes(b"P" * 256)

        # Video orfao na biblioteca (fora da watchlist) e arquivo nao-midia protegido
        orf_bib = lib_dir / "Anime Removido" / "ep01.mkv"
        orf_bib.parent.mkdir(parents=True, exist_ok=True)
        orf_bib.write_bytes(b"D" * 4096)
        nota_pessoal = lib_dir / "Anime Removido" / "notas.txt"
        nota_pessoal.write_text("nao apagar", encoding="utf-8")

        svc = LimpezaOrfaosService(repo, MagicMock(), str(lib_dir))
        diag = svc.inspecionar_armazenamento()

        assert diag.bytes_biblioteca >= 1024 + 4096
        assert diag.arquivos_temp_assistidos == 1
        assert diag.bytes_temp_assistidos == 2048
        assert diag.arquivos_temp_orfaos == 1
        assert diag.bytes_temp_orfaos == 512
        assert diag.arquivos_sobras_temp == 2
        assert diag.arquivos_biblioteca_orfaos == 1
        assert diag.bytes_biblioteca_orfaos == 4096
        assert diag.possui_temp_legado is False

        # Com pasta _temp_downloads legada presente
        Path(obter_pasta_temp_downloads_legada(str(lib_dir))).mkdir(parents=True, exist_ok=True)
        assert svc.inspecionar_armazenamento().possui_temp_legado is True
    finally:
        repo.encerrar()


def test_limpar_sobras_protege_ativos_lote_e_respeita_checkboxes(tmp_path: Path) -> None:
    """Protege batch compartilhado por episodio ativo, limpa seletivamente e preserva nao-midia."""
    repo = RepositorioSqlite(str(tmp_path / "omnime.db"))
    downloader = MagicMock()
    try:
        lib_dir = tmp_path / "Bib"
        lib_dir.mkdir()
        temp_dir = Path(obter_pasta_temp_downloads(str(lib_dir)))
        temp_dir.mkdir(parents=True, exist_ok=True)
        repo.salvar_obra(202, "Batch Anime", SearchProfile())

        # ep1 assistido e ep2 baixando compartilham hash_lote -> ep1 temp protegido
        pasta_lote = temp_dir / "BatchLote"
        pasta_lote.mkdir()
        raw_ep1 = pasta_lote / "ep01.mkv"
        raw_ep2 = pasta_lote / "ep02.mkv"
        raw_ep1.write_bytes(b"1" * 1000)
        raw_ep2.write_bytes(b"2" * 1000)
        repo.salvar_episodio(
            _criar_ep(
                "202:1",
                202,
                1.0,
                EpisodeStatus.ASSISTIDO,
                raw_file_path=str(raw_ep1),
                torrent_hash="hash_lote",
                is_watched=True,
            )
        )
        repo.salvar_episodio(
            _criar_ep(
                "202:2",
                202,
                2.0,
                EpisodeStatus.BAIXANDO,
                raw_file_path=str(raw_ep2),
                torrent_hash="hash_lote",
                is_watched=False,
            )
        )

        # ep3 assistido com hash exclusivo e biblioteca removida -> deve ser limpo e ter DB limpo
        raw_ep3 = temp_dir / "Solo" / "ep03.mkv"
        raw_ep3.parent.mkdir()
        raw_ep3.write_bytes(b"3" * 1500)
        repo.salvar_episodio(
            _criar_ep(
                "202:3",
                202,
                3.0,
                EpisodeStatus.ASSISTIDO,
                raw_file_path=str(raw_ep3),
                torrent_hash="hash_ep3",
                is_watched=True,
            )
        )

        # Orfao na Biblioteca e arquivo .txt nao-midia
        orf_bib = lib_dir / "Antigo" / "ep99.mkv"
        orf_bib.parent.mkdir(parents=True)
        orf_bib.write_bytes(b"9" * 3000)
        txt_bib = lib_dir / "Antigo" / "leia.txt"
        txt_bib.write_text("protegido", encoding="utf-8")

        svc = LimpezaOrfaosService(repo, downloader, str(lib_dir))

        # Rodada 1: apenas sobras temp (padrao); orfao da biblioteca deve permanecer
        res1 = svc.limpar_sobras(incluir_sobras_temp=True, incluir_orfaos_biblioteca=False)
        assert res1.arquivos_temp_removidos == 1
        assert res1.bytes_temp_liberados == 1500
        assert res1.arquivos_biblioteca_removidos == 0
        assert not raw_ep3.exists()
        assert raw_ep1.exists() and raw_ep2.exists()
        assert orf_bib.exists()
        assert txt_bib.exists()
        downloader.remover_torrent.assert_called_once_with("hash_ep3", apagar_dados=True)
        ep3_db = repo.obter_episodio("202:3")
        assert ep3_db is not None
        assert ep3_db.raw_file_path is None and ep3_db.torrent_hash is None

        # Rodada 2: incluir orfaos da biblioteca -> remove .mkv orfao mas preserva leia.txt
        res2 = svc.limpar_sobras(incluir_sobras_temp=False, incluir_orfaos_biblioteca=True)
        assert res2.arquivos_biblioteca_removidos == 1
        assert res2.bytes_biblioteca_liberados == 3000
        assert not orf_bib.exists()
        assert txt_bib.exists()
    finally:
        repo.encerrar()


def test_limpar_sobras_tolera_arquivo_em_uso_e_limpa_restante(tmp_path: Path) -> None:
    """PermissionError em um arquivo em uso registra em bloqueados e conclui limpeza restante."""
    repo = RepositorioSqlite(str(tmp_path / "omnime.db"))
    try:
        lib_dir = tmp_path / "Bib"
        lib_dir.mkdir()
        temp_dir = Path(obter_pasta_temp_downloads(str(lib_dir)))
        temp_dir.mkdir(parents=True)

        travado = temp_dir / "travado.mkv"
        livre = temp_dir / "livre.mkv"
        travado.write_bytes(b"T" * 500)
        livre.write_bytes(b"L" * 700)

        svc = LimpezaOrfaosService(repo, MagicMock(), str(lib_dir))
        orig_remove = os.remove

        def _fake_remove(path: str | bytes | os.PathLike[str]) -> None:
            if os.path.basename(os.fspath(path)) == "travado.mkv":
                raise PermissionError("em uso pelo processo")
            orig_remove(path)

        with patch("omnime.services.limpeza_orfaos.os.remove", side_effect=_fake_remove):
            res = svc.limpar_sobras(incluir_sobras_temp=True, incluir_orfaos_biblioteca=False)

        assert res.arquivos_temp_removidos == 1
        assert res.bytes_temp_liberados == 700
        assert len(res.bloqueados) == 1
        assert travado.exists()
        assert not livre.exists()
        assert "em uso foram ignorados" in res.mensagem
    finally:
        repo.encerrar()


def test_storage_presenter_formatacao_e_linguagem_clara() -> None:
    """Presenters Zero-GUI devem gerar textos humanos livres de jargoes tecnicos."""
    resumo = DiskStorageSummaryDTO(
        bytes_biblioteca=2 * 1024**3,
        bytes_downloads=500 * 1024**2,
        bytes_livres_volume=40 * 1024**3,
        arquivos_temp_assistidos=2,
        bytes_temp_assistidos=300 * 1024**2,
        arquivos_temp_orfaos=1,
        bytes_temp_orfaos=100 * 1024**2,
        arquivos_biblioteca_orfaos=3,
        bytes_biblioteca_orfaos=1024**3,
        possui_temp_legado=False,
    )
    txt_resumo = formatar_resumo_armazenamento(resumo)
    assert "Biblioteca:" in txt_resumo
    assert "Livre no disco:" in txt_resumo
    assert "hardlink" not in txt_resumo.lower()

    previa = formatar_previa_limpeza_sobras(resumo)
    assert "3 arquivo(s)" in previa.rotulo_sobras_temp
    assert "3 arquivo(s)" in previa.rotulo_orfaos_biblioteca
    assert previa.tem_algo_para_limpar is True

    opt_msg = formatar_resultado_otimizacao(
        LibraryOptimizationResultDTO(arquivos_verificados=5, hardlinks_criados=2, bytes_economizados=1024**3)
    )
    assert "hardlink" not in opt_msg.lower()
    assert "deduplicado" not in opt_msg.lower()

    limp_msg = formatar_resultado_limpeza_sobras(
        OrphanCleanupResultDTO(arquivos_temp_removidos=2, bytes_temp_liberados=1024**2)
    )
    assert "2 arquivo(s) removido(s)" in limp_msg


def test_modal_config_oculta_legado_exibe_espaco_e_limpeza_inline(tmp_path: Path) -> None:
    """Modal Config -> Geral oculta botao legado quando ausente, exibe resumo e limpa sobras inline."""
    _garantir_qapp()
    lib_dir = tmp_path / "BibliotecaOmnime"
    lib_dir.mkdir()
    temp_dir = Path(obter_pasta_temp_downloads(str(lib_dir)))
    temp_dir.mkdir(parents=True, exist_ok=True)
    sobra = temp_dir / "sobra_orfa.mkv"
    sobra.write_bytes(b"X" * 2048)

    env_path = tmp_path / ".env"
    store = EnvJsonConfigStore(str(tmp_path / "prefs.json"))
    cfg_ini = AppConfigDTO(
        library_dir=str(lib_dir),
        tradutor_exe_path="",
        mpchc_exe_path="",
        qb_url="http://127.0.0.1:18080",
        qb_username="admin",
        qb_password="123",
    )
    store.salvar(str(env_path), cfg_ini)
    repo = RepositorioSqlite(str(tmp_path / "omnime.db"))
    orq = OrquestradorOmnime(
        repo=repo,
        metadata=FakeMetadata(),
        indexer=FakeIndexer(),
        downloader=MagicMock(),
        post_processor=FakePostProcessor(),
        player=FakePlayer(),
        library_dir=str(lib_dir),
        config_store=store,
    )
    view = FakeView()
    ctrl = ControladorApp(
        view,
        orquestrador=orq,
        executor_assincrono=False,
        caminho_env=str(env_path),
        config_store=store,
    )
    try:
        modal = ModalConfiguracoesQt(None, ctrl.get_current_settings(), controller=ctrl)
        QApplication.processEvents()
        try:
            assert modal.btn_mover_temp_legado.isHidden() is True
            assert "Biblioteca:" in modal.lbl_espaco.text()
            assert "Livre no disco:" in modal.lbl_espaco.text()
            assert modal.painel_limpeza_sobras.isHidden() is True

            # Abre previa inline e valida defaults dos 2 checkboxes
            modal.btn_limpar_sobras.click()
            QApplication.processEvents()
            assert modal.painel_limpeza_sobras.isHidden() is False
            assert modal.painel_limpeza_sobras.chk_sobras_temp.isChecked() is True
            assert modal.painel_limpeza_sobras.chk_orfaos_bib.isChecked() is False

            # Cancelar nao apaga
            modal.painel_limpeza_sobras.btn_cancelar.click()
            QApplication.processEvents()
            assert modal.painel_limpeza_sobras.isHidden() is True
            assert sobra.exists()

            # Confirmar executa limpeza e atualiza label inline
            modal.btn_limpar_sobras.click()
            modal.painel_limpeza_sobras.btn_confirmar.click()
            QApplication.processEvents()
            assert not sobra.exists()
            assert modal.painel_limpeza_sobras.isHidden() is True
            assert "1 arquivo(s) removido(s)" in modal.lbl_status_biblioteca.text()
            assert modal.btn_deduplicar_hardlinks.text() == "Otimizar Espaço em Disco"
        finally:
            modal.close()
    finally:
        repo.encerrar()


def test_rotulos_humanizados_em_modais_e_watchlist() -> None:
    """Garante rotulos claros em PT-BR sem jargoes nos modais e card da Watchlist."""
    _garantir_qapp()
    modal_sel = ModalSelecaoDownloadQt(None, anime_title="Frieren", total_episodes=28)
    modal_perf = ModalPerfilAnimeQt(None, anilist_id=154587, title="Frieren")
    bloco = BlocoAnimeWatchlistQt(None)
    try:
        assert "temporada inteira" in modal_sel.chk_preferir_batch.text()
        assert "temporada inteira" in modal_perf.chk_preferir_batch.text()
        assert "Transcrever áudio automaticamente" in modal_perf.chk_whisper.text()
        assert bloco._acao_reconciliar_batch.text() == "Vincular Pacote de Episódios"
        assert bloco._acao_limpar_assistidos.text() == "Limpar vídeos assistidos"
    finally:
        modal_sel.close()
        modal_perf.close()
        bloco.close()
