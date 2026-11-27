"""Script de automacao de build do Omnime para distribuicao Windows (Arquitetura Sidecar)."""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
from typing import Optional

DIRETORIO_RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKENDS_BUILD = ("ctk", "pyside6")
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
    ui_backend: str = "pyside6",
) -> list[str]:
    """Monta o comando de execucao do PyInstaller sem --add-binary (Mera Agregacao GPL/LGPL)."""
    backend = str(ui_backend or "ctk").strip().lower()
    if backend not in BACKENDS_BUILD:
        raise ValueError(f"Backend UI desconhecido para build: {ui_backend!r}")
    if backend == "pyside6" and modo_onefile:
        raise ValueError(
            "Violacao de conformidade LGPLv3: backend 'pyside6' exige distribuicao --onedir "
            "para preservar ligacao dinamica das DLLs Qt."
        )

    raiz = diretorio_raiz or DIRETORIO_RAIZ
    pyinstaller = obter_pyinstaller_exec(raiz)
    script_alvo = os.path.join(raiz, "Omnime.py")
    env_example = os.path.join(raiz, ".env.example")
    modo_flag = "--onefile" if modo_onefile else "--onedir"

    cmd = [
        pyinstaller,
        "--noconfirm",
        modo_flag,
        "--windowed",
        "--name",
        "Omnime",
        "--distpath",
        os.path.join(raiz, "dist"),
        "--workpath",
        os.path.join(raiz, "build"),
        "--specpath",
        os.path.join(raiz, "packaging"),
    ]
    if backend == "ctk":
        cmd.extend(["--collect-data", "customtkinter"])
    else:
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
    ui_backend: str = "pyside6",
) -> str:
    """Monta a estrutura de pastas sidecar da distribuicao em dist/ com a pasta bin/ e LEIA-ME."""
    _ = ui_backend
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
            "nenhum utilitario externo (MKVToolNix, MPC-HC, TradutorLegendas) e embutido\n"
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
    ui_backend: str = "pyside6",
) -> None:
    """Executa o empacotamento completo do Omnime gerando pasta dist com estrutura Sidecar."""
    desproteger_arquivos_dist(os.path.join(DIRETORIO_RAIZ, "dist"))
    cmd = montar_comando_pyinstaller(modo_onefile=modo_onefile, ui_backend=ui_backend)
    validar_comando_sem_binarios_terceiros(cmd)

    modo_desc = "--onefile" if modo_onefile else "--onedir"
    print(f"[BUILD] Empacotando Omnime ({modo_desc}, --windowed, ui={ui_backend})...")
    subprocess.run(cmd, cwd=DIRETORIO_RAIZ, check=True)

    pasta_final = montar_distribuicao_sidecar(
        DIRETORIO_RAIZ,
        modo_onefile=modo_onefile,
        incluir_preferencias=incluir_preferencias,
        ui_backend=ui_backend,
    )
    print(f"[BUILD] Distribuicao Sidecar concluida com sucesso em: {pasta_final}")


def main() -> None:
    """Interpreta argumentos de linha de comando e inicia a compilacao."""
    parser = argparse.ArgumentParser(description="Automacao de Build Desktop do Omnime (.exe)")
    parser.add_argument(
        "--onefile",
        action="store_true",
        help="Gera um unico executavel portatil em vez da distribuicao padrao onedir.",
    )
    parser.add_argument(
        "--incluir-preferencias",
        action="store_true",
        help="Inclui preferencias.json existente na pasta de distribuicao (nunca copia .env).",
    )
    parser.add_argument(
        "--ui",
        choices=BACKENDS_BUILD,
        default="pyside6",
        help="Backend de interface alvo do pacote (ctk ou pyside6).",
    )
    args = parser.parse_args()
    compilar_executavel(
        modo_onefile=args.onefile,
        incluir_preferencias=args.incluir_preferencias,
        ui_backend=args.ui,
    )


if __name__ == "__main__":
    main()
