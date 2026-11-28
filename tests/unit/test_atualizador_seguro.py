"""Testes unitarios do verificador e auto-atualizador seguro SHA-256 (Omnime e TDL)."""
from __future__ import annotations

import hashlib
import zipfile
from pathlib import Path
from typing import Any

import pytest
import requests

from omnime.detector_ferramentas import DetectorFerramentas
from omnime.infra.aplicador_atualizacao import AplicadorAtualizacaoOmnime, ServicoAtualizacao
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
    assert Path(plano.diretorio_extraido, "Omnime.exe").is_file()
    assert Path(plano.diretorio_extraido, "_internal").is_dir()

    caminho_cmd = aplicador_ok.gerar_script_substituicao(plano, pid_atual=99999)
    conteudo_cmd = Path(caminho_cmd).read_text(encoding="utf-8")
    assert "Omnime.exe" in conteudo_cmd
    assert "_internal" in conteudo_cmd
    assert ":rollback" in conteudo_cmd
    assert "omnime.db" not in conteudo_cmd
    assert ".env\r\n" not in conteudo_cmd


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
