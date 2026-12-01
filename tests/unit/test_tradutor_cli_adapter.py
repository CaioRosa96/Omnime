"""Testes unitarios para o adaptador CLI do TradutorLegendas26 no Omnime."""
from __future__ import annotations

import json
import subprocess
import sys
from unittest.mock import MagicMock, patch

import pytest

from omnime.adapters.tradutor_cli_adapter import TradutorLegendasCliAdapter
from omnime.domain.enums import CodigoSaidaCli
from omnime.domain.models import PostProcessRequest
from omnime.ports.post_processor_port import PostProcessorPort


def test_adapter_satisfaz_contrato_post_processor_port():
    adapter = TradutorLegendasCliAdapter(executable_path="dummy.exe")
    assert isinstance(adapter, PostProcessorPort)


def test_montagem_de_comando_completo():
    adapter = TradutorLegendasCliAdapter(
        executable_path=r"D:\path\TradutorLegendas26.py",
        python_venv_path=r"D:\path\venv\Scripts\python.exe",
    )
    req = PostProcessRequest(
        input_mkv_path=r"D:\Torrents\anime_05.mkv",
        output_dir=r"E:\Biblioteca\Anime",
        canonical_anime_title="Tensei Shitara Ken Deshita",
        anilist_id=139587,
        target_lang="pt-br",
        enable_whisper=True,
        skip_if_target_exists=True,
        overwrite=True,
    )
    cmd = adapter._montar_comando(req)

    assert cmd[0] == r"D:\path\venv\Scripts\python.exe"
    assert cmd[1] == r"D:\path\TradutorLegendas26.py"
    assert "--headless" in cmd
    assert "--input" in cmd and r"D:\Torrents\anime_05.mkv" in cmd
    assert "--output-dir" in cmd and r"E:\Biblioteca\Anime" in cmd
    assert "--dest" in cmd
    assert cmd[cmd.index("--dest") + 1] == "pt"
    assert "--anime-title" in cmd and "Tensei Shitara Ken Deshita" in cmd
    assert "--anilist-id" in cmd and "139587" in cmd
    assert "--skip-if-target-exists" in cmd
    assert "--overwrite" in cmd
    assert "--enable-whisper" in cmd
    assert "--json-output" in cmd


@pytest.mark.parametrize(
    "entrada,esperado",
    [
        ("pt-br", "pt"),
        ("PT_BR", "pt"),
        ("por", "pt"),
        ("eng", "en"),
        ("spa", "es"),
        ("jpn", "ja"),
        ("", "pt"),
        ("fr", "fr"),
    ],
)
def test_normalizacao_idioma_destino(entrada: str, esperado: str):
    adapter = TradutorLegendasCliAdapter(executable_path="fake.exe")
    req = PostProcessRequest(
        input_mkv_path="input.mkv",
        output_dir="output",
        canonical_anime_title="Anime",
        target_lang=entrada,
    )
    cmd = adapter._montar_comando(req)
    assert cmd[cmd.index("--dest") + 1] == esperado


def test_processar_episodio_sucesso_exit_code_0():
    adapter = TradutorLegendasCliAdapter(executable_path="fake.exe")
    req = PostProcessRequest(
        input_mkv_path="input.mkv",
        output_dir="output",
        canonical_anime_title="Anime",
    )
    payload = {
        "status": "SUCESSO",
        "exit_code": 0,
        "input_path": "input.mkv",
        "output_video_path": "output/input_PT-BR.mkv",
        "output_subtitle_path": None,
        "source_lang_detected": "eng",
        "target_lang": "pt-br",
        "anime_title_used": "Anime",
        "glossary_terms_count": 10,
        "used_whisper_transcription": False,
        "elapsed_seconds": 12.5,
        "error_message": None,
    }
    fake_stdout = "Algum log previo...\n" + json.dumps(payload) + "\n"
    proc_mock = MagicMock(returncode=0, stdout=fake_stdout, stderr="")

    with patch("subprocess.run", return_value=proc_mock):
        result = adapter.processar_episodio(req)

    assert result.success is True
    assert result.exit_code == 0
    assert result.skipped_already_exists is False
    assert result.should_retry is False
    assert result.output_video_path == "output/input_PT-BR.mkv"
    assert result.error_message is None


def test_processar_episodio_ignorado_exit_code_2():
    adapter = TradutorLegendasCliAdapter(executable_path="fake.exe")
    req = PostProcessRequest(
        input_mkv_path="input.mkv",
        output_dir="output",
        canonical_anime_title="Anime",
    )
    payload = {
        "status": "IGNORADO_IDIOMA_EXISTENTE",
        "exit_code": 2,
        "input_path": "input.mkv",
        "output_video_path": "input.mkv",
        "error_message": None,
    }
    proc_mock = MagicMock(returncode=2, stdout=json.dumps(payload), stderr="")

    with patch("subprocess.run", return_value=proc_mock):
        result = adapter.processar_episodio(req)

    assert result.success is True
    assert result.exit_code == 2
    assert result.skipped_already_exists is True
    assert result.should_retry is False
    assert result.output_video_path == "input.mkv"


def test_processar_episodio_retry_exit_code_3_disjuntor():
    adapter = TradutorLegendasCliAdapter(executable_path="fake.exe")
    req = PostProcessRequest(
        input_mkv_path="input.mkv",
        output_dir="output",
        canonical_anime_title="Anime",
    )
    payload = {
        "status": "ERRO_REDE_OU_DISJUNTOR",
        "exit_code": 3,
        "error_message": "Circuit Breaker aberto: 5 falhas consecutivas.",
    }
    proc_mock = MagicMock(returncode=3, stdout=json.dumps(payload), stderr="")

    with patch("subprocess.run", return_value=proc_mock):
        result = adapter.processar_episodio(req)

    assert result.success is False
    assert result.exit_code == 3
    assert result.should_retry is True
    assert "Circuit Breaker" in result.error_message


def test_processar_episodio_sem_legenda_exit_code_4():
    adapter = TradutorLegendasCliAdapter(executable_path="fake.exe")
    req = PostProcessRequest(
        input_mkv_path="input.mkv",
        output_dir="output",
        canonical_anime_title="Anime",
    )
    payload = {
        "status": "SEM_LEGENDA_DISPONIVEL",
        "exit_code": 4,
        "error_message": "Sem legendas embutidas.",
    }
    proc_mock = MagicMock(returncode=4, stdout=json.dumps(payload), stderr="")

    with patch("subprocess.run", return_value=proc_mock):
        result = adapter.processar_episodio(req)

    assert result.success is False
    assert result.exit_code == 4
    assert result.should_retry is False


def test_processar_episodio_dependencia_ausente_exit_code_5():
    adapter = TradutorLegendasCliAdapter(executable_path="fake.exe")
    req = PostProcessRequest(
        input_mkv_path="input.mkv",
        output_dir="output",
        canonical_anime_title="Anime",
    )
    payload = {
        "status": "DEPENDENCIA_AUSENTE",
        "exit_code": 5,
        "error_message": "MKVToolNix nao encontrado.",
    }
    proc_mock = MagicMock(returncode=5, stdout=json.dumps(payload), stderr="")

    with patch("subprocess.run", return_value=proc_mock):
        result = adapter.processar_episodio(req)

    assert result.success is False
    assert result.exit_code == 5
    assert result.should_retry is False


def test_processar_episodio_erro_sistema_oserror():
    adapter = TradutorLegendasCliAdapter(executable_path="inexistente.exe")
    req = PostProcessRequest(
        input_mkv_path="input.mkv",
        output_dir="output",
        canonical_anime_title="Anime",
    )
    with patch("subprocess.run", side_effect=OSError("Executavel nao encontrado")):
        result = adapter.processar_episodio(req)

    assert result.success is False
    assert result.exit_code == CodigoSaidaCli.ERRO_FATAL_ARQUIVO
    assert "Falha ao executar processo" in result.error_message


def test_esta_disponivel_binario_e_script(tmp_path):
    exe_fake = tmp_path / "TradutorLegendas.exe"
    exe_fake.write_bytes(b"MZ fake exe")

    adapter_exe = TradutorLegendasCliAdapter(str(exe_fake))
    assert adapter_exe.esta_disponivel() is True

    # Mesmo passando python_venv_path inexistente, se executable_path for .exe, deve ser ignorado
    adapter_exe_com_venv = TradutorLegendasCliAdapter(
        str(exe_fake), python_venv_path=str(tmp_path / "python_inexistente.exe")
    )
    assert adapter_exe_com_venv.esta_disponivel() is True
    req = PostProcessRequest(input_mkv_path="in.mkv", output_dir="out", canonical_anime_title="Anime")
    cmd = adapter_exe_com_venv._montar_comando(req)
    assert cmd[0] == str(exe_fake)

    adapter_invalido = TradutorLegendasCliAdapter(str(tmp_path / "nao_existe.exe"))
    assert adapter_invalido.esta_disponivel() is False


def test_processar_episodio_rejeita_exit_0_sem_json_headless():
    """Exit code 0 sem JSON headless indica GUI antiga fechada ou execucao invalida."""
    adapter = TradutorLegendasCliAdapter(executable_path="gui_antiga.exe")
    req = PostProcessRequest(
        input_mkv_path="input.mkv",
        output_dir="output",
        canonical_anime_title="Anime",
    )
    proc_mock = MagicMock(returncode=0, stdout="", stderr="")

    with patch("subprocess.run", return_value=proc_mock):
        result = adapter.processar_episodio(req)

    assert result.success is False
    assert result.output_video_path is None
    assert result.error_message and "headless" in result.error_message.lower()


def test_processar_episodio_timeout_expired():
    """Timeout de 900s deve ser tratado com elegancia gerando erro transitorio com retry."""
    adapter = TradutorLegendasCliAdapter(executable_path="fake.exe")
    req = PostProcessRequest(
        input_mkv_path="input.mkv",
        output_dir="output",
        canonical_anime_title="Anime",
    )
    with patch("subprocess.run", side_effect=subprocess.TimeoutExpired(cmd=["fake.exe"], timeout=900)):
        result = adapter.processar_episodio(req)

    assert result.success is False
    assert result.exit_code == CodigoSaidaCli.ERRO_REDE_OU_DISJUNTOR
    assert result.should_retry is True
    assert "Timeout de 900s excedido" in result.error_message


def test_processar_episodio_injeta_env_utf8_preservando_ambiente(monkeypatch):
    """Garante que o adaptador injeta PYTHONUTF8 e PYTHONIOENCODING sem descartar o ambiente atual."""
    monkeypatch.delenv("PYTHONUTF8", raising=False)
    monkeypatch.delenv("PYTHONIOENCODING", raising=False)
    monkeypatch.setenv("OMNIME_TEST_SENTINEL", "ok")

    adapter = TradutorLegendasCliAdapter(executable_path="fake.exe")
    req = PostProcessRequest(
        input_mkv_path="input.mkv",
        output_dir="output",
        canonical_anime_title="Anime",
    )
    proc_mock = MagicMock(
        returncode=0,
        stdout=json.dumps({"status": "SUCESSO", "output_video_path": "out.mkv"}),
        stderr="",
    )

    with patch("subprocess.run", return_value=proc_mock) as mock_run:
        result = adapter.processar_episodio(req)

    assert result.success is True
    kwargs = mock_run.call_args.kwargs
    env_enviado = kwargs.get("env")
    assert isinstance(env_enviado, dict)
    assert env_enviado.get("PYTHONUTF8") == "1"
    assert env_enviado.get("PYTHONIOENCODING") == "utf-8"
    assert env_enviado.get("OMNIME_TEST_SENTINEL") == "ok"


def test_processar_episodio_titulo_unicode_fora_cp1252_sem_erro_charmap(tmp_path, monkeypatch):
    """Reproduz falha de UnicodeEncodeError (cp1252) com simbolo fora do charmap no caminho e titulo."""
    monkeypatch.delenv("PYTHONUTF8", raising=False)
    monkeypatch.delenv("PYTHONIOENCODING", raising=False)

    script = tmp_path / "fake_tradutor.py"
    script.write_text(
        "\n".join(
            [
                "import argparse, json, os, sys",
                "parser = argparse.ArgumentParser()",
                "parser.add_argument('--headless', action='store_true')",
                "parser.add_argument('--input', required=True)",
                "parser.add_argument('--output-dir', required=True)",
                "parser.add_argument('--dest', default='pt')",
                "parser.add_argument('--anime-title', default=None)",
                "parser.add_argument('--json-output', action='store_true')",
                "parser.add_argument('--skip-if-target-exists', action='store_true')",
                "parser.add_argument('--overwrite', action='store_true')",
                "parser.add_argument('--anilist-id', type=int, default=None)",
                "parser.add_argument('--enable-whisper', action='store_true')",
                "args = parser.parse_args()",
                "sys.stderr.write('Extração de Mídia\\n')",
                "sys.stderr.flush()",
                "payload = {",
                "    'status': 'SUCESSO',",
                "    'exit_code': 0,",
                "    'input_path': args.input,",
                "    'output_video_path': os.path.join(args.output_dir, 'ep09_PT.mkv'),",
                "    'anime_title_used': args.anime_title,",
                "    'error_message': None,",
                "}",
                "sys.stdout.write(json.dumps(payload, ensure_ascii=False) + '\\n')",
                "sys.stdout.flush()",
            ]
        ),
        encoding="utf-8",
    )

    output_dir = tmp_path / "Magical\u2605Explorer"
    output_dir.mkdir(parents=True, exist_ok=True)
    adapter = TradutorLegendasCliAdapter(
        executable_path=str(script),
        python_venv_path=sys.executable,
    )
    req = PostProcessRequest(
        input_mkv_path=str(tmp_path / "ep09.mkv"),
        output_dir=str(output_dir),
        canonical_anime_title="Magical\u2605Explorer: Eroge no Yuujin Chara",
    )

    result = adapter.processar_episodio(req)

    assert result.success is True
    assert result.exit_code == 0
    assert result.error_message is None
    assert result.output_video_path is not None
    assert "Magical\u2605Explorer" in result.output_video_path


def test_processar_episodio_stderr_utf8_sem_mojibake(tmp_path, monkeypatch):
    """Garante que mensagens acentuadas no stderr chegam em UTF-8 sem caractere de substituicao."""
    monkeypatch.delenv("PYTHONUTF8", raising=False)
    monkeypatch.delenv("PYTHONIOENCODING", raising=False)

    script = tmp_path / "fake_tradutor_erro.py"
    script.write_text(
        "\n".join(
            [
                "import sys",
                "sys.stderr.write('Falha na extração de mídia e multiplexação\\n')",
                "sys.stderr.flush()",
                "sys.exit(1)",
            ]
        ),
        encoding="utf-8",
    )

    adapter = TradutorLegendasCliAdapter(
        executable_path=str(script),
        python_venv_path=sys.executable,
    )
    req = PostProcessRequest(
        input_mkv_path=str(tmp_path / "ep09.mkv"),
        output_dir=str(tmp_path),
        canonical_anime_title="Anime Teste",
    )

    result = adapter.processar_episodio(req)

    assert result.success is False
    assert result.exit_code == 1
    assert result.error_message is not None
    assert "extração de mídia e multiplexação" in result.error_message
    assert "\ufffd" not in result.error_message
