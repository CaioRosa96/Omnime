"""Orquestrador de download sob demanda e provisionamento das ferramentas externas do Omnime."""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from typing import Any, Callable, Optional

from ..detector_ferramentas import DetectorFerramentas
from ..ports.tool_installer_port import ToolInstallerPort
from .baixador_releases import BaixadorReleasesGithub
from .mpchc_ini import ler_linhas_ini_mpchc
from .mpchc_registro import garantir_webserver_registro_mpchc


class InstaladorDependencias(ToolInstallerPort):
    """Instala utilitarios na pasta bin/ local ou aciona instaladores oficiais do sistema."""

    WINGET_ID_MPCHC = "clsid2.mpc-hc"
    WINGET_ID_QBITTORRENT = "qBittorrent.qBittorrent"
    URL_API_TDL = "https://api.github.com/repos/CaioRosa96/TradutorDeLegendas/releases/latest"
    URL_API_MPCHC = "https://api.github.com/repos/clsid2/mpc-hc/releases/latest"

    def __init__(
        self,
        detector: DetectorFerramentas,
        baixador: Optional[BaixadorReleasesGithub] = None,
        executar: Optional[Callable[..., Any]] = None,
    ) -> None:
        self._detector = detector
        self._baixador = baixador or BaixadorReleasesGithub()
        self._executar = executar or subprocess.run

    def baixar_tradutor(
        self,
        ao_progredir: Optional[Callable[[float, str], None]] = None,
        cancelado: Optional[Callable[[], bool]] = None,
    ) -> str:
        """Baixa o executavel mais recente do Tradutor de Legendas para a pasta bin/."""
        pasta_destino = self._detector.pasta_portatil(self._detector.PASTA_TRADUTOR)
        os.makedirs(pasta_destino, exist_ok=True)

        filtros = [
            lambda n: n.lower() == "tradutorlegendas.exe",
            lambda n: n.lower() == "tradutorlegendas_classico.exe",
            lambda n: n.lower().endswith(".exe"),
            lambda n: n.lower().endswith(".zip"),
        ]
        nome_asset, url = self._baixador.resolver_asset(self.URL_API_TDL, filtros)

        if nome_asset.lower().endswith(".zip"):
            with tempfile.TemporaryDirectory() as pasta_tmp:
                caminho_zip = os.path.join(pasta_tmp, nome_asset)
                self._baixador.baixar(url, caminho_zip, ao_progredir=ao_progredir, cancelado=cancelado)
                pasta_extracao = os.path.join(pasta_tmp, "extraido")
                BaixadorReleasesGithub.extrair_zip_seguro(caminho_zip, pasta_extracao)
                self._achatar_pasta_unica(pasta_extracao)
                self._copiar_preservando_existentes(pasta_extracao, pasta_destino, chaves_preservar=set())
        else:
            destino_exe = os.path.join(pasta_destino, self._detector.EXE_TRADUTOR)
            self._baixador.baixar(url, destino_exe, ao_progredir=ao_progredir, cancelado=cancelado)

        deteccao = self._detector.detectar_tradutor()
        return deteccao.caminho

    def baixar_mpchc_portatil(
        self,
        ao_progredir: Optional[Callable[[float, str], None]] = None,
        cancelado: Optional[Callable[[], bool]] = None,
    ) -> str:
        """Baixa e extrai a versao portatil do MPC-HC em bin/ preservando e configurando o .ini."""
        pasta_destino = self._detector.pasta_portatil(self._detector.PASTA_MPCHC)
        os.makedirs(pasta_destino, exist_ok=True)

        filtros = [
            lambda n: "x64" in n.lower() and n.lower().endswith(".zip"),
            lambda n: n.lower().endswith(".zip"),
        ]
        nome_asset, url = self._baixador.resolver_asset(self.URL_API_MPCHC, filtros)

        with tempfile.TemporaryDirectory() as pasta_tmp:
            caminho_zip = os.path.join(pasta_tmp, nome_asset)
            self._baixador.baixar(url, caminho_zip, ao_progredir=ao_progredir, cancelado=cancelado)

            pasta_extracao = os.path.join(pasta_tmp, "extraido")
            BaixadorReleasesGithub.extrair_zip_seguro(caminho_zip, pasta_extracao)
            self._achatar_pasta_unica(pasta_extracao)
            self._copiar_preservando_existentes(
                pasta_extracao, pasta_destino, chaves_preservar={"mpc-hc64.ini", "mpc-hc.ini"}
            )

        self._garantir_config_ini_mpchc(pasta_destino)
        deteccao = self._detector.detectar_mpchc()
        return deteccao.caminho

    @staticmethod
    def _garantir_config_ini_mpchc(pasta_destino: str) -> None:
        """Garante WebServer na porta 13579 e RememberFilePos=1 na secao [Settings] do .ini portatil."""
        ini_64 = os.path.join(pasta_destino, "mpc-hc64.ini")
        ini_32 = os.path.join(pasta_destino, "mpc-hc.ini")
        alvos = [p for p in (ini_64, ini_32) if os.path.isfile(p)] or [ini_64]
        obrigatorias = {
            "EnableWebServer": "1",
            "WebServerPort": "13579",
            "WebServerLocalhostOnly": "1",
            "RememberFilePos": "1",
        }
        for caminho_ini in alvos:
            linhas = ler_linhas_ini_mpchc(caminho_ini)
            em_settings = False
            encontrou_settings = False
            gravadas: set[str] = set()
            saida: list[str] = []
            for linha in linhas:
                limpa = linha.strip()
                if limpa.startswith("[") and limpa.endswith("]"):
                    if em_settings:
                        for ch, val in obrigatorias.items():
                            if ch.lower() not in gravadas:
                                saida.append(f"{ch}={val}")
                                gravadas.add(ch.lower())
                    em_settings = limpa.lower() == "[settings]"
                    if em_settings:
                        encontrou_settings = True
                    saida.append(linha)
                    continue
                if em_settings and "=" in limpa and not limpa.startswith((";", "#")):
                    chave_atual = limpa.split("=", 1)[0].strip()
                    for ch, val in obrigatorias.items():
                        if chave_atual.lower() == ch.lower():
                            saida.append(f"{ch}={val}")
                            gravadas.add(ch.lower())
                            break
                    else:
                        saida.append(linha)
                else:
                    saida.append(linha)
            if not encontrou_settings:
                saida.append("[Settings]")
            for ch, val in obrigatorias.items():
                if ch.lower() not in gravadas:
                    saida.append(f"{ch}={val}")
            with open(caminho_ini, "w", encoding="utf-8") as f:
                f.write("\n".join(saida) + "\n")

    def instalar_via_winget(self, id_pacote: str) -> bool:
        """Instala silenciosamente uma ferramenta oficial sem abrir janela de terminal no Windows."""
        winget = shutil.which("winget") or shutil.which("winget.exe")
        if not winget:
            return False

        cmd = [
            winget,
            "install",
            "--id",
            id_pacote,
            "--exact",
            "--silent",
            "--accept-source-agreements",
            "--accept-package-agreements",
        ]
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" and hasattr(subprocess, "CREATE_NO_WINDOW") else 0
        try:
            res = self._executar(cmd, capture_output=True, text=True, creationflags=flags, timeout=180)
            ok = getattr(res, "returncode", 1) == 0
            if ok and id_pacote == self.WINGET_ID_MPCHC:
                garantir_webserver_registro_mpchc()
            return ok
        except (OSError, subprocess.TimeoutExpired):
            return False

    @staticmethod
    def _achatar_pasta_unica(pasta_raiz: str) -> None:
        """Se houver uma unica subpasta contendo os arquivos dentro do zip, move tudo para a raiz."""
        itens = os.listdir(pasta_raiz)
        if len(itens) == 1:
            sub = os.path.join(pasta_raiz, itens[0])
            if os.path.isdir(sub):
                for filho in os.listdir(sub):
                    origem = os.path.join(sub, filho)
                    destino = os.path.join(pasta_raiz, filho)
                    if not os.path.exists(destino):
                        shutil.move(origem, destino)
                try:
                    os.rmdir(sub)
                except OSError:
                    pass

    @staticmethod
    def _copiar_preservando_existentes(
        origem: str, destino: str, chaves_preservar: set[str]
    ) -> None:
        """Copia arquivos novos para a pasta destino sem sobrescrever configs personalizadas."""
        os.makedirs(destino, exist_ok=True)
        for raiz, _, arquivos in os.walk(origem):
            relativa = os.path.relpath(raiz, origem)
            alvo_dir = os.path.join(destino, relativa) if relativa != "." else destino
            os.makedirs(alvo_dir, exist_ok=True)
            for arq in arquivos:
                caminho_orig = os.path.join(raiz, arq)
                caminho_dest = os.path.join(alvo_dir, arq)
                if arq.lower() in chaves_preservar and os.path.isfile(caminho_dest):
                    continue
                shutil.copy2(caminho_orig, caminho_dest)
