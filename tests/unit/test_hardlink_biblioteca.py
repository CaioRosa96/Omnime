"""Testes unitarios (Red -> Green) para hardlink NTFS atomico com fallback na Biblioteca."""
from __future__ import annotations

import errno
import os
from pathlib import Path
from unittest.mock import MagicMock

from omnime.domain.enums import EpisodeStatus
from omnime.domain.models import SearchProfile, TrackedEpisode
from omnime.repositories.sqlite_repository import RepositorioSqlite
from omnime.services import migracao_biblioteca as mod_migracao
from omnime.services.caminhos_pipeline import (
    copiar_video_para_biblioteca,
    vincular_ou_copiar_video_para_biblioteca,
)
from omnime.services.gerenciador_player import GerenciadorPlayerService
from omnime.services.migracao_biblioteca import MigradorBibliotecaService
from omnime.services.retradutor_legendas import RetradutorLegendasService


def test_vincular_ou_copiar_cria_hardlink_mesmo_volume(tmp_path: Path) -> None:
    """Cria hardlink no mesmo volume NTFS sem duplicar bytes e mantem retrocompatibilidade."""
    pasta_temp = tmp_path / "_temp_downloads"
    pasta_temp.mkdir(parents=True)
    origem = pasta_temp / "ep01.mkv"
    origem.write_bytes(b"dados_episodio_01")

    pasta_dest = tmp_path / "Biblioteca" / "Anime"
    destino_str, usou_hardlink = vincular_ou_copiar_video_para_biblioteca(str(origem), str(pasta_dest))

    assert usou_hardlink is True
    destino = Path(destino_str)
    assert destino.is_file()
    assert os.path.samefile(origem, destino) is True
    assert os.stat(origem).st_nlink >= 2
    assert destino.read_bytes() == b"dados_episodio_01"

    origem2 = pasta_temp / "ep02.mkv"
    origem2.write_bytes(b"dados_episodio_02")
    destino2_str = copiar_video_para_biblioteca(str(origem2), str(pasta_dest))
    assert os.path.samefile(origem2, destino2_str) is True


def test_vincular_ou_copiar_idempotente_quando_ja_e_hardlink(tmp_path: Path) -> None:
    """Chamar novamente quando o destino ja e hardlink da origem nao falha e mantem integridade."""
    pasta_temp = tmp_path / "_temp_downloads"
    pasta_temp.mkdir(parents=True)
    origem = pasta_temp / "ep01.mkv"
    origem.write_bytes(b"conteudo_unico")
    pasta_dest = tmp_path / "Biblioteca" / "Anime"

    destino1, hl1 = vincular_ou_copiar_video_para_biblioteca(str(origem), str(pasta_dest))
    destino2, hl2 = vincular_ou_copiar_video_para_biblioteca(str(origem), str(pasta_dest))

    assert hl1 is True and hl2 is True
    assert destino1 == destino2
    assert os.path.samefile(origem, destino2) is True
    assert Path(destino2).read_bytes() == b"conteudo_unico"


def test_vincular_ou_copiar_substitui_copia_fisica_existente_atomicamente(tmp_path: Path) -> None:
    """Substitui copia fisica pre-existente por hardlink atomicamente sem deixar arquivos .tmp."""
    pasta_temp = tmp_path / "_temp_downloads"
    pasta_temp.mkdir(parents=True)
    origem = pasta_temp / "ep01.mkv"
    origem.write_bytes(b"conteudo_original")

    pasta_dest = tmp_path / "Biblioteca" / "Anime"
    pasta_dest.mkdir(parents=True)
    destino_existente = pasta_dest / "ep01.mkv"
    destino_existente.write_bytes(b"copia_fisica_separada")

    assert os.path.samefile(origem, destino_existente) is False

    destino_str, usou_hardlink = vincular_ou_copiar_video_para_biblioteca(str(origem), str(pasta_dest))

    assert usou_hardlink is True
    assert os.path.samefile(origem, destino_str) is True
    assert Path(destino_str).read_bytes() == b"conteudo_original"
    assert [p for p in pasta_dest.iterdir() if ".omnime_hl.tmp" in p.name] == []


def test_vincular_ou_copiar_fallback_copia_quando_os_link_falha(tmp_path: Path, monkeypatch) -> None:
    """Se os.link falhar com EXDEV, faz fallback para shutil.copy2 sem residuos temporarios."""
    pasta_temp = tmp_path / "_temp_downloads"
    pasta_temp.mkdir(parents=True)
    origem = pasta_temp / "ep01.mkv"
    origem.write_bytes(b"conteudo_cross_device")

    pasta_dest = tmp_path / "Biblioteca" / "Anime"
    pasta_dest.mkdir(parents=True)
    (pasta_dest / "ep01.mkv").write_bytes(b"arquivo_antigo")

    def _link_falha(src: str, dst: str) -> None:
        raise OSError(errno.EXDEV, "Invalid cross-device link")

    monkeypatch.setattr(os, "link", _link_falha)

    destino_str, usou_hardlink = vincular_ou_copiar_video_para_biblioteca(str(origem), str(pasta_dest))

    assert usou_hardlink is False
    assert os.path.samefile(origem, destino_str) is False
    assert Path(destino_str).read_bytes() == b"conteudo_cross_device"
    assert [p for p in pasta_dest.iterdir() if ".omnime_hl.tmp" in p.name] == []


def test_excluir_e_retraduzir_hardlink_preserva_arquivo_em_seeding(tmp_path: Path) -> None:
    """Exclusao respeita Batch compartilhado, limpa temp no ultimo/unico ep e preserva seed na retraducao."""
    from omnime.services.caminhos_pipeline import obter_pasta_temp_downloads

    lib_dir = tmp_path / "Biblioteca"
    pasta_temp = Path(obter_pasta_temp_downloads(str(lib_dir), "Anime"))
    pasta_anime = lib_dir / "Anime"
    pasta_temp.mkdir(parents=True)

    raw_ep01 = pasta_temp / "ep01.mkv"
    raw_ep02 = pasta_temp / "ep02.mkv"
    raw_ep03 = pasta_temp / "ep03.mkv"
    raw_ep01.write_bytes(b"seed_ep01")
    raw_ep02.write_bytes(b"seed_ep02")
    raw_ep03.write_bytes(b"seed_ep03")

    proc_hl1, usou_hl1 = vincular_ou_copiar_video_para_biblioteca(str(raw_ep01), str(pasta_anime))
    proc_hl2, usou_hl2 = vincular_ou_copiar_video_para_biblioteca(str(raw_ep02), str(pasta_anime))
    proc_hl3, usou_hl3 = vincular_ou_copiar_video_para_biblioteca(str(raw_ep03), str(pasta_anime))
    assert usou_hl1 and usou_hl2 and usou_hl3
    assert os.stat(raw_ep01).st_nlink >= 2

    repo = RepositorioSqlite(str(tmp_path / "hl.db"))
    repo.salvar_obra(101, "Anime", SearchProfile())
    hash_batch = "a" * 40
    hash_solo = "b" * 40
    ep1 = TrackedEpisode(
        episode_id="101:ep01",
        anilist_id=101,
        episode_number=1.0,
        airing_at_utc="2026-11-15T10:00:00+00:00",
        status=EpisodeStatus.PRONTO_PARA_ASSISTIR,
        torrent_hash=hash_batch,
        raw_file_path=str(raw_ep01),
        processed_file_path=proc_hl1,
    )
    ep2_batch = TrackedEpisode(
        episode_id="101:ep02",
        anilist_id=101,
        episode_number=2.0,
        airing_at_utc="2026-11-15T10:00:00+00:00",
        status=EpisodeStatus.PRONTO_PARA_ASSISTIR,
        torrent_hash=hash_batch,
        raw_file_path=str(raw_ep02),
        processed_file_path=proc_hl2,
    )
    ep3_solo = TrackedEpisode(
        episode_id="101:ep03",
        anilist_id=101,
        episode_number=3.0,
        airing_at_utc="2026-11-15T10:00:00+00:00",
        status=EpisodeStatus.PRONTO_PARA_ASSISTIR,
        torrent_hash=hash_solo,
        raw_file_path=str(raw_ep03),
        processed_file_path=proc_hl3,
    )
    for item in (ep1, ep2_batch, ep3_solo):
        repo.salvar_episodio(item)

    dl = MagicMock()
    dl.remover_torrent.return_value = True
    player_mgr = GerenciadorPlayerService(
        repo=repo,
        player=MagicMock(),
        library_dir=str(lib_dir),
        emitir_evento=MagicMock(),
        downloader=dl,
    )

    # Caso (i): Batch compartilhado -> excluir ep01 remove biblioteca, preserva temp/torrent
    assert player_mgr.excluir_video_biblioteca(ep1) is True
    assert not Path(proc_hl1).exists()
    assert raw_ep01.is_file() and raw_ep01.read_bytes() == b"seed_ep01"
    assert os.stat(raw_ep01).st_nlink == 1
    dl.remover_torrent.assert_not_called()

    # Caso (iii): Retraducao sempre preserva _temp_downloads intacto
    novo_pt = pasta_anime / "ep03_PT.mkv"

    def _executar_pos(ep_arg: TrackedEpisode, fonte: str, **kwargs) -> TrackedEpisode:
        assert fonte == str(raw_ep03)
        novo_pt.write_bytes(b"video_retraduzido_pt")
        ep_ok = TrackedEpisode(
            episode_id=ep_arg.episode_id,
            anilist_id=ep_arg.anilist_id,
            episode_number=ep_arg.episode_number,
            airing_at_utc=ep_arg.airing_at_utc,
            status=EpisodeStatus.PRONTO_PARA_ASSISTIR,
            torrent_hash=hash_solo,
            raw_file_path=str(raw_ep03),
            processed_file_path=str(novo_pt),
        )
        repo.salvar_episodio(ep_ok)
        return ep_ok

    retradutor = RetradutorLegendasService(
        repo=repo,
        downloader=MagicMock(),
        library_dir=str(lib_dir),
        executor_pos_processamento=_executar_pos,
        marcador_erro_fatal=lambda e, m: e,
    )
    res = retradutor.forcar_traducao_episodio(ep3_solo)
    assert res.status == EpisodeStatus.PRONTO_PARA_ASSISTIR
    assert novo_pt.is_file() and novo_pt.read_bytes() == b"video_retraduzido_pt"
    assert not Path(proc_hl3).exists()
    assert raw_ep03.is_file() and raw_ep03.read_bytes() == b"seed_ep03"

    # Caso (ii): Episodio exclusivo -> excluir remove biblioteca, _temp_downloads e torrent
    assert player_mgr.excluir_video_biblioteca(res) is True
    assert not novo_pt.exists()
    assert not raw_ep03.exists()
    dl.remover_torrent.assert_called_once_with(hash_solo, apagar_dados=True)
    repo.encerrar()


def test_migracao_biblioteca_nao_conta_hardlinks_em_dobro_no_mesmo_volume(
    tmp_path: Path, monkeypatch
) -> None:
    """Migracao no mesmo volume deduplica pares hardlinkados ao somar required_bytes."""
    from omnime.services.caminhos_pipeline import obter_pasta_temp_downloads

    bib_antiga = tmp_path / "BibAntiga"
    bib_nova = tmp_path / "BibNova"
    pasta_temp = bib_antiga / "_temp_downloads" / "Anime"
    pasta_anime = bib_antiga / "Anime"
    pasta_temp.mkdir(parents=True)

    raw_seed = pasta_temp / "ep01.mkv"
    raw_seed.write_bytes(b"A" * 2048)
    proc_hl, usou_hl = vincular_ou_copiar_video_para_biblioteca(str(raw_seed), str(pasta_anime))
    assert usou_hl is True

    repo = RepositorioSqlite(str(tmp_path / "hl_mig.db"))
    repo.salvar_obra(101, "Anime", SearchProfile())
    repo.salvar_episodio(
        TrackedEpisode(
            episode_id="101:ep01",
            anilist_id=101,
            episode_number=1.0,
            airing_at_utc="2026-11-15T10:00:00+00:00",
            status=EpisodeStatus.PRONTO_PARA_ASSISTIR,
            raw_file_path=str(raw_seed),
            processed_file_path=proc_hl,
        )
    )

    # Espaco livre simulado: 3000 bytes (maior que 2048, menor que 4096)
    monkeypatch.setattr(mod_migracao, "obter_espaco_livre_destino", lambda _: 3000)

    migrador = MigradorBibliotecaService(repo=repo, downloader=None)
    resultado = migrador.migrar_biblioteca(str(bib_antiga), str(bib_nova))

    assert resultado.has_enough_space is True
    assert resultado.success is True
    assert resultado.required_bytes == 2048
    assert (bib_nova / "Anime" / "ep01.mkv").is_file()
    assert (Path(obter_pasta_temp_downloads(str(bib_nova), "Anime")) / "ep01.mkv").is_file()
    assert not (bib_nova / "_temp_downloads").exists()
    repo.encerrar()
