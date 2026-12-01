"""Testes unitarios cobrindo bootstrap, eventos tipados, infraestrutura e robustez de controladores."""
from __future__ import annotations

import io
import os
import threading
from types import MappingProxyType

from PIL import Image

from omnime import bootstrap
from omnime.adapters.cover_cache_adapter import CoverCacheAdapter
from omnime.controlador import ControladorApp
from omnime.controlador_configuracao import ControladorConfiguracao
from omnime.controlador_diagnostico import ControladorDiagnostico
from omnime.domain.models import SeasonCatalogEntry, TrackedEpisode
from omnime.events import (
    CicloConcluido,
    EpisodioAtualizado,
    LogEmitido,
    WatchlistAlterada,
    adaptar_callback_legado,
    para_evento_legado,
    para_evento_tipado,
)
from omnime.infra.season_cache_store import SeasonCacheStore
from omnime.orquestrador import OrquestradorOmnime
from omnime.presentation.contracts import TOOL_MPCHC, TOOL_TRADUTOR
from tests.fakes import (
    FakeDownloader,
    FakeIndexer,
    FakeMetadata,
    FakePlayer,
    FakePostProcessor,
    FakeRepository,
    FakeView,
)


def test_events_tipados_roundtrip_e_imutabilidade() -> None:
    ep = TrackedEpisode("1:ep01", 1, 1.0, "2026-01-01T00:00:00Z")
    ev_log = para_evento_tipado("log", "ola")
    ev_wl = para_evento_tipado("watchlist_alterada", 77)
    ev_ep = para_evento_tipado("episodio_atualizado", ep)
    ev_ciclo = para_evento_tipado("ciclo_concluido", {"baixados": 2})

    assert isinstance(ev_log, LogEmitido) and para_evento_legado(ev_log) == ("log", "ola")
    assert isinstance(ev_wl, WatchlistAlterada) and para_evento_legado(ev_wl) == ("watchlist_alterada", 77)
    assert isinstance(ev_ep, EpisodioAtualizado) and para_evento_legado(ev_ep) == ("episodio_atualizado", ep)
    assert isinstance(ev_ciclo, CicloConcluido) and isinstance(ev_ciclo.resumo, MappingProxyType)
    assert para_evento_legado(ev_ciclo) == ("ciclo_concluido", {"baixados": 2})
    assert para_evento_tipado("desconhecido", None) is None

    capturados: list[tuple[str, object]] = []
    cb = adaptar_callback_legado(lambda nome, payload: capturados.append((nome, payload)))
    cb(ev_ciclo)
    assert capturados == [("ciclo_concluido", {"baixados": 2})]


def test_bootstrap_montagem_e_adapter_factory_preserva_fakes(tmp_path) -> None:
    store = bootstrap.criar_config_store(str(tmp_path), str(tmp_path))
    fabrica = bootstrap.criar_fabrica_adaptadores()
    launcher = bootstrap.criar_sistema_launcher()
    instalador = bootstrap.criar_instalador_ferramentas(config_store=store)
    orq = bootstrap.criar_orquestrador(config_store=store, adapter_factory=fabrica)
    try:
        assert launcher is not None and instalador is not None
        cfg = store.carregar()
        fake_dl, fake_pp, fake_pl = FakeDownloader(), FakePostProcessor(), FakePlayer()
        dl, pp, pl = fabrica.recarregar_se_concreto(cfg, fake_dl, fake_pp, fake_pl)
        assert dl is None and pp is None and pl is None

        concreto_dl = fabrica.criar_downloader(cfg)
        concreto_pp = fabrica.criar_post_processor(cfg)
        concreto_pl = fabrica.criar_player(cfg)
        novo_dl, novo_pp, novo_pl = fabrica.recarregar_se_concreto(
            cfg, concreto_dl, concreto_pp, concreto_pl
        )
        assert novo_dl is not None and novo_dl is not concreto_dl
        assert novo_pp is not None and novo_pp is not concreto_pp
        assert novo_pl is not None and novo_pl is not concreto_pl
    finally:
        orq.encerrar()

    view = FakeView()
    ctrl = bootstrap.criar_controlador(view, config_store=store)
    try:
        assert isinstance(ctrl, ControladorApp)
        assert view.controller is ctrl
    finally:
        ctrl.on_closing()


def test_cover_cache_adapter_armazena_valida_e_rejeita_bytes_invalidos(tmp_path) -> None:
    cache = CoverCacheAdapter(str(tmp_path))
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), (10, 20, 30)).save(buf, format="PNG")

    caminho = cache.armazenar_capa(123, buf.getvalue())
    assert caminho is not None and os.path.isfile(caminho)
    assert cache.obter_caminho_capa(123) == caminho

    invalido = cache.armazenar_capa(456, b"nao-eh-imagem")
    assert invalido is None
    assert not list(tmp_path.glob("*.tmp"))


def test_season_cache_store_descarta_capa_removida_do_disco(tmp_path) -> None:
    capas_dir = tmp_path / "capas"
    capas_dir.mkdir()
    capa_morta = capas_dir / "999.jpg"
    capa_morta.write_bytes(b"img")

    cache = SeasonCacheStore(capas_dir=str(capas_dir))
    cache.salvar([SeasonCatalogEntry(anilist_id=999, canonical_title="Teste", cover_local_path=str(capa_morta))])
    capa_morta.unlink()

    cache_recarregado = SeasonCacheStore(capas_dir=str(capas_dir))
    itens = cache_recarregado.carregar(set())
    assert len(itens) == 1
    assert itens[0].cover_local_path is None


def test_registrar_caminho_ferramenta_ignora_tipo_desconhecido_e_respeita_log_dir_env(
    tmp_path, monkeypatch
) -> None:
    log_env_dir = tmp_path / "logs_do_env"
    (tmp_path / ".env").write_text(f"OMNIME_LOG_DIR={log_env_dir}\n", encoding="utf-8")
    monkeypatch.delenv("OMNIME_LOG_DIR", raising=False)

    store = bootstrap.criar_config_store(str(tmp_path), str(tmp_path))
    orq = OrquestradorOmnime(
        repo=FakeRepository(),
        metadata=FakeMetadata(),
        indexer=FakeIndexer(),
        downloader=FakeDownloader(),
        post_processor=FakePostProcessor(),
        player=FakePlayer(),
        library_dir=str(tmp_path / "Bib"),
        config_store=store,
    )
    view = FakeView()
    abertas: list[str] = []

    class _FakeLauncher:
        def abrir_pasta(self, caminho: str) -> bool:
            abertas.append(caminho)
            return True

        def abrir_url(self, url: str) -> bool:
            return True

    logs: list[str] = []
    launcher = _FakeLauncher()
    ctrl_cfg = ControladorConfiguracao(
        caminho_env=str(tmp_path / ".env"),
        orquestrador=orq,
        view=view,
        executar_tarefa=lambda fn, _ctx: fn(),
        log_ui=logs.append,
        config_store=store,
        system_launcher=launcher,
        instalador=bootstrap.criar_instalador_ferramentas(config_store=store),
    )
    ctrl_diag = ControladorDiagnostico(
        orquestrador=orq,
        view=view,
        executar_tarefa=lambda fn, _ctx: fn(),
        log_ui=logs.append,
        config_store=store,
        system_launcher=launcher,
        sync_season=lambda: None,
    )
    try:
        ctrl_cfg.registrar_caminho_ferramenta(TOOL_MPCHC, str(tmp_path / "mpc.exe"))
        ctrl_cfg.registrar_caminho_ferramenta(TOOL_TRADUTOR, str(tmp_path / "tradutor.exe"))
        antes = ctrl_cfg.get_current_settings()

        ctrl_cfg.registrar_caminho_ferramenta("desconhecido", str(tmp_path / "intruso.exe"))
        depois = ctrl_cfg.get_current_settings()
        assert depois.mpchc_exe_path == antes.mpchc_exe_path
        assert depois.tradutor_exe_path == antes.tradutor_exe_path
        assert any("desconhecido" in msg.lower() for msg in logs)

        ctrl_diag.open_logs_folder()
        assert abertas == [str(log_env_dir.resolve())]
    finally:
        orq.encerrar()


def test_controlador_ignora_submissao_se_pool_ja_encerrado(tmp_path) -> None:
    store = bootstrap.criar_config_store(str(tmp_path), str(tmp_path))
    orq = OrquestradorOmnime(
        repo=FakeRepository(),
        metadata=FakeMetadata(),
        indexer=FakeIndexer(),
        downloader=FakeDownloader(),
        post_processor=FakePostProcessor(),
        player=FakePlayer(),
        library_dir=str(tmp_path / "Bib"),
        config_store=store,
    )
    ctrl = ControladorApp(orquestrador=orq, view=FakeView(), executor_assincrono=True, config_store=store)
    ctrl._pool_io.shutdown(wait=True)
    ctrl._encerrando = False
    ctrl._executar_tarefa(lambda: None, "tarefa pos shutdown")
    ctrl._encerrando = True
    orq.encerrar()


def test_interface_grafica_qt_dispatch_off_main_thread(qapp_qt) -> None:
    from omnime.ui.factory import criar_interface

    view = criar_interface("pyside6")
    executado = threading.Event()
    try:
        t = threading.Thread(target=lambda: view.schedule(1, executado.set))
        t.start()
        t.join(timeout=2.0)

        import time

        limite = time.monotonic() + 2.0
        while not executado.is_set() and time.monotonic() < limite:
            qapp_qt.processEvents()
            time.sleep(0.01)
        assert executado.is_set()
    finally:
        view.close()


def test_season_cache_store_ignora_json_corrompido(tmp_path) -> None:
    cache_file = tmp_path / "temporada_cache.json"
    cache_file.write_text("{corrompido", encoding="utf-8")
    store = SeasonCacheStore(cache_file_path=str(cache_file), capas_dir=str(tmp_path))
    assert store.carregar(set()) == []
