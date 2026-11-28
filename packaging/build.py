"""Script de automacao de build do Omnime para distribuicao Windows (Arquitetura Sidecar)."""
from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import zipfile
from typing import Optional

DIRETORIO_RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODULOS_QT_OCIOSOS: tuple[str, ...] = (
    "PySide6.Qt3DAnimation",
    "PySide6.Qt3DCore",
    "PySide6.Qt3DExtras",
    "PySide6.Qt3DInput",
    "PySide6.Qt3DLogic",
    "PySide6.Qt3DRender",
    "PySide6.QtBluetooth",
    "PySide6.QtCharts",
    "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets",
    "PySide6.QtNfc",
    "PySide6.QtPdf",
    "PySide6.QtPdfWidgets",
    "PySide6.QtPositioning",
    "PySide6.QtQml",
    "PySide6.QtQuick",
    "PySide6.QtQuickWidgets",
    "PySide6.QtSensors",
    "PySide6.QtSerialPort",
    "PySide6.QtSql",
    "PySide6.QtTest",
    "PySide6.QtWebChannel",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
)
_ARQUIVOS_SENSIVEIS_RELEASE = frozenset({".env", "preferencias.json"})
_EXTENSOES_DADOS_LOCAIS = (".db", ".db-wal", ".db-shm", ".db-journal", ".log")
_PASTAS_DADOS_LOCAIS = frozenset({
    "logs",
    "cache_capas",
    "qbittorrent_profile",
    "biblioteca",
    "__pycache__",
})


def _obter_versao_build() -> str:
    try:
        from omnime.versao import InfoVersao

        return str(InfoVersao.NUMERO)
    except Exception:
        return "1.7.0"


def obter_pyinstaller_exec(diretorio_raiz: Optional[str] = None) -> str:
    """Localiza o binario do PyInstaller no ambiente virtual ou no PATH do sistema."""
    raiz = diretorio_raiz or DIRETORIO_RAIZ
    no_venv = os.path.join(raiz, "venv", "Scripts", "pyinstaller.exe")
    if os.path.isfile(no_venv):
        return no_venv
    return "pyinstaller"


def montar_comando_pyinstaller(
    modo_onefile: bool = False,
    diretorio_raiz: Optional[str] = None,
) -> list[str]:
    """Monta o comando de execucao do PyInstaller sem --add-binary (Mera Agregacao GPL/LGPL)."""
    if modo_onefile:
        raise ValueError(
            "Violacao de conformidade LGPLv3: PySide6 exige distribuicao --onedir "
            "para preservar ligacao dinamica das DLLs Qt."
        )

    raiz = diretorio_raiz or DIRETORIO_RAIZ
    pyinstaller = obter_pyinstaller_exec(raiz)
    script_alvo = os.path.join(raiz, "Omnime.py")
    env_example = os.path.join(raiz, ".env.example")
    icone_app = os.path.join(raiz, "assets", "omnime.ico")

    cmd = [
        pyinstaller,
        "--noconfirm",
        "--onedir",
        "--windowed",
        "--name",
        "Omnime",
        "--hidden-import",
        "omnime.ui.pyside6.app",
        "--distpath",
        os.path.join(raiz, "dist"),
        "--workpath",
        os.path.join(raiz, "build"),
        "--specpath",
        os.path.join(raiz, "packaging"),
    ]
    if os.path.isfile(icone_app):
        cmd.extend(["--icon", icone_app])

    for modulo in MODULOS_QT_OCIOSOS:
        cmd.extend(["--exclude-module", modulo])

    if os.path.isfile(env_example):
        cmd.extend(["--add-data", f"{env_example};."])

    cmd.append(script_alvo)
    return cmd


def validar_comando_sem_binarios_terceiros(cmd: list[str]) -> None:
    """Garante conformidade GPL certificando que nenhum binario utilitario e embutido no executavel."""
    if "--add-binary" in cmd:
        raise ValueError("Violacao de conformidade GPL: --add-binary nao deve ser utilizado no Omnime.exe.")


def montar_distribuicao_sidecar(
    diretorio_base: str,
    modo_onefile: bool = False,
    incluir_preferencias: bool = False,
) -> str:
    """Monta a estrutura de pastas sidecar da distribuicao em dist/ com a pasta bin/ e LEIA-ME."""
    pasta_dist = (
        os.path.join(diretorio_base, "dist", "Omnime")
        if not modo_onefile
        else os.path.join(diretorio_base, "dist")
    )
    pasta_bin = os.path.join(pasta_dist, "bin")
    os.makedirs(pasta_bin, exist_ok=True)

    leia_me = os.path.join(pasta_bin, "LEIA-ME.txt")
    with open(leia_me, "w", encoding="utf-8") as arq:
        arq.write(
            "Omnime - Pasta de Ferramentas Auxiliares (Sidecar)\n"
            "===================================================\n\n"
            "De acordo com os termos de licenciamento da GPLv2/GPLv3 (Mera Agregacao),\n"
            "nenhum utilitario externo (qBittorrent, MKVToolNix, MPC-HC, TradutorDeLegendas) e embutido\n"
            "dentro do executavel Omnime.exe.\n\n"
            "Esta pasta 'bin/' e o local onde as versoes portateis residem de forma\n"
            "independente. O usuario pode substituir ou atualizar qualquer utilitario\n"
            "a qualquer momento ou apontar caminhos alternativos nas Configuracoes.\n"
        )

    env_example_origem = os.path.join(diretorio_base, ".env.example")
    env_example_dest = os.path.join(pasta_dist, ".env.example")
    if os.path.isfile(env_example_origem) and not os.path.isfile(env_example_dest):
        shutil.copy2(env_example_origem, env_example_dest)

    licenses_origem = os.path.join(diretorio_base, "LICENSES")
    licenses_dest = os.path.join(pasta_dist, "LICENSES")
    if os.path.isdir(licenses_origem):
        shutil.copytree(licenses_origem, licenses_dest, dirs_exist_ok=True)

    if incluir_preferencias:
        pref_origem = os.path.join(diretorio_base, "preferencias.json")
        pref_dest = os.path.join(pasta_dist, "preferencias.json")
        if os.path.isfile(pref_origem):
            shutil.copy2(pref_origem, pref_dest)

    return pasta_dist


def _deve_incluir_na_release(rel_parts: tuple[str, ...], eh_dir: bool = False) -> bool:
    if not rel_parts:
        return True
    topo = rel_parts[0].lower()
    nome = rel_parts[-1].lower()
    if topo in _PASTAS_DADOS_LOCAIS:
        return False
    if any(parte.lower() == "__pycache__" for parte in rel_parts):
        return False
    if nome in _ARQUIVOS_SENSIVEIS_RELEASE or nome.endswith(_EXTENSOES_DADOS_LOCAIS):
        return False
    if topo == "bin":
        if eh_dir:
            return len(rel_parts) == 1
        return len(rel_parts) == 2 and nome == "leia-me.txt"
    return True


def _calcular_sha256_streaming(caminho: str) -> str:
    digest = hashlib.sha256()
    with open(caminho, "rb") as arq:
        while pedaco := arq.read(65536):
            digest.update(pedaco)
    return digest.hexdigest().lower()


def empacotar_zip_release(
    diretorio_base: str,
    versao: Optional[str] = None,
) -> tuple[str, str]:
    """Empacota dist/Omnime/ em Omnime-v{versao}-win64.zip limpo e gera dist/SHA256SUMS.txt."""
    ver = (versao or _obter_versao_build()).strip().lstrip("vV")
    pasta_dist_raiz = os.path.join(diretorio_base, "dist")
    pasta_app = os.path.join(pasta_dist_raiz, "Omnime")
    if not os.path.isdir(pasta_app):
        raise FileNotFoundError(f"Diretorio compilado nao encontrado: {pasta_app}")

    nome_zip = f"Omnime-v{ver}-win64.zip"
    caminho_zip = os.path.join(pasta_dist_raiz, nome_zip)
    caminho_zip_tmp = f"{caminho_zip}.tmp"

    with zipfile.ZipFile(caminho_zip_tmp, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for raiz, dirs, files in os.walk(pasta_app):
            rel_dir = os.path.relpath(raiz, pasta_app)
            parts_dir = () if rel_dir == "." else tuple(rel_dir.split(os.sep))
            dirs[:] = [
                d for d in sorted(dirs) if _deve_incluir_na_release(parts_dir + (d,), eh_dir=True)
            ]
            for arq in sorted(files):
                parts_arq = parts_dir + (arq,)
                if not _deve_incluir_na_release(parts_arq, eh_dir=False):
                    continue
                caminho_orig = os.path.join(raiz, arq)
                arcname = "/".join(("Omnime", *parts_arq))
                zf.write(caminho_orig, arcname)

    if os.path.isfile(caminho_zip):
        os.remove(caminho_zip)
    os.replace(caminho_zip_tmp, caminho_zip)

    sha256_zip = _calcular_sha256_streaming(caminho_zip)
    caminho_sums = os.path.join(pasta_dist_raiz, "SHA256SUMS.txt")
    with open(caminho_sums, "w", encoding="utf-8") as arq:
        arq.write(f"{sha256_zip}  {nome_zip}\n")

    return caminho_zip, caminho_sums


def desproteger_arquivos_dist(pasta_dist: str) -> None:
    """Remove atributos de somente-leitura que impedem o PyInstaller de limpar a pasta dist."""
    if not os.path.isdir(pasta_dist):
        return
    import stat

    for root, dirs, files in os.walk(pasta_dist):
        for nome in (*dirs, *files):
            try:
                os.chmod(os.path.join(root, nome), stat.S_IWRITE)
            except OSError:
                pass


def compilar_executavel(
    modo_onefile: bool = False,
    incluir_preferencias: bool = False,
    empacotar_release: bool = False,
) -> None:
    """Executa o empacotamento completo do Omnime gerando pasta dist com estrutura Sidecar."""
    desproteger_arquivos_dist(os.path.join(DIRETORIO_RAIZ, "dist"))
    cmd = montar_comando_pyinstaller(modo_onefile=modo_onefile)
    validar_comando_sem_binarios_terceiros(cmd)

    modo_desc = "--onefile" if modo_onefile else "--onedir"
    print(f"[BUILD] Empacotando Omnime ({modo_desc}, --windowed, PySide6)...")
    subprocess.run(cmd, cwd=DIRETORIO_RAIZ, check=True)

    pasta_final = montar_distribuicao_sidecar(
        DIRETORIO_RAIZ,
        modo_onefile=modo_onefile,
        incluir_preferencias=incluir_preferencias,
    )
    print(f"[BUILD] Distribuicao Sidecar concluida com sucesso em: {pasta_final}")
    if empacotar_release:
        caminho_zip, caminho_sums = empacotar_zip_release(DIRETORIO_RAIZ)
        print(f"[BUILD] Pacote de release gerado: {caminho_zip}")
        print(f"[BUILD] Checksums SHA-256 gravados em: {caminho_sums}")


def main() -> None:
    """Interpreta argumentos de linha de comando e inicia a compilacao."""
    parser = argparse.ArgumentParser(description="Automacao de Build Desktop do Omnime (.exe)")
    parser.add_argument(
        "--onefile",
        action="store_true",
        help="Rejeitado por conformidade LGPLv3 (PySide6 exige --onedir).",
    )
    parser.add_argument(
        "--incluir-preferencias",
        action="store_true",
        help="Inclui preferencias.json existente na pasta de distribuicao (nunca copia .env).",
    )
    parser.add_argument(
        "--pacote-release",
        action="store_true",
        help="Empacota dist/Omnime em .zip limpo de release e gera SHA256SUMS.txt.",
    )
    args = parser.parse_args()
    compilar_executavel(
        modo_onefile=args.onefile,
        incluir_preferencias=args.incluir_preferencias,
        empacotar_release=args.pacote_release,
    )


if __name__ == "__main__":
    main()
