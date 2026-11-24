"""Leitura tolerante a encodings de arquivos .ini do MPC-HC no Windows."""
from __future__ import annotations

import os


def ler_linhas_ini_mpchc(caminho_ini: str) -> list[str]:
    """Le as linhas de configuracao do mpc-hc.ini tolerando multiplos encodings do Windows."""
    if not os.path.isfile(caminho_ini):
        return []
    for enc in ("utf-8-sig", "utf-16", "utf-16-le", "latin-1"):
        try:
            with open(caminho_ini, "r", encoding=enc) as f:
                texto = f.read()
            if "\x00" in texto:
                continue
            return texto.splitlines()
        except Exception:
            continue
    return []
