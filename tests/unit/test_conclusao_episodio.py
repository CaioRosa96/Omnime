"""Testes unitarios e de regressao para o fluxo de conclusao e exclusao de video."""
from __future__ import annotations

import os
from pathlib import Path
from unittest.mock import MagicMock
import pytest

from omnime.config import GerenciadorConfig, salvar_config_em_env
from omnime.contratos_ui import AppConfigDTO, EpisodeViewDTO, InterfaceGraficaPort
from omnime.controlador import ControladorApp
from omnime.domain.enums import EpisodeStatus
from omnime.domain.models import PlayerSessionStatus, SearchProfile, TrackedEpisode
from omnime.orquestrador import OrquestradorOmnime
from omnime.repositories.sqlite_repository import RepositorioSqlite
from omnime.ui.ctk.card_episodio import CardEpisodio
from omnime.ui.ctk.modal_confirmacao_conclusao import ModalConfirmacaoConclusao

_ENV_CHAVES_ISOLAMENTO = (
    "OMNIME_LIBRARY_DIR",
    "TRADUTOR_EXE_PATH",
    "MPCHC_EXE_PATH",
    "QBITTORRENT_URL",
    "QBITTORRENT_USERNAME",
    "QBITTORRENT_PASSWORD",
    "OMNIME_AUTO_DELETE_WATCHED",
)


@pytest.fixture(autouse=True)
def _isolar_variaveis_ambiente(monkeypatch: pytest.MonkeyPatch) -> None:
    """Garante que alteracoes de .env/os.environ nos testes nao vazem para outros testes."""
    snapshot = {k: os.environ.get(k) for k in _ENV_CHAVES_ISOLAMENTO}
    yield
    for chave, valor_orig in snapshot.items():
        if valor_orig is None:
            monkeypatch.delenv(chave, raising=False)
            os.environ.pop(chave, None)
        else:
            os.environ[chave] = valor_orig


def _criar_orquestrador_isolado(tmp_path: Path, lib_dir: Path | None = None) -> tuple[OrquestradorOmnime, RepositorioSqlite, MagicMock]:
    repo = RepositorioSqlite(str(tmp_path / "test.db"))
    biblioteca = lib_dir or (tmp_path / "Biblioteca")
    biblioteca.mkdir(parents=True, exist_ok=True)
    player_mock = MagicMock()
    orq = OrquestradorOmnime(
        repo=repo,
        metadata=MagicMock(),
        indexer=MagicMock(),
        downloader=MagicMock(),
        post_processor=MagicMock(),
        player=player_mock,
        library_dir=str(biblioteca),
    )
    return orq, repo, player_mock


def test_config_auto_delete_watched_video_e_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Valida leitura e persistencia da flag auto_delete_watched_video."""
    monkeypatch.setenv("OMNIME_AUTO_DELETE_WATCHED", "true")
    assert GerenciadorConfig.get_auto_delete_watched_video() is True

    monkeypatch.setenv("OMNIME_AUTO_DELETE_WATCHED", "0")
    assert GerenciadorConfig.get_auto_delete_watched_video() is False

    caminho_env = str(tmp_path / ".env")
    cfg = AppConfigDTO(
        library_dir=str(tmp_path),
        tradutor_exe_path="trad.exe",
        mpchc_exe_path="mpc.exe",
        qb_url="http://localhost:8080",
        qb_username="admin",
        qb_password="pwd",
        auto_delete_watched_video=True,
    )
    salvar_config_em_env(caminho_env, cfg)
    with open(caminho_env, "r", encoding="utf-8") as f:
        conteudo = f.read()
    assert "OMNIME_AUTO_DELETE_WATCHED=true" in conteudo


def test_sqlite_limpar_arquivo_processado(tmp_path: Path) -> None:
    """Valida que limpar_arquivo_processado remove o caminho sem perder metadados."""
    repo = RepositorioSqlite(str(tmp_path / "test_clean.db"))
    repo.salvar_obra(100, "Anime 100", SearchProfile())
    caminho_video = str(tmp_path / "video.mkv")
    ep = TrackedEpisode(
        episode_id="ep_clean_1",
        anilist_id=100,
        episode_number=1.0,
        airing_at_utc="2026-11-16T12:00:00Z",
        status=EpisodeStatus.PRONTO_PARA_ASSISTIR,
        processed_file_path=caminho_video,
    )
    repo.salvar_episodio(ep)
    assert repo.obter_episodio("ep_clean_1").processed_file_path == caminho_video

    sucesso = repo.limpar_arquivo_processado("ep_clean_1")
    assert sucesso is True

    ep_pos = repo.obter_episodio("ep_clean_1")
    assert ep_pos.processed_file_path is None
    assert ep_pos.anilist_id == 100


def test_controlador_concluir_episodio_com_exclusao_de_arquivo(tmp_path: Path) -> None:
    """Valida que concluir_episodio com excluir_video remove o arquivo na biblioteca e marca assistido."""
    caminho_env = str(tmp_path / ".env")
    orq, repo, _ = _criar_orquestrador_isolado(tmp_path, lib_dir=tmp_path)
    repo.salvar_obra(200, "Anime 200", SearchProfile())
    video_dummy = tmp_path / "video_teste.mkv"
    video_dummy.write_text("conteudo-video", encoding="utf-8")

    ep = TrackedEpisode(
        episode_id="ep_del_1",
        anilist_id=200,
        episode_number=2.0,
        airing_at_utc="2026-11-16T12:00:00Z",
        status=EpisodeStatus.PRONTO_PARA_ASSISTIR,
        processed_file_path=str(video_dummy),
    )
    repo.salvar_episodio(ep)

    view_mock = MagicMock(spec=InterfaceGraficaPort)
    ctrl = ControladorApp(
        view=view_mock,
        orquestrador=orq,
        executor_assincrono=False,
        caminho_env=caminho_env,
    )

    assert video_dummy.is_file()

    ctrl.concluir_episodio("ep_del_1", excluir_video=True, sempre_excluir=False)

    assert not video_dummy.is_file()
    ep_final = repo.obter_episodio("ep_del_1")
    assert ep_final.is_watched is True
    assert ep_final.status == EpisodeStatus.ASSISTIDO
    assert ep_final.processed_file_path is None
    view_mock.update_episode_card.assert_called()


def test_controlador_concluir_episodio_sempre_excluir_persiste_preferencia(tmp_path: Path) -> None:
    """Valida que marcar sempre_excluir atualiza a configuracao do sistema sem vazamento de env."""
    caminho_env = str(tmp_path / ".env")
    orq, repo, _ = _criar_orquestrador_isolado(tmp_path)
    repo.salvar_obra(300, "Anime 300", SearchProfile())
    ep = TrackedEpisode(
        episode_id="ep_sempre_1",
        anilist_id=300,
        episode_number=3.0,
        airing_at_utc="2026-11-16T12:00:00Z",
        status=EpisodeStatus.PRONTO_PARA_ASSISTIR,
    )
    repo.salvar_episodio(ep)

    view_mock = MagicMock(spec=InterfaceGraficaPort)
    ctrl = ControladorApp(
        view=view_mock,
        orquestrador=orq,
        executor_assincrono=False,
        caminho_env=caminho_env,
    )

    ctrl.concluir_episodio("ep_sempre_1", excluir_video=False, sempre_excluir=True)
    assert ctrl.get_current_settings().auto_delete_watched_video is True


def test_concluir_episodio_bloqueia_exclusao_de_arquivo_em_seeding_ou_fora_da_biblioteca(tmp_path: Path) -> None:
    """Regressao: nunca apagar arquivo bruto em seed ou arquivo fora da pasta library_dir."""
    lib_dir = tmp_path / "Biblioteca"
    pasta_downloads = tmp_path / "Downloads_qBittorrent"
    lib_dir.mkdir()
    pasta_downloads.mkdir()

    # Caso 1: arquivo dentro da biblioteca mas igual ao raw_file_path (seeding direto)
    arq_seeding = lib_dir / "ep_seed.mkv"
    arq_seeding.write_bytes(b"seed-data")

    # Caso 2: arquivo fora da library_dir
    arq_externo = pasta_downloads / "ep_externo.mkv"
    arq_externo.write_bytes(b"external-data")

    orq, repo, _ = _criar_orquestrador_isolado(tmp_path, lib_dir=lib_dir)
    repo.salvar_obra(400, "Anime Seed", SearchProfile())

    repo.salvar_episodio(
        TrackedEpisode(
            episode_id="400:ep01",
            anilist_id=400,
            episode_number=1.0,
            airing_at_utc="2026-11-16T12:00:00Z",
            status=EpisodeStatus.PRONTO_PARA_ASSISTIR,
            raw_file_path=str(arq_seeding),
            processed_file_path=str(arq_seeding),
        )
    )
    repo.salvar_episodio(
        TrackedEpisode(
            episode_id="400:ep02",
            anilist_id=400,
            episode_number=2.0,
            airing_at_utc="2026-11-16T12:00:00Z",
            status=EpisodeStatus.PRONTO_PARA_ASSISTIR,
            processed_file_path=str(arq_externo),
        )
    )

    ep1 = orq.concluir_episodio("400:ep01", excluir_video=True)
    ep2 = orq.concluir_episodio("400:ep02", excluir_video=True)

    assert arq_seeding.is_file()
    assert arq_externo.is_file()
    assert ep1 is not None and ep1.processed_file_path == str(arq_seeding)
    assert ep2 is not None and ep2.processed_file_path == str(arq_externo)


def test_concluir_episodio_preserva_caminho_se_os_remove_falhar(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Regressao: se os.remove falhar por File Lock, manter processed_file_path no DB e no DTO."""
    lib_dir = tmp_path / "Biblioteca"
    orq, repo, _ = _criar_orquestrador_isolado(tmp_path, lib_dir=lib_dir)
    repo.salvar_obra(500, "Anime Lock", SearchProfile())
    video = lib_dir / "ep_lock.mkv"
    video.write_bytes(b"locked")

    repo.salvar_episodio(
        TrackedEpisode(
            episode_id="500:ep01",
            anilist_id=500,
            episode_number=1.0,
            airing_at_utc="2026-11-16T12:00:00Z",
            status=EpisodeStatus.PRONTO_PARA_ASSISTIR,
            processed_file_path=str(video),
        )
    )

    def _falhar_remove(path: str) -> None:
        raise PermissionError("Arquivo em uso pelo MPC-HC")

    monkeypatch.setattr(os, "remove", _falhar_remove)

    view_mock = MagicMock(spec=InterfaceGraficaPort)
    ctrl = ControladorApp(
        view=view_mock,
        orquestrador=orq,
        executor_assincrono=False,
        caminho_env=str(tmp_path / ".env"),
    )
    ctrl.concluir_episodio("500:ep01", excluir_video=True, sempre_excluir=False)

    ep_banco = repo.obter_episodio("500:ep01")
    assert ep_banco.is_watched is True
    assert ep_banco.status == EpisodeStatus.ASSISTIDO
    assert ep_banco.processed_file_path == str(video)

    dto_enviado = view_mock.update_episode_card.call_args[0][0]
    assert dto_enviado.processed_file_path == str(video)


def test_player_checkin_85_auto_exclui_quando_preferencia_ativa(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Regressao: ao atingir >= 85% e fechar player com OMNIME_AUTO_DELETE_WATCHED=true, excluir video."""
    monkeypatch.setenv("OMNIME_AUTO_DELETE_WATCHED", "true")
    lib_dir = tmp_path / "Biblioteca"
    orq, repo, player_mock = _criar_orquestrador_isolado(tmp_path, lib_dir=lib_dir)
    repo.salvar_obra(600, "Anime AutoDel", SearchProfile())
    video = lib_dir / "Anime AutoDel" / "Ep01.mkv"
    video.parent.mkdir(parents=True, exist_ok=True)
    video.write_bytes(b"video-content")

    repo.salvar_episodio(
        TrackedEpisode(
            episode_id="600:ep01",
            anilist_id=600,
            episode_number=1.0,
            airing_at_utc="2026-11-16T12:00:00Z",
            status=EpisodeStatus.EM_ANDAMENTO,
            processed_file_path=str(video),
        )
    )
    orq.player_mgr.active_player_episode_id = "600:ep01"
    player_mock.obter_status_reproducao.return_value = PlayerSessionStatus(
        is_running=False,
        filepath=str(video),
        position_ms=1300000,
        duration_ms=1420000,
        state=0,
    )

    ep_final = orq.monitorar_sessao_player_ativa()
    assert ep_final is not None
    assert ep_final.is_watched is True
    assert ep_final.status == EpisodeStatus.ASSISTIDO
    assert ep_final.processed_file_path is None
    assert not video.is_file()
    assert repo.obter_episodio("600:ep01").processed_file_path is None


def test_card_episodio_estados_pos_exclusao_e_pos_checkin_85_e_desmarcar(tmp_path: Path, shared_tk_root) -> None:
    """Regressao: estados do card apos check-in 85%, apos exclusao de video e ao desmarcar sem video."""
    orq, repo, _ = _criar_orquestrador_isolado(tmp_path)
    repo.salvar_obra(700, "Anime UI", SearchProfile())
    repo.salvar_episodio(
        TrackedEpisode(
            episode_id="700:ep01",
            anilist_id=700,
            episode_number=1.0,
            airing_at_utc="2026-11-16T12:00:00Z",
            status=EpisodeStatus.ASSISTIDO,
            is_watched=True,
            playback_position_ms=1350000,
            duration_ms=1420000,
            processed_file_path=None,
        )
    )
    ep_desmarcado = orq.alternar_episodio_assistido("700:ep01", False)
    assert ep_desmarcado is not None
    assert ep_desmarcado.status == EpisodeStatus.NA_JANELA_DE_BUSCA
    assert ep_desmarcado.playback_position_ms == 0
    assert repo.obter_episodio("700:ep01").playback_position_ms == 0

    if shared_tk_root is None:
        pytest.skip("Ambiente sem servidor grafico")
    root = shared_tk_root

    try:
        concluidos: list[EpisodeViewDTO] = []

        # Caso 1: check-in 85% ocorrido com arquivo ainda em disco -> mostra Reassistir e Confirmar Conclusao
        dto_pos_85 = EpisodeViewDTO(
            episode_id="700:ep02",
            anilist_id=700,
            episode_number=2.0,
            title="Episodio 02",
            airing_at_local_str="Seg 12:00",
            status="ASSISTIDO",
            playback_position_ms=1300000,
            duration_ms=1420000,
            is_watched=True,
            processed_file_path=str(tmp_path / "Biblioteca" / "Ep02.mkv"),
        )
        card = CardEpisodio(root, dto_pos_85, on_concluir=concluidos.append)
        assert card.btn_primario.cget("text") == "Reassistir"
        assert card.btn_primario.cget("state") == "normal"
        assert card.btn_recomecar.cget("text") == "Concluir e Limpar Vídeo"
        card.btn_recomecar.invoke()
        assert len(concluidos) == 1 and concluidos[0].episode_id == "700:ep02"

        # Caso 2: video excluido -> botao primario desabilitado ("Vídeo Excluído")
        dto_excluido = EpisodeViewDTO(
            episode_id="700:ep02",
            anilist_id=700,
            episode_number=2.0,
            title="Episodio 02",
            airing_at_local_str="Seg 12:00",
            status="ASSISTIDO",
            is_watched=True,
            processed_file_path=None,
        )
        card.atualizar_dados(dto_excluido)
        assert card.btn_primario.cget("state") == "disabled"
        assert card.btn_primario.cget("text") == "Vídeo Excluído"

        # Caso 3: episodio em retraducao (possui processed_file_path mas status TRADUZINDO) -> desabilitado
        dto_retrad = EpisodeViewDTO(
            episode_id="700:ep02",
            anilist_id=700,
            episode_number=2.0,
            title="Episodio 02",
            airing_at_local_str="Seg 12:00",
            status="TRADUZINDO",
            processed_file_path=str(tmp_path / "Biblioteca" / "Ep02.mkv"),
        )
        card.atualizar_dados(dto_retrad)
        assert card.btn_primario.cget("state") == "disabled"
        assert card.btn_primario.cget("text") == "Em Processamento..."

        # Caso 4: playback_position_ms > 0 com duration_ms == 0 -> exibe "Parou em MM:SS"
        dto_sem_dur = EpisodeViewDTO(
            episode_id="700:ep02",
            anilist_id=700,
            episode_number=2.0,
            title="Episodio 02",
            airing_at_local_str="Seg 12:00",
            status="EM_ANDAMENTO",
            playback_position_ms=515000,
            duration_ms=0,
            is_watched=False,
            processed_file_path=str(tmp_path / "Biblioteca" / "Ep02.mkv"),
        )
        card.atualizar_dados(dto_sem_dur)
        assert card.lbl_progresso.cget("text") == "Parou em 08:35"

        # Caso 5: clicar em Reassistir aciona on_play com from_beginning=True
        plays_acionados: list[tuple[str, bool]] = []
        card_reassistir = CardEpisodio(
            root, dto_pos_85, on_play=lambda eid, fb: plays_acionados.append((eid, fb))
        )
        card_reassistir.btn_primario.invoke()
        assert plays_acionados == [("700:ep02", True)]
    finally:
        for child in list(root.winfo_children()):
            try:
                child.destroy()
            except Exception:
                pass


def test_modal_confirmacao_conclusao_callbacks(shared_tk_root) -> None:
    """Valida construcao e disparo dos checkboxes do modal de confirmacao."""
    if shared_tk_root is None:
        pytest.skip("Ambiente sem servidor grafico")
    root = shared_tk_root

    try:
        confirmados: list[tuple[bool, bool]] = []

        def _callback(excluir: bool, sempre: bool) -> None:
            confirmados.append((excluir, sempre))

        modal = ModalConfirmacaoConclusao(
            root,
            titulo_episodio="Ep. 04 - Episodio 04",
            possui_arquivo_video=True,
            sempre_excluir_padrao=False,
            on_confirm=_callback,
        )
        assert modal.chk_excluir_atual.get() == 1
        assert modal.chk_sempre_excluir.get() == 0

        modal._confirmar()
        assert confirmados == [(True, False)]

        confirmados.clear()
        modal2 = ModalConfirmacaoConclusao(
            root,
            titulo_episodio="Ep. 05 - Sem Video",
            possui_arquivo_video=False,
            on_confirm=_callback,
        )
        modal2._confirmar()
        assert confirmados == [(False, False)]
    finally:
        for child in list(root.winfo_children()):
            try:
                child.destroy()
            except Exception:
                pass


def test_player_reassistir_inicia_do_zero_e_ignora_filepath_de_outro_video(tmp_path: Path) -> None:
    """Regressao ALTO-01: episodio assistido reabre em 0ms e WebUI de outro arquivo nao sobrescreve posicao."""
    lib_dir = tmp_path / "Biblioteca"
    orq, repo, player_mock = _criar_orquestrador_isolado(tmp_path, lib_dir=lib_dir)
    repo.salvar_obra(800, "Anime Guard", SearchProfile())
    video_ep1 = lib_dir / "Ep01.mkv"
    video_ep1.write_bytes(b"video1")

    repo.salvar_episodio(
        TrackedEpisode(
            episode_id="800:ep01",
            anilist_id=800,
            episode_number=1.0,
            airing_at_utc="2026-11-16T12:00:00Z",
            status=EpisodeStatus.ASSISTIDO,
            is_watched=True,
            playback_position_ms=1380000,
            duration_ms=1420000,
            processed_file_path=str(video_ep1),
        )
    )
    player_mock.reproduzir.return_value = True
    assert orq.reproduzir_episodio("800:ep01", from_beginning=False) is True
    player_mock.reproduzir.assert_called_with(str(video_ep1), start_ms=0)

    # Se o MPC-HC retornar status de outro arquivo diferente, nao deve sobrescrever 800:ep01
    player_mock.obter_status_reproducao.return_value = PlayerSessionStatus(
        is_running=True,
        filepath=str(lib_dir / "OutroAnime_Ep99.mkv"),
        position_ms=999000,
        duration_ms=1420000,
        state=2,
    )
    res_outro = orq.monitorar_sessao_player_ativa()
    assert res_outro is None
    assert repo.obter_episodio("800:ep01").playback_position_ms == 1380000
