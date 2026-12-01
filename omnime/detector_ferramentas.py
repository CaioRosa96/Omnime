"""Deteccao heuristica e instantanea das ferramentas externas (Sidecar) usadas pelo Omnime."""
from __future__ import annotations

import os
import shutil
from collections.abc import Sequence
from dataclasses import dataclass

ORIGEM_PORTATIL = "portatil"
ORIGEM_SISTEMA = "sistema"
ORIGEM_PERSONALIZADO = "personalizado"
ORIGEM_AUSENTE = "ausente"


@dataclass(frozen=True, slots=True)
class ResultadoDeteccao:
    """Value Object com o caminho localizado e a origem da ferramenta."""

    caminho: str
    origem: str
    python_path: str | None = None

    @property
    def encontrado(self) -> bool:
        return self.origem != ORIGEM_AUSENTE and bool(self.caminho)


class DetectorFerramentas:
    """Localiza executaveis em bin/ local, Registro do Windows, Program Files e PATH.

    Nunca varre discos inteiros: apenas locais deterministicos sao consultados.
    """

    NOME_PASTA_BIN = "bin"
    PASTA_MPCHC = "mpc-hc"
    PASTA_TRADUTOR = "TradutorLegendas"
    PASTA_QBITTORRENT = "qbittorrent"
    PASTA_MKVTOOLNIX = "mkvtoolnix"
    EXES_MPCHC = ("mpc-hc64.exe", "mpc-hc.exe")
    EXE_TRADUTOR = "TradutorLegendas.exe"
    EXES_TRADUTOR = (
        "TradutorLegendas26.py",
        "TradutorLegendas.py",
        "TradutorLegendas26.exe",
        "TradutorLegendas.exe",
    )
    PASTAS_CONHECIDAS_TRADUTOR: tuple[str, ...] = ()
    EXE_QBITTORRENT = "qbittorrent.exe"
    EXES_MKVTOOLNIX = ("mkvmerge.exe",)

    def __init__(self, diretorio_base: str, pastas_extras_tradutor: Sequence[str] = ()) -> None:
        self._diretorio_base = os.path.abspath(diretorio_base)
        self._pastas_extras_tradutor = tuple(p.strip() for p in pastas_extras_tradutor if p and p.strip())

    @property
    def pasta_bin(self) -> str:
        return os.path.join(self._diretorio_base, self.NOME_PASTA_BIN)

    def pasta_portatil(self, subpasta: str) -> str:
        return os.path.join(self.pasta_bin, subpasta)

    def _obter_pastas_extras_tradutor(self) -> tuple[str, ...]:
        bruto_env = os.environ.get("OMNIME_EXTRA_TOOL_DIRS", "").strip()
        extras_env = tuple(p.strip() for p in bruto_env.split(os.pathsep) if p.strip()) if bruto_env else ()
        return tuple(dict.fromkeys((*self.PASTAS_CONHECIDAS_TRADUTOR, *self._pastas_extras_tradutor, *extras_env)))

    def detectar_mpchc(self) -> ResultadoDeteccao:
        locais = [os.path.join(self.pasta_portatil(self.PASTA_MPCHC), exe) for exe in self.EXES_MPCHC]
        return self._resolver(locais, self.EXES_MPCHC, ("MPC-HC",))

    def detectar_tradutor(self) -> ResultadoDeteccao:
        locais = []
        for nome in self.EXES_TRADUTOR:
            locais.append(os.path.join(self.pasta_portatil(self.PASTA_TRADUTOR), nome))
            locais.append(os.path.join(self._diretorio_base, nome))
        pai = os.path.dirname(self._diretorio_base)
        avo = os.path.dirname(pai)
        for sub in ("TDL", "TradutorLegendas", "TradutorLegendas26"):
            for base in (pai, avo):
                for nome in self.EXES_TRADUTOR:
                    locais.append(os.path.join(base, sub, nome))
        return self._resolver(
            locais,
            self.EXES_TRADUTOR,
            ("TDL", "TradutorLegendas", "TradutorLegendas26"),
            self._obter_pastas_extras_tradutor(),
        )

    def detectar_qbittorrent(self) -> ResultadoDeteccao:
        locais = [os.path.join(self.pasta_portatil(self.PASTA_QBITTORRENT), self.EXE_QBITTORRENT)]
        return self._resolver(locais, (self.EXE_QBITTORRENT,), ("qBittorrent",))

    def detectar_mkvtoolnix(self) -> ResultadoDeteccao:
        """Localiza o binario mkvmerge.exe em bin/mkvtoolnix, App Paths, Program Files ou PATH."""
        locais = [
            os.path.join(self.pasta_portatil(self.PASTA_MKVTOOLNIX), exe)
            for exe in self.EXES_MKVTOOLNIX
        ]
        return self._resolver(locais, self.EXES_MKVTOOLNIX, ("MKVToolNix",))

    def _resolver(
        self,
        locais_portateis: Sequence[str],
        nomes_exe: Sequence[str],
        pastas_programa: Sequence[str],
        pastas_conhecidas: Sequence[str] = (),
    ) -> ResultadoDeteccao:
        for local in locais_portateis:
            if os.path.isfile(local):
                py_path = resolver_python_venv(local)
                return ResultadoDeteccao(local, ORIGEM_PORTATIL, python_path=py_path)
        no_sistema = self._buscar_no_sistema(nomes_exe, pastas_programa, pastas_conhecidas)
        if no_sistema:
            py_path = resolver_python_venv(no_sistema)
            return ResultadoDeteccao(no_sistema, ORIGEM_SISTEMA, python_path=py_path)
        return ResultadoDeteccao("", ORIGEM_AUSENTE)

    def _buscar_no_sistema(
        self,
        nomes_exe: Sequence[str],
        pastas_programa: Sequence[str],
        pastas_conhecidas: Sequence[str] = (),
    ) -> str:
        for nome in nomes_exe:
            registrado = _consultar_app_paths(nome)
            if registrado:
                return registrado
        encontrado = self._buscar_em_pastas(pastas_conhecidas, nomes_exe)
        if encontrado:
            return encontrado
        pastas_expandidas = [
            os.path.join(raiz, pasta)
            for raiz in _raizes_programas()
            for pasta in pastas_programa
        ]
        encontrado = self._buscar_em_pastas(pastas_expandidas, nomes_exe)
        if encontrado:
            return encontrado
        for nome in nomes_exe:
            no_path = shutil.which(nome)
            if no_path:
                return os.path.abspath(no_path)
        return ""

    @staticmethod
    def _buscar_em_pastas(pastas: Sequence[str], nomes_exe: Sequence[str]) -> str:
        for pasta in pastas:
            if not os.path.isdir(pasta):
                continue
            for nome in nomes_exe:
                candidato = os.path.join(pasta, nome)
                if os.path.isfile(candidato):
                    return candidato
        return ""


def resolver_python_venv(caminho_script: str) -> str | None:
    """Localiza o interpretador python no venv adjacente ao script .py."""
    if not caminho_script or not caminho_script.lower().endswith(".py"):
        return None
    dir_script = os.path.dirname(os.path.abspath(caminho_script))
    candidatos = (
        os.path.join(dir_script, "venv", "Scripts", "python.exe"),
        os.path.join(os.path.dirname(dir_script), "venv", "Scripts", "python.exe"),
    )
    for c in candidatos:
        if os.path.isfile(c):
            return os.path.abspath(c)
    return None


def _raizes_programas() -> list[str]:
    chaves = ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432")
    raizes = [os.environ[c] for c in chaves if os.environ.get(c)]
    local_app = os.environ.get("LOCALAPPDATA")
    if local_app:
        raizes.append(os.path.join(local_app, "Programs"))
    return list(dict.fromkeys(raizes))


def _consultar_app_paths(nome_exe: str) -> str:
    """Consulta a chave App Paths do Registro do Windows (HKCU e HKLM)."""
    if os.name != "nt":
        return ""
    import winreg

    subchave = rf"Software\Microsoft\Windows\CurrentVersion\App Paths\{nome_exe}"
    for raiz in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(raiz, subchave) as chave:
                valor, _ = winreg.QueryValueEx(chave, "")
        except OSError:
            continue
        caminho = str(valor).strip().strip('"')
        if caminho and os.path.isfile(caminho):
            return caminho
    return ""
