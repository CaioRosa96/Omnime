"""Configuracoes globais e fixtures compartilhadas do pytest para o Omnime."""
from __future__ import annotations

import os
import sys
import pytest

if sys.platform == "win32":
    _tcl_path = os.path.join(sys.base_prefix, "tcl", "tcl8.6")
    _tk_path = os.path.join(sys.base_prefix, "tcl", "tk8.6")
    if os.path.isdir(_tcl_path) and "TCL_LIBRARY" not in os.environ:
        os.environ["TCL_LIBRARY"] = _tcl_path
    if os.path.isdir(_tk_path) and "TK_LIBRARY" not in os.environ:
        os.environ["TK_LIBRARY"] = _tk_path


@pytest.fixture(scope="session", autouse=True)
def isolar_sessao_testes(tmp_path_factory):
    """Isola diretorios globais ja no escopo de sessao (antes de fixtures scope=module)."""
    from omnime import config as mod_config, preferencias_portateis as mod_pref
    from omnime.adapters import anilist_adapter as mod_anilist
    from omnime.config import GerenciadorConfig
    from omnime.infra import (
        config_store as mod_config_store,
        paths as mod_paths,
        season_cache_store as mod_season_cache,
    )
    from omnime.preferencias_portateis import PreferenciasPortateis

    sess_dir = tmp_path_factory.mktemp("omnime_session")
    sess_str = str(sess_dir)
    orig_proj = GerenciadorConfig.DIRETORIO_PROJETO
    orig_exec = GerenciadorConfig.DIRETORIO_EXECUCAO
    orig_obter = PreferenciasPortateis.__dict__["obter_caminho_padrao"]

    orig_paths_exec = mod_paths.obter_diretorio_execucao
    orig_store_exec = mod_config_store.obter_diretorio_execucao
    orig_pref_exec = mod_pref.obter_diretorio_execucao
    orig_cfg_exec = mod_config.obter_diretorio_execucao

    orig_paths_capas = mod_paths.obter_capas_dir_padrao
    orig_store_capas = mod_config_store.obter_capas_dir_padrao
    orig_cache_capas = mod_season_cache.obter_capas_dir_padrao
    orig_anilist_capas = mod_anilist.obter_capas_dir_padrao

    def _sess_exec() -> str:
        return sess_str

    def _sess_capas(diretorio_base: str | None = None) -> str:
        return os.path.join(diretorio_base or sess_str, "cache_capas")

    mod_paths.obter_diretorio_execucao = _sess_exec
    mod_config_store.obter_diretorio_execucao = _sess_exec
    mod_pref.obter_diretorio_execucao = _sess_exec
    mod_config.obter_diretorio_execucao = _sess_exec

    mod_paths.obter_capas_dir_padrao = _sess_capas
    mod_config_store.obter_capas_dir_padrao = _sess_capas
    mod_season_cache.obter_capas_dir_padrao = _sess_capas
    mod_anilist.obter_capas_dir_padrao = _sess_capas

    GerenciadorConfig.DIRETORIO_PROJETO = sess_str
    GerenciadorConfig.DIRETORIO_EXECUCAO = sess_str
    PreferenciasPortateis.obter_caminho_padrao = classmethod(
        lambda cls: str(sess_dir / cls.NOME_ARQUIVO)
    )
    yield
    mod_paths.obter_diretorio_execucao = orig_paths_exec
    mod_config_store.obter_diretorio_execucao = orig_store_exec
    mod_pref.obter_diretorio_execucao = orig_pref_exec
    mod_config.obter_diretorio_execucao = orig_cfg_exec

    mod_paths.obter_capas_dir_padrao = orig_paths_capas
    mod_config_store.obter_capas_dir_padrao = orig_store_capas
    mod_season_cache.obter_capas_dir_padrao = orig_cache_capas
    mod_anilist.obter_capas_dir_padrao = orig_anilist_capas

    GerenciadorConfig.DIRETORIO_PROJETO = orig_proj
    GerenciadorConfig.DIRETORIO_EXECUCAO = orig_exec
    PreferenciasPortateis.obter_caminho_padrao = orig_obter


@pytest.fixture(scope="session")
def shared_app_gui():
    """Instancia unica de InterfaceGrafica (raiz CTk) compartilhada na sessao de testes."""
    try:
        from omnime.interface import InterfaceGrafica

        app = InterfaceGrafica(tema_inicial="escuro")
        app.withdraw()
    except Exception:
        app = None
    yield app
    if app is not None:
        try:
            app.update_idletasks()
            app.destroy()
        except Exception:
            pass


def resetar_estado_app_gui(app) -> None:
    """Restaura estado visual limpo da InterfaceGrafica compartilhada entre modulos de teste."""
    app.sidebar._clicar_aba("grade")
    app._ao_selecionar_aba("grade")
    app._watchlist_cache = []
    app._watchlist_render_pendente = False
    wl = app.painel_watchlist
    wl._cancelar_job_lote()
    wl._animes = []
    wl._termo_busca = ""
    wl._animes_expandidos.clear()
    for container in wl._containers.values():
        for bloco in list(container.blocos_por_anime.values()):
            bloco.destroy()
        container.blocos_por_anime.clear()
        container.blocos_visiveis.clear()
        container.ids_blocos_visiveis.clear()
        container.cards_visiveis.clear()
        container.ultimo_render_chave = None
        container.render_incompleto = False
        container.contagem_texto = "0 animes"
    wl.definir_modo_filtro("todos", reconstruir=False)
    app.painel_grade.selecionar_dia("Todos")
    app.painel_grade.filtrar_por_texto("")
    app.painel_grade.renderizar_grade([])
    app.header.entry_busca.delete(0, "end")
    app.header._ultimo_termo_emitido = ""
    app.footer.limpar_console()
    app._aplicar_dev_mode(False)
    app.alternar_tema("escuro")


@pytest.fixture(scope="session")
def shared_tk_root(shared_app_gui):
    """Janela auxiliar derivada da raiz CTk unica para testes isolados de widgets/modais."""
    if shared_app_gui is None:
        yield None
        return
    try:
        import customtkinter as ctk

        root = ctk.CTkToplevel(shared_app_gui)
        root.withdraw()
    except Exception:
        root = None
    yield root
    if root is not None:
        try:
            root.destroy()
        except Exception:
            pass


@pytest.fixture(autouse=True)
def isolar_ambiente_testes(tmp_path, monkeypatch):
    """Garante que nenhum teste suje ou leia .env / preferencias.json reais da raiz."""
    chaves_limpar = (
        "TRADUTOR_EXE_PATH",
        "TRADUTOR_PYTHON_PATH",
        "MPCHC_EXE_PATH",
        "QBITTORRENT_URL",
        "QBITTORRENT_USERNAME",
        "QBITTORRENT_PASSWORD",
        "QBITTORRENT_CATEGORY",
        "ANILIST_API_URL",
        "NYAA_RSS_URL",
        "ANIMESCHEDULE_API_KEY",
        "OMNIME_AUTO_DELETE_WATCHED",
        "OMNIME_DEV_MODE",
        "OMNIME_TEMP_DOWNLOADS_DIR",
        "OMNIME_TRANSLATE_SYNOPSES",
        "OMNIME_SHORTCUTS_JSON",
        "OMNIME_WATCHLIST_RECOLHIDOS",
        "OMNIME_TEMA",
        "OMNIME_EXTRA_TOOL_DIRS",
    )
    for chave in chaves_limpar:
        monkeypatch.delenv(chave, raising=False)

    log_dir = tmp_path / "test_logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("OMNIME_LOG_DIR", str(log_dir))

    db_file = tmp_path / "test_omnime.db"
    monkeypatch.setenv("OMNIME_DB_PATH", str(db_file))

    lib_dir = tmp_path / "test_library"
    lib_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("OMNIME_LIBRARY_DIR", str(lib_dir))

    from omnime import config as mod_config, preferencias_portateis as mod_pref
    from omnime.adapters import anilist_adapter as mod_anilist
    from omnime.config import GerenciadorConfig
    from omnime.infra import (
        config_store as mod_config_store,
        paths as mod_paths,
        season_cache_store as mod_season_cache,
    )
    from omnime.preferencias_portateis import PreferenciasPortateis

    proj_dir = tmp_path / "_omnime_root"
    proj_dir.mkdir(parents=True, exist_ok=True)
    proj_str = str(proj_dir)

    def _proj_exec() -> str:
        return proj_str

    def _proj_capas(diretorio_base: str | None = None) -> str:
        return os.path.join(diretorio_base or proj_str, "cache_capas")

    monkeypatch.setattr(mod_paths, "obter_diretorio_execucao", _proj_exec)
    monkeypatch.setattr(mod_config_store, "obter_diretorio_execucao", _proj_exec)
    monkeypatch.setattr(mod_pref, "obter_diretorio_execucao", _proj_exec)
    monkeypatch.setattr(mod_config, "obter_diretorio_execucao", _proj_exec)

    monkeypatch.setattr(mod_paths, "obter_capas_dir_padrao", _proj_capas)
    monkeypatch.setattr(mod_config_store, "obter_capas_dir_padrao", _proj_capas)
    monkeypatch.setattr(mod_season_cache, "obter_capas_dir_padrao", _proj_capas)
    monkeypatch.setattr(mod_anilist, "obter_capas_dir_padrao", _proj_capas)

    monkeypatch.setattr(GerenciadorConfig, "DIRETORIO_PROJETO", proj_str)
    monkeypatch.setattr(GerenciadorConfig, "DIRETORIO_EXECUCAO", proj_str)
    pref_path = proj_dir / PreferenciasPortateis.NOME_ARQUIVO
    monkeypatch.setattr(
        PreferenciasPortateis,
        "obter_caminho_padrao",
        classmethod(lambda cls: str(pref_path)),
    )
    GerenciadorConfig.resetar_inicializacao()

    yield {
        "log_dir": str(log_dir),
        "db_file": str(db_file),
        "lib_dir": str(lib_dir),
    }

    GerenciadorConfig.resetar_inicializacao()
