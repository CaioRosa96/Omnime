"""Testes unitarios para a deteccao robusta do TDL e resolucao de venv."""
from __future__ import annotations

from pathlib import Path
from unittest.mock import patch
import pytest

from omnime.detector_ferramentas import (
    ORIGEM_PORTATIL,
    ORIGEM_SISTEMA,
    DetectorFerramentas,
    resolver_python_venv,
)


def test_resolver_python_venv_adjacente(tmp_path: Path):
    script_dir = tmp_path / "TDL"
    venv_python = script_dir / "venv" / "Scripts" / "python.exe"
    venv_python.parent.mkdir(parents=True, exist_ok=True)
    venv_python.write_text("")

    script = script_dir / "TradutorLegendas26.py"
    script.write_text("")

    py_resolvido = resolver_python_venv(str(script))
    assert py_resolvido is not None
    assert Path(py_resolvido).resolve() == venv_python.resolve()


def test_resolver_python_venv_retorna_none_para_executavel(tmp_path: Path):
    exe_path = tmp_path / "TradutorLegendas.exe"
    exe_path.write_text("")
    assert resolver_python_venv(str(exe_path)) is None


def test_detectar_tradutor_em_pasta_conhecida_sistema(tmp_path: Path):
    pasta_tdl = tmp_path / "TDL_Fake"
    pasta_tdl.mkdir()
    script = pasta_tdl / "TradutorLegendas26.py"
    script.write_text("")

    detector = DetectorFerramentas(diretorio_base=str(tmp_path / "Omnime"))
    with patch.object(DetectorFerramentas, "PASTAS_CONHECIDAS_TRADUTOR", (str(pasta_tdl),)):
        res = detector.detectar_tradutor()
        assert res.encontrado is True
        assert res.origem == ORIGEM_SISTEMA
        assert res.caminho == str(script)


def test_detector_nao_vaza_pastas_tradutor_e_aceita_env_extras(tmp_path: Path, monkeypatch) -> None:
    assert DetectorFerramentas.PASTAS_CONHECIDAS_TRADUTOR == ()

    pasta_extra = tmp_path / "Extras"
    pasta_extra.mkdir()
    mpc_falso = pasta_extra / "mpc-hc64.exe"
    mpc_falso.write_text("")
    tdl_extra = pasta_extra / "TradutorLegendas26.py"
    tdl_extra.write_text("")

    monkeypatch.setenv("OMNIME_EXTRA_TOOL_DIRS", str(pasta_extra))
    monkeypatch.setattr("omnime.detector_ferramentas._consultar_app_paths", lambda _nome: "")
    monkeypatch.setattr("omnime.detector_ferramentas._raizes_programas", lambda: [])
    monkeypatch.setattr("omnime.detector_ferramentas.shutil.which", lambda _nome: None)

    detector = DetectorFerramentas(diretorio_base=str(tmp_path / "Omnime"))
    res_tdl = detector.detectar_tradutor()
    res_mpc = detector.detectar_mpchc()
    res_qb = detector.detectar_qbittorrent()

    assert res_tdl.encontrado is True and res_tdl.caminho == str(tdl_extra)
    assert res_mpc.encontrado is False
    assert res_qb.encontrado is False


def test_detectar_tradutor_em_pasta_irma(tmp_path: Path):
    raiz = tmp_path / "Projetos"
    pasta_omnime = raiz / "Omnime"
    pasta_tdl = raiz / "TDL"
    pasta_omnime.mkdir(parents=True)
    pasta_tdl.mkdir(parents=True)

    script = pasta_tdl / "TradutorLegendas26.py"
    script.write_text("")

    detector = DetectorFerramentas(diretorio_base=str(pasta_omnime))
    res = detector.detectar_tradutor()

    assert res.encontrado is True
    assert res.caminho == str(script)


def test_detectar_tradutor_portatil_bin(tmp_path: Path):
    pasta_omnime = tmp_path / "Omnime"
    pasta_bin_tdl = pasta_omnime / "bin" / "TradutorLegendas"
    pasta_bin_tdl.mkdir(parents=True)
    exe_portatil = pasta_bin_tdl / "TradutorLegendas.exe"
    exe_portatil.write_text("")

    detector = DetectorFerramentas(diretorio_base=str(pasta_omnime))
    res = detector.detectar_tradutor()

    assert res.encontrado is True
    assert res.origem == ORIGEM_PORTATIL
    assert res.caminho == str(exe_portatil)


def test_tradutor_cli_adapter_script_sem_venv_indisponivel(tmp_path: Path):
    from omnime.adapters import TradutorLegendasCliAdapter

    script = tmp_path / "TradutorLegendas26.py"
    script.write_text("# script")
    # Sem venv adjacente nem parametro de venv: deve ser indisponivel para evitar OSError 193
    adapter = TradutorLegendasCliAdapter(str(script), python_venv_path=None)
    assert adapter.esta_disponivel() is False


def test_tradutor_cli_adapter_script_com_venv_disponivel(tmp_path: Path):
    from omnime.adapters import TradutorLegendasCliAdapter

    script = tmp_path / "TradutorLegendas26.py"
    script.write_text("# script")
    venv_py = tmp_path / "venv" / "Scripts" / "python.exe"
    venv_py.parent.mkdir(parents=True, exist_ok=True)
    venv_py.write_text("")

    adapter = TradutorLegendasCliAdapter(str(script))
    assert adapter.esta_disponivel() is True
    assert adapter._python_venv_path == str(venv_py.resolve())


def test_salvar_config_em_env_persiste_tradutor_python_path(tmp_path: Path, monkeypatch):
    from omnime.config import salvar_config_em_env
    from omnime.contratos_ui import AppConfigDTO
    from omnime.preferencias_portateis import PreferenciasPortateis

    script = tmp_path / "TradutorLegendas26.py"
    script.write_text("# script")
    venv_py = tmp_path / "venv" / "Scripts" / "python.exe"
    venv_py.parent.mkdir(parents=True, exist_ok=True)
    venv_py.write_text("")

    caminho_env = tmp_path / ".env"
    cfg = AppConfigDTO(
        library_dir=str(tmp_path / "Lib"),
        tradutor_exe_path=str(script),
        mpchc_exe_path="C:\\mpc.exe",
        qb_url="http://127.0.0.1:8080",
        qb_username="admin",
        qb_password="pwd",
    )
    salvar_config_em_env(str(caminho_env), cfg)

    conteudo_env = caminho_env.read_text(encoding="utf-8")
    assert f"TRADUTOR_PYTHON_PATH={venv_py.resolve()}" in conteudo_env
    prefs = PreferenciasPortateis.carregar(PreferenciasPortateis.caminho_no_diretorio(str(tmp_path)))
    assert prefs.get("TRADUTOR_PYTHON_PATH") == str(venv_py.resolve())


def test_modal_config_limpa_tradutor_python_path_quando_executavel_muda(shared_tk_root, tmp_path: Path) -> None:
    if shared_tk_root is None:
        pytest.skip("Ambiente sem servidor grafico")
    from omnime.contratos_ui import AppConfigDTO
    from omnime.ui.ctk.modal_config import ModalConfiguracoes

    cfg_inicial = AppConfigDTO(
        library_dir=str(tmp_path / "Lib"),
        tradutor_exe_path="C:\\Antigo\\TradutorLegendas26.py",
        tradutor_python_path="C:\\Antigo\\venv\\Scripts\\python.exe",
        mpchc_exe_path="",
        qb_url="http://127.0.0.1:8080",
        qb_username="admin",
        qb_password="",
    )
    modal = ModalConfiguracoes(shared_tk_root, cfg_inicial)
    try:
        assert modal.obter_config_construida().tradutor_python_path == cfg_inicial.tradutor_python_path
        modal.entry_tradutor.delete(0, "end")
        modal.entry_tradutor.insert(0, "D:\\Novo\\TradutorLegendas26.py")
        assert modal.obter_config_construida().tradutor_python_path is None
    finally:
        modal.destroy()

