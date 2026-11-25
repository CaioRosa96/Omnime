"""Testes de regressao para pasta _temp_downloads irma, botao Pasta, exclusao real e hardlinks."""
from __future__ import annotations

import os
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from omnime.contratos_ui import AppConfigDTO
from omnime.controlador import ControladorApp
from omnime.domain.enums import EpisodeStatus
from omnime.domain.models import PlayerSessionStatus, SearchProfile, TrackedEpisode
from omnime.infra.config_store import EnvJsonConfigStore
from omnime.orquestrador import OrquestradorOmnime
from omnime.preferencias_portateis import PreferenciasPortateis
from omnime.repositories.sqlite_repository import RepositorioSqlite
from omnime.services.caminhos_pipeline import (
    esta_em_pasta_temp_downloads,
    obter_pasta_temp_downloads,
    obter_pasta_temp_downloads_legada,
    pode_modificar_arquivo_biblioteca,
    vincular_ou_copiar_video_para_biblioteca,
)
from omnime.services.migracao_biblioteca import MigradorBibliotecaService
from tests.fakes.fake_adapters import FakeIndexer, FakeMetadata, FakePlayer, FakePostProcessor


def _criar_orquestrador(
    tmp_path: Path,
    lib_dir: Path,
    downloader=None,
    temp_dir: str | None = None,
):
    repo = RepositorioSqlite(str(tmp_path / "armazenamento.db"))
    dl = downloader or MagicMock()
    orq = OrquestradorOmnime(
        repo=repo,
        metadata=FakeMetadata(""),
        indexer=FakeIndexer(),
        downloader=dl,
        post_processor=FakePostProcessor(),
        player=FakePlayer(PlayerSessionStatus(False, None, 0, 0, 0)),
        library_dir=str(lib_dir),
        temp_downloads_dir=temp_dir,
    )
    return orq, repo, dl


def test_caminhos_temp_irma_legado_e_protecao(tmp_path: Path) -> None:
    lib_dir = tmp_path / "BibliotecaOmnime"
    irma = Path(obter_pasta_temp_downloads(str(lib_dir)))
    irma_anime = Path(obter_pasta_temp_downloads(str(lib_dir), "Clevatess II"))
    custom = Path(obter_pasta_temp_downloads(str(lib_dir), "Clevatess II", str(tmp_path / "CustomTemp")))
    legada = Path(obter_pasta_temp_downloads_legada(str(lib_dir)))

    assert irma == tmp_path / "BibliotecaOmnime_temp_downloads"
    assert irma_anime == tmp_path / "BibliotecaOmnime_temp_downloads" / "Clevatess II"
    assert custom == tmp_path / "CustomTemp" / "Clevatess II"
    assert legada == lib_dir / "_temp_downloads"

    assert esta_em_pasta_temp_downloads(str(irma_anime / "ep01.mkv"), str(lib_dir)) is True
    assert esta_em_pasta_temp_downloads(str(legada / "Anime" / "ep01.mkv"), str(lib_dir)) is True
    assert esta_em_pasta_temp_downloads(str(lib_dir / "Anime" / "ep01.mkv"), str(lib_dir)) is False

    pode_leg, _ = pode_modificar_arquivo_biblioteca(str(legada / "Anime" / "ep01.mkv"), None, str(lib_dir))
    pode_irma, _ = pode_modificar_arquivo_biblioteca(str(irma_anime / "ep01.mkv"), None, str(lib_dir))
    assert pode_leg is False
    assert pode_irma is False


def test_botao_pasta_nunca_abre_temp_downloads(tmp_path: Path) -> None:
    lib_dir = tmp_path / "BibliotecaOmnime"
    pasta_anime = lib_dir / "Anime Teste"
    pasta_temp = Path(obter_pasta_temp_downloads(str(lib_dir), "Anime Teste"))
    pasta_anime.mkdir(parents=True)
    pasta_temp.mkdir(parents=True)

    arq_proc = pasta_anime / "ep01.mkv"
    arq_raw_ep02 = pasta_temp / "ep02.mkv"
    arq_raw_ep03 = pasta_temp / "ep03.mkv"
    arq_proc.write_bytes(b"ok")
    arq_raw_ep02.write_bytes(b"raw2")
    arq_raw_ep03.write_bytes(b"raw3")

    orq, repo, _ = _criar_orquestrador(tmp_path, lib_dir)
    repo.salvar_obra(100, "Anime Teste", SearchProfile())
    repo.salvar_obra(200, "Anime Sem Pasta", SearchProfile())
    repo.salvar_episodio(
        TrackedEpisode(
            episode_id="100:ep01",
            anilist_id=100,
            episode_number=1.0,
            airing_at_utc="2026-11-16T10:00:00Z",
            status=EpisodeStatus.PRONTO_PARA_ASSISTIR,
            raw_file_path=str(pasta_temp / "ep01.mkv"),
            processed_file_path=str(arq_proc),
        )
    )
    repo.salvar_episodio(
        TrackedEpisode(
            episode_id="100:ep02",
            anilist_id=100,
            episode_number=2.0,
            airing_at_utc="2026-11-16T10:00:00Z",
            status=EpisodeStatus.ASSISTIDO,
            is_watched=True,
            raw_file_path=str(arq_raw_ep02),
            processed_file_path=None,
        )
    )
    repo.salvar_episodio(
        TrackedEpisode(
            episode_id="100:ep03",
            anilist_id=100,
            episode_number=3.0,
            airing_at_utc="2026-11-16T10:00:00Z",
            status=EpisodeStatus.ATRASADO_OU_ERRO,
            raw_file_path=str(arq_raw_ep03),
            processed_file_path=None,
        )
    )
    repo.salvar_episodio(
        TrackedEpisode(
            episode_id="200:ep01",
            anilist_id=200,
            episode_number=1.0,
            airing_at_utc="2026-11-16T10:00:00Z",
            status=EpisodeStatus.ASSISTIDO,
            is_watched=True,
            raw_file_path=str(lib_dir / "_temp_downloads" / "Anime Sem Pasta" / "ep01.mkv"),
            processed_file_path=None,
        )
    )

    abertas: list[str] = []
    launcher = MagicMock()
    launcher.abrir_pasta.side_effect = lambda p: abertas.append(p) or True
    view = MagicMock()
    ctrl = ControladorApp(
        view=view,
        orquestrador=orq,
        executor_assincrono=False,
        caminho_env=str(tmp_path / ".env"),
        system_launcher=launcher,
    )

    ctrl.open_episode_folder("100:ep01")
    ctrl.open_episode_folder("100:ep02")
    ctrl.open_episode_folder("100:ep03")
    ctrl.open_episode_folder("200:ep01")

    assert abertas == [
        str(pasta_anime),
        str(pasta_anime),
        str(pasta_anime),
        str(lib_dir),
    ]
    orq.encerrar()


def test_exclusao_episodio_remove_torrent_e_temp_respeitando_batch(tmp_path: Path) -> None:
    lib_dir = tmp_path / "BibliotecaOmnime"
    pasta_temp = Path(obter_pasta_temp_downloads(str(lib_dir), "Batch Anime"))
    pasta_anime = lib_dir / "Batch Anime"
    pasta_temp.mkdir(parents=True)

    raw_ep01 = pasta_temp / "ep01.mkv"
    raw_ep02 = pasta_temp / "ep02.mkv"
    raw_ep01.write_bytes(b"conteudo_ep01")
    raw_ep02.write_bytes(b"conteudo_ep02")

    proc_ep01, _ = vincular_ou_copiar_video_para_biblioteca(str(raw_ep01), str(pasta_anime))
    proc_ep02, _ = vincular_ou_copiar_video_para_biblioteca(str(raw_ep02), str(pasta_anime))

    dl = MagicMock()
    dl.remover_torrent.return_value = True
    orq, repo, _ = _criar_orquestrador(tmp_path, lib_dir, downloader=dl)
    repo.salvar_obra(300, "Batch Anime", SearchProfile())
    hash_batch = "b" * 40
    repo.salvar_episodio(
        TrackedEpisode(
            episode_id="300:ep01",
            anilist_id=300,
            episode_number=1.0,
            airing_at_utc="2026-11-16T10:00:00Z",
            status=EpisodeStatus.PRONTO_PARA_ASSISTIR,
            torrent_hash=hash_batch,
            raw_file_path=str(raw_ep01),
            processed_file_path=proc_ep01,
        )
    )
    repo.salvar_episodio(
        TrackedEpisode(
            episode_id="300:ep02",
            anilist_id=300,
            episode_number=2.0,
            airing_at_utc="2026-11-16T10:00:00Z",
            status=EpisodeStatus.PRONTO_PARA_ASSISTIR,
            torrent_hash=hash_batch,
            raw_file_path=str(raw_ep02),
            processed_file_path=proc_ep02,
        )
    )

    ep1_res = orq.concluir_episodio("300:ep01", excluir_video=True)
    assert ep1_res is not None
    assert not Path(proc_ep01).exists()
    assert raw_ep01.is_file()
    dl.remover_torrent.assert_not_called()
    ep1_db = repo.obter_episodio("300:ep01")
    assert ep1_db is not None and ep1_db.processed_file_path is None

    ep2_res = orq.concluir_episodio("300:ep02", excluir_video=True)
    assert ep2_res is not None
    assert not Path(proc_ep02).exists()
    assert not raw_ep02.exists()
    dl.remover_torrent.assert_called_once_with(hash_batch, apagar_dados=True)
    ep2_db = repo.obter_episodio("300:ep02")
    assert ep2_db is not None
    assert ep2_db.processed_file_path is None
    assert ep2_db.raw_file_path is None
    assert ep2_db.torrent_hash is None
    orq.encerrar()


def test_exclusao_episodio_unico_limpa_disco_e_colunas_sqlite(tmp_path: Path) -> None:
    lib_dir = tmp_path / "BibliotecaOmnime"
    pasta_temp = Path(obter_pasta_temp_downloads(str(lib_dir), "Solo Anime"))
    pasta_anime = lib_dir / "Solo Anime"
    pasta_temp.mkdir(parents=True)

    raw_ep01 = pasta_temp / "solo_01.mkv"
    raw_ep01.write_bytes(b"dados_solo_real")
    proc_ep01, hl = vincular_ou_copiar_video_para_biblioteca(str(raw_ep01), str(pasta_anime))
    assert hl is True

    dl = MagicMock()
    dl.remover_torrent.return_value = True
    orq, repo, _ = _criar_orquestrador(tmp_path, lib_dir, downloader=dl)
    repo.salvar_obra(301, "Solo Anime", SearchProfile())
    hash_solo = "c" * 40
    repo.salvar_episodio(
        TrackedEpisode(
            episode_id="301:ep01",
            anilist_id=301,
            episode_number=1.0,
            airing_at_utc="2026-11-16T10:00:00Z",
            status=EpisodeStatus.PRONTO_PARA_ASSISTIR,
            torrent_hash=hash_solo,
            raw_file_path=str(raw_ep01),
            processed_file_path=proc_ep01,
        )
    )

    res = orq.concluir_episodio("301:ep01", excluir_video=True)
    assert res is not None
    assert res.processed_file_path is None
    assert res.raw_file_path is None
    assert res.torrent_hash is None
    assert not Path(proc_ep01).exists()
    assert not raw_ep01.exists()
    dl.remover_torrent.assert_called_once_with(hash_solo, apagar_dados=True)

    ep_db = repo.obter_episodio("301:ep01")
    assert ep_db is not None
    assert ep_db.is_watched is True
    assert ep_db.status == EpisodeStatus.ASSISTIDO
    assert ep_db.processed_file_path is None
    assert ep_db.raw_file_path is None
    assert ep_db.torrent_hash is None
    orq.encerrar()


def test_remover_da_watchlist_remove_torrents_e_temp_preservando_biblioteca_e_compartilhado(tmp_path: Path) -> None:
    lib_dir = tmp_path / "BibliotecaOmnime"
    pasta_temp_irma = Path(obter_pasta_temp_downloads(str(lib_dir), "Obra Alvo"))
    pasta_temp_legada = Path(obter_pasta_temp_downloads_legada(str(lib_dir), "Obra Alvo"))
    pasta_lib_alvo = lib_dir / "Obra Alvo"
    pasta_temp_irma.mkdir(parents=True)
    pasta_temp_legada.mkdir(parents=True)
    pasta_lib_alvo.mkdir(parents=True)

    arq_temp1 = pasta_temp_irma / "ep01.mkv"
    arq_temp2 = pasta_temp_legada / "ep02.mkv"
    arq_lib = pasta_lib_alvo / "ep01.mkv"
    arq_temp1.write_bytes(b"temp1")
    arq_temp2.write_bytes(b"temp2")
    arq_lib.write_bytes(b"final_na_biblioteca")

    dl = MagicMock()
    dl.remover_torrent.return_value = True
    orq, repo, _ = _criar_orquestrador(tmp_path, lib_dir, downloader=dl)
    repo.salvar_obra(401, "Obra Alvo", SearchProfile())
    repo.salvar_obra(402, "Outra Obra", SearchProfile())
    hash_exclusivo = "d" * 40
    hash_compartilhado = "e" * 40
    repo.salvar_episodio(
        TrackedEpisode(
            episode_id="401:ep01",
            anilist_id=401,
            episode_number=1.0,
            airing_at_utc="2026-11-16T10:00:00Z",
            status=EpisodeStatus.PRONTO_PARA_ASSISTIR,
            torrent_hash=hash_exclusivo,
            raw_file_path=str(arq_temp1),
            processed_file_path=str(arq_lib),
        )
    )
    repo.salvar_episodio(
        TrackedEpisode(
            episode_id="401:ep02",
            anilist_id=401,
            episode_number=2.0,
            airing_at_utc="2026-11-16T10:00:00Z",
            status=EpisodeStatus.BAIXANDO,
            torrent_hash=hash_compartilhado,
            raw_file_path=str(arq_temp2),
        )
    )
    repo.salvar_episodio(
        TrackedEpisode(
            episode_id="402:ep01",
            anilist_id=402,
            episode_number=1.0,
            airing_at_utc="2026-11-16T10:00:00Z",
            status=EpisodeStatus.PRONTO_PARA_ASSISTIR,
            torrent_hash=hash_compartilhado,
            raw_file_path=str(arq_temp2),
        )
    )

    assert orq.remover_da_watchlist(401) is True
    assert repo.obter_obra(401) is None
    dl.remover_torrent.assert_called_once_with(hash_exclusivo, apagar_dados=True)
    assert not arq_temp1.exists()
    assert arq_temp2.exists()
    assert arq_lib.is_file()
    orq.encerrar()


def test_otimizador_biblioteca_deduplica_copias_identicas_sem_tocar_tdl(tmp_path: Path) -> None:
    from omnime.services.otimizador_biblioteca import OtimizadorBibliotecaService

    lib_dir = tmp_path / "BibliotecaOmnime"
    pasta_temp = Path(obter_pasta_temp_downloads(str(lib_dir), "Clevatess II"))
    pasta_lib = lib_dir / "Clevatess II"
    pasta_temp.mkdir(parents=True)
    pasta_lib.mkdir(parents=True)

    conteudo_a = b"A" * 4096
    raw_dup = pasta_temp / "S02E01.mkv"
    proc_dup = pasta_lib / "S02E01.mkv"
    raw_dup.write_bytes(conteudo_a)
    proc_dup.write_bytes(conteudo_a)

    raw_tdl = pasta_temp / "S02E02.mkv"
    proc_tdl = pasta_lib / "S02E02_PT.mkv"
    raw_tdl.write_bytes(b"B" * 4096)
    proc_tdl.write_bytes(b"C" * 4096)

    raw_hl = pasta_temp / "S02E03.mkv"
    raw_hl.write_bytes(b"D" * 2048)
    proc_hl, _ = vincular_ou_copiar_video_para_biblioteca(str(raw_hl), str(pasta_lib))

    repo = RepositorioSqlite(str(tmp_path / "opt.db"))
    repo.salvar_obra(198946, "Clevatess II", SearchProfile())
    for num, r_path, p_path, src in (
        (1.0, raw_dup, proc_dup, "ORIGINAL_PT"),
        (2.0, raw_tdl, proc_tdl, "TDL"),
        (3.0, raw_hl, proc_hl, "ORIGINAL_PT"),
    ):
        repo.salvar_episodio(
            TrackedEpisode(
                episode_id=f"198946:ep{int(num):02d}",
                anilist_id=198946,
                episode_number=num,
                airing_at_utc="2026-11-16T10:00:00Z",
                status=EpisodeStatus.PRONTO_PARA_ASSISTIR,
                fonte_legenda=src,
                raw_file_path=str(r_path),
                processed_file_path=str(p_path),
            )
        )

    assert os.path.samefile(raw_dup, proc_dup) is False
    otim = OtimizadorBibliotecaService(repo=repo, library_dir=str(lib_dir))
    res = otim.deduplicar_hardlinks()

    assert res.arquivos_verificados == 3
    assert res.hardlinks_criados == 1
    assert res.bytes_economizados == len(conteudo_a)
    assert res.ja_hardlinks == 1
    assert res.ignorados_diferentes == 1
    assert os.path.samefile(raw_dup, proc_dup) is True
    assert os.stat(raw_dup).st_nlink >= 2
    assert raw_dup.read_bytes() == conteudo_a
    assert os.path.samefile(raw_tdl, proc_tdl) is False
    assert proc_tdl.read_bytes() == b"C" * 4096
    repo.encerrar()


def test_migrar_temp_downloads_legado_para_pasta_irma(tmp_path: Path) -> None:
    lib_dir = tmp_path / "BibliotecaOmnime"
    legada = lib_dir / "_temp_downloads" / "Frieren"
    legada.mkdir(parents=True)
    arq = legada / "Frieren_01.mkv"
    arq.write_bytes(b"dados_frieren")

    dl = MagicMock()
    dl.esta_online.return_value = True
    dl.mover_torrent.return_value = True
    repo = RepositorioSqlite(str(tmp_path / "mig_leg.db"))
    repo.salvar_obra(154587, "Frieren", SearchProfile())
    hash_t = "f" * 40
    repo.salvar_episodio(
        TrackedEpisode(
            episode_id="154587:ep01",
            anilist_id=154587,
            episode_number=1.0,
            airing_at_utc="2026-11-16T10:00:00Z",
            status=EpisodeStatus.PRONTO_PARA_ASSISTIR,
            torrent_hash=hash_t,
            raw_file_path=str(arq),
        )
    )

    migrador = MigradorBibliotecaService(repo=repo, downloader=dl)
    res = migrador.migrar_temp_downloads_legado(str(lib_dir))

    destino_esperado = Path(obter_pasta_temp_downloads(str(lib_dir), "Frieren")) / "Frieren_01.mkv"
    assert res.success is True
    assert res.has_enough_space is True
    assert res.moved_files_count == 1
    assert destino_esperado.is_file()
    assert not (lib_dir / "_temp_downloads").exists()
    dl.mover_torrent.assert_called_once_with(hash_t, str(destino_esperado.parent))
    ep_pos = repo.obter_episodio("154587:ep01")
    assert ep_pos is not None and ep_pos.raw_file_path == str(destino_esperado)
    repo.encerrar()


def test_config_store_e_modal_config_expoe_temp_dir_e_otimizacao(tmp_path: Path, monkeypatch, shared_app_gui) -> None:
    monkeypatch.delenv("OMNIME_TEMP_DOWNLOADS_DIR", raising=False)
    store = EnvJsonConfigStore(diretorio_execucao=str(tmp_path), diretorio_projeto=str(tmp_path))
    env_file = tmp_path / ".env"
    pasta_temp_custom = str(tmp_path / "SeedExterno")

    store.salvar(
        str(env_file),
        AppConfigDTO(
            library_dir=str(tmp_path / "Bib"),
            tradutor_exe_path="",
            mpchc_exe_path="",
            qb_url="http://127.0.0.1:8080",
            qb_username="admin",
            qb_password="123",
            temp_downloads_dir=pasta_temp_custom,
        ),
    )

    assert "OMNIME_TEMP_DOWNLOADS_DIR" not in os.environ
    assert store.carregar().temp_downloads_dir == pasta_temp_custom
    assert "OMNIME_TEMP_DOWNLOADS_DIR" in PreferenciasPortateis.CHAVES_PERMITIDAS

    if shared_app_gui is None:
        pytest.skip("Ambiente sem servidor grafico disponivel para CustomTkinter")

    from omnime.ui.ctk.modal_config import ModalConfiguracoes

    cfg = AppConfigDTO(
        library_dir=str(tmp_path / "Bib"),
        tradutor_exe_path="",
        mpchc_exe_path="",
        qb_url="http://127.0.0.1:8080",
        qb_username="admin",
        qb_password="123",
        temp_downloads_dir=pasta_temp_custom,
    )
    modal = ModalConfiguracoes(shared_app_gui, cfg)
    try:
        assert modal.entry_temp_downloads.get().strip() == pasta_temp_custom
        assert hasattr(modal, "btn_deduplicar_hardlinks")
        assert hasattr(modal, "btn_mover_temp_legado")
        construida = modal.obter_config_construida()
        assert construida.temp_downloads_dir == pasta_temp_custom
    finally:
        modal.destroy()
