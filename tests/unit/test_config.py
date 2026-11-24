"""Testes unitarios para o modulo de configuracoes do Omnime."""
from __future__ import annotations

import os
from omnime.config import GerenciadorConfig, ConfiguracaoSistema


def test_gerenciador_config_diretorios_padrao(monkeypatch, tmp_path):
    monkeypatch.delenv("OMNIME_LIBRARY_DIR", raising=False)
    monkeypatch.delenv("OMNIME_DB_PATH", raising=False)
    monkeypatch.delenv("OMNIME_LOG_DIR", raising=False)

    lib_dir = GerenciadorConfig.get_library_dir()
    db_path = GerenciadorConfig.get_db_path()
    capas_dir = GerenciadorConfig.get_capas_dir()

    assert os.path.isabs(lib_dir)
    assert os.path.isabs(db_path)
    assert db_path.endswith("omnime.db")
    assert os.path.isdir(capas_dir)


def test_gerenciador_config_respeita_variaveis_ambiente(monkeypatch, tmp_path):
    custom_lib = str(tmp_path / "custom_lib")
    custom_db = str(tmp_path / "custom.db")
    custom_log = str(tmp_path / "custom_logs")

    monkeypatch.setenv("OMNIME_LIBRARY_DIR", custom_lib)
    monkeypatch.setenv("OMNIME_DB_PATH", custom_db)
    monkeypatch.setenv("OMNIME_LOG_DIR", custom_log)

    assert GerenciadorConfig.get_library_dir() == os.path.abspath(custom_lib)
    assert GerenciadorConfig.get_db_path() == os.path.abspath(custom_db)
    assert GerenciadorConfig.get_log_dir() == os.path.abspath(custom_log)


def test_gerenciador_config_qbittorrent(monkeypatch):
    monkeypatch.setenv("QBITTORRENT_URL", "http://192.168.1.50:8080")
    monkeypatch.setenv("QBITTORRENT_USERNAME", "custom_user")
    monkeypatch.setenv("QBITTORRENT_PASSWORD", "secret123")
    monkeypatch.setenv("QBITTORRENT_CATEGORY", "animes_vip")

    qb = GerenciadorConfig.get_qbittorrent_config()
    assert qb["url"] == "http://192.168.1.50:8080"
    assert qb["username"] == "custom_user"
    assert qb["password"] == "secret123"
    assert qb["category"] == "animes_vip"


def test_carregar_configuracao_completa():
    config = GerenciadorConfig.carregar_configuracao_completa()
    assert isinstance(config, ConfiguracaoSistema)
    assert config.library_dir
    assert config.db_path
    assert config.anilist_api_url.startswith("https://")
    assert config.nyaa_rss_url.startswith("https://")


def test_get_tradutor_paths_sidecar_e_nao_vazamento_python_path_em_exe(monkeypatch, tmp_path):
    """Testa deteccao Sidecar em bin/ e bloqueio de vazamento de TRADUTOR_PYTHON_PATH sobre .exe."""
    monkeypatch.setattr(GerenciadorConfig, "DIRETORIO_EXECUCAO", str(tmp_path))
    monkeypatch.setattr(GerenciadorConfig, "DIRETORIO_PROJETO", str(tmp_path))
    exe_sidecar = tmp_path / "bin" / "TradutorLegendas" / "TradutorLegendas.exe"
    exe_sidecar.parent.mkdir(parents=True, exist_ok=True)
    exe_sidecar.write_bytes(b"MZ")

    py_fantasma = tmp_path / "venv" / "Scripts" / "python.exe"
    py_fantasma.parent.mkdir(parents=True, exist_ok=True)
    py_fantasma.write_bytes(b"MZ")

    # Mesmo com TRADUTOR_PYTHON_PATH preenchido no ambiente, se o alvo for .exe, py_venv deve ser None
    monkeypatch.setenv("TRADUTOR_PYTHON_PATH", str(py_fantasma))
    exe, py_venv = GerenciadorConfig.get_tradutor_paths()
    assert exe == str(exe_sidecar)
    assert py_venv is None

    # Quando TRADUTOR_EXE_PATH aponta explicitamente para um script .py, py_venv deve ser retornado
    script_cand = tmp_path / "TradutorLegendas26.py"
    script_cand.write_text("# script", encoding="utf-8")
    monkeypatch.setenv("TRADUTOR_EXE_PATH", str(script_cand))
    exe_py, py_venv_ativo = GerenciadorConfig.get_tradutor_paths()
    assert exe_py == str(script_cand)
    assert py_venv_ativo == str(py_fantasma)


def test_gerenciador_config_guarda_inicializado_evita_leituras_repetidas(monkeypatch):
    """Garante que a guarda _inicializado evita reler disco em chamadas sucessivas."""
    from unittest.mock import MagicMock
    from omnime import config as config_mod

    mock_carregar = MagicMock()
    monkeypatch.setattr(config_mod, "_carregar_env", mock_carregar)

    GerenciadorConfig.resetar_inicializacao()
    assert GerenciadorConfig._inicializado is False

    GerenciadorConfig.inicializar()
    assert GerenciadorConfig._inicializado is True
    assert mock_carregar.call_count == 1

    # Segunda chamada nao deve reler o .env
    GerenciadorConfig.inicializar()
    assert mock_carregar.call_count == 1

    # Com forcar=True deve reler
    GerenciadorConfig.inicializar(forcar=True)
    assert mock_carregar.call_count == 2

