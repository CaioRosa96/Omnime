"""Adaptador para invocacao do TradutorLegendas26 como processo CLI independente."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

from ..detector_ferramentas import DetectorFerramentas, resolver_python_venv
from ..domain.enums import CodigoSaidaCli
from ..domain.models import PostProcessRequest, PostProcessResult
from ..logger import app_logger
from ..ports.post_processor_port import PostProcessorPort


def _resolver_diretorio_execucao_adaptador() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return str(Path(__file__).resolve().parents[2])


class TradutorLegendasCliAdapter(PostProcessorPort):
    """Invoca o TradutorLegendas26 via CLI Headless com isolamento de processo no Windows."""

    def __init__(
        self,
        executable_path: str,
        python_venv_path: str | None = None,
        diretorio_base: str | None = None,
        mkvtoolnix_path: str | None = None,
    ) -> None:
        self._executable_path = executable_path
        eh_py = bool(executable_path and executable_path.strip().lower().endswith(".py"))
        if eh_py and not python_venv_path:
            python_venv_path = resolver_python_venv(executable_path)
        self._python_venv_path = python_venv_path if eh_py else None
        self._diretorio_base = (diretorio_base or "").strip() or _resolver_diretorio_execucao_adaptador()
        self._mkvtoolnix_path = (mkvtoolnix_path or "").strip() or None

    def _usa_python_venv(self) -> bool:
        return bool(
            self._python_venv_path
            and self._executable_path
            and self._executable_path.strip().lower().endswith(".py")
        )

    def esta_disponivel(self) -> bool:
        """Verifica se o binario compilado ou script com venv estao acessiveis."""
        if not self._executable_path:
            return False
        if self._executable_path.strip().lower().endswith(".py"):
            return bool(
                self._python_venv_path
                and os.path.isfile(str(self._python_venv_path))
                and os.path.isfile(self._executable_path)
            )
        return os.path.isfile(self._executable_path)

    def resolver_mkvmerge_path(self) -> str:
        """Localiza o binario mkvmerge.exe configurado ou detectado no sistema/pasta bin."""
        if self._mkvtoolnix_path and os.path.isfile(self._mkvtoolnix_path):
            return self._mkvtoolnix_path
        det = DetectorFerramentas(self._diretorio_base).detectar_mkvtoolnix()
        return det.caminho if det.encontrado else ""

    def mkvtoolnix_disponivel(self) -> bool:
        """Indica se o MKVToolNix (mkvmerge.exe) esta acessivel para o tradutor."""
        return bool(self.resolver_mkvmerge_path())

    def processar_episodio(self, req: PostProcessRequest) -> PostProcessResult:
        """Dispara a traducao e remuxing em processo efemero e retorna o resultado."""
        cmd = self._montar_comando(req)
        env = self._construir_env_utf8()
        creation_flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        inicio = time.monotonic()
        app_logger.info("[TRADUTOR] Disparando CLI headless: %s", cmd)

        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
                creationflags=creation_flags,
                check=False,
                timeout=900,
            )
        except subprocess.TimeoutExpired as e:
            app_logger.error("[TRADUTOR] Timeout de 900s excedido na execucao do tradutor: %s", e)
            return PostProcessResult(
                success=False,
                exit_code=CodigoSaidaCli.ERRO_REDE_OU_DISJUNTOR,
                skipped_already_exists=False,
                should_retry=True,
                output_video_path=None,
                error_message=f"Timeout de 900s excedido ao processar legendas: {e}",
            )
        except OSError as e:
            app_logger.error("[TRADUTOR] Falha de sistema ao executar tradutor: %s", e)
            return PostProcessResult(
                success=False,
                exit_code=CodigoSaidaCli.ERRO_FATAL_ARQUIVO,
                skipped_already_exists=False,
                should_retry=False,
                output_video_path=None,
                error_message=f"Falha ao executar processo do tradutor: {e}",
            )

        duracao = round(time.monotonic() - inicio, 2)
        payload = self._extrair_json_stdout(proc.stdout)
        output_video = payload.get("output_video_path") if payload else None
        stderr_limpo = (proc.stderr or "").strip()
        error_msg = payload.get("error_message") if payload else self._resumir_erro_stderr(stderr_limpo)
        status_cli = payload.get("status") if payload else "SEM_JSON"
        app_logger.info(
            "[TRADUTOR] CLI finalizou em %.2fs | exit_code=%s | status=%s | output=%s",
            duracao,
            proc.returncode,
            status_cli,
            output_video,
        )

        if proc.returncode == CodigoSaidaCli.SUCESSO:
            if not payload or not output_video:
                msg_invalido = (
                    "Tradutor finalizou com codigo 0 sem JSON headless valido ou arquivo de saida "
                    "(verifique se o executavel suporta --headless)."
                )
                app_logger.error("[TRADUTOR] %s | stderr=%s", msg_invalido, stderr_limpo[:400])
                return PostProcessResult(
                    success=False,
                    exit_code=CodigoSaidaCli.ERRO_FATAL_ARQUIVO,
                    skipped_already_exists=False,
                    should_retry=False,
                    output_video_path=None,
                    error_message=msg_invalido,
                )
            return PostProcessResult(
                success=True,
                exit_code=CodigoSaidaCli.SUCESSO,
                skipped_already_exists=False,
                should_retry=False,
                output_video_path=output_video,
                error_message=None,
            )

        if stderr_limpo and proc.returncode != CodigoSaidaCli.IGNORADO_IDIOMA_EXISTENTE:
            app_logger.warning("[TRADUTOR] stderr (%s): %s", proc.returncode, stderr_limpo[:500])

        if proc.returncode == CodigoSaidaCli.IGNORADO_IDIOMA_EXISTENTE:
            return PostProcessResult(
                success=True,
                exit_code=CodigoSaidaCli.IGNORADO_IDIOMA_EXISTENTE,
                skipped_already_exists=True,
                should_retry=False,
                output_video_path=output_video or req.input_mkv_path,
                error_message=None,
            )

        if proc.returncode == CodigoSaidaCli.ERRO_REDE_OU_DISJUNTOR:
            return PostProcessResult(
                success=False,
                exit_code=CodigoSaidaCli.ERRO_REDE_OU_DISJUNTOR,
                skipped_already_exists=False,
                should_retry=True,
                output_video_path=None,
                error_message=error_msg or "Disjuntor aberto ou falha temporaria de rede.",
            )

        if proc.returncode == CodigoSaidaCli.SEM_LEGENDA_DISPONIVEL:
            return PostProcessResult(
                success=False,
                exit_code=CodigoSaidaCli.SEM_LEGENDA_DISPONIVEL,
                skipped_already_exists=False,
                should_retry=False,
                output_video_path=None,
                error_message=error_msg or "Video sem legendas embutidas compativeis.",
            )

        if proc.returncode == CodigoSaidaCli.DEPENDENCIA_AUSENTE:
            return PostProcessResult(
                success=False,
                exit_code=CodigoSaidaCli.DEPENDENCIA_AUSENTE,
                skipped_already_exists=False,
                should_retry=False,
                output_video_path=None,
                error_message=error_msg or "Dependencias externas (MKVToolNix) ausentes.",
            )

        return PostProcessResult(
            success=False,
            exit_code=proc.returncode,
            skipped_already_exists=False,
            should_retry=False,
            output_video_path=None,
            error_message=error_msg or f"Falha no pos-processamento (exit code {proc.returncode}).",
        )

    @staticmethod
    def _resumir_erro_stderr(stderr_limpo: str, limite: int = 300) -> str | None:
        """Resume stderr bruto (ex. tracebacks Python) preservando mensagens curtas."""
        bruto = (stderr_limpo or "").strip()
        if not bruto:
            return None
        linhas = [
            linha.strip()
            for linha in bruto.splitlines()
            if linha.strip() and not set(linha.strip()).issubset({"^", "~", "-"})
        ]
        if len(linhas) > 1 or "Traceback (most recent call last):" in bruto:
            resumo = linhas[-1] if linhas else bruto
        else:
            resumo = " ".join(bruto.split())
        if len(resumo) > limite:
            return resumo[: max(1, limite - 3)].rstrip() + "..."
        return resumo

    def _construir_env_utf8(self) -> dict[str, str]:
        """Forca UTF-8 e garante o diretorio do mkvmerge no PATH do subprocesso."""
        env = os.environ.copy()
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        mkv_exe = self.resolver_mkvmerge_path()
        if mkv_exe:
            pasta_mkv = os.path.dirname(os.path.abspath(mkv_exe))
            path_atual = env.get("PATH", "")
            partes = [os.path.normcase(os.path.abspath(p)) for p in path_atual.split(os.pathsep) if p]
            if os.path.normcase(pasta_mkv) not in partes:
                env["PATH"] = f"{pasta_mkv}{os.pathsep}{path_atual}" if path_atual else pasta_mkv
        return env

    @staticmethod
    def _normalizar_idioma_destino(target_lang: str) -> str:
        """Converte codigos regionais ou ISO-639-2 para os codigos aceitos pelo googletrans."""
        limpo = (target_lang or "").strip().lower()
        if not limpo:
            return "pt"
        mapa = {
            "pt-br": "pt",
            "pt_br": "pt",
            "por": "pt",
            "eng": "en",
            "spa": "es",
            "jpn": "ja",
        }
        return mapa.get(limpo, limpo)

    def _montar_comando(self, req: PostProcessRequest) -> list[str]:
        if self._usa_python_venv():
            base_cmd = [str(self._python_venv_path), self._executable_path]
        else:
            base_cmd = [self._executable_path]

        cmd = base_cmd + [
            "--headless",
            "--input", req.input_mkv_path,
            "--output-dir", req.output_dir,
            "--dest", self._normalizar_idioma_destino(req.target_lang),
            "--anime-title", req.canonical_anime_title,
            "--json-output",
        ]
        if req.skip_if_target_exists:
            cmd.append("--skip-if-target-exists")
        if req.overwrite:
            cmd.append("--overwrite")
        if req.anilist_id is not None:
            cmd.extend(["--anilist-id", str(req.anilist_id)])
        if req.enable_whisper:
            cmd.append("--enable-whisper")
        return cmd

    @staticmethod
    def _extrair_json_stdout(stdout: str) -> dict | None:
        """Localiza a linha JSON de resultado na saida padrao de forma tolerante."""
        if not stdout:
            return None
        for linha in reversed(stdout.splitlines()):
            linha_limpa = linha.strip()
            if linha_limpa.startswith("{") and linha_limpa.endswith("}"):
                try:
                    return json.loads(linha_limpa)
                except json.JSONDecodeError:
                    continue
        return None
