"""Orquestrador de download sob demanda e provisionamento das ferramentas externas do Omnime."""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from collections.abc import Callable
from typing import Any

from ..detector_ferramentas import DetectorFerramentas
from ..ports.tool_installer_port import ToolInstallerPort
from ..versao import InfoVersao
from .baixador_releases import (
    BaixadorReleasesGithub,
    ErroDownloadPermanente,
    calcular_sha256_arquivo,
    verificar_sha256,
)
from .mpchc_ini import ler_linhas_ini_mpchc
from .mpchc_registro import garantir_webserver_registro_mpchc
from .verificador_atualizacao import gravar_manifesto_tradutor


class InstaladorDependencias(ToolInstallerPort):
    """Instala utilitarios na pasta bin/ local ou aciona instaladores oficiais do sistema."""

    WINGET_ID_MPCHC = "clsid2.mpc-hc"
    WINGET_ID_QBITTORRENT = "qBittorrent.qBittorrent"
    WINGET_ID_MKVTOOLNIX = "MoritzBunkus.MKVToolNix"
    URL_API_TDL = InfoVersao.URL_API_TRADUTOR_RELEASES
    URL_API_MPCHC = "https://api.github.com/repos/clsid2/mpc-hc/releases/latest"

    def __init__(
        self,
        detector: DetectorFerramentas,
        baixador: BaixadorReleasesGithub | None = None,
        executar: Callable[..., Any] | None = None,
    ) -> None:
        self._detector = detector
        self._baixador = baixador or BaixadorReleasesGithub()
        self._executar = executar or subprocess.run

    def baixar_tradutor(
        self,
        ao_progredir: Callable[[float, str], None] | None = None,
        cancelado: Callable[[], bool] | None = None,
    ) -> str:
        """Baixa o executavel mais recente do Tradutor de Legendas para a pasta bin/ com validacao SHA-256."""
        pasta_destino = self._detector.pasta_portatil(self._detector.PASTA_TRADUTOR)
        os.makedirs(pasta_destino, exist_ok=True)

        filtros = [
            lambda n: n.lower() == "tradutorlegendas.exe",
            lambda n: n.lower() == "tradutorlegendas_classico.exe",
            lambda n: n.lower().endswith(".exe"),
            lambda n: n.lower().endswith(".zip"),
        ]
        nome_asset, url = self._baixador.resolver_asset(self.URL_API_TDL, filtros)
        tag_release = ""
        sha256_esperado = ""
        if hasattr(self._baixador, "obter_release_detalhada") and hasattr(
            self._baixador, "extrair_sha256_de_release"
        ):
            try:
                dados = self._baixador.obter_release_detalhada(self.URL_API_TDL)
                tag_release = str(dados.get("tag_name", "") or "").strip()
                sha256_esperado = self._baixador.extrair_sha256_de_release(dados, nome_asset)
            except Exception:
                pass

        if nome_asset.lower().endswith(".zip"):
            with tempfile.TemporaryDirectory() as pasta_tmp:
                caminho_zip = os.path.join(pasta_tmp, nome_asset)
                self._baixador.baixar(url, caminho_zip, ao_progredir=ao_progredir, cancelado=cancelado)
                if sha256_esperado and not verificar_sha256(caminho_zip, sha256_esperado):
                    raise ErroDownloadPermanente(
                        "Falha na verificacao SHA-256 do pacote do Tradutor de Legendas."
                    )
                pasta_extracao = os.path.join(pasta_tmp, "extraido")
                BaixadorReleasesGithub.extrair_zip_seguro(caminho_zip, pasta_extracao)
                self._achatar_pasta_unica(pasta_extracao)
                self._copiar_preservando_existentes(pasta_extracao, pasta_destino, chaves_preservar=set())
        else:
            destino_exe = os.path.join(pasta_destino, self._detector.EXE_TRADUTOR)
            destino_tmp = f"{destino_exe}.staging"
            self._baixador.baixar(url, destino_tmp, ao_progredir=ao_progredir, cancelado=cancelado)
            if sha256_esperado and not verificar_sha256(destino_tmp, sha256_esperado):
                if os.path.isfile(destino_tmp):
                    os.remove(destino_tmp)
                raise ErroDownloadPermanente(
                    "Falha na verificacao SHA-256 do executavel TradutorLegendas.exe."
                )
            if os.path.isfile(destino_exe):
                os.replace(destino_tmp, destino_exe)
            else:
                os.rename(destino_tmp, destino_exe)

        deteccao = self._detector.detectar_tradutor()
        if deteccao.encontrado and os.path.isfile(deteccao.caminho):
            sha_real = sha256_esperado or calcular_sha256_arquivo(deteccao.caminho)
            gravar_manifesto_tradutor(pasta_destino, tag_release, nome_asset, sha_real)
        return deteccao.caminho

    def baixar_mpchc_portatil(
        self,
        ao_progredir: Callable[[float, str], None] | None = None,
        cancelado: Callable[[], bool] | None = None,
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
            InstaladorDependencias._atualizar_ini_mpchc(caminho_ini, obrigatorias)

    @staticmethod
    def _atualizar_ini_mpchc(caminho_ini: str, obrigatorias: dict[str, str]) -> None:
        linhas = ler_linhas_ini_mpchc(caminho_ini)
        mapa_low = {ch.lower(): (ch, val) for ch, val in obrigatorias.items()}
        em_settings = False
        encontrou_settings = False
        gravadas: set[str] = set()
        saida: list[str] = []

        for linha in linhas:
            limpa = linha.strip()
            if limpa.startswith("[") and limpa.endswith("]"):
                if em_settings:
                    InstaladorDependencias._acrescentar_obrigatorias_ini(saida, obrigatorias, gravadas)
                em_settings = limpa.lower() == "[settings]"
                encontrou_settings = encontrou_settings or em_settings
                saida.append(linha)
                continue
            saida.append(
                InstaladorDependencias._reescrever_linha_settings(linha, limpa, em_settings, mapa_low, gravadas)
            )

        if not encontrou_settings:
            saida.append("[Settings]")
        InstaladorDependencias._acrescentar_obrigatorias_ini(saida, obrigatorias, gravadas)
        with open(caminho_ini, "w", encoding="utf-8") as f:
            f.write("\n".join(saida) + "\n")

    @staticmethod
    def _reescrever_linha_settings(
        linha: str,
        limpa: str,
        em_settings: bool,
        mapa_low: dict[str, tuple[str, str]],
        gravadas: set[str],
    ) -> str:
        if em_settings and "=" in limpa and not limpa.startswith((";", "#")):
            chave_low = limpa.split("=", 1)[0].strip().lower()
            if chave_low in mapa_low:
                ch, val = mapa_low[chave_low]
                gravadas.add(chave_low)
                return f"{ch}={val}"
        return linha

    @staticmethod
    def _acrescentar_obrigatorias_ini(
        saida: list[str], obrigatorias: dict[str, str], gravadas: set[str]
    ) -> None:
        for ch, val in obrigatorias.items():
            if ch.lower() not in gravadas:
                saida.append(f"{ch}={val}")
                gravadas.add(ch.lower())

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

    def configurar_webserver_mpchc_sistema(self) -> bool:
        """Habilita Web Interface loopback (13579) no Registro HKCU para MPC-HC do sistema."""
        return garantir_webserver_registro_mpchc()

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
