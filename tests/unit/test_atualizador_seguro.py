"""Testes unitarios do verificador e auto-atualizador seguro SHA-256 (Omnime e TDL)."""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
import requests

from omnime.detector_ferramentas import DetectorFerramentas
from omnime.infra.aplicador_atualizacao import (
    AplicadorAtualizacaoOmnime,
    ServicoAtualizacao,
    _achatar_pasta_unica_extracao,
)
from omnime.infra.baixador_releases import (
    BaixadorReleasesGithub,
    ErroDownloadPermanente,
    parsear_sha256sums,
    validar_url_github_https,
    verificar_sha256,
)
from omnime.infra.verificador_atualizacao import (
    VerificadorAtualizacaoGithub,
    gravar_manifesto_tradutor,
    ler_manifesto_tradutor,
    parsear_semver,
    versao_mais_recente,
)
from omnime.ports.updater_port import ResultadoVerificacaoAtualizacao


class _RespostaFake:
    def __init__(
        self,
        status_code: int = 200,
        json_data: Any = None,
        text: str = "",
        content: bytes = b"",
    ) -> None:
        self.status_code = status_code
        self._json_data = json_data
        self.text = text
        self.content = content
        self.headers = {"content-length": str(len(content))}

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
    def __init__(self, mapa: dict[str, _RespostaFake | Exception]) -> None:
        self._mapa = mapa

    def get(self, url: str, **kwargs):
        _ = kwargs
        item = self._mapa.get(url)
        if item is None:
            return _RespostaFake(status_code=404)
        if isinstance(item, Exception):
            raise item
        return item


def _criar_zip_onedir(caminho: Path, com_internal: bool = True, zipslip: bool = False) -> bytes:
    with zipfile.ZipFile(caminho, "w") as zf:
        if zipslip:
            zf.writestr("../../fora.txt", b"malicioso")
        else:
            zf.writestr("Omnime/Omnime.exe", b"MZ-NOVO")
            zf.writestr("Omnime/LICENSES/PySide6-LGPLv3.txt", b"LGPLv3")
            zf.writestr("Omnime/.env.example", b"OMNIME_LIBRARY_DIR=Biblioteca\n")
            if com_internal:
                zf.writestr("Omnime/_internal/python311.dll", b"DLL")
    return caminho.read_bytes()


def test_semver_e_parse_sha256sums() -> None:
    assert parsear_semver("v1.8.2") == (1, 8, 2)
    assert versao_mais_recente("v1.8.0", "1.7.0") is True
    assert versao_mais_recente("1.7.0", "1.7.0") is False
    assert versao_mais_recente("v1.6.9", "1.7.0") is False

    h1 = "a" * 64
    h2 = "B" * 64
    mapa = parsear_sha256sums(f"# comentario\n{h1}  Omnime-v1.8.0-win64.zip\n{h2} *TradutorLegendas.exe\n")
    assert mapa["omnime-v1.8.0-win64.zip"] == h1
    assert mapa["tradutorlegendas.exe"] == h2.lower()


def test_validacao_url_github_e_sha256(tmp_path: Path) -> None:
    validar_url_github_https("https://github.com/CaioRosa96/Omnime/releases/download/v1.8.0/Omnime.zip")
    with pytest.raises(ErroDownloadPermanente):
        validar_url_github_https("http://github.com/CaioRosa96/Omnime/releases")
    with pytest.raises(ErroDownloadPermanente):
        validar_url_github_https("https://evil.example.com/Omnime.zip")

    arq = tmp_path / "teste.bin"
    arq.write_bytes(b"conteudo-seguro")
    sha_ok = hashlib.sha256(b"conteudo-seguro").hexdigest()
    assert verificar_sha256(str(arq), sha_ok) is True
    assert verificar_sha256(str(arq), f"sha256:{sha_ok}") is True
    assert verificar_sha256(str(arq), "0" * 64) is False


def test_verificador_omnime_trata_404_offline_draft_e_release_valida(tmp_path: Path) -> None:
    url_api = "https://api.github.com/repos/CaioRosa96/Omnime/releases/latest"
    ver_404 = VerificadorAtualizacaoGithub(
        baixador=BaixadorReleasesGithub(sessao=_SessaoFake({url_api: _RespostaFake(404)})),
        url_api_omnime=url_api,
    )
    res_404 = ver_404.verificar_omnime("1.7.0", executando_compilado=True)
    assert res_404.disponivel is False
    assert res_404.codigo_erro == "sem_release"

    ver_net = VerificadorAtualizacaoGithub(
        baixador=BaixadorReleasesGithub(
            sessao=_SessaoFake({url_api: requests.ConnectionError("sem internet")})
        ),
        url_api_omnime=url_api,
    )
    res_net = ver_net.verificar_omnime("1.7.0", executando_compilado=False)
    assert res_net.disponivel is False
    assert res_net.codigo_erro == "erro_rede"

    url_zip = "https://github.com/CaioRosa96/Omnime/releases/download/v1.8.0/Omnime-v1.8.0-win64.zip"
    url_sums = "https://github.com/CaioRosa96/Omnime/releases/download/v1.8.0/SHA256SUMS.txt"
    sha = "c" * 64
    dados_rel = {
        "tag_name": "v1.8.0",
        "html_url": "https://github.com/CaioRosa96/Omnime/releases/tag/v1.8.0",
        "draft": False,
        "prerelease": False,
        "body": "Novidades v1.8.0",
        "assets": [
            {"name": "Omnime-v1.8.0-win64.zip", "browser_download_url": url_zip},
            {"name": "SHA256SUMS.txt", "browser_download_url": url_sums},
        ],
    }
    sessao = _SessaoFake({
        url_api: _RespostaFake(200, json_data=dados_rel),
        url_sums: _RespostaFake(200, text=f"{sha}  Omnime-v1.8.0-win64.zip\n"),
    })
    ver_ok = VerificadorAtualizacaoGithub(baixador=BaixadorReleasesGithub(sessao=sessao), url_api_omnime=url_api)
    res_frozen = ver_ok.verificar_omnime("1.7.0", executando_compilado=True, pode_escrever_app=True)
    assert res_frozen.disponivel is True
    assert res_frozen.pode_auto_atualizar is True
    assert res_frozen.sha256_esperado == sha

    res_source = ver_ok.verificar_omnime("1.7.0", executando_compilado=False, pode_escrever_app=False)
    assert res_source.disponivel is True
    assert res_source.pode_auto_atualizar is False
    assert res_source.modo_execucao == "source"


def test_aplicador_staging_sha256_zipslip_e_script_preserva_dados(tmp_path: Path) -> None:
    app_dir = tmp_path / "OmnimeApp"
    app_dir.mkdir()
    (app_dir / "Omnime.exe").write_bytes(b"MZ-ANTIGO")
    (app_dir / "_internal").mkdir()
    (app_dir / ".env").write_text("QBITTORRENT_PASSWORD=segredo\n", encoding="utf-8")

    pacote_bytes = _criar_zip_onedir(tmp_path / "src_ok.zip", com_internal=True)
    sha_ok = hashlib.sha256(pacote_bytes).hexdigest()
    url_zip = "https://github.com/CaioRosa96/Omnime/releases/download/v1.8.0/Omnime-v1.8.0-win64.zip"

    aplicador_mismatch = AplicadorAtualizacaoOmnime(
        baixador=BaixadorReleasesGithub(sessao=_SessaoFake({url_zip: _RespostaFake(200, content=pacote_bytes)}))
    )
    res_bad_sha = ResultadoVerificacaoAtualizacao(
        alvo="omnime",
        versao_atual="1.7.0",
        versao_disponivel="1.8.0",
        disponivel=True,
        pode_auto_atualizar=True,
        url_download=url_zip,
        nome_asset="Omnime-v1.8.0-win64.zip",
        sha256_esperado="f" * 64,
    )
    with pytest.raises(ErroDownloadPermanente, match="SHA-256"):
        aplicador_mismatch.preparar_atualizacao(res_bad_sha, str(app_dir))

    res_sem_sha = ResultadoVerificacaoAtualizacao(
        alvo="omnime",
        versao_atual="1.7.0",
        versao_disponivel="1.8.0",
        disponivel=True,
        pode_auto_atualizar=False,
        url_download=url_zip,
        nome_asset="Omnime-v1.8.0-win64.zip",
        sha256_esperado="",
    )
    with pytest.raises(ErroDownloadPermanente, match="SHA-256"):
        aplicador_mismatch.preparar_atualizacao(res_sem_sha, str(app_dir))

    bytes_zipslip = _criar_zip_onedir(tmp_path / "zipslip.zip", zipslip=True)
    aplicador_zs = AplicadorAtualizacaoOmnime(
        baixador=BaixadorReleasesGithub(sessao=_SessaoFake({url_zip: _RespostaFake(200, content=bytes_zipslip)}))
    )
    res_zs = ResultadoVerificacaoAtualizacao(
        alvo="omnime",
        versao_atual="1.7.0",
        versao_disponivel="1.8.0",
        disponivel=True,
        pode_auto_atualizar=True,
        url_download=url_zip,
        nome_asset="Omnime-v1.8.0-win64.zip",
        sha256_esperado=hashlib.sha256(bytes_zipslip).hexdigest(),
    )
    with pytest.raises(ErroDownloadPermanente, match="ZipSlip"):
        aplicador_zs.preparar_atualizacao(res_zs, str(app_dir))

    aplicador_ok = AplicadorAtualizacaoOmnime(
        baixador=BaixadorReleasesGithub(sessao=_SessaoFake({url_zip: _RespostaFake(200, content=pacote_bytes)}))
    )
    res_ok = ResultadoVerificacaoAtualizacao(
        alvo="omnime",
        versao_atual="1.7.0",
        versao_disponivel="1.8.0",
        disponivel=True,
        pode_auto_atualizar=True,
        url_download=url_zip,
        nome_asset="Omnime-v1.8.0-win64.zip",
        sha256_esperado=sha_ok,
    )
    plano = aplicador_ok.preparar_atualizacao(res_ok, str(app_dir))
    try:
        assert Path(plano.diretorio_extraido, "Omnime.exe").is_file()
        assert Path(plano.diretorio_extraido, "_internal").is_dir()

        caminho_cmd = aplicador_ok.gerar_script_substituicao(plano, pid_atual=99999)
        conteudo_cmd = Path(caminho_cmd).read_text(encoding="utf-8")
        assert "Omnime.exe" in conteudo_cmd
        assert "_internal" in conteudo_cmd
        assert ":rollback" in conteudo_cmd
        assert "omnime.db" not in conteudo_cmd
        assert ".env\r\n" not in conteudo_cmd
    finally:
        shutil.rmtree(plano.diretorio_staging, ignore_errors=True)


def test_verificador_tradutor_bin_via_manifesto_e_hash_local(tmp_path: Path, monkeypatch) -> None:
    detector = DetectorFerramentas(str(tmp_path))
    pasta_tdl = Path(detector.pasta_portatil(detector.PASTA_TRADUTOR))
    pasta_tdl.mkdir(parents=True)
    exe = pasta_tdl / "TradutorLegendas.exe"
    exe.write_bytes(b"TDL-V2.9.0")
    monkeypatch.setattr(DetectorFerramentas, "_buscar_no_sistema", lambda *a: "")

    gravar_manifesto_tradutor(str(pasta_tdl), "v2.9.0", "TradutorLegendas.exe", "a" * 64)
    assert ler_manifesto_tradutor(str(pasta_tdl))["tag"] == "2.9.0"

    url_api_tdl = "https://api.github.com/repos/CaioRosa96/TradutorDeLegendas/releases/latest"
    url_exe = "https://github.com/CaioRosa96/TradutorDeLegendas/releases/download/v2.9.3/TradutorLegendas.exe"
    sha_novo = hashlib.sha256(b"TDL-V2.9.3").hexdigest()
    sessao = _SessaoFake({
        url_api_tdl: _RespostaFake(
            200,
            json_data={
                "tag_name": "v2.9.3",
                "html_url": "https://github.com/CaioRosa96/TradutorDeLegendas/releases/tag/v2.9.3",
                "assets": [
                    {
                        "name": "TradutorLegendas.exe",
                        "browser_download_url": url_exe,
                        "digest": f"sha256:{sha_novo}",
                    }
                ],
            },
        )
    })
    ver = VerificadorAtualizacaoGithub(
        baixador=BaixadorReleasesGithub(sessao=sessao), url_api_tradutor=url_api_tdl
    )
    res = ver.verificar_tradutor(detector)
    assert res.disponivel is True
    assert res.pode_auto_atualizar is True
    assert res.versao_atual == "2.9.0"
    assert res.versao_disponivel == "2.9.3"


def test_servico_atualizacao_executando_compilado_switch(tmp_path: Path, monkeypatch) -> None:
    servico = ServicoAtualizacao(DetectorFerramentas(str(tmp_path)), diretorio_app=str(tmp_path))
    monkeypatch.delattr("sys.frozen", raising=False)
    assert servico.executando_compilado() is False
    monkeypatch.setattr("sys.frozen", True, raising=False)
    assert servico.executando_compilado() is True


def test_aplicador_achatar_pasta_e_permissao_escrita(tmp_path: Path, monkeypatch) -> None:
    pasta_plana = tmp_path / "plana"
    pasta_plana.mkdir()
    (pasta_plana / "Omnime.exe").write_bytes(b"MZ")
    assert _achatar_pasta_unica_extracao(str(pasta_plana)) == str(pasta_plana)

    pasta_sub_vazia = tmp_path / "sub_sem_exe"
    (pasta_sub_vazia / "qualquer").mkdir(parents=True)
    assert _achatar_pasta_unica_extracao(str(pasta_sub_vazia)) == str(pasta_sub_vazia)

    pasta_duas = tmp_path / "duas_subs"
    (pasta_duas / "a").mkdir(parents=True)
    (pasta_duas / "b").mkdir(parents=True)
    assert _achatar_pasta_unica_extracao(str(pasta_duas)) == str(pasta_duas)

    assert AplicadorAtualizacaoOmnime.verificar_permissao_escrita("") is False
    assert AplicadorAtualizacaoOmnime.verificar_permissao_escrita(str(tmp_path / "inexistente")) is False

    def _falhar_open(*args, **kwargs):
        raise PermissionError("acesso negado")

    monkeypatch.setattr("builtins.open", _falhar_open)
    assert AplicadorAtualizacaoOmnime.verificar_permissao_escrita(str(tmp_path)) is False


def test_aplicador_validacoes_erros_progresso_e_disparo_script(tmp_path: Path, monkeypatch) -> None:
    app_dir = tmp_path / "OmnimeApp"
    app_dir.mkdir()
    url_zip = "https://github.com/CaioRosa96/Omnime/releases/download/v1.8.0/Omnime-v1.8.0-win64.zip"

    aplicador_vazio = AplicadorAtualizacaoOmnime(
        baixador=BaixadorReleasesGithub(sessao=_SessaoFake({}))
    )
    with pytest.raises(ErroDownloadPermanente, match="Nenhuma atualizacao valida"):
        aplicador_vazio.preparar_atualizacao(
            ResultadoVerificacaoAtualizacao(alvo="omnime", versao_atual="1.7.0", disponivel=False),
            str(app_dir),
        )

    with pytest.raises(ErroDownloadPermanente, match="Permissao de escrita"):
        aplicador_vazio.preparar_atualizacao(
            ResultadoVerificacaoAtualizacao(
                alvo="omnime",
                versao_atual="1.7.0",
                versao_disponivel="1.8.0",
                disponivel=True,
                pode_auto_atualizar=True,
                url_download=url_zip,
                nome_asset="Omnime-v1.8.0-win64.zip",
                sha256_esperado="a" * 64,
            ),
            str(tmp_path / "dir_inexistente"),
        )

    bytes_sem_internal = _criar_zip_onedir(tmp_path / "sem_internal.zip", com_internal=False)
    aplicador_sem_int = AplicadorAtualizacaoOmnime(
        baixador=BaixadorReleasesGithub(
            sessao=_SessaoFake({url_zip: _RespostaFake(200, content=bytes_sem_internal)})
        )
    )
    with pytest.raises(ErroDownloadPermanente, match="_internal"):
        aplicador_sem_int.preparar_atualizacao(
            ResultadoVerificacaoAtualizacao(
                alvo="omnime",
                versao_atual="1.7.0",
                versao_disponivel="1.8.0",
                disponivel=True,
                pode_auto_atualizar=True,
                url_download=url_zip,
                nome_asset="Omnime-v1.8.0-win64.zip",
                sha256_esperado=hashlib.sha256(bytes_sem_internal).hexdigest(),
            ),
            str(app_dir),
        )

    bytes_ok = _criar_zip_onedir(tmp_path / "com_progresso.zip", com_internal=True)
    progs: list[tuple[float, str]] = []
    aplicador_ok = AplicadorAtualizacaoOmnime(
        baixador=BaixadorReleasesGithub(
            sessao=_SessaoFake({url_zip: _RespostaFake(200, content=bytes_ok)})
        )
    )
    plano = aplicador_ok.preparar_atualizacao(
        ResultadoVerificacaoAtualizacao(
            alvo="omnime",
            versao_atual="1.7.0",
            versao_disponivel="1.8.0",
            disponivel=True,
            pode_auto_atualizar=True,
            url_download=url_zip,
            nome_asset="Omnime-v1.8.0-win64.zip",
            sha256_esperado=hashlib.sha256(bytes_ok).hexdigest(),
        ),
        str(app_dir),
        ao_progredir=lambda f, m: progs.append((f, m)),
    )
    try:
        assert any(0.0 < f <= 0.75 for f, _ in progs)
        assert any(f == 0.82 for f, _ in progs)
        assert any(f == 0.9 for f, _ in progs)
        assert progs[-1][0] == 1.0

        chamadas_popen: list[tuple[Any, dict[str, Any]]] = []

        def _fake_popen(cmd, **kwargs):
            chamadas_popen.append((cmd, kwargs))
            return MagicMock()

        monkeypatch.setattr(subprocess, "Popen", _fake_popen)
        script_path = aplicador_ok.gerar_script_substituicao(plano, pid_atual=1234)
        assert AplicadorAtualizacaoOmnime.disparar_script_substituicao(script_path) is True
        assert chamadas_popen[0][0] == ["cmd.exe", "/c", script_path]
        assert chamadas_popen[0][1]["close_fds"] is True
        if os.name == "nt":
            esperado = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
            assert chamadas_popen[0][1]["creationflags"] == esperado

        monkeypatch.setattr(os, "name", "posix")
        assert AplicadorAtualizacaoOmnime.disparar_script_substituicao(script_path) is True
        assert chamadas_popen[1][1]["creationflags"] == 0
    finally:
        shutil.rmtree(plano.diretorio_staging, ignore_errors=True)


def test_servico_atualizacao_delegacoes_e_resolucao_diretorio(tmp_path: Path, monkeypatch) -> None:
    detector = DetectorFerramentas(str(tmp_path))
    verificador = MagicMock()
    aplicador = MagicMock()
    instalador = MagicMock()

    verificador.verificar_omnime.return_value = ResultadoVerificacaoAtualizacao(
        alvo="omnime", versao_atual="1.7.0", versao_disponivel="1.8.0", disponivel=True
    )
    verificador.verificar_tradutor.return_value = ResultadoVerificacaoAtualizacao(
        alvo="tradutor", versao_atual="2.9.0", versao_disponivel="2.9.3", disponivel=True
    )
    aplicador.verificar_permissao_escrita.return_value = True
    plano_fake = MagicMock()
    aplicador.preparar_atualizacao.return_value = plano_fake
    aplicador.gerar_script_substituicao.return_value = str(tmp_path / "update.cmd")
    aplicador.disparar_script_substituicao.return_value = True
    instalador.baixar_tradutor.return_value = str(tmp_path / "TradutorLegendas.exe")

    servico_explicito = ServicoAtualizacao(
        detector=detector,
        verificador=verificador,
        aplicador=aplicador,
        instalador=instalador,
        diretorio_app=str(tmp_path / "app_fixo"),
    )
    assert servico_explicito._resolver_diretorio_app() == str(tmp_path / "app_fixo")

    servico_auto = ServicoAtualizacao(
        detector=detector,
        verificador=verificador,
        aplicador=aplicador,
        instalador=instalador,
        diretorio_app=None,
    )
    monkeypatch.delattr("sys.frozen", raising=False)
    dir_source = servico_auto._resolver_diretorio_app()
    assert os.path.isdir(dir_source)
    res_src = servico_auto.verificar_atualizacao_omnime("1.7.0")
    assert res_src.disponivel is True
    verificador.verificar_omnime.assert_called_with(
        "1.7.0", executando_compilado=False, pode_escrever_app=False
    )

    monkeypatch.setattr("sys.frozen", True, raising=False)
    exe_fake = str(tmp_path / "dist_app" / "Omnime.exe")
    monkeypatch.setattr(sys, "executable", exe_fake)
    assert servico_auto._resolver_diretorio_app() == str(tmp_path / "dist_app")
    servico_auto.verificar_atualizacao_omnime("1.7.0")
    verificador.verificar_omnime.assert_called_with(
        "1.7.0", executando_compilado=True, pode_escrever_app=True
    )

    assert servico_auto.verificar_atualizacao_tradutor().alvo == "tradutor"
    assert servico_auto.preparar_atualizacao_omnime(res_src) is plano_fake
    assert servico_auto.aplicar_atualizacao_omnime(plano_fake) is True
    assert servico_auto.atualizar_tradutor() == str(tmp_path / "TradutorLegendas.exe")
