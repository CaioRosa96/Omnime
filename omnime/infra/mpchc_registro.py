"""Configuracao automatica da Web Interface e retomada no Registro HKCU do MPC-HC."""
from __future__ import annotations

import os
import subprocess
import sys
from typing import Callable, Mapping, Optional

CHAVE_REGISTRO_MPCHC = r"Software\MPC-HC\MPC-HC\Settings"
VALORES_WEBSERVER_MPCHC: dict[str, int] = {
    "EnableWebServer": 1,
    "WebServerPort": 13579,
    "WebServerLocalhostOnly": 1,
    "RememberFilePos": 1,
}


def mpchc_em_execucao(verificador_processos: Optional[Callable[[], str]] = None) -> bool:
    """Indica se mpc-hc64.exe ou mpc-hc.exe esta em execucao no Windows."""
    if sys.platform != "win32" and verificador_processos is None:
        return False
    try:
        if verificador_processos is not None:
            saida = verificador_processos()
        else:
            flags = subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
            res = subprocess.run(
                ["tasklist", "/NH"],
                capture_output=True,
                text=True,
                creationflags=flags,
                timeout=3,
                check=False,
            )
            saida = res.stdout or ""
        baixo = saida.lower()
        return "mpc-hc64.exe" in baixo or "mpc-hc.exe" in baixo
    except Exception:
        return False


def _gravar_dwords_hkcu(subchave: str, valores: Mapping[str, int]) -> bool:
    if sys.platform != "win32":
        return False
    import winreg

    try:
        with winreg.CreateKeyEx(
            winreg.HKEY_CURRENT_USER, subchave, 0, winreg.KEY_SET_VALUE
        ) as key:
            for nome, val in valores.items():
                winreg.SetValueEx(key, nome, 0, winreg.REG_DWORD, int(val))
        return True
    except OSError:
        return False


def garantir_webserver_registro_mpchc(
    gravador_registro: Optional[Callable[[str, Mapping[str, int]], bool]] = None,
    em_execucao_cb: Optional[Callable[[], bool]] = None,
) -> bool:
    """Habilita WebServer loopback (13579) e RememberFilePos no Registro HKCU se MPC-HC fechado."""
    if os.name != "nt" and gravador_registro is None:
        return False
    checar_ativo = em_execucao_cb or mpchc_em_execucao
    if checar_ativo():
        return False
    gravador = gravador_registro or _gravar_dwords_hkcu
    return bool(gravador(CHAVE_REGISTRO_MPCHC, VALORES_WEBSERVER_MPCHC))
