"""Script universal para consolidar codigos de qualquer projeto para o Gemini Web.

Este utilitario consolida os codigos de qualquer projeto (Python, Java, TypeScript, etc.)
em no maximo 8 a 10 arquivos (respeitando o limite de 10 anexos do Gemini Web) e tambem
disponibiliza uma opcao unificada em arquivo unico (00_PROJETO_COMPLETO.md).
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from datetime import datetime
import os
from pathlib import Path
import sys


MAPA_LINGUAGENS: dict[str, str] = {
    "py": "python",
    "js": "javascript",
    "jsx": "jsx",
    "ts": "typescript",
    "tsx": "tsx",
    "java": "java",
    "kt": "kotlin",
    "rs": "rust",
    "go": "go",
    "cs": "csharp",
    "cpp": "cpp",
    "c": "c",
    "sql": "sql",
    "html": "html",
    "css": "css",
    "json": "json",
    "yaml": "yaml",
    "yml": "yaml",
}

EXTENSOES_PADRAO: set[str] = {
    ".py",
    ".java",
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".rs",
    ".go",
    ".cs",
    ".cpp",
    ".c",
    ".sql",
}


@dataclass(frozen=True, slots=True)
class ItemResumo:
    """Informacoes de resumo sobre um pacote processado."""

    identificador: str
    pastas_origem: tuple[str, ...]
    arquivo_saida: str
    total_arquivos: int
    total_linhas: int


@dataclass(slots=True)
class ConfiguracaoAgrupador:
    """Parametros de configuracao para consolidacao de arquivos de codigo."""

    diretorio_raiz: Path = field(default_factory=Path.cwd)
    diretorio_saida: Path = field(default_factory=lambda: Path("contexto_gemini"))
    max_itens: int = 8  # Teto padrao para caber com folga nos 10 itens do Gemini Web
    modo: str = "auto"  # 'auto' (adaptativo universal), 'camadas' ou 'pastas'
    gerar_unificado: bool = True
    incluir_testes: bool = True
    extensoes_permitidas: set[str] = field(default_factory=lambda: set(EXTENSOES_PADRAO))
    pastas_ignoradas: set[str] = field(
        default_factory=lambda: {
            "venv",
            ".venv",
            "env",
            "ENV",
            "node_modules",
            "target",
            "bin",
            "obj",
            ".gradle",
            "__pycache__",
            ".git",
            ".pytest_cache",
            ".idea",
            ".vscode",
            "build",
            "dist",
            "logs",
            "cache_capas",
            ".tox",
            ".mypy_cache",
        }
    )
    arquivos_ignorados: set[str] = field(
        default_factory=lambda: {
            ".env",
            ".env.local",
            ".env.example",
            "preferencias.json",
            "omnime.db",
            "Omnime.zip",
            "package-lock.json",
            "yarn.lock",
            "pnpm-lock.yaml",
        }
    )


class AgrupadorContexto:
    """Responsavel por escanear pastas e consolidar codigos em arquivos Markdown."""

    MAPEAMENTO_OMNIME: dict[str, list[str]] = {
        "01_raiz_e_build": [".", "packaging"],
        "02_omnime_core": ["omnime", "omnime/infra"],
        "03_domain_e_ports": ["omnime/domain", "omnime/ports"],
        "04_adapters": ["omnime/adapters"],
        "05_repositories": ["omnime/repositories"],
        "06_services": ["omnime/services"],
        "07_ui": ["omnime/presentation", "omnime/ui", "omnime/ui/ctk"],
        "08_testes": ["tests", "tests/fakes", "tests/unit"],
    }

    def __init__(self, config: ConfiguracaoAgrupador) -> None:
        self._config = config
        self._raiz = config.diretorio_raiz.resolve()
        self._saida = (
            config.diretorio_saida
            if config.diretorio_saida.is_absolute()
            else (self._raiz / config.diretorio_saida).resolve()
        )

    def _deve_ignorar_pasta(self, pasta: Path) -> bool:
        """Verifica se a pasta informada coincide com pastas ignoradas ou a saida."""
        if pasta.resolve() == self._saida:
            return True
        for parte in pasta.parts:
            if parte in self._config.pastas_ignoradas:
                return True
        if not self._config.incluir_testes:
            partes_lower = {p.lower() for p in pasta.parts}
            if {"test", "tests", "teste", "testes"} & partes_lower:
                return True
        return False

    def _deve_ignorar_arquivo(self, arquivo: Path) -> bool:
        """Verifica se o arquivo deve ser ignorado por extensao, nome ou seguranca."""
        nome = arquivo.name
        if nome in self._config.arquivos_ignorados:
            return True
        if nome.startswith((".env", ".~")):
            return True
        if arquivo.suffix.lower() not in self._config.extensoes_permitidas:
            return True
        return False

    @staticmethod
    def _obter_delimitador_markdown(conteudo: str) -> str:
        """Calcula o numero seguro de crases para nao quebrar blocos Markdown."""
        num_crases = 3
        while "`" * num_crases in conteudo:
            num_crases += 1
        return "`" * num_crases

    def _formatar_arquivo(self, arquivo: Path) -> tuple[str, int]:
        """Le o arquivo e gera a secao correspondente em Markdown."""
        caminho_relativo = arquivo.relative_to(self._raiz).as_posix()
        try:
            conteudo = arquivo.read_text(encoding="utf-8", errors="replace")
        except Exception as erro:
            conteudo = f"# Erro ao ler arquivo {caminho_relativo}: {erro}"

        linhas = conteudo.splitlines()
        total_linhas = len(linhas)
        delimitador = self._obter_delimitador_markdown(conteudo)
        ext = arquivo.suffix.lstrip(".").lower()
        linguagem = MAPA_LINGUAGENS.get(ext, ext)

        bloco = (
            f"## Arquivo: {caminho_relativo}\n"
            f"- Caminho relativo: `{caminho_relativo}`\n"
            f"- Total de linhas: {total_linhas}\n\n"
            f"{delimitador}{linguagem}\n"
            f"{conteudo}\n"
            f"{delimitador}\n\n"
            f"---\n\n"
        )
        return bloco, total_linhas

    def _coletar_arquivos_por_pasta(self) -> dict[str, list[Path]]:
        """Mapeia pastas relativas para suas listas de arquivos validos."""
        mapa: dict[str, list[Path]] = {}
        for pasta_str, subpastas, arquivos in os.walk(self._raiz):
            pasta = Path(pasta_str)
            subpastas[:] = [
                sp for sp in subpastas if not self._deve_ignorar_pasta(pasta / sp)
            ]
            if self._deve_ignorar_pasta(pasta):
                continue
            validos = sorted(
                [pasta / a for a in arquivos if not self._deve_ignorar_arquivo(pasta / a)]
            )
            if validos:
                rel = "." if pasta == self._raiz else pasta.relative_to(self._raiz).as_posix()
                mapa[rel] = validos
        return mapa

    def _eh_projeto_omnime(self) -> bool:
        """Detecta se o projeto atual e o Omnime para aplicar camadas especificas."""
        return (self._raiz / "omnime").is_dir() and (self._raiz / "Omnime.py").is_file()

    def _agrupar_adaptativo_universal(
        self, mapa_pastas: dict[str, list[Path]]
    ) -> dict[str, tuple[list[str], list[Path]]]:
        """Agrupa qualquer projeto garantindo <= max_itens de forma auto-balanceada."""
        if len(mapa_pastas) <= self._config.max_itens:
            return {
                f"{i+1:02d}_{p.replace('/', '_') if p != '.' else 'raiz'}": ([p], arqs)
                for i, (p, arqs) in enumerate(mapa_pastas.items())
            }

        # Agrupa pelo primeiro nivel de diretorio (ex: src/..., tests/..., etc.)
        grupos_primeiro_nivel: dict[str, tuple[list[str], list[Path]]] = {}
        for pasta, arqs in mapa_pastas.items():
            if pasta == ".":
                chave = "raiz"
            else:
                chave = pasta.split("/")[0]

            if chave not in grupos_primeiro_nivel:
                grupos_primeiro_nivel[chave] = ([pasta], list(arqs))
            else:
                grupos_primeiro_nivel[chave][0].append(pasta)
                grupos_primeiro_nivel[chave][1].extend(arqs)

        # Se ainda exceder o teto, funde os menores grupos ate atingir <= max_itens
        lista_grupos = [
            (chave, pastas, arqs)
            for chave, (pastas, arqs) in grupos_primeiro_nivel.items()
        ]
        while len(lista_grupos) > self._config.max_itens:
            lista_grupos.sort(key=lambda item: len(item[2]))
            menor_1 = lista_grupos.pop(0)
            menor_2 = lista_grupos.pop(0)
            nova_chave = f"{menor_1[0]}_e_{menor_2[0]}"
            novas_pastas = menor_1[1] + menor_2[1]
            novos_arqs = menor_1[2] + menor_2[2]
            lista_grupos.append((nova_chave, novas_pastas, novos_arqs))

        resultado: dict[str, tuple[list[str], list[Path]]] = {}
        for i, (chave, pastas, arqs) in enumerate(sorted(lista_grupos, key=lambda x: x[0])):
            resultado[f"{i+1:02d}_{chave}"] = (pastas, arqs)
        return resultado

    def executar(self) -> list[ItemResumo]:
        """Executa a consolidacao dos codigos e gera os arquivos na pasta de saida."""
        self._saida.mkdir(parents=True, exist_ok=True)
        mapa_pastas = self._coletar_arquivos_por_pasta()

        if self._config.modo == "pastas":
            grupos = {
                f"contexto_{p.replace('/', '_') if p != '.' else 'raiz'}": ([p], arqs)
                for p, arqs in mapa_pastas.items()
            }
        elif self._config.modo == "camadas" or (
            self._config.modo == "auto" and self._eh_projeto_omnime()
        ):
            grupos = {}
            pastas_alocadas: set[str] = set()
            for nome_grupo, pastas in self.MAPEAMENTO_OMNIME.items():
                arquivos_grupo: list[Path] = []
                pastas_presentes: list[str] = []
                for p in pastas:
                    if p in mapa_pastas:
                        arquivos_grupo.extend(mapa_pastas[p])
                        pastas_presentes.append(p)
                        pastas_alocadas.add(p)
                if arquivos_grupo:
                    grupos[nome_grupo] = (pastas_presentes, arquivos_grupo)
            for pasta_rel, arquivos in mapa_pastas.items():
                if pasta_rel not in pastas_alocadas:
                    grupos[f"extra_{pasta_rel.replace('/', '_')}"] = ([pasta_rel], arquivos)
        else:
            grupos = self._agrupar_adaptativo_universal(mapa_pastas)

        resumos: list[ItemResumo] = []
        todos_os_blocos: list[str] = []
        total_linhas_global = 0

        for nome_grupo, (pastas_origem, arquivos) in grupos.items():
            nome_arquivo = f"{nome_grupo}.md"
            caminho_saida = self._saida / nome_arquivo

            origens_str = ", ".join(f"`{p}`" for p in pastas_origem)
            blocos_grupo: list[str] = [
                f"# Contexto de Codigo: {nome_grupo}\n",
                f"- Pastas de origem: {origens_str}\n",
                f"- Total de arquivos: {len(arquivos)}\n\n",
                "---\n\n",
            ]

            linhas_grupo = 0
            for arq in arquivos:
                bloco, qtd_linhas = self._formatar_arquivo(arq)
                blocos_grupo.append(bloco)
                linhas_grupo += qtd_linhas

            conteudo_consolidado = "".join(blocos_grupo)
            caminho_saida.write_text(conteudo_consolidado, encoding="utf-8")

            resumo = ItemResumo(
                identificador=nome_grupo,
                pastas_origem=tuple(pastas_origem),
                arquivo_saida=nome_arquivo,
                total_arquivos=len(arquivos),
                total_linhas=linhas_grupo,
            )
            resumos.append(resumo)

            if self._config.gerar_unificado:
                todos_os_blocos.append(conteudo_consolidado)
                total_linhas_global += linhas_grupo

        if self._config.gerar_unificado and todos_os_blocos:
            unificado_path = self._saida / "00_PROJETO_COMPLETO.md"
            cabecalho = (
                f"# Contexto Unificado Completo do Projeto\n"
                f"- Data de geracao: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}\n"
                f"- Total de arquivos de codigo: {sum(r.total_arquivos for r in resumos)}\n"
                f"- Total de linhas: {total_linhas_global}\n\n"
                f"---\n\n"
            )
            unificado_path.write_text(
                cabecalho + "\n\n".join(todos_os_blocos), encoding="utf-8"
            )

        self._gerar_indice(resumos)
        return resumos

    def _gerar_indice(self, resumos: list[ItemResumo]) -> None:
        """Gera arquivo INDICE.md para orientacao rapida no Gemini Web."""
        indice_path = self._saida / "INDICE.md"
        data_formatada = datetime.now().strftime("%d/%m/%Y %H:%M:%S")
        total_arquivos = sum(r.total_arquivos for r in resumos)
        total_linhas = sum(r.total_linhas for r in resumos)

        linhas_tabela = [
            "| Arquivo de Contexto | Pastas Agrupadas | Arquivos | Linhas |",
            "| :--- | :--- | :---: | :---: |",
        ]
        for r in resumos:
            origem = ", ".join(r.pastas_origem)
            linhas_tabela.append(
                f"| [`{r.arquivo_saida}`]({r.arquivo_saida}) | `{origem}` | {r.total_arquivos} | {r.total_linhas} |"
            )

        conteudo_indice = (
            f"# Indice de Contexto para Gemini Web\n\n"
            f"- Data de geracao: {data_formatada}\n"
            f"- Total de arquivos de contexto: {len(resumos)} (limite maximo do Gemini Web: 10 itens)\n"
            f"- Total de arquivos de codigo: {total_arquivos}\n"
            f"- Total de linhas de codigo: {total_linhas}\n\n"
            f"## Arquivos Gerados (Compativel com upload direto no Gemini Web)\n\n"
            + "\n".join(linhas_tabela)
            + "\n\n"
            f"## Como Usar no Gemini Web\n"
            f"1. **Para enviar o projeto inteiro:** selecione os {len(resumos)} arquivos numerados e anexe todos de uma vez.\n"
            f"2. **Para enviar em 1 unico anexo:** anexe apenas [`00_PROJETO_COMPLETO.md`](00_PROJETO_COMPLETO.md).\n"
        )
        indice_path.write_text(conteudo_indice, encoding="utf-8")


def criar_argumentos() -> argparse.ArgumentParser:
    """Cria analisador de argumentos de linha de comando."""
    parser = argparse.ArgumentParser(
        description="Consolida codigos de qualquer projeto em ate 8-10 arquivos para Gemini Web."
    )
    parser.add_argument(
        "--raiz",
        type=Path,
        default=Path.cwd(),
        help="Diretorio raiz do projeto a ser consolidado (padrao: diretorio atual).",
    )
    parser.add_argument(
        "--saida",
        type=Path,
        default=Path("contexto_gemini"),
        help="Pasta de destino (padrao: contexto_gemini).",
    )
    parser.add_argument(
        "--ext",
        type=str,
        default="",
        help="Extensoes desejadas separadas por virgula (ex: .py,.java,.ts). Padrao: linguagens comuns.",
    )
    parser.add_argument(
        "--max-itens",
        type=int,
        default=8,
        help="Quantidade maxima de arquivos consolidados (padrao: 8, maximo recomendado: 10).",
    )
    parser.add_argument(
        "--modo",
        choices=["auto", "camadas", "pastas"],
        default="auto",
        help="Modo: 'auto' (adaptativo universal), 'camadas' (arquitetura) ou 'pastas' (pasta por pasta).",
    )
    parser.add_argument(
        "--sem-testes",
        action="store_true",
        help="Se informado, ignora pastas de teste.",
    )
    parser.add_argument(
        "--sem-unificado",
        action="store_true",
        help="Nao gera o arquivo unificado 00_PROJETO_COMPLETO.md.",
    )
    return parser


def main() -> int:
    """Ponto de entrada para execucao direta via terminal."""
    parser = criar_argumentos()
    args = parser.parse_args()

    extensoes = (
        {
            ext.strip() if ext.strip().startswith(".") else f".{ext.strip()}"
            for ext in args.ext.split(",")
            if ext.strip()
        }
        if args.ext
        else EXTENSOES_PADRAO
    )

    config = ConfiguracaoAgrupador(
        diretorio_raiz=args.raiz,
        diretorio_saida=args.saida,
        max_itens=args.max_itens,
        modo=args.modo,
        extensoes_permitidas=extensoes,
        incluir_testes=not args.sem_testes,
        gerar_unificado=not args.sem_unificado,
    )

    agrupador = AgrupadorContexto(config)
    resumos = agrupador.executar()

    print("=" * 65)
    print("CONSOLIDACAO DE CODIGOS CONCLUIDA (COMPATIVEL COM GEMINI WEB <= 10 ITENS)")
    print("=" * 65)
    print(f"Projeto raiz: {config.diretorio_raiz.resolve()}")
    print(f"Diretorio de saida: {config.diretorio_saida}")
    print(f"Total de arquivos gerados: {len(resumos)} (limite do Gemini: 10)")
    print(f"Total de arquivos de codigo: {sum(r.total_arquivos for r in resumos)}")
    print(f"Total de linhas: {sum(r.total_linhas for r in resumos)}")
    print("\nArquivos para anexo:")
    for r in resumos:
        print(f"  - {r.arquivo_saida:<25} ({r.total_arquivos:>2} arqs, {r.total_linhas:>5} linhas)")
    if config.gerar_unificado:
        print(f"  - {'00_PROJETO_COMPLETO.md':<25} (Opcao para anexo unico)")
    print(f"  - {'INDICE.md':<25} (Sumario geral)")
    print("=" * 65)
    return 0


if __name__ == "__main__":
    sys.exit(main())
