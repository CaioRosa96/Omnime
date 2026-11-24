"""Testes unitarios de performance da UI, cache/decodificacao de capas e consultas em lote."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
import threading
import time
from unittest.mock import MagicMock, patch
import pytest
from PIL import Image

from omnime.adapters.qbittorrent_adapter import QBittorrentAdapter
from omnime.contratos_ui import AnimeSeasonCardDTO, EpisodeViewDTO, SearchProfileDTO, TrackedAnimeDTO
from omnime.controlador_catalogo import ControladorCatalogo
from omnime.domain.enums import EpisodeStatus
from omnime.domain.models import SeasonCatalogEntry, TrackedEpisode
from omnime.interface import (
    InterfaceGrafica,
    _INTERVALO_FILA_OCIOSO_MS,
    _MAX_CALLBACKS_POR_TICK,
    _TICKS_VAZIOS_PARA_OCIOSO,
)
from omnime.orquestrador import OrquestradorOmnime
from omnime.repositories.sqlite_repository import RepositorioSqlite
from omnime.ui.carregador_capas import CarregadorCapas
from omnime.ui.ctk.footer import _MAX_LINHAS_CONSOLE
from omnime.ui.ctk.watchlist import _CARDS_POR_LOTE_INICIAL
from omnime.ui.ctk.widgets_leves import BarraProgressoLeve, BotaoLeve, LabelLeve, escalar_fonte_ctk
from prototipo_interface_omnime import MockControladorApp


def _criar_imagem_teste(caminho: Path, tamanho: tuple[int, int] = (220, 310)) -> Path:
    Image.new("RGB", tamanho, color=(60, 110, 200)).save(caminho, format="JPEG")
    return caminho


def _drenar_render_grade(app: InterfaceGrafica, timeout_s: float = 3.0) -> None:
    limite = time.monotonic() + timeout_s
    while app.painel_grade._render_job_id is not None and time.monotonic() < limite:
        app.update()
        time.sleep(0.015)
    app.update()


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
            carregador.solicitar_decodificacao(str(caminho), tamanho_dpi, lambda *_: ev.set())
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


@pytest.fixture(scope="module")
def app_perf_gui(shared_app_gui):
    """Reutiliza a instancia unica de InterfaceGrafica para testes de otimizacao da UI."""
    if shared_app_gui is None:
        pytest.skip("Ambiente sem servidor grafico disponivel para CustomTkinter")
        return
    from tests.conftest import resetar_estado_app_gui

    resetar_estado_app_gui(shared_app_gui)
    MockControladorApp(shared_app_gui)
    yield shared_app_gui
    resetar_estado_app_gui(shared_app_gui)


def test_header_debounce_busca_e_ignora_texto_inalterado(app_perf_gui: InterfaceGrafica) -> None:
    """Garante que digitacao rapida aplica debounce e nao dispara busca quando texto nao muda."""
    app = app_perf_gui
    chamadas: list[str] = []
    orig_cb = app.header._on_search_change
    app.header._on_search_change = chamadas.append
    app.header._ultimo_termo_emitido = ""
    try:
        app.header.entry_busca.delete(0, "end")
        app.header.entry_busca.insert(0, "Fri")
        app.header._ao_digitar_busca()
        app.header.entry_busca.insert("end", "eren")
        app.header._ao_digitar_busca()
        assert chamadas == []

        limite = time.monotonic() + 1.0
        while not chamadas and time.monotonic() < limite:
            app.update()
            time.sleep(0.02)
        assert chamadas == ["Frieren"]

        # Evento sem alteracao no texto normalizado (ex: Shift ou espaco extra) nao reemite
        app.header._ao_digitar_busca()
        t_fim = time.monotonic() + 0.28
        while time.monotonic() < t_fim:
            app.update()
            time.sleep(0.02)
        assert chamadas == ["Frieren"]
    finally:
        app.header._on_search_change = orig_cb
        app.header.entry_busca.delete(0, "end")
        app.header._ultimo_termo_emitido = ""


def test_grade_semanal_diff_in_place_pool_e_paginacao(app_perf_gui: InterfaceGrafica) -> None:
    """Valida diff in-place, reciclagem de cards no pool e paginacao de 24 itens + Carregar mais."""
    app = app_perf_gui
    grade = app.painel_grade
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
    _drenar_render_grade(app)

    assert len(grade._cards_visiveis) == 24
    assert grade.btn_carregar_mais.winfo_manager() == "grid"
    assert "6 restantes" in grade.btn_carregar_mais.cget("text")

    # Diff in-place: alterar is_tracked de um card mantem a mesma instancia de widget
    card_original = grade._cards_visiveis[1000]
    cards_editados = [replace(cards_30[0], is_tracked=True)] + cards_30[1:]
    grade.renderizar_grade(cards_editados)
    assert grade._cards_visiveis[1000] is card_original
    assert card_original.btn_acao.cget("text") == "Editar Perfil"

    # Carregar mais exibe todos os 30 cards e oculta o botao
    grade._carregar_proxima_pagina()
    _drenar_render_grade(app)
    assert len(grade._cards_visiveis) == 30
    assert grade.btn_carregar_mais.winfo_manager() == ""

    # Troca para um dia especifico envia os cards excedentes para o pool sem destrui-los
    grade.selecionar_dia("Seg")
    _drenar_render_grade(app)
    assert len(grade._pool_cards_livres) > 0


def test_interface_backoff_fila_ui_orcamento_e_poda_logs(app_perf_gui: InterfaceGrafica) -> None:
    """Valida backoff adaptativo da fila UI, limite por tick e poda do console de logs."""
    app = app_perf_gui
    while not app._fila_ui.empty():
        app._fila_ui.get_nowait()

    # Fila vazia repetidamente ativa intervalo ocioso (120ms)
    app._ticks_fila_vazios = _TICKS_VAZIOS_PARA_OCIOSO - 1
    app._drenar_fila_ui()
    assert app._intervalo_fila_atual_ms == _INTERVALO_FILA_OCIOSO_MS

    # Enfileira mais callbacks do que o limite por tick
    executados: list[int] = []
    total_callbacks = _MAX_CALLBACKS_POR_TICK + 5
    for idx in range(total_callbacks):
        app._fila_ui.put(lambda n=idx: executados.append(n))

    app._drenar_fila_ui()
    assert len(executados) == _MAX_CALLBACKS_POR_TICK
    assert not app._fila_ui.empty()

    app._drenar_fila_ui()
    assert len(executados) == total_callbacks
    assert app._fila_ui.empty()

    # Poda do console de logs acima de _MAX_LINHAS_CONSOLE
    for i in range(_MAX_LINHAS_CONSOLE + 30):
        app.footer.escrever_log(f"linha {i}")
    assert app.footer._linhas_console == _MAX_LINHAS_CONSOLE
    linhas_texto = int(app.footer.txt_console.index("end-1c").split(".")[0]) - 1
    assert linhas_texto <= _MAX_LINHAS_CONSOLE


def _drenar_render_watchlist(app: InterfaceGrafica, timeout_s: float = 3.0) -> None:
    limite = time.monotonic() + timeout_s
    while app.painel_watchlist._render_job_id is not None and time.monotonic() < limite:
        app.update()
        time.sleep(0.015)
    app.update()


def test_widgets_leves_api_ctk_dpi_e_short_circuit(app_perf_gui: InterfaceGrafica) -> None:
    """Valida compatibilidade CTk, fonte DPI negativa, invoke, disabled e short-circuit de widgets leves."""
    app = app_perf_gui
    fonte_px = escalar_fonte_ctk(app, ("Segoe UI", 12, "bold"))
    assert isinstance(fonte_px, tuple)
    assert fonte_px[0] == "Segoe UI"
    assert isinstance(fonte_px[1], int) and fonte_px[1] < 0
    assert fonte_px[2] == "bold"

    lbl = LabelLeve(app, text="Inicial", fg_color="#111218", text_color="#f8fafc", corner_radius=2, height=20)
    assert lbl.cget("text") == "Inicial"
    assert lbl.cget("fg_color") == "#111218"
    assert lbl.cget("text_color") == "#f8fafc"
    lbl.configure(text="Atualizado", fg_color="#242636", text_color="#94a3b8")
    # Configuracao identica nao falha e preserva valores
    lbl.configure(text="Atualizado", fg_color="#242636", text_color="#94a3b8")
    assert lbl.cget("text") == "Atualizado"
    assert lbl.cget("fg_color") == "#242636"
    assert lbl.cget("text_color") == "#94a3b8"

    cliques = {"qtd": 0}
    btn = BotaoLeve(
        app,
        text="Acao",
        command=lambda: cliques.__setitem__("qtd", cliques["qtd"] + 1),
        fg_color="#2d6cdf",
        hover_color="#2458b8",
        text_color="#ffffff",
        border_color="#383a52",
        border_width=1,
        corner_radius=2,
        width=120,
        height=26,
    )
    assert btn.cget("fg_color") == "#2d6cdf"
    assert btn.cget("hover_color") == "#2458b8"
    assert btn.cget("text_color") == "#ffffff"
    assert btn.cget("border_color") == "#383a52"
    assert btn.cget("border_width") == 1
    btn.invoke()
    assert cliques["qtd"] == 1

    btn.configure(state="disabled", text="Desabilitado")
    assert btn.cget("state") == "disabled"
    btn.invoke()
    assert cliques["qtd"] == 1

    btn.configure(state="normal", text="Reativado")
    btn.configure(state="normal", text="Reativado")
    btn.invoke()
    assert cliques["qtd"] == 2

    pb = BarraProgressoLeve(app, fg_color="#161722", progress_color="#2d6cdf", height=6)
    pb.pack()
    app.update_idletasks()
    pb.set(0.5)
    pb.set(0.5)
    pb.configure(fg_color="#1e293b", progress_color="#287d4e")
    pb.configure(fg_color="#1e293b", progress_color="#287d4e")
    assert pb._fg_color == "#1e293b"
    assert pb._progress_color == "#287d4e"

    lbl.destroy()
    btn.destroy()
    pb.destroy()


def test_watchlist_reutiliza_blocos_e_cards_nas_trocas_de_aba_e_tema(app_perf_gui: InterfaceGrafica) -> None:
    """Garante reuso de BlocoAnimeWatchlist/CardEpisodio entre abas, expansao, tema e clique repetido."""
    app = app_perf_gui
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

    try:
        app.sidebar._clicar_aba("grade")
        app.render_watchlist(animes)
        app.update()
        assert app._watchlist_render_pendente is True

        # Primeira ida a cada modo constroi os widgets dedicados daquele container
        app.sidebar._clicar_aba("watchlist")
        _drenar_render_watchlist(app)
        bloco_todos_501 = wl._containers["todos"].blocos_por_anime[501]
        bloco_todos_502 = wl._containers["todos"].blocos_por_anime[502]
        card_todos_501_ep04 = wl._containers["todos"].cards_visiveis["501:ep04"]
        card_todos_502_ep01 = wl._containers["todos"].cards_visiveis["502:ep01"]

        app.sidebar._clicar_aba("em_andamento")
        _drenar_render_watchlist(app)
        bloco_em_501 = wl._containers["em_andamento"].blocos_por_anime[501]
        card_em_501_ep04 = wl._containers["em_andamento"].cards_visiveis["501:ep04"]

        app.sidebar._clicar_aba("downloads")
        _drenar_render_watchlist(app)
        bloco_dl_502 = wl._containers["downloads"].blocos_por_anime[502]
        card_dl_502_ep01 = wl._containers["downloads"].cards_visiveis["502:ep01"]

        # Segunda rodada completa entre todas as 4 abas: zero reconstrucao e 100% reuso (is)
        with patch.object(wl, "_reconstruir_lista", wraps=wl._reconstruir_lista) as spy_reconst:
            app.sidebar._clicar_aba("watchlist")
            assert wl._blocos_por_anime[501] is bloco_todos_501
            assert wl._blocos_por_anime[502] is bloco_todos_502
            assert wl._cards_episodios["501:ep04"] is card_todos_501_ep04
            assert wl._cards_episodios["502:ep01"] is card_todos_502_ep01

            app.sidebar._clicar_aba("em_andamento")
            assert wl._blocos_por_anime[501] is bloco_em_501
            assert wl._cards_episodios["501:ep04"] is card_em_501_ep04

            app.sidebar._clicar_aba("downloads")
            assert wl._blocos_por_anime[502] is bloco_dl_502
            assert wl._cards_episodios["502:ep01"] is card_dl_502_ep01

            app.sidebar._clicar_aba("grade")
            app.sidebar._clicar_aba("watchlist")
            assert wl._blocos_por_anime[501] is bloco_todos_501
            assert wl._cards_episodios["501:ep04"] is card_todos_501_ep04

            # Clicar na aba ja ativa nao dispara _reconstruir_lista
            app.sidebar._clicar_aba("watchlist")
            assert spy_reconst.call_count == 0

        # Expandir anime 501 nao recria o outro bloco
        wl._alternar_expansao_anime(501)
        assert wl._blocos_por_anime[501] is bloco_todos_501
        assert wl._blocos_por_anime[502] is bloco_todos_502
        assert wl._cards_episodios["501:ep04"] is card_todos_501_ep04
        assert len([eid for eid in wl._cards_episodios if eid.startswith("501:")]) == 6
        wl._alternar_expansao_anime(501)
        assert len([eid for eid in wl._cards_episodios if eid.startswith("501:")]) == 3

        # Troca de tema mantem as mesmas instancias de blocos e cards
        app.alternar_tema("claro")
        assert wl._containers["todos"].blocos_por_anime[501] is bloco_todos_501
        assert wl._containers["todos"].blocos_por_anime[502] is bloco_todos_502
        assert wl._containers["todos"].cards_visiveis["501:ep04"] is card_todos_501_ep04
        assert wl._containers["em_andamento"].blocos_por_anime[501] is bloco_em_501
        assert wl._containers["downloads"].blocos_por_anime[502] is bloco_dl_502
        app.alternar_tema("escuro")
        assert wl._containers["todos"].blocos_por_anime[501] is bloco_todos_501
    finally:
        wl._animes_expandidos.clear()
        app.alternar_tema("escuro")


def test_watchlist_renderizacao_em_lotes_e_cancelamento_ao_trocar_para_grade(app_perf_gui: InterfaceGrafica) -> None:
    """Valida renderizacao incremental >12 cards, cancelamento ao ir para grade e retomada completa."""
    app = app_perf_gui
    wl = app.painel_watchlist
    for container in wl._containers.values():
        for bloco in list(container.blocos_por_anime.values()):
            bloco.destroy()
        container.blocos_por_anime.clear()
        container.blocos_visiveis.clear()
        container.ids_blocos_visiveis.clear()
        container.cards_visiveis.clear()
        container.ultimo_render_chave = None
        container.render_incompleto = False

    animes_12 = [
        TrackedAnimeDTO(
            anilist_id=7000 + i,
            canonical_title=f"Anime Lote {i:02d}",
            cover_local_path=None,
            total_episodes=4,
            profile=SearchProfileDTO(),
            episodes=tuple(
                EpisodeViewDTO(
                    episode_id=f"{7000 + i}:ep{e:02d}",
                    anilist_id=7000 + i,
                    episode_number=float(e),
                    title=f"Episodio {e:02d}",
                    airing_at_local_str="Qua 18:00",
                    status="PRONTO",
                    processed_file_path=f"C:/bib/{7000 + i}_{e}.mkv",
                )
                for e in range(1, 5)
            ),
        )
        for i in range(12)
    ]

    try:
        app.sidebar._clicar_aba("grade")
        app.render_watchlist(animes_12)
        app.update()

        # Ao entrar na Watchlist com 48 cards (> _CARDS_POR_LOTE_INICIAL), primeiro lote roda e agenda restante
        app.sidebar._clicar_aba("watchlist")
        assert 0 < len(wl._cards_episodios) <= _CARDS_POR_LOTE_INICIAL * 2
        assert len(wl._blocos_anime) < 12
        assert wl._render_job_id is not None

        # Troca imediata para Grade cancela job pendente e preserva retomada pendente
        app.sidebar._clicar_aba("grade")
        assert wl._render_job_id is None
        assert app._watchlist_render_pendente is True

        # Retorno para Watchlist e drenagem completa conclui todos os 12 blocos e 48 cards
        app.sidebar._clicar_aba("watchlist")
        _drenar_render_watchlist(app)
        assert wl._render_job_id is None
        assert wl._render_incompleto is False
        assert len(wl._blocos_anime) == 12
        assert len(wl._cards_episodios) == 48
    finally:
        app.sidebar._clicar_aba("grade")
