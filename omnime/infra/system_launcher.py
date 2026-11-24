"""Adaptador de infraestrutura para abertura de diretorios e URLs no sistema operacional."""
from __future__ import annotations

import os
import subprocess
import sys
import webbrowser

from ..ports.system_launcher_port import SystemLauncherPort


class SystemLauncher(SystemLauncherPort):
    """Implementa SystemLauncherPort via chamadas de sistema operacional desacopladas."""

    def abrir_pasta(self, pasta: str) -> bool:
        """Abre uma pasta existente no gerenciador de arquivos do sistema."""
        if not pasta or not os.path.isdir(pasta):
            return False
        if hasattr(os, "startfile"):
            os.startfile(pasta)
            return True
        comando = ["open", pasta] if sys.platform == "darwin" else ["xdg-open", pasta]
        subprocess.Popen(comando)
        return True

    def abrir_url(self, url: str) -> bool:
        """Abre uma URL HTTP/HTTPS confiavel no navegador padrao do usuario."""
        url_limpa = str(url or "").strip()
        if not url_limpa.startswith(("https://", "http://")):
            return False
        webbrowser.open_new_tab(url_limpa)
        return True
