"""Testes unitarios do script Inno Setup, staging seguro, SHA256SUMS multi-artefato e release dual."""
from __future__ import annotations

import hashlib
import importlib.util
import os
import re
import sys
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from omnime.infra.baixador_releases import BaixadorReleasesGithub, parsear_sha256sums
from omnime.infra.verificador_atualizacao import VerificadorAtualizacaoGithub

RAIZ_PROJETO = Path(__file__).resolve().parents[2]


def _carregar_modulo_build():
    spec = importlib.util.spec_from_file_location("omnime_build_inno", RAIZ_PROJETO / "packaging" / "build.py")
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def _carregar_modulo_inno():
    nome_mod = "omnime_inno_installer"
    if nome_mod in sys.modules:
        return sys.modules[nome_mod]
    spec = importlib.util.spec_from_file_location(nome_mod, RAIZ_PROJETO / "packaging" / "inno_installer.py")
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[nome_mod] = modulo
    spec.loader.exec_module(modulo)
    return modulo


class _RespostaFake:
    def __init__(self, status_code: int = 200, json_data: Any = None, text: str = "") -> None:
        self.status_code = status_code
        self._json_data = json_data
        self.text = text
        self.content = text.encode("utf-8")
        self.headers = {"content-length": str(len(self.content))}

    def json(self) -> Any:
        return self._json_data

    def iter_content(self, chunk_size: int = 65536):
        _ = chunk_size
        if self.content:
            yield self.content

    def __enter__(self):
        return self

    def __exit__(self, *args) -> None:
        return None


class _SessaoFake:
    def __init__(self, mapa: dict[str, _RespostaFake]) -> None:
        self._mapa = mapa

    def get(self, url: str, **kwargs):
        _ = kwargs
        return self._mapa.get(url, _RespostaFake(status_code=404))


def test_script_inno_setup_cumpre_contrato_seguranca_lgpl_e_ptbr() -> None:
    """Valida diretivas obrigatorias de instalacao sem admin, PT-BR, --onedir e preservacao de dados."""
    iss_path = RAIZ_PROJETO / "packaging" / "omnime_setup.iss"
    assert iss_path.is_file()
    texto = iss_path.read_text(encoding="utf-8")

    assert r"DefaultDirName={localappdata}\Programs\Omnime" in texto
    assert "PrivilegesRequired=lowest" in texto
    assert "OutputBaseFilename=Omnime-v{#AppVersion}-Setup" in texto
    assert r"compiler:Languages\BrazilianPortuguese.isl" in texto
    assert "Name: \"desktopicon\"" in texto
    assert "#ifdef SetupIcon" in texto
    assert "SetupIconFile={#SetupIcon}" in texto

    # Limpeza em upgrade restrita exclusivamente a {app}\_internal, sem [UninstallDelete] amplo
    assert r'Type: filesandordirs; Name: "{app}\_internal"' in texto
    assert "[UninstallDelete]" not in texto
    assert "--onefile" not in texto
    assert "--add-binary" not in texto

    secao_files = texto.split("[Files]", 1)[1].split("[Icons]", 1)[0]
    assert '".env"' not in secao_files.lower()
    assert r'Source: "{#SourceDir}\*"' in secao_files


def test_staging_release_e_comando_iscc_sem_vazar_segredos_ou_binarios(tmp_path: Path) -> None:
    """Garante paridade entre staging do Inno Setup e filtro limpo do pacote .zip."""
    build = _carregar_modulo_build()
    pasta_app = tmp_path / "dist" / "Omnime"
    (pasta_app / "_internal").mkdir(parents=True)
    (pasta_app / "LICENSES").mkdir()
    (pasta_app / "bin" / "TradutorLegendas").mkdir(parents=True)
    (pasta_app / "logs").mkdir()
    (pasta_app / "cache_capas").mkdir()
    (pasta_app / "Biblioteca" / "Anime").mkdir(parents=True)
    (pasta_app / "qbittorrent_profile").mkdir()

    (pasta_app / "Omnime.exe").write_bytes(b"MZ-APP")
    (pasta_app / "_internal" / "PySide6.dll").write_bytes(b"LGPL-DLL")
    (pasta_app / "LICENSES" / "PySide6-LGPLv3.txt").write_text("LGPLv3", encoding="utf-8")
    (pasta_app / ".env.example").write_text("OMNIME_LIBRARY_DIR=Biblioteca\n", encoding="utf-8")
    (pasta_app / "bin" / "LEIA-ME.txt").write_text("Sidecar", encoding="utf-8")

    # Arquivos sensiveis/locais que jamais podem ir para o instalador
    (pasta_app / ".env").write_text("QBITTORRENT_PASSWORD=segredo\n", encoding="utf-8")
    (pasta_app / "preferencias.json").write_text('{"OMNIME_TEMA": "escuro"}', encoding="utf-8")
    (pasta_app / "omnime.db").write_bytes(b"SQLITE")
    (pasta_app / "omnime.db-wal").write_bytes(b"WAL")
    (pasta_app / "logs" / "omnime.log").write_text("log", encoding="utf-8")
    (pasta_app / "cache_capas" / "capa.jpg").write_bytes(b"JPG")
    (pasta_app / "Biblioteca" / "Anime" / "ep01.mkv").write_bytes(b"MKV")
    (pasta_app / "qbittorrent_profile" / "qBittorrent.ini").write_text("cfg", encoding="utf-8")
    (pasta_app / "bin" / "TradutorLegendas" / "TradutorLegendas.exe").write_bytes(b"TDL")

    inno = _carregar_modulo_inno()
    pasta_staging = tmp_path / "build" / "inno_staging"
    inno.preparar_staging_release(str(pasta_app), str(pasta_staging), build._deve_incluir_na_release)

    assert (pasta_staging / "Omnime.exe").is_file()
    assert (pasta_staging / "_internal" / "PySide6.dll").is_file()
    assert (pasta_staging / "LICENSES" / "PySide6-LGPLv3.txt").is_file()
    assert (pasta_staging / ".env.example").is_file()
    assert (pasta_staging / "bin" / "LEIA-ME.txt").is_file()

    assert not (pasta_staging / ".env").exists()
    assert not (pasta_staging / "preferencias.json").exists()
    assert not (pasta_staging / "omnime.db").exists()
    assert not (pasta_staging / "omnime.db-wal").exists()
    assert not (pasta_staging / "logs").exists()
    assert not (pasta_staging / "cache_capas").exists()
    assert not (pasta_staging / "Biblioteca").exists()
    assert not (pasta_staging / "qbittorrent_profile").exists()
    assert not (pasta_staging / "bin" / "TradutorLegendas").exists()

    cmd_sem_ico = inno.montar_comando_iscc(
        "ISCC.exe",
        str(RAIZ_PROJETO / "packaging" / "omnime_setup.iss"),
        "v1.9.0",
        str(pasta_staging),
        str(tmp_path / "dist"),
        icone_path=str(tmp_path / "inexistente.ico"),
    )
    assert "/DAppVersion=1.9.0" in cmd_sem_ico
    assert not any(arg.startswith("/DSetupIcon=") for arg in cmd_sem_ico)

    ico = tmp_path / "omnime.ico"
    ico.write_bytes(b"ICO")
    cmd_com_ico = inno.montar_comando_iscc(
        "ISCC.exe",
        str(RAIZ_PROJETO / "packaging" / "omnime_setup.iss"),
        "1.9.0",
        str(pasta_staging),
        str(tmp_path / "dist"),
        icone_path=str(ico),
    )
    assert any(arg.startswith("/DSetupIcon=") for arg in cmd_com_ico)


def test_empacotar_release_com_instalador_gera_sha256sums_multi_artefato(tmp_path: Path) -> None:
    """Simula ISCC.exe, limpa staging ao final e grava SHA256SUMS.txt com zip + Setup.exe."""
    build = _carregar_modulo_build()
    pasta_app = tmp_path / "dist" / "Omnime"
    (pasta_app / "_internal").mkdir(parents=True)
    (pasta_app / "LICENSES").mkdir()
    (pasta_app / "bin").mkdir()
    (pasta_app / "Omnime.exe").write_bytes(b"MZ-APP")
    (pasta_app / "_internal" / "qt6.dll").write_bytes(b"DLL")
    (pasta_app / "LICENSES" / "PySide6-LGPLv3.txt").write_text("LGPLv3", encoding="utf-8")
    (pasta_app / ".env.example").write_text("OMNIME_LIBRARY_DIR=Biblioteca\n", encoding="utf-8")
    (pasta_app / "bin" / "LEIA-ME.txt").write_text("Sidecar", encoding="utf-8")

    # Copia o script .iss real para o workspace temporario
    iss_dest = tmp_path / "packaging" / "omnime_setup.iss"
    iss_dest.parent.mkdir(parents=True)
    iss_dest.write_text(
        (RAIZ_PROJETO / "packaging" / "omnime_setup.iss").read_text(encoding="utf-8"),
        encoding="utf-8",
    )

    iscc_fake = tmp_path / "ISCC.exe"
    iscc_fake.write_bytes(b"ISCC")

    inno = _carregar_modulo_inno()
    with patch.object(inno, "localizar_iscc", return_value=None):
        with pytest.raises(FileNotFoundError, match="winget install JRSoftware.InnoSetup"):
            build.empacotar_instalador_release(str(tmp_path), versao="1.9.0")

    def _simular_iscc(cmd: list[str], cwd: str, check: bool) -> None:
        assert check is True
        assert os.path.abspath(cwd) == os.path.abspath(str(tmp_path))
        src_arg = next(a for a in cmd if a.startswith("/DSourceDir=")).split("=", 1)[1]
        assert Path(src_arg, "Omnime.exe").is_file()
        assert Path(src_arg, "LICENSES", "PySide6-LGPLv3.txt").is_file()
        assert not Path(src_arg, ".env").exists()
        setup_out = Path(tmp_path, "dist", "Omnime-v1.9.0-Setup.exe")
        setup_out.write_bytes(b"MZ-SETUP-INNO-1.9.0")

    with patch.object(inno.subprocess, "run", side_effect=_simular_iscc):
        caminho_zip, caminho_setup, caminho_sums = build.empacotar_release_completa(
            str(tmp_path),
            versao="1.9.0",
            incluir_instalador=True,
            iscc_exec=str(iscc_fake),
        )

    assert caminho_setup is not None
    assert Path(caminho_zip).name == "Omnime-v1.9.0-win64.zip"
    assert Path(caminho_setup).name == "Omnime-v1.9.0-Setup.exe"
    assert not (tmp_path / "build" / "inno_staging").exists()

    mapa = parsear_sha256sums(Path(caminho_sums).read_text(encoding="utf-8"))
    sha_zip = hashlib.sha256(Path(caminho_zip).read_bytes()).hexdigest().lower()
    sha_setup = hashlib.sha256(Path(caminho_setup).read_bytes()).hexdigest().lower()
    assert mapa == {
        "omnime-v1.9.0-setup.exe": sha_setup,
        "omnime-v1.9.0-win64.zip": sha_zip,
    }


def test_localizar_iscc_custom_e_gravar_sha256sums_unitario(tmp_path: Path) -> None:
    """Valida localizacao customizada de ISCC.exe e ordenacao deterministica em SHA256SUMS.txt."""
    inno = _carregar_modulo_inno()
    fake_iscc = tmp_path / "ISCC.exe"
    fake_iscc.write_bytes(b"ISCC")
    assert inno.localizar_iscc(str(fake_iscc)) == str(fake_iscc.resolve())

    b_file = tmp_path / "z_item.zip"
    a_file = tmp_path / "a_item.exe"
    b_file.write_bytes(b"ZIP")
    a_file.write_bytes(b"EXE")
    sums = inno.gravar_sha256sums(str(tmp_path), [str(b_file), str(a_file)])
    linhas = Path(sums).read_text(encoding="utf-8").strip().splitlines()
    assert len(linhas) == 2
    assert linhas[0].endswith("  a_item.exe")
    assert linhas[1].endswith("  z_item.zip")


def test_verificador_atualizacao_seleciona_zip_e_valida_sha256_com_setup_exe_na_release() -> None:
    """Presenca de Setup.exe na Release nao afeta selecao do .zip nem validacao SHA-256."""
    url_api = "https://api.github.com/repos/CaioRosa96/Omnime/releases/latest"
    url_setup = "https://github.com/CaioRosa96/Omnime/releases/download/v1.9.0/Omnime-v1.9.0-Setup.exe"
    url_zip = "https://github.com/CaioRosa96/Omnime/releases/download/v1.9.0/Omnime-v1.9.0-win64.zip"
    url_sums = "https://github.com/CaioRosa96/Omnime/releases/download/v1.9.0/SHA256SUMS.txt"

    sha_setup = "1" * 64
    sha_zip = "2" * 64
    dados_rel = {
        "tag_name": "v1.9.0",
        "html_url": "https://github.com/CaioRosa96/Omnime/releases/tag/v1.9.0",
        "draft": False,
        "prerelease": False,
        "body": "Instalador e portatil",
        "assets": [
            {"name": "Omnime-v1.9.0-Setup.exe", "browser_download_url": url_setup},
            {"name": "Omnime-v1.9.0-win64.zip", "browser_download_url": url_zip},
            {"name": "SHA256SUMS.txt", "browser_download_url": url_sums},
        ],
    }
    sessao = _SessaoFake({
        url_api: _RespostaFake(200, json_data=dados_rel),
        url_sums: _RespostaFake(
            200,
            text=f"{sha_setup}  Omnime-v1.9.0-Setup.exe\n{sha_zip}  Omnime-v1.9.0-win64.zip\n",
        ),
    })
    ver = VerificadorAtualizacaoGithub(baixador=BaixadorReleasesGithub(sessao=sessao), url_api_omnime=url_api)
    res = ver.verificar_omnime("1.8.1", executando_compilado=True, pode_escrever_app=True)

    assert res.disponivel is True
    assert res.pode_auto_atualizar is True
    assert res.nome_asset == "Omnime-v1.9.0-win64.zip"
    assert res.url_download == url_zip
    assert res.sha256_esperado == sha_zip


def test_workflow_release_yml_publica_setup_zip_e_sha256sums() -> None:
    """Workflow do GitHub Actions deve compilar Setup.exe + win64.zip e validar ambos."""
    yml_path = RAIZ_PROJETO / ".github" / "workflows" / "release.yml"
    conteudo = yml_path.read_text(encoding="utf-8")

    assert re.search(r"python\s+packaging/build\.py\s+--pacote-release\s+--com-instalador", conteudo)
    assert "ISCC.exe" in conteudo
    assert "dist/Omnime-v*-Setup.exe" in conteudo
    assert "dist/Omnime-v*-win64.zip" in conteudo
    assert '"$setup" "$zip" "$sums"' in conteudo
