"""Testes unitarios de performance da UI, cache/decodificacao de capas e consultas em lote."""
from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from PIL import Image

from omnime.adapters.qbittorrent_adapter import QBittorrentAdapter
from omnime.controlador_catalogo import ControladorCatalogo
from omnime.domain.enums import EpisodeStatus
from omnime.domain.models import SeasonCatalogEntry, TrackedEpisode
from omnime.orquestrador import OrquestradorOmnime
from omnime.presentation.contracts import AnimeSeasonCardDTO, EpisodeViewDTO, SearchProfileDTO, TrackedAnimeDTO
from omnime.repositories.sqlite_repository import RepositorioSqlite
from omnime.ui.carregador_capas import CarregadorCapas
from omnime.ui.factory import criar_interface
from omnime.ui.pyside6.app import InterfaceGraficaQt
from omnime.ui.pyside6.footer import _MAX_LINHAS_CONSOLE
from prototipo_interface_omnime import MockControladorApp


def _criar_imagem_teste(caminho: Path, tamanho: tuple[int, int] = (220, 310)) -> Path:
    Image.new("RGB", tamanho, color=(60, 110, 200)).save(caminho, format="JPEG")
    return caminho


def test_carregador_capas_decode_dpi_dedup_lru_e_shutdown(tmp_path: Path) -> None:
    """Valida redimensionamento DPI, deduplicacao concorrente, despejo LRU e shutdown."""
    img1 = _criar_imagem_teste(tmp_path / "c1.jpg")
    img2 = _criar_imagem_teste(tmp_path / "c2.jpg")
    img3 = _criar_imagem_teste(tmp_path / "c3.jpg")
    tamanho_dpi = (round(110 * 1.5), round(155 * 1.5))  # (165, 232)

    carregador = CarregadorCapas(limite_cache=2, max_workers=2)
    try:
        barreira = threading.Event()
        aberturas = {"qtd": 0}
        orig_decode = CarregadorCapas.decodificar_imagem

        def _decode_controlado(cam: str, tam: tuple[int, int]):
            aberturas["qtd"] += 1
            barreira.wait(timeout=2.0)
            return orig_decode(cam, tam)

        resultados: list[tuple[str, Image.Image | None]] = []
        pronto = threading.Event()
        lock_res = threading.Lock()

        def _cb(cam: str, im: Image.Image | None) -> None:
            with lock_res:
                resultados.append((cam, im))
                if len(resultados) == 3:
                    pronto.set()

        with patch.object(CarregadorCapas, "decodificar_imagem", side_effect=_decode_controlado):
            carregador.solicitar_decodificacao(str(img1), tamanho_dpi, _cb)
            carregador.solicitar_decodificacao(str(img1), tamanho_dpi, _cb)
            carregador.solicitar_decodificacao(str(img1), tamanho_dpi, _cb)
            barreira.set()
            assert pronto.wait(timeout=3.0)

        assert aberturas["qtd"] == 1
        assert len(resultados) == 3
        for _, im in resultados:
            assert im is not None
            assert im.size == (165, 232)
            assert im.mode == "RGBA"

        # Preenche cache acima de limite_cache=2 e verifica despejo do mais antigo
        for caminho in (img2, img3):
            ev = threading.Event()
            carregador.solicitar_decodificacao(str(caminho), tamanho_dpi, lambda *_, _ev=ev: _ev.set())
            assert ev.wait(timeout=3.0)

        assert carregador.obter_pil_cache(str(img1), tamanho_dpi) is None
        assert carregador.obter_pil_cache(str(img2), tamanho_dpi) is not None
        assert carregador.obter_pil_cache(str(img3), tamanho_dpi) is not None
    finally:
        carregador.encerrar()


def test_controlador_catalogo_deduplica_capas_em_download_simultaneo() -> None:
    """Garante que agendar_download_capas nao submete o mesmo anilist_id ja em voo."""
    iniciou = threading.Event()
    liberar = threading.Event()
    chamadas: list[int] = []

    orq = MagicMock()

    def _baixar_lento(aid: int, url: str) -> str:
        chamadas.append(aid)
        iniciou.set()
        liberar.wait(timeout=3.0)
        return f"C:/capas/{aid}.jpg"

    orq.baixar_capa.side_effect = _baixar_lento
    view = MagicMock()
    pool = ThreadPoolExecutor(max_workers=2)
    try:
        ctrl = ControladorCatalogo(
            orquestrador=orq,
            view=view,
            pool_capas=pool,
            executar_tarefa=lambda fn, _ctx: fn(),
            renderizar_watchlist_ui=lambda: None,
            log_ui=lambda _: None,
            refresh_system_status=lambda: None,
            assincrono=True,
        )
        itens = [
            SeasonCatalogEntry(
                anilist_id=555,
                canonical_title="Anime 555",
                cover_url="https://img/555.jpg",
                cover_local_path=None,
                is_tracked=True,
            )
        ]
        ctrl.agendar_download_capas(itens)
        assert iniciou.wait(timeout=2.0)
        ctrl.agendar_download_capas(itens)
        liberar.set()
        pool.shutdown(wait=True)
        assert chamadas == [555]
    finally:
        pool.shutdown(wait=False)


def test_qbittorrent_e_orquestrador_consultam_progressos_em_lote(tmp_path: Path) -> None:
    """Valida consulta em lote com unica chamada HTTP torrents_info para episodios BAIXANDO."""
    cliente = MagicMock()
    h1 = "1111111111111111111111111111111111111111"
    h2 = "2222222222222222222222222222222222222222"
    cliente.torrents_info.return_value = [
        {"hash": h1, "name": "Ep 1", "state": "downloading", "progress": 0.42, "save_path": "D:/dl", "content_path": "", "amount_left": 100},
        {"hash": h2, "name": "Ep 2", "state": "downloading", "progress": 0.88, "save_path": "D:/dl", "content_path": "", "amount_left": 20},
    ]
    downloader = QBittorrentAdapter("http://127.0.0.1:8080", "admin", "pwd", client_factory=lambda **kw: cliente)
    orq = OrquestradorOmnime(
        repo=RepositorioSqlite(str(tmp_path / "lote.db")),
        metadata=MagicMock(),
        indexer=MagicMock(),
        downloader=downloader,
        post_processor=MagicMock(),
        player=MagicMock(),
        library_dir=str(tmp_path / "Bib"),
    )

    eps = [
        TrackedEpisode("1:ep01", 1, 1.0, "2026-11-15T15:00:00Z", status=EpisodeStatus.BAIXANDO, torrent_hash=h1.upper()),
        TrackedEpisode("1:ep02", 1, 2.0, "2026-11-15T15:00:00Z", status=EpisodeStatus.BAIXANDO, torrent_hash=h2),
        TrackedEpisode("1:ep03", 1, 3.0, "2026-11-15T15:00:00Z", status=EpisodeStatus.PRONTO_PARA_ASSISTIR, torrent_hash="3" * 40),
    ]
    progressos = orq.obter_progressos_download(eps)

    cliente.torrents_info.assert_called_once_with(torrent_hashes=f"{h1}|{h2}")
    assert progressos == {"1:ep01": 0.42, "1:ep02": 0.88}


@pytest.fixture
def app_perf_qt(qapp_qt):
    """Cria uma instancia limpa de InterfaceGraficaQt para testes de otimizacao da UI."""
    view = criar_interface("pyside6", tema_inicial="escuro")
    assert isinstance(view, InterfaceGraficaQt)
    MockControladorApp(view)
    yield view
    view.close()
    qapp_qt.processEvents()


def test_grade_semanal_debounce_busca_e_ignora_texto_inalterado(
    app_perf_qt: InterfaceGraficaQt, qapp_qt
) -> None:
    """Garante que digitacao rapida na Grade Semanal Qt aplica debounce sem reemitir texto igual."""
    grade = app_perf_qt.painel_grade
    chamadas: list[str] = []
    orig_fn = grade.filtrar_por_texto

    def _spy_filtrar(termo: str) -> None:
        chamadas.append(termo)
        orig_fn(termo)

    grade.filtrar_por_texto = _spy_filtrar  # type: ignore[method-assign]
    try:
        grade.entry_filtro.setText("Fri")
        grade.entry_filtro.setText("Frieren")
        assert chamadas == []

        limite = time.monotonic() + 1.5
        while not chamadas and time.monotonic() < limite:
            qapp_qt.processEvents()
            time.sleep(0.02)
        assert chamadas == ["Frieren"]
        assert grade._termo_busca == "frieren"

        # Chamada repetida com mesmo texto normalizado nao dispara reconstrucao
        grade.filtrar_por_texto("  Frieren  ")
        assert grade._termo_busca == "frieren"
    finally:
        grade.filtrar_por_texto = orig_fn  # type: ignore[method-assign]
        grade.limpar_filtro()


def test_grade_semanal_diff_in_place_cache_e_paginacao(app_perf_qt: InterfaceGraficaQt) -> None:
    """Valida diff in-place, cache de cards por ID e paginacao de 24 itens + Carregar mais."""
    grade = app_perf_qt.painel_grade
    cards_30 = [
        AnimeSeasonCardDTO(
            anilist_id=1000 + i,
            canonical_title=f"Anime Temporada {i:02d}",
            subtitle_romaji=f"Subtitle {i:02d}",
            studio="Estudio X",
            weekday_index=i % 7,
            airing_time_local="12:00",
            next_episode_number=1,
            total_episodes=12,
            cover_local_path=None,
            is_tracked=False,
            synopsis_short="Sinopse curta",
        )
        for i in range(30)
    ]

    grade.selecionar_dia("Todos")
    grade.renderizar_grade(cards_30)

    assert len(grade._cards_visiveis) == 24
    assert grade.btn_carregar_mais.isHidden() is False
    assert "6 restantes" in grade.btn_carregar_mais.text()

    # Diff in-place: alterar is_tracked de um card mantem a mesma instancia de widget
    card_original = grade._cards_visiveis[1000]
    cards_editados = [replace(cards_30[0], is_tracked=True)] + cards_30[1:]
    grade.renderizar_grade(cards_editados)
    assert grade._cards_visiveis[1000] is card_original
    assert card_original.btn_acao.text() == "Editar Perfil"

    # Carregar mais exibe todos os 30 cards e oculta o botao
    grade._carregar_proxima_pagina()
    assert len(grade._cards_visiveis) == 30
    assert grade.btn_carregar_mais.isHidden() is True

    # Troca para um dia especifico mantem os cards anteriores no cache _cards_por_id
    grade.selecionar_dia("Seg")
    assert len(grade._cards_por_id) >= 30


def test_footer_poda_console_logs_qt(app_perf_qt: InterfaceGraficaQt) -> None:
    """Valida teto de linhas do console de logs no FooterQt."""
    footer = app_perf_qt.footer
    for i in range(_MAX_LINHAS_CONSOLE + 30):
        footer.escrever_log(f"linha {i}")
    assert footer.txt_console.blockCount() <= _MAX_LINHAS_CONSOLE


def test_watchlist_reutiliza_blocos_e_cards_nas_trocas_de_aba_e_tema(
    app_perf_qt: InterfaceGraficaQt, qapp_qt
) -> None:
    """Garante reuso de BlocoAnimeWatchlistQt/CardEpisodioQt entre abas, expansao e tema."""
    app = app_perf_qt
    wl = app.painel_watchlist
    animes = [
        TrackedAnimeDTO(
            anilist_id=501,
            canonical_title="Anime Alpha",
            cover_local_path=None,
            total_episodes=6,
            profile=SearchProfileDTO(),
            episodes=tuple(
                EpisodeViewDTO(
                    episode_id=f"501:ep{i:02d}",
                    anilist_id=501,
                    episode_number=float(i),
                    title=f"Episodio {i:02d}",
                    airing_at_local_str="Seg 12:00",
                    status="ASSISTIDO" if i <= 3 else ("PRONTO" if i == 4 else "AGUARDANDO"),
                    is_watched=(i <= 3),
                    processed_file_path="C:/bib/ep04.mkv" if i == 4 else None,
                )
                for i in range(1, 7)
            ),
        ),
        TrackedAnimeDTO(
            anilist_id=502,
            canonical_title="Anime Beta",
            cover_local_path=None,
            total_episodes=2,
            profile=SearchProfileDTO(),
            episodes=(
                EpisodeViewDTO("502:ep01", 502, 1.0, "Episodio 01", "Ter 12:00", "BAIXANDO", download_progress=0.5),
                EpisodeViewDTO("502:ep02", 502, 2.0, "Episodio 02", "Ter 12:00", "AGUARDANDO"),
            ),
        ),
    ]

    app.sidebar._clicar_aba("grade")
    app.render_watchlist(animes)
    qapp_qt.processEvents()
    assert app._watchlist_render_pendente is True

    # Primeira ida a cada modo constroi os widgets dedicados daquele container
    app.sidebar._clicar_aba("watchlist")
    qapp_qt.processEvents()
    bloco_todos_501 = wl._containers["todos"].obter_bloco(501)
    bloco_todos_502 = wl._containers["todos"].obter_bloco(502)
    assert bloco_todos_501 is not None and bloco_todos_502 is not None
    card_todos_501_ep04 = wl._containers["todos"].cards_visiveis["501:ep04"]
    card_todos_502_ep01 = wl._containers["todos"].cards_visiveis["502:ep01"]

    app.sidebar._clicar_aba("em_andamento")
    qapp_qt.processEvents()
    bloco_em_501 = wl._containers["em_andamento"].obter_bloco(501)
    assert bloco_em_501 is not None
    card_em_501_ep04 = wl._containers["em_andamento"].cards_visiveis["501:ep04"]

    app.sidebar._clicar_aba("downloads")
    qapp_qt.processEvents()
    bloco_dl_502 = wl._containers["downloads"].obter_bloco(502)
    assert bloco_dl_502 is not None
    card_dl_502_ep01 = wl._containers["downloads"].cards_visiveis["502:ep01"]

    # Segunda rodada completa entre as 3 abas de watchlist: reuso de instancias (is)
    app.sidebar._clicar_aba("watchlist")
    assert wl._containers["todos"].obter_bloco(501) is bloco_todos_501
    assert wl._containers["todos"].obter_bloco(502) is bloco_todos_502
    assert wl._cards_episodios["501:ep04"] is card_todos_501_ep04
    assert wl._cards_episodios["502:ep01"] is card_todos_502_ep01

    app.sidebar._clicar_aba("em_andamento")
    assert wl._containers["em_andamento"].obter_bloco(501) is bloco_em_501
    assert wl._cards_episodios["501:ep04"] is card_em_501_ep04

    app.sidebar._clicar_aba("downloads")
    assert wl._containers["downloads"].obter_bloco(502) is bloco_dl_502
    assert wl._cards_episodios["502:ep01"] is card_dl_502_ep01

    # Expandir anime 501 nao recria o outro bloco
    app.sidebar._clicar_aba("watchlist")
    wl._alternar_expansao_anime(501)
    assert wl._containers["todos"].obter_bloco(501) is bloco_todos_501
    assert wl._containers["todos"].obter_bloco(502) is bloco_todos_502
    assert wl._cards_episodios["501:ep04"] is card_todos_501_ep04
    assert len([eid for eid in wl._cards_episodios if eid.startswith("501:")]) == 6
    wl._alternar_expansao_anime(501)
    assert len([eid for eid in wl._cards_episodios if eid.startswith("501:")]) == 3

    # Troca de tema mantem as mesmas instancias de blocos e cards
    app.alternar_tema("claro", persistir=False)
    assert wl._containers["todos"].obter_bloco(501) is bloco_todos_501
    assert wl._containers["todos"].obter_bloco(502) is bloco_todos_502
    assert wl._containers["todos"].cards_visiveis["501:ep04"] is card_todos_501_ep04
    assert wl._containers["em_andamento"].obter_bloco(501) is bloco_em_501
    assert wl._containers["downloads"].obter_bloco(502) is bloco_dl_502
    app.alternar_tema("escuro", persistir=False)
    assert wl._containers["todos"].obter_bloco(501) is bloco_todos_501
