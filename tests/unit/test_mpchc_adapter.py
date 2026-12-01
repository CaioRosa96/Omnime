"""Testes unitarios isolados do MpcHcAdapter (PlayerPort)."""
from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import requests

from omnime.adapters.mpchc_adapter import MpcHcAdapter, extrair_variaveis_html_mpchc
from omnime.ports.player_port import PlayerPort

_HTML_VARIABLES_EXEMPLO = """
<html><body>
<p id="filepath">E:\\Biblioteca\\Animes\\TenKen\\Ep05_PT-BR.mkv</p>
<p id="state">2</p>
<p id="position">702000</p>
<p id="duration">1420000</p>
</body></html>
"""


def test_mpchc_adapter_satisfaz_contrato_player_port(tmp_path: Path) -> None:
    exe = tmp_path / "mpc-hc64.exe"
    exe.write_bytes(b"MZ")
    adapter = MpcHcAdapter(exe_path=str(exe))
    assert isinstance(adapter, PlayerPort)
    assert adapter.esta_disponivel() is True


def test_extrair_variaveis_html_mpchc() -> None:
    vars_map = extrair_variaveis_html_mpchc(_HTML_VARIABLES_EXEMPLO)
    assert vars_map["filepath"].endswith("Ep05_PT-BR.mkv")
    assert vars_map["state"] == "2"
    assert vars_map["position"] == "702000"
    assert vars_map["duration"] == "1420000"
    assert extrair_variaveis_html_mpchc("") == {}


def test_reproduzir_monta_comando_play_e_start(tmp_path: Path) -> None:
    exe = tmp_path / "mpc-hc64.exe"
    exe.write_bytes(b"MZ")
    video = tmp_path / "ep05.mkv"
    video.write_bytes(b"video")

    adapter = MpcHcAdapter(exe_path=str(exe))
    proc_mock = MagicMock()
    proc_mock.poll.return_value = None

    with patch("omnime.adapters.mpchc_adapter.subprocess.Popen", return_value=proc_mock) as mock_popen:
        ok = adapter.reproduzir(str(video), start_ms=702000)

    assert ok is True
    assert mock_popen.call_args.args[0] == [str(exe), str(video.resolve()), "/play", "/start", "702000"]

    with patch("omnime.adapters.mpchc_adapter.subprocess.Popen", return_value=proc_mock) as mock_popen_zero:
        assert adapter.reproduzir(str(video), start_ms=0) is True

    assert mock_popen_zero.call_args.args[0] == [str(exe), str(video.resolve()), "/play"]
    assert adapter.reproduzir(str(tmp_path / "inexistente.mkv")) is False


def test_obter_status_reproducao_webui_e_fallback(tmp_path: Path) -> None:
    exe = tmp_path / "mpc-hc64.exe"
    exe.write_bytes(b"MZ")
    video = tmp_path / "ep05.mkv"
    video.write_bytes(b"video")

    adapter = MpcHcAdapter(exe_path=str(exe), web_port=13579)
    proc_mock = MagicMock()
    proc_mock.poll.return_value = None
    with patch("omnime.adapters.mpchc_adapter.subprocess.Popen", return_value=proc_mock):
        adapter.reproduzir(str(video))

    resp_ok = MagicMock(status_code=200, text=_HTML_VARIABLES_EXEMPLO)
    with patch("omnime.adapters.mpchc_adapter.requests.get", return_value=resp_ok):
        status = adapter.obter_status_reproducao()

    assert status.is_running is True
    assert status.position_ms == 702000
    assert status.duration_ms == 1420000
    assert status.state == 2
    assert status.filepath == "E:\\Biblioteca\\Animes\\TenKen\\Ep05_PT-BR.mkv"

    with (
        patch("omnime.adapters.mpchc_adapter.requests.get", side_effect=requests.ConnectionError("offline")),
        patch("omnime.adapters.mpchc_adapter._ler_posicao_registro_windows", return_value=515000),
    ):
        fallback = adapter.obter_status_reproducao()

    assert fallback.is_running is True
    assert fallback.position_ms == 515000
    assert fallback.filepath == str(video.resolve())

    # Fallback lendo mpc-hc64.ini portatil ao lado do executavel (unidades de 100ns -> ms)
    ini_path = tmp_path / "mpc-hc64.ini"
    ini_path.write_text(
        f"[Settings]\nFile Name 0={video.resolve()}\nFile Position 0=6120000000\n",
        encoding="utf-8",
    )
    with (
        patch("omnime.adapters.mpchc_adapter.requests.get", side_effect=requests.ConnectionError("offline")),
        patch("omnime.adapters.mpchc_adapter._ler_posicao_registro_windows", return_value=0),
    ):
        fallback_ini = adapter.obter_status_reproducao()

    assert fallback_ini.position_ms == 612000

    # Fallback com .ini gravado em UTF-16-LE sem BOM (evitando falso positivo de utf-8 com bytes nulos)
    ini_path.write_bytes(
        f"[Settings]\r\nFile Name 0={video.resolve()}\r\nFile Position 0=4500000000\r\n".encode("utf-16-le")
    )
    with (
        patch("omnime.adapters.mpchc_adapter.requests.get", side_effect=requests.ConnectionError("offline")),
        patch("omnime.adapters.mpchc_adapter._ler_posicao_registro_windows", return_value=0),
    ):
        fallback_utf16le = adapter.obter_status_reproducao()

    assert fallback_utf16le.position_ms == 450000
