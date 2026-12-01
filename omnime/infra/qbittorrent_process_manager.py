"""Gerenciador de ciclo de vida, porta dedicada e auto-start do qBittorrent isolado."""
from __future__ import annotations

import os
import socket
import subprocess
import threading
import time
from collections.abc import Callable
from typing import Any
from urllib.parse import urlparse

from ..detector_ferramentas import DetectorFerramentas
from ..ports.managed_qbittorrent_port import ManagedQBittorrentPort, ResultadoPreparacaoQB
from .qbittorrent_ini import (
    garantir_configuracao_ini_qbittorrent,
    ler_linhas_ini_qt,
    ler_valor_chave_ini,
    obter_caminho_ini_perfil,
)
from .qbittorrent_pbkdf2 import (
    gerar_hash_pbkdf2_qbittorrent,
    gerar_senha_webui,
    validar_hash_pbkdf2_qbittorrent,
)

PORTA_WEBUI_PADRAO = 18080
PORTA_WEBUI_MAX = 18099
_SW_SHOWMINNOACTIVE = 7


def _porta_loopback_livre(porta: int) -> bool:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind(("127.0.0.1", int(porta)))
        return True
    except OSError:
        return False
    finally:
        sock.close()


def _extrair_porta_url(url: str, padrao: int = PORTA_WEBUI_PADRAO) -> int:
    try:
        parsed = urlparse(str(url or "").strip())
        if parsed.port and 1 <= parsed.port <= 65535:
            return int(parsed.port)
    except ValueError:
        pass
    return padrao


def _lancar_processo_minimizado(cmd: list[str]) -> Any:
    kwargs: dict[str, Any] = {}
    if os.name == "nt":
        if hasattr(subprocess, "CREATE_NO_WINDOW"):
            kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startupinfo.wShowWindow = _SW_SHOWMINNOACTIVE
        kwargs["startupinfo"] = startupinfo
    return subprocess.Popen(cmd, **kwargs)


class QBittorrentProcessManager(ManagedQBittorrentPort):
    """Provisiona perfil isolado, garante instancia unica e encerra com app_shutdown()."""

    def __init__(
        self,
        detector: DetectorFerramentas,
        popen_factory: Callable[[list[str]], Any] | None = None,
        verificador_porta: Callable[[int], bool] | None = None,
        relogio: Callable[[], float] | None = None,
        sleeper: Callable[[float], None] | None = None,
        timeout_inicio_segundos: float = 10.0,
        cooldown_falha_segundos: float = 45.0,
    ) -> None:
        self._detector = detector
        self._popen_factory = popen_factory or _lancar_processo_minimizado
        self._verificador_porta = verificador_porta or _porta_loopback_livre
        self._relogio = relogio or time.monotonic
        self._sleeper = sleeper or time.sleep
        self._timeout_inicio = max(1.0, float(timeout_inicio_segundos))
        self._cooldown_falha = max(0.0, float(cooldown_falha_segundos))
        self._lock = threading.Lock()
        self._processo: Any = None
        self._iniciado_pelo_omnime = False
        self._ultima_falha_ts: float | None = None

    def detectar_executavel(self, caminho_customizado: str = "") -> str:
        """Retorna caminho valido do qbittorrent.exe ou string vazia."""
        cand = str(caminho_customizado or "").strip()
        if cand and os.path.isfile(cand):
            return os.path.abspath(cand)
        det = self._detector.detectar_qbittorrent()
        return det.caminho if det.encontrado else ""

    def resolver_porta_webui_disponivel(self, porta_preferida: int = PORTA_WEBUI_PADRAO) -> int:
        """Seleciona porta loopback livre dando preferencia a porta informada e faixa dedicada."""
        candidatos = [porta_preferida] + [
            p for p in range(PORTA_WEBUI_PADRAO, PORTA_WEBUI_MAX + 1) if p != porta_preferida
        ]
        for porta in candidatos:
            if 1024 <= porta <= 65535 and self._verificador_porta(porta):
                return porta
        return porta_preferida

    def garantir_perfil_e_credenciais(
        self,
        profile_dir: str,
        url_atual: str,
        usuario_atual: str,
        senha_atual: str,
    ) -> ResultadoPreparacaoQB:
        """Garante credenciais fortes, porta loopback disponivel e INI do perfil isolado."""
        caminho_ini = obter_caminho_ini_perfil(profile_dir)
        linhas_ini = ler_linhas_ini_qt(caminho_ini)

        usuario = str(usuario_atual or "").strip() or "omnime"
        senha = str(senha_atual or "")
        alterou = False
        if not senha or senha == "adminadmin":
            senha = gerar_senha_webui()
            alterou = True

        porta_ini_raw = ler_valor_chave_ini(linhas_ini, "Preferences", r"WebUI\Port")
        porta_base = _extrair_porta_url(url_atual, PORTA_WEBUI_PADRAO)
        if porta_ini_raw and porta_ini_raw.isdigit():
            porta_base = int(porta_ini_raw)
        if url_atual.strip() == "http://127.0.0.1:8080" and not os.path.isfile(caminho_ini):
            porta_base = PORTA_WEBUI_PADRAO

        porta = self.resolver_porta_webui_disponivel(porta_base)
        nova_url = f"http://127.0.0.1:{porta}"
        if nova_url != str(url_atual or "").strip() or usuario != str(usuario_atual or "").strip():
            alterou = True

        hash_atual = ler_valor_chave_ini(linhas_ini, "Preferences", r"WebUI\Password_PBKDF2") or ""
        if validar_hash_pbkdf2_qbittorrent(senha, hash_atual):
            hash_final = hash_atual.strip().strip('"').strip("'")
        else:
            hash_final = gerar_hash_pbkdf2_qbittorrent(senha)

        ini_gravado = garantir_configuracao_ini_qbittorrent(
            profile_dir=profile_dir,
            porta_webui=porta,
            usuario=usuario,
            hash_pbkdf2=hash_final,
        )
        return ResultadoPreparacaoQB(
            url=nova_url,
            usuario=usuario,
            senha=senha,
            porta=porta,
            ini_path=ini_gravado,
            alterou_credenciais=alterou,
        )

    def garantir_em_execucao(
        self,
        exe_path: str,
        profile_dir: str,
        url: str,
        testar_online: Callable[[], bool],
        forcar: bool = False,
    ) -> tuple[bool, str]:
        """Inicia o qBittorrent com --profile=<pasta> de forma serializada e segura."""
        _ = url
        with self._lock:
            if testar_online():
                return True, "qBittorrent conectado."

            agora = self._relogio()
            if (
                not forcar
                and self._ultima_falha_ts is not None
                and (agora - self._ultima_falha_ts) < self._cooldown_falha
            ):
                return False, "Aguardando intervalo antes de tentar iniciar o qBittorrent novamente."

            exe = self.detectar_executavel(exe_path)
            if not exe:
                self._ultima_falha_ts = self._relogio()
                return False, "Executavel do qBittorrent nao encontrado."

            perfil_abs = os.path.abspath(profile_dir)
            os.makedirs(perfil_abs, exist_ok=True)
            cmd = [exe, f"--profile={perfil_abs}", "--no-splash"]
            try:
                proc = self._popen_factory(cmd)
            except OSError as exc:
                self._ultima_falha_ts = self._relogio()
                return False, f"Falha ao iniciar qBittorrent: {exc}"

            self._processo = proc
            self._iniciado_pelo_omnime = True

            inicio = self._relogio()
            espera = 0.25
            while (self._relogio() - inicio) < self._timeout_inicio:
                if testar_online():
                    self._ultima_falha_ts = None
                    return True, "qBittorrent iniciado e conectado."
                if proc is not None and callable(getattr(proc, "poll", None)) and proc.poll() is not None:
                    self._ultima_falha_ts = self._relogio()
                    return False, "qBittorrent encerrou antes de responder na WebUI."
                self._sleeper(espera)
                espera = min(0.5, espera + 0.05)

            if testar_online():
                self._ultima_falha_ts = None
                return True, "qBittorrent iniciado e conectado."

            self._ultima_falha_ts = self._relogio()
            return False, "qBittorrent iniciado, mas a WebUI nao respondeu dentro do tempo limite."

    def encerrar_se_gerenciado(self, encerrar_api_cb: Callable[[], bool]) -> bool:
        """Encerra graciosamente via WebUI API apenas se iniciado pelo Omnime."""
        with self._lock:
            if not self._iniciado_pelo_omnime:
                return False
            proc = self._processo
            ok = False
            try:
                ok = bool(encerrar_api_cb())
            except Exception:
                ok = False
            if ok and proc is not None and callable(getattr(proc, "wait", None)):
                try:
                    proc.wait(timeout=4.0)
                except Exception:
                    pass
            self._iniciado_pelo_omnime = False
            self._processo = None
            return ok
