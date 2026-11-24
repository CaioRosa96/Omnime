"""Adaptador para reproducao de videos e monitoramento de tempo no MPC-HC."""
from __future__ import annotations

import html
import os
import re
import subprocess
import sys
from typing import Any, Optional

import requests

from ..domain.models import PlayerSessionStatus
from ..infra.mpchc_ini import ler_linhas_ini_mpchc
from ..ports.player_port import PlayerPort

_RE_VARIAVEL_MPC = re.compile(r'<p\s+id=["\']([^"\']+)["\'][^>]*>(.*?)</p>', re.IGNORECASE | re.DOTALL)


def extrair_variaveis_html_mpchc(html_texto: str) -> dict[str, str]:
    """Extrai o mapa de variaveis da pagina /variables.html da WebUI do MPC-HC."""
    variaveis: dict[str, str] = {}
    if not html_texto:
        return variaveis
    for chave, valor in _RE_VARIAVEL_MPC.findall(html_texto):
        variaveis[chave.strip().lower()] = html.unescape(valor.strip())
    return variaveis


def _para_inteiro(valor: Optional[str], padrao: int = 0) -> int:
    if not valor:
        return padrao
    try:
        return int(float(valor.strip()))
    except (ValueError, TypeError):
        return padrao


def _normalizar_posicao_mpc(bruto: int) -> int:
    """Converte posicoes gravadas pelo MPC-HC (unidades de 100ns quando grandes) para ms."""
    return bruto // 10000 if bruto > 86_400_000 else bruto


def _ler_posicao_ini_portatil(exe_path: Optional[str], file_path: Optional[str]) -> int:
    """Consulta o arquivo .ini portatil (mpc-hc64.ini / mpc-hc.ini) ao lado do executavel."""
    if not exe_path or not file_path:
        return 0
    pasta = os.path.dirname(os.path.abspath(exe_path))
    stem = os.path.splitext(os.path.basename(exe_path))[0]
    candidatos = list(dict.fromkeys([f"{stem}.ini", "mpc-hc64.ini", "mpc-hc.ini"]))
    alvo = os.path.normcase(os.path.abspath(file_path))

    for nome_ini in candidatos:
        caminho_ini = os.path.join(pasta, nome_ini)
        if not os.path.isfile(caminho_ini):
            continue
        linhas = ler_linhas_ini_mpchc(caminho_ini)
        pares: dict[str, str] = {}
        for linha in linhas:
            limpa = linha.strip()
            if "=" in limpa and not limpa.startswith(("[", ";", "#")):
                k, v = limpa.split("=", 1)
                pares[k.strip().lower()] = v.strip().strip('"')
        for idx in range(50):
            nome_val = pares.get(f"file name {idx}")
            if nome_val and os.path.normcase(os.path.abspath(nome_val)) == alvo:
                pos_val = pares.get(f"file position {idx}")
                if pos_val:
                    try:
                        return _normalizar_posicao_mpc(int(pos_val))
                    except ValueError:
                        continue
    return 0


def _ler_posicao_registro_windows(file_path: Optional[str]) -> int:
    """Consulta o historico recente do MPC-HC no Registro do Windows em milissegundos."""
    if sys.platform != "win32" or not file_path:
        return 0
    try:
        import winreg

        alvo = os.path.normcase(os.path.abspath(file_path))
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\MPC-HC\MPC-HC\Settings") as key:
            for idx in range(20):
                try:
                    nome_val, _ = winreg.QueryValueEx(key, f"File Name {idx}")
                    if os.path.normcase(os.path.abspath(str(nome_val))) == alvo:
                        pos_val, _ = winreg.QueryValueEx(key, f"File Position {idx}")
                        return _normalizar_posicao_mpc(int(pos_val))
                except FileNotFoundError:
                    continue
    except Exception:
        return 0
    return 0


class MpcHcAdapter(PlayerPort):
    """Lanca o MPC-HC com retomada via CLI e monitora progresso via WebUI/Registro."""

    def __init__(
        self,
        exe_path: Optional[str] = None,
        web_port: int = 13579,
        timeout: float = 1.5,
    ) -> None:
        self._exe_path = exe_path if exe_path is not None else os.environ.get("MPCHC_EXE_PATH", "").strip()
        self._web_port = web_port
        self._timeout = timeout
        self._processo: Optional[subprocess.Popen[Any]] = None
        self._ultimo_arquivo: Optional[str] = None

    def esta_disponivel(self) -> bool:
        """Verifica se o executavel do MPC-HC existe no caminho configurado."""
        return bool(self._exe_path and os.path.isfile(self._exe_path))

    def reproduzir(self, file_path: str, start_ms: int = 0) -> bool:
        """Abre o video no MPC-HC no timestamp especificado em milissegundos."""
        if not self.esta_disponivel() or not file_path or not os.path.isfile(file_path):
            return False
        caminho_abs = os.path.abspath(file_path)
        cmd = [self._exe_path, caminho_abs, "/play"]
        if start_ms > 0:
            cmd.extend(["/start", str(int(start_ms))])
        try:
            self._processo = subprocess.Popen(cmd)
            self._ultimo_arquivo = caminho_abs
            return True
        except OSError:
            return False

    def obter_status_reproducao(self) -> PlayerSessionStatus:
        """Consulta a Web Interface local com fallback para processo e Registro Windows."""
        url = f"http://127.0.0.1:{self._web_port}/variables.html"
        try:
            resp = requests.get(url, timeout=self._timeout)
            if resp.status_code == 200:
                dados = extrair_variaveis_html_mpchc(resp.text)
                if dados:
                    filepath = dados.get("filepath") or self._ultimo_arquivo
                    return PlayerSessionStatus(
                        is_running=True,
                        filepath=filepath,
                        position_ms=_para_inteiro(dados.get("position")),
                        duration_ms=_para_inteiro(dados.get("duration")),
                        state=_para_inteiro(dados.get("state")),
                    )
        except requests.RequestException:
            pass

        em_execucao = self._processo is not None and self._processo.poll() is None
        pos_fallback = _ler_posicao_ini_portatil(self._exe_path, self._ultimo_arquivo)
        if pos_fallback <= 0:
            pos_fallback = _ler_posicao_registro_windows(self._ultimo_arquivo)
        return PlayerSessionStatus(
            is_running=em_execucao,
            filepath=self._ultimo_arquivo,
            position_ms=pos_fallback,
            duration_ms=0,
            state=2 if em_execucao else 0,
        )

    def parar(self) -> None:
        """Encerra o processo do MPC-HC caso esteja em execucao."""
        if self._processo is not None and self._processo.poll() is None:
            try:
                self._processo.terminate()
                self._processo.wait(timeout=2.0)
            except Exception:
                try:
                    self._processo.kill()
                except Exception:
                    pass
            finally:
                self._processo = None

