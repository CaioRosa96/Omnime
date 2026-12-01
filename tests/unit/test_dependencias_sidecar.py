"""Testes da persistencia hibrida, deteccao heuristica e empacotamento Sidecar do Omnime."""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path

import pytest

from omnime.detector_ferramentas import (
    ORIGEM_AUSENTE,
    ORIGEM_PORTATIL,
    ORIGEM_SISTEMA,
    DetectorFerramentas,
)
from omnime.infra.config_store import EnvJsonConfigStore
from omnime.preferencias_portateis import PreferenciasPortateis
from omnime.presentation.contracts import AppConfigDTO

RAIZ_PROJETO = Path(__file__).resolve().parents[2]


def _criar_arquivo(caminho: Path) -> Path:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_bytes(b"MZ")
    return caminho


def _carregar_modulo_build():
    spec = importlib.util.spec_from_file_location("omnime_build", RAIZ_PROJETO / "packaging" / "build.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def test_preferencias_nunca_persistem_senha(tmp_path: Path) -> None:
    arquivo = tmp_path / "preferencias.json"
    PreferenciasPortateis.salvar(str(arquivo), {
        "MPCHC_EXE_PATH": "C:/mpc.exe",
        "QBITTORRENT_PASSWORD": "segredo",
    })
    dados = json.loads(arquivo.read_text(encoding="utf-8"))
    assert dados == {"MPCHC_EXE_PATH": "C:/mpc.exe"}


def test_preferencias_ignoram_json_corrompido(tmp_path: Path) -> None:
    arquivo = tmp_path / "preferencias.json"
    arquivo.write_text("{invalido", encoding="utf-8")
    assert PreferenciasPortateis.carregar(str(arquivo)) == {}


def test_preferencias_preservam_chaves_existentes(tmp_path: Path) -> None:
    arquivo = tmp_path / "preferencias.json"
    PreferenciasPortateis.salvar(str(arquivo), {"OMNIME_LIBRARY_DIR": "D:/Lib"})
    PreferenciasPortateis.salvar(str(arquivo), {"MPCHC_EXE_PATH": "C:/mpc.exe"})
    assert PreferenciasPortateis.carregar(str(arquivo)) == {
        "OMNIME_LIBRARY_DIR": "D:/Lib", "MPCHC_EXE_PATH": "C:/mpc.exe",
    }


def test_salvar_config_sincroniza_env_e_preferencias_ao_lado_do_env(tmp_path: Path) -> None:
    env_path = tmp_path / ".env"
    store = EnvJsonConfigStore(diretorio_execucao=str(tmp_path), diretorio_projeto=str(tmp_path))
    store.salvar(str(env_path), AppConfigDTO(
        str(tmp_path / "Lib"), "tdl.exe", "mpc.exe", "http://127.0.0.1:8080", "admin", "segredo",
    ))
    assert "QBITTORRENT_PASSWORD=segredo" in env_path.read_text(encoding="utf-8")
    dados = json.loads((tmp_path / "preferencias.json").read_text(encoding="utf-8"))
    assert dados["MPCHC_EXE_PATH"] == "mpc.exe"
    assert dados["TRADUTOR_EXE_PATH"] == "tdl.exe"
    assert "QBITTORRENT_PASSWORD" not in dados


def test_detector_prioriza_pasta_bin_local_mpchc(tmp_path: Path, monkeypatch) -> None:
    exe = _criar_arquivo(tmp_path / "bin" / "mpc-hc" / "mpc-hc64.exe")
    monkeypatch.setattr(DetectorFerramentas, "_buscar_no_sistema", lambda self, *a: "C:/sistema/mpc-hc64.exe")
    resultado = DetectorFerramentas(str(tmp_path)).detectar_mpchc()
    assert resultado.caminho == str(exe)
    assert resultado.origem == ORIGEM_PORTATIL


def test_detector_mpchc_recorre_ao_sistema(tmp_path: Path, monkeypatch) -> None:
    exe_sistema = _criar_arquivo(tmp_path / "ProgramFiles" / "MPC-HC" / "mpc-hc64.exe")
    monkeypatch.setattr(DetectorFerramentas, "_buscar_no_sistema", lambda self, *a: str(exe_sistema))
    resultado = DetectorFerramentas(str(tmp_path)).detectar_mpchc()
    assert resultado.origem == ORIGEM_SISTEMA
    assert resultado.encontrado is True


def test_detector_tradutor_ausente(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(DetectorFerramentas, "_buscar_no_sistema", lambda self, *a: "")
    resultado = DetectorFerramentas(str(tmp_path)).detectar_tradutor()
    assert resultado.origem == ORIGEM_AUSENTE
    assert resultado.encontrado is False


def test_config_tradutor_usa_bin_quando_nao_configurado(tmp_path: Path, monkeypatch) -> None:
    exe = _criar_arquivo(tmp_path / "bin" / "TradutorLegendas" / "TradutorLegendas.exe")
    monkeypatch.delenv("TRADUTOR_EXE_PATH", raising=False)
    monkeypatch.delenv("TRADUTOR_PYTHON_PATH", raising=False)
    cfg = EnvJsonConfigStore(diretorio_execucao=str(tmp_path), diretorio_projeto=str(tmp_path)).carregar()
    assert (cfg.tradutor_exe_path, cfg.tradutor_python_path) == (str(exe), None)


def test_config_tradutor_script_py_usa_venv_adjacente(tmp_path: Path, monkeypatch) -> None:
    script = _criar_arquivo(tmp_path / "TDL" / "TradutorLegendas26.py")
    venv_py = _criar_arquivo(tmp_path / "TDL" / "venv" / "Scripts" / "python.exe")
    monkeypatch.setenv("TRADUTOR_EXE_PATH", str(script))
    monkeypatch.delenv("TRADUTOR_PYTHON_PATH", raising=False)
    cfg = EnvJsonConfigStore(diretorio_execucao=str(tmp_path), diretorio_projeto=str(tmp_path)).carregar()
    assert (cfg.tradutor_exe_path, cfg.tradutor_python_path) == (str(script), str(venv_py))


def test_config_mpchc_personalizado_tem_prioridade(tmp_path: Path, monkeypatch) -> None:
    _criar_arquivo(tmp_path / "bin" / "mpc-hc" / "mpc-hc64.exe")
    personalizado = _criar_arquivo(tmp_path / "Outro" / "mpc-hc64.exe")
    monkeypatch.setenv("MPCHC_EXE_PATH", str(personalizado))
    cfg = EnvJsonConfigStore(diretorio_execucao=str(tmp_path), diretorio_projeto=str(tmp_path)).carregar()
    assert cfg.mpchc_exe_path == os.path.abspath(personalizado)


def test_config_sem_caminhos_fixos_de_desenvolvimento() -> None:
    fonte = (RAIZ_PROJETO / "omnime" / "infra" / "config_store.py").read_text(encoding="utf-8")
    assert "D:\\programas" not in fonte


def test_build_pyinstaller_sem_add_binary() -> None:
    build = _carregar_modulo_build()
    cmd_qt = build.montar_comando_pyinstaller(modo_onefile=False)
    assert "--add-binary" not in cmd_qt
    assert "--onedir" in cmd_qt
    build.validar_comando_sem_binarios_terceiros(cmd_qt)


def test_build_monta_pasta_sidecar(tmp_path: Path) -> None:
    build = _carregar_modulo_build()
    (tmp_path / ".env.example").write_text("OMNIME_LIBRARY_DIR=\n", encoding="utf-8")
    (tmp_path / ".env").write_text("QBITTORRENT_PASSWORD=segredo\n", encoding="utf-8")
    (tmp_path / "preferencias.json").write_text('{"OMNIME_TEMA": "escuro"}', encoding="utf-8")

    pasta = Path(build.montar_distribuicao_sidecar(str(tmp_path), modo_onefile=False))
    assert pasta == tmp_path / "dist" / "Omnime"
    assert (pasta / "bin" / "LEIA-ME.txt").is_file()
    assert (pasta / ".env.example").is_file()
    assert not (pasta / ".env").exists()
    assert not (pasta / "preferencias.json").exists()

    pasta_com_pref = Path(
        build.montar_distribuicao_sidecar(str(tmp_path), modo_onefile=False, incluir_preferencias=True)
    )
    assert not (pasta_com_pref / ".env").exists()
    assert (pasta_com_pref / "preferencias.json").is_file()


def test_build_pyside6_onedir_lgpl_exclusoes_e_licencas(tmp_path: Path) -> None:
    build = _carregar_modulo_build()
    with pytest.raises(ValueError, match="LGPLv3"):
        build.montar_comando_pyinstaller(modo_onefile=True)

    cmd = build.montar_comando_pyinstaller(modo_onefile=False)
    assert "--onedir" in cmd
    assert "customtkinter" not in cmd
    assert "--exclude-module" in cmd
    assert "PySide6.QtWebEngineWidgets" in cmd

    licenses_dir = tmp_path / "LICENSES"
    licenses_dir.mkdir()
    (licenses_dir / "PySide6-LGPLv3.txt").write_text("LGPLv3", encoding="utf-8")
    pasta = Path(build.montar_distribuicao_sidecar(str(tmp_path), modo_onefile=False))
    assert (pasta / "LICENSES" / "PySide6-LGPLv3.txt").is_file()


def test_build_empacotar_zip_release_e_sha256sums(tmp_path: Path) -> None:
    import hashlib
    import zipfile

    build = _carregar_modulo_build()
    pasta_app = tmp_path / "dist" / "Omnime"
    (pasta_app / "_internal").mkdir(parents=True)
    (pasta_app / "bin" / "TradutorLegendas").mkdir(parents=True)
    (pasta_app / "logs").mkdir()
    (pasta_app / "Omnime.exe").write_bytes(b"MZ-APP")
    (pasta_app / "_internal" / "qt6.dll").write_bytes(b"DLL")
    (pasta_app / ".env.example").write_text("OMNIME_LIBRARY_DIR=Biblioteca\n", encoding="utf-8")
    (pasta_app / ".env").write_text("QBITTORRENT_PASSWORD=segredo\n", encoding="utf-8")
    (pasta_app / "omnime.db").write_bytes(b"SQLITE")
    (pasta_app / "logs" / "app.log").write_text("log", encoding="utf-8")
    (pasta_app / "bin" / "LEIA-ME.txt").write_text("Sidecar", encoding="utf-8")
    (pasta_app / "bin" / "TradutorLegendas" / "TradutorLegendas.exe").write_bytes(b"TDL")

    caminho_zip, caminho_sums = build.empacotar_zip_release(str(tmp_path), versao="1.7.0")
    zip_path = Path(caminho_zip)
    sums_path = Path(caminho_sums)
    assert zip_path.name == "Omnime-v1.7.0-win64.zip"
    assert zip_path.is_file()
    assert sums_path.is_file()

    digest_real = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    assert sums_path.read_text(encoding="utf-8").strip() == f"{digest_real}  {zip_path.name}"

    with zipfile.ZipFile(zip_path, "r") as zf:
        nomes = set(zf.namelist())
    assert "Omnime/Omnime.exe" in nomes
    assert "Omnime/_internal/qt6.dll" in nomes
    assert "Omnime/bin/LEIA-ME.txt" in nomes
    assert "Omnime/.env" not in nomes
    assert "Omnime/omnime.db" not in nomes
    assert "Omnime/logs/app.log" not in nomes
    assert "Omnime/bin/TradutorLegendas/TradutorLegendas.exe" not in nomes


def test_preferencias_obter_caminho_padrao() -> None:
    caminho = PreferenciasPortateis.obter_caminho_padrao()
    assert isinstance(caminho, str)
    assert caminho.endswith("preferencias.json")


def test_preferencias_salvar_e_obter_tema(tmp_path: Path, monkeypatch) -> None:
    arquivo = tmp_path / "preferencias.json"
    monkeypatch.delenv("OMNIME_TEMA", raising=False)

    assert PreferenciasPortateis.obter_tema(str(arquivo), padrao="escuro") == "escuro"

    PreferenciasPortateis.salvar_tema("ms_dos", str(arquivo))
    assert PreferenciasPortateis.obter_tema(str(arquivo)) == "ms_dos"
    assert os.environ.get("OMNIME_TEMA") == "ms_dos"

    # Ignora tema desconhecido
    PreferenciasPortateis.salvar_tema("tema_inexistente", str(arquivo))
    assert PreferenciasPortateis.obter_tema(str(arquivo)) == "ms_dos"

    # Suporta passar caminho de pasta diretamente
    pasta_tmp = tmp_path / "subpasta"
    pasta_tmp.mkdir()
    PreferenciasPortateis.salvar_tema("alto_contraste", str(pasta_tmp))
    assert PreferenciasPortateis.obter_tema(str(pasta_tmp)) == "alto_contraste"
