"""Staging SHA-256 e aplicacao atomica com rollback para distribuicoes Windows --onedir."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from typing import Callable, Optional

from ..detector_ferramentas import DetectorFerramentas
from ..ports.updater_port import (
    PlanoAplicacaoAtualizacao,
    ResultadoVerificacaoAtualizacao,
    UpdaterPort,
)
from .baixador_releases import (
    BaixadorReleasesGithub,
    ErroDownloadPermanente,
    validar_url_github_https,
    verificar_sha256,
)
from .instalador_dependencias import InstaladorDependencias
from .verificador_atualizacao import VerificadorAtualizacaoGithub


def _achatar_pasta_unica_extracao(pasta_raiz: str) -> str:
    """Se o zip contiver uma pasta raiz unica (ex.: Omnime/), retorna essa subpasta."""
    if os.path.isfile(os.path.join(pasta_raiz, "Omnime.exe")):
        return pasta_raiz
    itens = [
        item for item in os.listdir(pasta_raiz) if os.path.isdir(os.path.join(pasta_raiz, item))
    ]
    if len(itens) == 1:
        sub = os.path.join(pasta_raiz, itens[0])
        if os.path.isfile(os.path.join(sub, "Omnime.exe")):
            return sub
    return pasta_raiz


class AplicadorAtualizacaoOmnime:
    """Prepara staging validado por SHA-256 e gera helper desacoplado de substituicao --onedir."""

    def __init__(
        self,
        baixador: Optional[BaixadorReleasesGithub] = None,
        diretorio_app: Optional[str] = None,
    ) -> None:
        self._baixador = baixador or BaixadorReleasesGithub(timeout_segundos=30)
        self._diretorio_app = diretorio_app

    @staticmethod
    def verificar_permissao_escrita(diretorio: str) -> bool:
        """Confirma que o processo atual pode criar e remover arquivos na pasta da aplicacao."""
        if not diretorio or not os.path.isdir(diretorio):
            return False
        sentinela = os.path.join(diretorio, f".omnime_write_test_{os.getpid()}.tmp")
        try:
            with open(sentinela, "w", encoding="utf-8") as arq:
                arq.write("ok")
            os.remove(sentinela)
            return True
        except OSError:
            return False

    def preparar_atualizacao(
        self,
        resultado: ResultadoVerificacaoAtualizacao,
        diretorio_app: str,
        ao_progredir: Optional[Callable[[float, str], None]] = None,
        cancelado: Optional[Callable[[], bool]] = None,
    ) -> PlanoAplicacaoAtualizacao:
        """Baixa o .zip em staging, exige SHA-256 valido e valida estrutura --onedir."""
        if not resultado.disponivel or not resultado.url_download:
            raise ErroDownloadPermanente("Nenhuma atualizacao valida disponivel para aplicar.")
        validar_url_github_https(resultado.url_download)
        if not resultado.sha256_esperado:
            raise ErroDownloadPermanente(
                "Atualizacao abortada por seguranca: hash SHA-256 ausente na release."
            )
        if not self.verificar_permissao_escrita(diretorio_app):
            raise ErroDownloadPermanente(
                "Permissao de escrita insuficiente na pasta de instalacao do Omnime."
            )

        staging = tempfile.mkdtemp(prefix=f"omnime_update_{resultado.versao_disponivel}_")
        nome_zip = os.path.basename(resultado.nome_asset or "Omnime-update.zip")
        caminho_zip = os.path.join(staging, nome_zip)

        def _prog_download(frac: float, msg: str) -> None:
            if ao_progredir:
                ao_progredir(min(0.75, max(0.0, frac) * 0.75), msg)

        self._baixador.baixar(
            resultado.url_download,
            caminho_zip,
            ao_progredir=_prog_download,
            cancelado=cancelado,
        )

        if ao_progredir:
            ao_progredir(0.82, "Verificando assinatura criptografica SHA-256...")
        if not verificar_sha256(caminho_zip, resultado.sha256_esperado):
            shutil.rmtree(staging, ignore_errors=True)
            raise ErroDownloadPermanente(
                "Falha na verificacao de integridade SHA-256. O download foi descartado."
            )

        if ao_progredir:
            ao_progredir(0.9, "Extraindo pacote de atualizacao...")
        pasta_extraida_bruta = os.path.join(staging, "extraido")
        BaixadorReleasesGithub.extrair_zip_seguro(caminho_zip, pasta_extraida_bruta)
        pasta_extraida = _achatar_pasta_unica_extracao(pasta_extraida_bruta)

        exe_novo = os.path.join(pasta_extraida, "Omnime.exe")
        internal_novo = os.path.join(pasta_extraida, "_internal")
        if not (os.path.isfile(exe_novo) and os.path.isdir(internal_novo)):
            shutil.rmtree(staging, ignore_errors=True)
            raise ErroDownloadPermanente(
                "Pacote de atualizacao invalido: Omnime.exe ou _internal/ ausentes."
            )

        if ao_progredir:
            ao_progredir(1.0, "Pacote verificado e pronto para reiniciar.")
        return PlanoAplicacaoAtualizacao(
            versao_destino=resultado.versao_disponivel,
            diretorio_app=os.path.abspath(diretorio_app),
            diretorio_staging=staging,
            diretorio_extraido=pasta_extraida,
            caminho_zip=caminho_zip,
            sha256_validado=resultado.sha256_esperado,
        )

    @staticmethod
    def gerar_script_substituicao(plano: PlanoAplicacaoAtualizacao, pid_atual: int) -> str:
        """Gera script .cmd seguro preservando dados do usuario e com rollback automatico."""
        app_dir = os.path.abspath(plano.diretorio_app)
        src_dir = os.path.abspath(plano.diretorio_extraido)
        staging = os.path.abspath(plano.diretorio_staging)
        caminho_cmd = os.path.join(staging, "aplicar_atualizacao.cmd")

        linhas = [
            "@echo off",
            "setlocal",
            f'set "APP_DIR={app_dir}"',
            f'set "SRC_DIR={src_dir}"',
            f'set "STAGING_DIR={staging}"',
            f'set "TARGET_PID={int(pid_atual)}"',
            "set /a TRIES=0",
            ":wait_pid",
            'tasklist /FI "PID eq %TARGET_PID%" 2>nul | find "%TARGET_PID%" >nul',
            "if errorlevel 1 goto :apply_update",
            "set /a TRIES+=1",
            "if %TRIES% GEQ 30 exit /b 1",
            "timeout /t 1 /nobreak >nul",
            "goto :wait_pid",
            "",
            ":apply_update",
            'if exist "%APP_DIR%\\Omnime.exe.bak" del /f /q "%APP_DIR%\\Omnime.exe.bak" >nul 2>&1',
            'if exist "%APP_DIR%\\_internal.bak" rmdir /s /q "%APP_DIR%\\_internal.bak" >nul 2>&1',
            'if exist "%APP_DIR%\\Omnime.exe" move /y "%APP_DIR%\\Omnime.exe" "%APP_DIR%\\Omnime.exe.bak" >nul || goto :rollback',
            'if exist "%APP_DIR%\\_internal" move /y "%APP_DIR%\\_internal" "%APP_DIR%\\_internal.bak" >nul || goto :rollback',
            'copy /y "%SRC_DIR%\\Omnime.exe" "%APP_DIR%\\Omnime.exe" >nul || goto :rollback',
            'xcopy /e /i /y /q "%SRC_DIR%\\_internal" "%APP_DIR%\\_internal" >nul || goto :rollback',
            'if exist "%SRC_DIR%\\LICENSES" xcopy /e /i /y /q "%SRC_DIR%\\LICENSES" "%APP_DIR%\\LICENSES" >nul',
            'if exist "%SRC_DIR%\\.env.example" copy /y "%SRC_DIR%\\.env.example" "%APP_DIR%\\.env.example" >nul',
            "",
            'del /f /q "%APP_DIR%\\Omnime.exe.bak" >nul 2>&1',
            'rmdir /s /q "%APP_DIR%\\_internal.bak" >nul 2>&1',
            'start "" "%APP_DIR%\\Omnime.exe"',
            'rmdir /s /q "%STAGING_DIR%" >nul 2>&1',
            "exit /b 0",
            "",
            ":rollback",
            'if exist "%APP_DIR%\\Omnime.exe" del /f /q "%APP_DIR%\\Omnime.exe" >nul 2>&1',
            'if exist "%APP_DIR%\\_internal" rmdir /s /q "%APP_DIR%\\_internal" >nul 2>&1',
            'if exist "%APP_DIR%\\Omnime.exe.bak" move /y "%APP_DIR%\\Omnime.exe.bak" "%APP_DIR%\\Omnime.exe" >nul 2>&1',
            'if exist "%APP_DIR%\\_internal.bak" move /y "%APP_DIR%\\_internal.bak" "%APP_DIR%\\_internal" >nul 2>&1',
            "exit /b 1",
        ]
        with open(caminho_cmd, "w", encoding="utf-8") as arq:
            arq.write("\r\n".join(linhas) + "\r\n")
        return caminho_cmd

    @staticmethod
    def disparar_script_substituicao(caminho_script: str) -> bool:
        """Executa o helper .cmd em processo completamente desacoplado sem janela de terminal."""
        flags = 0
        if os.name == "nt":
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(
                subprocess, "DETACHED_PROCESS", 0
            )
        subprocess.Popen(
            ["cmd.exe", "/c", caminho_script],
            creationflags=flags,
            close_fds=True,
        )
        return True


class ServicoAtualizacao(UpdaterPort):
    """Implementacao concreta de UpdaterPort integrando Omnime e TradutorDeLegendas."""

    def __init__(
        self,
        detector: DetectorFerramentas,
        verificador: Optional[VerificadorAtualizacaoGithub] = None,
        aplicador: Optional[AplicadorAtualizacaoOmnime] = None,
        instalador: Optional[InstaladorDependencias] = None,
        diretorio_app: Optional[str] = None,
    ) -> None:
        self._detector = detector
        self._verificador = verificador or VerificadorAtualizacaoGithub()
        self._aplicador = aplicador or AplicadorAtualizacaoOmnime()
        self._instalador = instalador or InstaladorDependencias(detector)
        self._diretorio_app = diretorio_app

    def executando_compilado(self) -> bool:
        return bool(getattr(sys, "frozen", False))

    def _resolver_diretorio_app(self) -> str:
        if self._diretorio_app:
            return self._diretorio_app
        if self.executando_compilado():
            return os.path.dirname(os.path.abspath(sys.executable))
        return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

    def verificar_atualizacao_omnime(
        self, versao_atual: str
    ) -> ResultadoVerificacaoAtualizacao:
        compilado = self.executando_compilado()
        pode_escrever = (
            self._aplicador.verificar_permissao_escrita(self._resolver_diretorio_app())
            if compilado
            else False
        )
        return self._verificador.verificar_omnime(
            versao_atual,
            executando_compilado=compilado,
            pode_escrever_app=pode_escrever,
        )

    def verificar_atualizacao_tradutor(self) -> ResultadoVerificacaoAtualizacao:
        return self._verificador.verificar_tradutor(self._detector)

    def preparar_atualizacao_omnime(
        self,
        resultado: ResultadoVerificacaoAtualizacao,
        ao_progredir: Optional[Callable[[float, str], None]] = None,
        cancelado: Optional[Callable[[], bool]] = None,
    ) -> PlanoAplicacaoAtualizacao:
        return self._aplicador.preparar_atualizacao(
            resultado,
            diretorio_app=self._resolver_diretorio_app(),
            ao_progredir=ao_progredir,
            cancelado=cancelado,
        )

    def aplicar_atualizacao_omnime(self, plano: PlanoAplicacaoAtualizacao) -> bool:
        caminho_cmd = self._aplicador.gerar_script_substituicao(plano, os.getpid())
        return self._aplicador.disparar_script_substituicao(caminho_cmd)

    def atualizar_tradutor(
        self,
        ao_progredir: Optional[Callable[[float, str], None]] = None,
        cancelado: Optional[Callable[[], bool]] = None,
    ) -> str:
        return self._instalador.baixar_tradutor(
            ao_progredir=ao_progredir, cancelado=cancelado
        )
