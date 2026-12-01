"""Testes unitarios para o servico de busca e substituicao de versoes PT."""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from omnime.domain.enums import EpisodeStatus, FonteLegenda
from omnime.domain.models import ReleaseCandidate, SearchProfile, TrackedEpisode, TrackedMedia
from omnime.presentation.contracts import EpisodeViewDTO
from omnime.services.substituicao_pt_service import SubstituicaoPtService
from omnime.ui.pyside6.gestor_substituicao_pt import GestorSubstituicaoPtQt


@pytest.fixture
def mocks_substituicao(tmp_path: Path):
    repo = MagicMock()
    downloader = MagicMock()
    indexer = MagicMock()
    library_dir = tmp_path / "Biblioteca"
    library_dir.mkdir()

    old_file = library_dir / "Ep01_TDL.mkv"
    old_file.write_text("dummy video content")

    service = SubstituicaoPtService(
        repo=repo,
        indexer=indexer,
        downloader=downloader,
        library_dir=str(library_dir),
    )
    return service, repo, downloader, indexer, old_file


def _criar_episodio_teste(old_file_path: str, em_substituicao: bool = False) -> TrackedEpisode:
    return TrackedEpisode(
        episode_id="1001:ep01",
        anilist_id=1001,
        episode_number=1.0,
        airing_at_utc="2026-11-18T12:00:00Z",
        status=EpisodeStatus.PRONTO_PARA_ASSISTIR,
        fonte_legenda=FonteLegenda.TDL.value,
        processed_file_path=old_file_path,
        em_substituicao=em_substituicao,
    )


def test_buscar_substituicao_pt_sucesso(mocks_substituicao):
    service, repo, downloader, indexer, old_file = mocks_substituicao
    ep = _criar_episodio_teste(str(old_file))
    repo.obter_episodio.return_value = ep
    repo.obter_obra.return_value = TrackedMedia(
        anilist_id=1001, canonical_title="Anime Teste", profile=SearchProfile()
    )
    repo.obter_aliases.return_value = []

    candidato_pt = ReleaseCandidate(
        raw_title="[Fansub] Anime Teste - 01 [PT-BR] 1080p.mkv",
        parsed_title="Anime Teste",
        episode_number=1.0,
        is_recap=False,
        group="Fansub",
        resolution="1080p",
        codec="h.264",
        magnet_url="magnet:?xt=urn:btih:pt_hash_123",
        torrent_hash="pt_hash_123",
        pub_date_utc="2026-11-18 12:00:00",
    )
    indexer.buscar_por_termo.return_value = [candidato_pt]

    candidato, msg = service.buscar_release_pt("1001:ep01")

    assert candidato is not None
    assert candidato.torrent_hash == "pt_hash_123"
    assert msg is None
    repo.salvar_episodio.assert_called_once()
    ep_salvo = repo.salvar_episodio.call_args[0][0]
    assert ep_salvo.em_substituicao is True


def test_buscar_substituicao_pt_nao_encontrado(mocks_substituicao):
    service, repo, downloader, indexer, old_file = mocks_substituicao
    ep = _criar_episodio_teste(str(old_file))
    repo.obter_episodio.return_value = ep
    repo.obter_obra.return_value = TrackedMedia(
        anilist_id=1001, canonical_title="Anime Teste", profile=SearchProfile()
    )
    repo.obter_aliases.return_value = []
    indexer.buscar_por_termo.return_value = []

    candidato, msg = service.buscar_release_pt("1001:ep01")

    assert candidato is None
    assert "Nenhum release com legenda em portugues" in (msg or "")
    assert repo.salvar_episodio.call_count == 2
    ep_restaurado = repo.salvar_episodio.call_args[0][0]
    assert ep_restaurado.em_substituicao is False


def test_iniciar_e_finalizar_substituicao_com_exclusao_segura(mocks_substituicao, tmp_path: Path):
    service, repo, downloader, indexer, old_file = mocks_substituicao
    ep = _criar_episodio_teste(str(old_file), em_substituicao=True)
    repo.obter_episodio.return_value = ep
    repo.obter_obra.return_value = TrackedMedia(
        anilist_id=1001, canonical_title="Anime Teste", profile=SearchProfile()
    )

    candidato_pt = ReleaseCandidate(
        raw_title="[Fansub] Anime Teste - 01 [PT-BR] 1080p.mkv",
        parsed_title="Anime Teste",
        episode_number=1.0,
        is_recap=False,
        group="Fansub",
        resolution="1080p",
        codec="h.264",
        magnet_url="magnet:?xt=urn:btih:pt_hash_123",
        torrent_hash="pt_hash_123",
        pub_date_utc="2026-11-18 12:00:00",
    )

    downloader.adicionar_torrent.return_value = "pt_hash_123"

    novo_arquivo_temp = tmp_path / "temp" / "Anime Teste - 01 [PT-BR].mkv"
    novo_arquivo_temp.parent.mkdir(parents=True, exist_ok=True)
    novo_arquivo_temp.write_text("novo video pt")

    service.iniciar_substituicao("1001:ep01", candidato_pt)
    assert service.esta_em_substituicao("1001:ep01") is True

    ep_final = service.finalizar_substituicao("1001:ep01", str(novo_arquivo_temp))

    assert ep_final is not None
    assert not old_file.exists()
    assert service.esta_em_substituicao("1001:ep01") is False
    assert ep_final.em_substituicao is False
    assert ep_final.fonte_legenda == FonteLegenda.ORIGINAL_PT.value
    assert Path(ep_final.processed_file_path).name == "Anime Teste - 01 [PT-BR].mkv"


def test_cancelar_substituicao_pt(mocks_substituicao):
    service, repo, downloader, indexer, old_file = mocks_substituicao
    ep = _criar_episodio_teste(str(old_file), em_substituicao=True)
    repo.obter_episodio.return_value = ep
    service._substituicoes_ativas["1001:ep01"] = {"info_hash": "pt_hash_999"}

    ep_rest = service.cancelar_substituicao("1001:ep01")

    downloader.remover_torrent.assert_called_once_with("pt_hash_999", apagar_dados=True)
    assert not service.esta_em_substituicao("1001:ep01")
    assert ep_rest is not None
    assert ep_rest.em_substituicao is False


def test_gestor_substituicao_pt_badge_e_estados(qapp_qt):
    from PySide6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget

    container = QWidget()
    layout = QVBoxLayout(container)
    btn = QPushButton("Buscar PT", container)
    lbl = QLabel("", container)
    gestor = GestorSubstituicaoPtQt(parent=container, btn_pt=btn, lbl_fonte=lbl, layout_destino=layout)
    try:
        dto_tdl = EpisodeViewDTO(
            episode_id="1001:ep01",
            anilist_id=1001,
            episode_number=1.0,
            title="Ep 01",
            airing_at_local_str="Hoje",
            status="PRONTO",
            fonte_legenda="TDL",
            pode_buscar_pt=True,
        )
        gestor.atualizar(dto_tdl)
        assert "[TDL PT]" in lbl.text()
        assert btn.isHidden() is False

        dto_orig = EpisodeViewDTO(
            episode_id="1001:ep01",
            anilist_id=1001,
            episode_number=1.0,
            title="Ep 01",
            airing_at_local_str="Hoje",
            status="PRONTO",
            fonte_legenda="ORIGINAL_PT",
            pode_buscar_pt=False,
        )
        gestor.atualizar(dto_orig)
        assert "[Original PT]" in lbl.text()
        assert btn.isHidden() is True
    finally:
        container.close()


def test_processar_substituicoes_ativas_conclui_quando_download_termina(mocks_substituicao, tmp_path: Path):
    service, repo, downloader, indexer, old_file = mocks_substituicao
    ep = _criar_episodio_teste(str(old_file), em_substituicao=True)
    ep = replace(ep, torrent_hash="pt_hash_123")
    repo.listar_episodios.return_value = [ep]
    repo.obter_episodio.return_value = ep
    repo.obter_obra.return_value = TrackedMedia(
        anilist_id=1001, canonical_title="Anime Teste", profile=SearchProfile()
    )

    novo_video = tmp_path / "temp" / "Anime Teste - 01 [PT-BR].mkv"
    novo_video.parent.mkdir(parents=True, exist_ok=True)
    novo_video.write_text("conteudo novo pt")

    downloader.esta_concluido_para_processamento.return_value = True
    downloader.obter_arquivo_principal.return_value = str(novo_video)

    concluidos = service.processar_substituicoes_ativas()

    assert len(concluidos) == 1
    assert concluidos[0].episode_id == "1001:ep01"
    assert concluidos[0].fonte_legenda == FonteLegenda.ORIGINAL_PT.value
    assert not old_file.exists()


def test_padrao_pt_rejeita_falsos_positivos_com_pt_no_meio_de_palavras():
    from omnime.services.substituicao_pt_service import _PADRAO_PT

    assert _PADRAO_PT.search("[Fansub] Anime - 01 [PT-BR] 1080p.mkv") is not None
    assert _PADRAO_PT.search("[Subs] Anime - 01 Legendado.mkv") is not None
    assert _PADRAO_PT.search("[Subs] Anime - 01 Portugues.mkv") is not None
    # Palavras em ingles contendo 'pt' nao devem casar como release PT
    assert _PADRAO_PT.search("[Group] Anime - Chapter 01 [1080p].mkv") is None
    assert _PADRAO_PT.search("[Group] Captain Tsubasa - 01 [1080p].mkv") is None
    assert _PADRAO_PT.search("[Group] Script Error - 01 [1080p].mkv") is None

