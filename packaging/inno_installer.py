"""Helpers puros de staging, compilacao Inno Setup e manifesto SHA256SUMS multi-artefato."""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
from collections.abc import Callable, Sequence


def localizar_iscc(caminho_custom: str | None = None) -> str | None:
    """Localiza o compilador de linha de comando do Inno Setup (ISCC.exe)."""
    if caminho_custom and os.path.isfile(caminho_custom):
        return os.path.abspath(caminho_custom)

    no_path = shutil.which("iscc") or shutil.which("ISCC.exe")
    if no_path:
        return os.path.abspath(no_path)

    candidatos = (
        os.path.join(os.environ.get("ProgramFiles(x86)", ""), "Inno Setup 6", "ISCC.exe"),
        os.path.join(os.environ.get("ProgramFiles", ""), "Inno Setup 6", "ISCC.exe"),
        os.path.join(os.environ.get("LocalAppData", ""), "Programs", "Inno Setup 6", "ISCC.exe"),
    )
    for candidato in candidatos:
        if candidato and os.path.isfile(candidato):
            return os.path.abspath(candidato)
    return None


def calcular_sha256_arquivo(caminho: str) -> str:
    """Calcula digest SHA-256 em streaming sem carregar artefatos grandes em RAM."""
    digest = hashlib.sha256()
    with open(caminho, "rb") as arq:
        while pedaco := arq.read(65536):
            digest.update(pedaco)
    return digest.hexdigest().lower()


def gravar_sha256sums(
    pasta_dist: str,
    caminhos_artefatos: Sequence[str],
    nome_arquivo: str = "SHA256SUMS.txt",
) -> str:
    """Gera SHA256SUMS.txt atomicamente para um ou mais artefatos da release."""
    os.makedirs(pasta_dist, exist_ok=True)
    existentes = [os.path.abspath(c) for c in caminhos_artefatos if c and os.path.isfile(c)]
    ordenados = sorted(existentes, key=lambda p: os.path.basename(p).lower())
    linhas = [
        f"{calcular_sha256_arquivo(caminho)}  {os.path.basename(caminho)}\n"
        for caminho in ordenados
    ]
    destino = os.path.join(pasta_dist, nome_arquivo)
    temp = f"{destino}.tmp"
    with open(temp, "w", encoding="utf-8") as arq:
        arq.writelines(linhas)
    os.replace(temp, destino)
    return destino


def preparar_staging_release(
    pasta_app: str,
    pasta_staging: str,
    filtro_inclusao: Callable[[tuple[str, ...], bool], bool],
) -> str:
    """Monta copia limpa de dist/Omnime filtrando dados locais, segredos e binarios sidecar."""
    if not os.path.isdir(pasta_app):
        raise FileNotFoundError(f"Diretorio compilado nao encontrado: {pasta_app}")

    staging_abs = os.path.abspath(pasta_staging)
    if os.path.exists(staging_abs):
        shutil.rmtree(staging_abs, ignore_errors=True)
    os.makedirs(staging_abs, exist_ok=True)

    for raiz, dirs, files in os.walk(pasta_app):
        rel_dir = os.path.relpath(raiz, pasta_app)
        parts_dir = () if rel_dir == "." else tuple(rel_dir.split(os.sep))
        dirs[:] = [d for d in sorted(dirs) if filtro_inclusao(parts_dir + (d,), True)]
        destino_dir = staging_abs if not parts_dir else os.path.join(staging_abs, *parts_dir)
        os.makedirs(destino_dir, exist_ok=True)
        for arq in sorted(files):
            parts_arq = parts_dir + (arq,)
            if not filtro_inclusao(parts_arq, False):
                continue
            shutil.copy2(os.path.join(raiz, arq), os.path.join(destino_dir, arq))

    return staging_abs


def montar_comando_iscc(
    iscc_exec: str,
    script_iss: str,
    versao: str,
    source_dir: str,
    output_dir: str,
    icone_path: str | None = None,
) -> list[str]:
    """Monta argumentos deterministas para compilacao via ISCC com versao do InfoVersao."""
    ver_limpa = str(versao or "").strip().lstrip("vV")
    cmd = [
        iscc_exec,
        f"/DAppVersion={ver_limpa}",
        f"/DSourceDir={os.path.abspath(source_dir)}",
        f"/DOutputDir={os.path.abspath(output_dir)}",
    ]
    if icone_path and os.path.isfile(icone_path):
        cmd.append(f"/DSetupIcon={os.path.abspath(icone_path)}")
    cmd.append(os.path.abspath(script_iss))
    return cmd


def compilar_instalador_inno(
    diretorio_base: str,
    versao: str,
    filtro_inclusao: Callable[[tuple[str, ...], bool], bool],
    iscc_exec: str | None = None,
) -> str:
    """Compila Omnime-v{versao}-Setup.exe usando staging limpo e script Inno Setup."""
    executavel_iscc = localizar_iscc(iscc_exec)
    if not executavel_iscc:
        raise FileNotFoundError(
            "Compilador do Inno Setup (ISCC.exe) nao encontrado. "
            "Instale com: winget install JRSoftware.InnoSetup"
        )

    ver_limpa = str(versao or "").strip().lstrip("vV")
    pasta_dist = os.path.join(diretorio_base, "dist")
    pasta_app = os.path.join(pasta_dist, "Omnime")
    pasta_staging = os.path.join(diretorio_base, "build", "inno_staging")
    script_iss = os.path.join(diretorio_base, "packaging", "omnime_setup.iss")
    if not os.path.isfile(script_iss):
        raise FileNotFoundError(f"Script Inno Setup nao encontrado: {script_iss}")

    icone_app = os.path.join(diretorio_base, "assets", "omnime.ico")
    setup_esperado = os.path.join(pasta_dist, f"Omnime-v{ver_limpa}-Setup.exe")

    try:
        preparar_staging_release(pasta_app, pasta_staging, filtro_inclusao)
        cmd = montar_comando_iscc(
            iscc_exec=executavel_iscc,
            script_iss=script_iss,
            versao=ver_limpa,
            source_dir=pasta_staging,
            output_dir=pasta_dist,
            icone_path=icone_app,
        )
        subprocess.run(cmd, cwd=diretorio_base, check=True)
    finally:
        if os.path.exists(pasta_staging):
            shutil.rmtree(pasta_staging, ignore_errors=True)

    if not os.path.isfile(setup_esperado):
        raise FileNotFoundError(f"Instalador esperado nao foi gerado: {setup_esperado}")
    return setup_esperado
