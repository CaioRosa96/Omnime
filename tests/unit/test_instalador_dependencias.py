"""Testes do download sob demanda, instalacao via winget e controlador de ferramentas externas."""
from __future__ import annotations

import subprocess
import zipfile
from pathlib import Path
from typing import Any

import pytest

from omnime.controlador_ferramentas import ControladorFerramentas
from omnime.detector_ferramentas import DetectorFerramentas, ResultadoDeteccao
from omnime.infra.baixador_releases import BaixadorReleasesGithub, ErroDownloadPermanente
from omnime.infra.instalador_dependencias import InstaladorDependencias


class RespostaFalsa:
    def __init__(self, status: int, dados: Any = None, conteudo: bytes = b"") -> None:
        self.status_code = status
        self._dados = dados
        self._conteudo = conteudo
        self.headers = {"content-length": str(len(conteudo))}

    def json(self) -> Any:
        return self._dados

    def iter_content(self, chunk_size: int):
        yield self._conteudo

    def __enter__(self) -> "RespostaFalsa":
        return self

    def __exit__(self, *args: Any) -> None:
        return None


class SessaoFalsa:
    def __init__(self, respostas: list[RespostaFalsa]) -> None:
        self.respostas = respostas
        self.chamadas = 0

    def get(self, url: str, **kwargs: Any) -> RespostaFalsa:
        self.chamadas += 1
        return self.respostas.pop(0)


class BaixadorFalso:
    """Simula o GitHub entregando um asset local previamente montado."""

    def __init__(self, nome_asset: str, origem: Path) -> None:
        self.nome_asset = nome_asset
        self.origem = origem

    def resolver_asset(self, url_api: str, filtros) -> tuple[str, str]:
        assert any(f(self.nome_asset) for f in filtros)
        return self.nome_asset, "https://exemplo/asset"

    def baixar(self, url: str, destino: str, ao_progredir=None, cancelado=None) -> str:
        Path(destino).write_bytes(self.origem.read_bytes())
        return destino


def _sem_sistema(monkeypatch) -> None:
    monkeypatch.setattr(DetectorFerramentas, "_buscar_no_sistema", lambda self, *a: "")


def test_baixador_resolve_asset_pela_ordem_de_prioridade() -> None:
    assets = [{"name": "TradutorLegendas_Classico.exe", "browser_download_url": "u1"},
              {"name": "TradutorLegendas.exe", "browser_download_url": "u2"}]
    baixador = BaixadorReleasesGithub(sessao=SessaoFalsa([RespostaFalsa(200, {"assets": assets})]))
    nome, url = baixador.resolver_asset("api", [lambda n: n.lower() == "tradutorlegendas.exe"])
    assert (nome, url) == ("TradutorLegendas.exe", "u2")


def test_baixador_nao_repete_erro_permanente_4xx() -> None:
    sessao = SessaoFalsa([RespostaFalsa(404), RespostaFalsa(404)])
    with pytest.raises(ErroDownloadPermanente):
        BaixadorReleasesGithub(sessao=sessao).resolver_asset("api", [lambda n: True])
    assert sessao.chamadas == 1


def test_baixador_grava_de_forma_atomica(tmp_path: Path) -> None:
    sessao = SessaoFalsa([RespostaFalsa(200, conteudo=b"MZ-binario")])
    destino = tmp_path / "app.exe"
    progresso: list[float] = []
    BaixadorReleasesGithub(sessao=sessao).baixar("url", str(destino), lambda f, m: progresso.append(f))
    assert destino.read_bytes() == b"MZ-binario"
    assert not (tmp_path / "app.exe.part").exists()
    assert progresso and progresso[-1] == 1.0


def test_extracao_bloqueia_zip_slip(tmp_path: Path) -> None:
    pacote = tmp_path / "malicioso.zip"
    with zipfile.ZipFile(pacote, "w") as zf:
        zf.writestr("../fora.txt", "x")
    with pytest.raises(ErroDownloadPermanente):
        BaixadorReleasesGithub.extrair_zip_seguro(str(pacote), str(tmp_path / "destino"))
    assert not (tmp_path / "fora.txt").exists()


def test_instalador_baixa_tradutor_exe_para_bin(tmp_path: Path, monkeypatch) -> None:
    _sem_sistema(monkeypatch)
    origem = tmp_path / "origem.exe"
    origem.write_bytes(b"MZ-TDL")
    detector = DetectorFerramentas(str(tmp_path / "app"))
    instalador = InstaladorDependencias(detector, BaixadorFalso("TradutorLegendas.exe", origem))
    caminho = instalador.baixar_tradutor()
    assert caminho == str(tmp_path / "app" / "bin" / "TradutorLegendas" / "TradutorLegendas.exe")
    assert detector.detectar_tradutor().caminho == caminho


def test_instalador_baixa_tradutor_zip_achata_pasta_mesmo_com_arquivos_preexistentes(
    tmp_path: Path, monkeypatch
) -> None:
    _sem_sistema(monkeypatch)
    pacote = tmp_path / "TradutorLegendas.zip"
    with zipfile.ZipFile(pacote, "w") as zf:
        zf.writestr("TradutorLegendas/TradutorLegendas.exe", "MZ-NOVO")
        zf.writestr("TradutorLegendas/README.txt", "doc")

    detector = DetectorFerramentas(str(tmp_path / "app"))
    pasta_tdl = tmp_path / "app" / "bin" / "TradutorLegendas"
    pasta_tdl.mkdir(parents=True)
    (pasta_tdl / "TradutorLegendas.exe").write_bytes(b"MZ-ANTIGO")
    (pasta_tdl / "outro.dll").write_bytes(b"DLL")

    caminho = InstaladorDependencias(detector, BaixadorFalso(pacote.name, pacote)).baixar_tradutor()
    assert caminho == str(pasta_tdl / "TradutorLegendas.exe")
    assert (pasta_tdl / "TradutorLegendas.exe").read_bytes() == b"MZ-NOVO"
    assert (pasta_tdl / "README.txt").is_file()


def test_instalador_mpchc_portatil_achata_pasta_e_preserva_ini(tmp_path: Path, monkeypatch) -> None:
    _sem_sistema(monkeypatch)
    pacote = tmp_path / "MPC-HC.2.3.6.x64.zip"
    with zipfile.ZipFile(pacote, "w") as zf:
        zf.writestr("MPC-HC.2.3.6.x64/mpc-hc64.exe", "MZ")
        zf.writestr("MPC-HC.2.3.6.x64/COPYING.txt", "GPL")
    detector = DetectorFerramentas(str(tmp_path / "app"))
    ini_usuario = tmp_path / "app" / "bin" / "mpc-hc" / "mpc-hc64.ini"
    ini_usuario.parent.mkdir(parents=True)
    ini_usuario.write_text("[Settings]\nLoop=1\n", encoding="utf-8")

    caminho = InstaladorDependencias(detector, BaixadorFalso(pacote.name, pacote)).baixar_mpchc_portatil()

    assert caminho == str(tmp_path / "app" / "bin" / "mpc-hc" / "mpc-hc64.exe")
    assert (tmp_path / "app" / "bin" / "mpc-hc" / "COPYING.txt").is_file()
    conteudo_ini = ini_usuario.read_text(encoding="utf-8")
    assert "[Settings]" in conteudo_ini
    assert "Loop=1" in conteudo_ini
    assert "EnableWebServer=1" in conteudo_ini
    assert "WebServerPort=13579" in conteudo_ini
    assert "WebServerLocalhostOnly=1" in conteudo_ini
    assert "RememberFilePos=1" in conteudo_ini


def test_instalador_winget_ausente_retorna_falso(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr("omnime.infra.instalador_dependencias.shutil.which", lambda nome: None)
    instalador = InstaladorDependencias(DetectorFerramentas(str(tmp_path)))
    assert instalador.instalar_via_winget(InstaladorDependencias.WINGET_ID_MPCHC) is False


def test_instalador_winget_isola_janela_de_console(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr("omnime.infra.instalador_dependencias.shutil.which", lambda nome: "winget.exe")
    capturado: dict[str, Any] = {}

    def executar_falso(cmd, **kwargs):
        capturado.update(cmd=cmd, **kwargs)
        return subprocess.CompletedProcess(cmd, 0)

    instalador = InstaladorDependencias(DetectorFerramentas(str(tmp_path)), executar=executar_falso)
    assert instalador.instalar_via_winget(InstaladorDependencias.WINGET_ID_MPCHC) is True
    assert "clsid2.mpc-hc" in capturado["cmd"]
    assert capturado["creationflags"] == (subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0)
    assert capturado["timeout"] == 180


def test_instalador_winget_timeout_retorna_falso(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr("omnime.infra.instalador_dependencias.shutil.which", lambda nome: "winget.exe")

    def executar_timeout(cmd, **kwargs):
        raise subprocess.TimeoutExpired(cmd=cmd, timeout=180)

    instalador = InstaladorDependencias(DetectorFerramentas(str(tmp_path)), executar=executar_timeout)
    assert instalador.instalar_via_winget(InstaladorDependencias.WINGET_ID_MPCHC) is False


def _controlador_sincrono(tmp_path: Path, instalador: Any = None) -> ControladorFerramentas:
    detector = DetectorFerramentas(str(tmp_path))
    return ControladorFerramentas(
        executar_tarefa=lambda fn, contexto: fn(),
        detector=detector,
        instalador=instalador or InstaladorDependencias(detector),
        log=lambda msg: None,
    )


def test_controlador_ferramentas_detecta_mpchc_portatil(tmp_path: Path, monkeypatch) -> None:
    _sem_sistema(monkeypatch)
    exe = tmp_path / "bin" / "mpc-hc" / "mpc-hc64.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"MZ")
    resultados = []
    _controlador_sincrono(tmp_path).detectar(ControladorFerramentas.TIPO_MPCHC, resultados.append)
    assert resultados[0].sucesso is True
    assert resultados[0].caminho == str(exe)


def test_controlador_ferramentas_reporta_falha_de_download(tmp_path: Path) -> None:
    class InstaladorQuebrado:
        def baixar_tradutor(self, ao_progredir=None, cancelado=None) -> str:
            raise ErroDownloadPermanente("HTTP 404")

    resultados = []
    ctrl = _controlador_sincrono(tmp_path, InstaladorQuebrado())
    ctrl.obter(ControladorFerramentas.TIPO_TRADUTOR, ControladorFerramentas.MODO_PORTATIL,
               lambda f, m: None, resultados.append)
    assert resultados[0].sucesso is False
    assert "HTTP 404" in resultados[0].mensagem


def test_resultado_deteccao_ausente_nao_encontrado() -> None:
    assert ResultadoDeteccao("", "ausente").encontrado is False


def test_controlador_ferramentas_obter_rejeita_binario_inexistente(tmp_path: Path) -> None:
    class InstaladorVazio:
        def baixar_tradutor(self, ao_progredir=None, cancelado=None) -> str:
            return ""

    resultados = []
    ctrl = _controlador_sincrono(tmp_path, InstaladorVazio())
    ctrl.obter(
        ControladorFerramentas.TIPO_TRADUTOR,
        ControladorFerramentas.MODO_PORTATIL,
        lambda f, m: None,
        resultados.append,
    )
    assert resultados[0].sucesso is False
    assert resultados[0].caminho == ""
