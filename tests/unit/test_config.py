"""Testes unitarios para o armazenamento de configuracoes do Omnime."""
from __future__ import annotations

import os

from omnime.infra.config_store import ConfiguracaoSistema, EnvJsonConfigStore
from omnime.presentation.contracts import AppConfigDTO


def test_config_store_diretorios_padrao(monkeypatch, tmp_path):
    monkeypatch.delenv("OMNIME_LIBRARY_DIR", raising=False)
    monkeypatch.delenv("OMNIME_DB_PATH", raising=False)
    monkeypatch.delenv("OMNIME_LOG_DIR", raising=False)

    store = EnvJsonConfigStore(diretorio_execucao=str(tmp_path), diretorio_projeto=str(tmp_path))
    lib_dir = store.carregar().library_dir
    db_path = store.obter_db_path()
    capas_dir = store.obter_capas_dir()

    assert os.path.isabs(lib_dir)
    assert os.path.isabs(db_path)
    assert db_path.endswith("omnime.db")
    assert os.path.isdir(capas_dir)


def test_config_store_respeita_variaveis_ambiente(monkeypatch, tmp_path):
    custom_lib = str(tmp_path / "custom_lib")
    custom_db = str(tmp_path / "custom.db")
    custom_log = str(tmp_path / "custom_logs")

    monkeypatch.setenv("OMNIME_LIBRARY_DIR", custom_lib)
    monkeypatch.setenv("OMNIME_DB_PATH", custom_db)
    monkeypatch.setenv("OMNIME_LOG_DIR", custom_log)

    store = EnvJsonConfigStore(diretorio_execucao=str(tmp_path), diretorio_projeto=str(tmp_path))
    assert store.carregar().library_dir == os.path.abspath(custom_lib)
    assert store.obter_db_path() == os.path.abspath(custom_db)
    assert store.obter_log_dir() == os.path.abspath(custom_log)


def test_config_store_qbittorrent(monkeypatch, tmp_path):
    monkeypatch.setenv("QBITTORRENT_URL", "http://192.168.1.50:8080")
    monkeypatch.setenv("QBITTORRENT_USERNAME", "custom_user")
    monkeypatch.setenv("QBITTORRENT_PASSWORD", "secret123")
    monkeypatch.setenv("QBITTORRENT_CATEGORY", "animes_vip")

    cfg = EnvJsonConfigStore(diretorio_execucao=str(tmp_path), diretorio_projeto=str(tmp_path)).carregar()
    assert cfg.qb_url == "http://192.168.1.50:8080"
    assert cfg.qb_username == "custom_user"
    assert cfg.qb_password == "secret123"
    assert cfg.qb_category == "animes_vip"


def test_carregar_configuracao_completa(tmp_path):
    config = EnvJsonConfigStore(diretorio_execucao=str(tmp_path), diretorio_projeto=str(tmp_path)).carregar()
    assert isinstance(config, ConfiguracaoSistema)
    assert config.library_dir
    assert config.db_path
    assert config.anilist_api_url.startswith("https://")
    assert config.nyaa_rss_url.startswith("https://")


def test_get_tradutor_paths_sidecar_e_nao_vazamento_python_path_em_exe(monkeypatch, tmp_path):
    """Testa deteccao Sidecar em bin/ e bloqueio de vazamento de TRADUTOR_PYTHON_PATH sobre .exe."""
    store = EnvJsonConfigStore(diretorio_execucao=str(tmp_path), diretorio_projeto=str(tmp_path))
    exe_sidecar = tmp_path / "bin" / "TradutorLegendas" / "TradutorLegendas.exe"
    exe_sidecar.parent.mkdir(parents=True, exist_ok=True)
    exe_sidecar.write_bytes(b"MZ")

    py_fantasma = tmp_path / "venv" / "Scripts" / "python.exe"
    py_fantasma.parent.mkdir(parents=True, exist_ok=True)
    py_fantasma.write_bytes(b"MZ")

    # Mesmo com TRADUTOR_PYTHON_PATH preenchido no ambiente, se o alvo for .exe, py_venv deve ser None
    monkeypatch.setenv("TRADUTOR_PYTHON_PATH", str(py_fantasma))
    cfg_exe = store.carregar()
    assert cfg_exe.tradutor_exe_path == str(exe_sidecar)
    assert cfg_exe.tradutor_python_path is None

    # Quando TRADUTOR_EXE_PATH aponta explicitamente para um script .py, py_venv deve ser retornado
    script_cand = tmp_path / "TradutorLegendas26.py"
    script_cand.write_text("# script", encoding="utf-8")
    monkeypatch.setenv("TRADUTOR_EXE_PATH", str(script_cand))
    cfg_py = store.carregar()
    assert cfg_py.tradutor_exe_path == str(script_cand)
    assert cfg_py.tradutor_python_path == str(py_fantasma)


def test_config_store_salvar_mantem_overrides_sem_mutar_env_e_resetar_limpa(monkeypatch, tmp_path):
    """Garante que salvar atualiza overrides sem mutar os.environ e resetar relera disco/ambiente."""
    monkeypatch.delenv("QBITTORRENT_USERNAME", raising=False)
    store = EnvJsonConfigStore(diretorio_execucao=str(tmp_path), diretorio_projeto=str(tmp_path))
    env_path = tmp_path / ".env"

    store.salvar(
        str(env_path),
        AppConfigDTO(
            library_dir=str(tmp_path / "Lib"),
            tradutor_exe_path="",
            mpchc_exe_path="",
            qb_url="http://127.0.0.1:18080",
            qb_username="usuario_salvo",
            qb_password="segredo",
        ),
    )
    assert "QBITTORRENT_USERNAME" not in os.environ
    assert store.carregar().qb_username == "usuario_salvo"

    # Resetar sem variavel no ambiente deve recarregar o valor persistido em disco (.env / preferencias.json)
    store.resetar()
    assert store.carregar().qb_username == "usuario_salvo"

    # Reaplicar override em memoria: overrides tem precedencia sobre os.environ ate resetar()
    store.salvar(
        str(env_path),
        AppConfigDTO(
            library_dir=str(tmp_path / "Lib"),
            tradutor_exe_path="",
            mpchc_exe_path="",
            qb_url="http://127.0.0.1:18080",
            qb_username="usuario_override",
            qb_password="segredo",
        ),
    )
    monkeypatch.setenv("QBITTORRENT_USERNAME", "usuario_env")
    assert store.carregar().qb_username == "usuario_override"

    store.resetar()
    assert store.carregar().qb_username == "usuario_env"

