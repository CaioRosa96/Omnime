"""Testes de regressao para seguranca de torrent_hash compartilhado e ReconciliadorBatchLocalService."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock

from omnime.domain.enums import EpisodeStatus
from omnime.domain.models import PostProcessResult, SearchProfile, TrackedEpisode
from omnime.orquestrador import OrquestradorOmnime
from omnime.repositories.sqlite_repository import RepositorioSqlite
from omnime.services.auditoria_biblioteca import AuditoriaBibliotecaService
from omnime.services.substituicao_pt_service import SubstituicaoPtService


def test_cancelar_substituicao_nao_apaga_torrent_compartilhado_em_batch(tmp_path: Path) -> None:
    """So chama remover_torrent(..., apagar_dados=True) se nenhum outro episodio usar o mesmo hash."""
    repo = RepositorioSqlite(str(tmp_path / "shared_hash.db"))
    downloader = MagicMock()
    indexer = MagicMock()
    lib_dir = tmp_path / "Biblioteca"
    lib_dir.mkdir()

    hash_batch = "e" * 40
    passado = (datetime.now(timezone.utc) - timedelta(hours=3)).isoformat()
    repo.salvar_obra(7001, "Clevatess II", SearchProfile())
    repo.salvar_episodio(
        TrackedEpisode(
            "7001:ep01", 7001, 1.0, passado,
            status=EpisodeStatus.PRONTO_PARA_ASSISTIR, torrent_hash=hash_batch, em_substituicao=True,
        )
    )
    repo.salvar_episodio(
        TrackedEpisode(
            "7001:ep02", 7001, 2.0, passado,
            status=EpisodeStatus.BAIXANDO, torrent_hash=hash_batch,
        )
    )

    service = SubstituicaoPtService(repo=repo, indexer=indexer, downloader=downloader, library_dir=str(lib_dir))
    service._substituicoes_ativas["7001:ep01"] = {"info_hash": hash_batch}

    restaurado = service.cancelar_substituicao("7001:ep01")
    assert restaurado is not None and restaurado.em_substituicao is False
    downloader.remover_torrent.assert_not_called()

    # Quando o hash e exclusivo de um unico episodio, remove normalmente
    hash_exclusivo = "f" * 40
    repo.salvar_episodio(
        TrackedEpisode(
            "7001:ep03", 7001, 3.0, passado,
            status=EpisodeStatus.PRONTO_PARA_ASSISTIR, torrent_hash=hash_exclusivo, em_substituicao=True,
        )
    )
    service._substituicoes_ativas["7001:ep03"] = {"info_hash": hash_exclusivo}
    service.cancelar_substituicao("7001:ep03")
    downloader.remover_torrent.assert_called_once_with(hash_exclusivo, apagar_dados=True)
    repo.encerrar()


def test_auditoria_e_retradutor_resolvem_via_obter_arquivo_episodio(tmp_path: Path) -> None:
    """AuditoriaBibliotecaService e RetradutorLegendasService usam obter_arquivo_episodio."""
    repo = RepositorioSqlite(str(tmp_path / "audit_batch.db"))
    downloader = MagicMock()
    post_processor = MagicMock()
    indexer = MagicMock()
    metadata = MagicMock()
    player = MagicMock()
    lib_dir = tmp_path / "Biblioteca"

    orq = OrquestradorOmnime(
        repo=repo, metadata=metadata, indexer=indexer,
        downloader=downloader, post_processor=post_processor,
        player=player, library_dir=str(lib_dir),
    )

    seed_dir = tmp_path / "seed"
    seed_dir.mkdir()
    ep2_raw = seed_dir / "Clevatess S02E02.mkv"
    ep2_raw.write_bytes(b"video_ep2_correto")
    ep10_raw = seed_dir / "Clevatess S02E10.mkv"
    ep10_raw.write_bytes(b"video_ep10_maior_errado" * 10)

    hash_batch = "1" * 40
    downloader.obter_arquivo_principal.return_value = str(ep10_raw)
    downloader.obter_arquivo_episodio.side_effect = (
        lambda h, num, season_number=None: str(ep2_raw) if abs(float(num) - 2.0) < 0.001 else None
    )

    repo.salvar_obra(7002, "Clevatess II", SearchProfile())
    passado = (datetime.now(timezone.utc) - timedelta(hours=3)).isoformat()
    repo.salvar_episodio(
        TrackedEpisode(
            "7002:ep02", 7002, 2.0, passado,
            status=EpisodeStatus.PRONTO_PARA_ASSISTIR,
            torrent_hash=hash_batch,
            raw_file_path=None,
            processed_file_path=str(lib_dir / "Clevatess II" / "sumiu.mkv"),
        )
    )

    post_processor.processar_episodio.side_effect = lambda req: PostProcessResult(
        success=True, exit_code=2, skipped_already_exists=True, should_retry=False, output_video_path=req.input_mkv_path
    )

    auditoria = AuditoriaBibliotecaService(repo=repo, downloader=downloader)
    reprocessados = auditoria.auditar_e_reprocessar(set(), orq.pipeline._executar_pos_processamento)
    assert len(reprocessados) == 1
    assert reprocessados[0].raw_file_path == str(ep2_raw)

    # Retraducao forcada sem raw_file_path salvo tambem busca ep02 especifico (e nao S02E10!)
    ep2_salvo = repo.obter_episodio("7002:ep02")
    assert ep2_salvo is not None
    repo.salvar_episodio(
        TrackedEpisode(
            ep2_salvo.episode_id, ep2_salvo.anilist_id, ep2_salvo.episode_number, ep2_salvo.airing_at_utc,
            status=EpisodeStatus.PRONTO_PARA_ASSISTIR,
            torrent_hash=hash_batch,
            raw_file_path=None,
            processed_file_path=ep2_salvo.processed_file_path,
        )
    )

    def _retrad(req):
        assert req.input_mkv_path == str(ep2_raw)
        saida = lib_dir / "Clevatess II" / "Clevatess S02E02_PT-BR.mkv"
        saida.write_bytes(b"retraduzido_ep2")
        return PostProcessResult(True, 0, False, False, str(saida))

    post_processor.processar_episodio.side_effect = _retrad
    retraduzido = orq.forcar_traducao_episodio("7002:ep02")
    assert retraduzido is not None and retraduzido.status == EpisodeStatus.PRONTO_PARA_ASSISTIR
    orq.encerrar()


def test_reconciliador_batch_local_corrige_ep_errado_e_substitui_tdl_sem_tocar_seed(tmp_path: Path) -> None:
    """Reconcilia pasta local _temp_downloads/<anime>/ corrigindo ep02->S02E10 e trocando TDL por ORIGINAL_PT."""
    repo = RepositorioSqlite(str(tmp_path / "reconcile.db"))
    downloader = MagicMock()
    downloader.listar_arquivos_torrent.return_value = []
    post_processor = MagicMock()
    indexer = MagicMock()
    metadata = MagicMock()
    player = MagicMock()
    lib_dir = tmp_path / "Biblioteca"

    orq = OrquestradorOmnime(
        repo=repo, metadata=metadata, indexer=indexer,
        downloader=downloader, post_processor=post_processor,
        player=player, library_dir=str(lib_dir),
    )

    repo.salvar_obra(
        7003, "Clevatess II", SearchProfile(target_subtitle_lang="pt-br"),
        title_english="Clevatess Season 2", total_episodes=3,
    )

    # Pasta _temp_downloads/Clevatess II com pacote batch AnoZu em seeding + avulso Yameii Dub
    pasta_temp_anime = lib_dir / "_temp_downloads" / "Clevatess II"
    pasta_batch = pasta_temp_anime / "[AnoZu] Clevatess S02 1080p CR WEB-DL Multi-Sub DDP 2.0 H.264"
    pasta_batch.mkdir(parents=True)
    seed_ep1 = pasta_batch / "[AnoZu] Clevatess S02E01 1080p Multi-Sub.mkv"
    seed_ep2 = pasta_batch / "[AnoZu] Clevatess S02E02 1080p Multi-Sub.mkv"
    seed_ep3 = pasta_batch / "[AnoZu] Clevatess S02E03 1080p Multi-Sub.mkv"
    seed_ep10 = pasta_batch / "[AnoZu] Clevatess S02E10 1080p Multi-Sub.mkv"
    avulso_dub = pasta_temp_anime / "[Yameii] Clevatess - S02E03 [English Dub] [1080p].mkv"

    for arq in (seed_ep1, seed_ep2, seed_ep3, seed_ep10, avulso_dub):
        arq.write_bytes(f"seed_{arq.name}".encode("utf-8"))

    # Estado degradado previo na Biblioteca e no banco:
    pasta_bib = lib_dir / "Clevatess II"
    pasta_bib.mkdir(parents=True)
    proc_errado_ep2 = pasta_bib / "[AnoZu] Clevatess S02E10 1080p Multi-Sub.mkv"
    proc_errado_ep2.write_bytes(b"copia_errada_ep10")
    proc_tdl_ep3 = pasta_bib / "[Yameii] Clevatess - S02E03_PT-BR.mkv"
    proc_tdl_ep3.write_bytes(b"tdl_ruim_dub")

    passado = (datetime.now(timezone.utc) - timedelta(hours=4)).isoformat()
    # ep01: estava com erro de busca
    repo.salvar_episodio(
        TrackedEpisode("7003:ep01", 7003, 1.0, passado, status=EpisodeStatus.ATRASADO_OU_ERRO, error_message="Erro")
    )
    # ep02: vinculado ao S02E10 errado!
    repo.salvar_episodio(
        TrackedEpisode(
            "7003:ep02", 7003, 2.0, passado,
            status=EpisodeStatus.PRONTO_PARA_ASSISTIR,
            raw_file_path=str(seed_ep10),
            processed_file_path=str(proc_errado_ep2),
            fonte_legenda="ORIGINAL_PT",
        )
    )
    # ep03: traduzido via TDL sobre avulso ruim
    repo.salvar_episodio(
        TrackedEpisode(
            "7003:ep03", 7003, 3.0, passado,
            status=EpisodeStatus.PRONTO_PARA_ASSISTIR,
            raw_file_path=str(avulso_dub),
            processed_file_path=str(proc_tdl_ep3),
            fonte_legenda="TDL",
        )
    )

    # Batch AnoZu ja contem legenda PT-BR nativa -> skipped_already_exists=True
    post_processor.processar_episodio.side_effect = lambda req: PostProcessResult(
        success=True, exit_code=2, skipped_already_exists=True, should_retry=False, output_video_path=req.input_mkv_path
    )

    res = orq.reconciliar_batch_local(7003)
    assert res.arquivos_mapeados >= 3
    assert res.episodios_corrigidos == 1
    assert res.episodios_atualizados_pt == 1
    assert res.episodios_vinculados == 1

    ep1_pos = repo.obter_episodio("7003:ep01")
    ep2_pos = repo.obter_episodio("7003:ep02")
    ep3_pos = repo.obter_episodio("7003:ep03")

    assert ep1_pos is not None and ep1_pos.status == EpisodeStatus.PRONTO_PARA_ASSISTIR
    assert ep1_pos.raw_file_path == str(seed_ep1) and ep1_pos.fonte_legenda == "ORIGINAL_PT"

    assert ep2_pos is not None and ep2_pos.raw_file_path == str(seed_ep2)
    assert ep2_pos.processed_file_path is not None and "S02E02" in ep2_pos.processed_file_path
    assert not proc_errado_ep2.exists()  # Copia errada na biblioteca foi limpa

    assert ep3_pos is not None and ep3_pos.raw_file_path == str(seed_ep3)
    assert ep3_pos.fonte_legenda == "ORIGINAL_PT"
    assert ep3_pos.processed_file_path is not None and "S02E03 1080p Multi-Sub" in ep3_pos.processed_file_path
    assert not proc_tdl_ep3.exists()  # Versao TDL antiga na biblioteca foi limpa

    # Garantia absoluta: NENHUM arquivo em _temp_downloads (seeding) foi apagado ou alterado!
    for arq in (seed_ep1, seed_ep2, seed_ep3, seed_ep10, avulso_dub):
        assert arq.is_file() and arq.read_bytes() == f"seed_{arq.name}".encode("utf-8")
    orq.encerrar()
