# Especificacao Tecnica: Contrato CLI Headless (`TradutorLegendas26` <-> `Omnime`)

Este documento define o contrato formal de comunicacao entre o **Omnime** (chamador via `TradutorLegendasCliAdapter`) e o **TradutorLegendas26** (executado em modo `--headless` sem inicializar o CustomTkinter).

---

## 1. Principio de Design no `TradutorLegendas26`

Conforme documentado no `AGENTS.md`, a classe `OrquestradorTraducoes` (`tradutor/orquestrador.py`) ja e 100% desacoplada da camada `InterfaceGrafica` (`tradutor/interface.py`), comunicando-se exclusivamente por callbacks (`log_cb`, `progress_cb`, `ask_overwrite_cb`, `finish_cb`).

Portanto, a adicao do modo CLI **nao altera nenhuma regra de negocio existente**:
- Se o executavel/script for iniciado **sem argumentos** (duplo clique ou `python TradutorLegendas26.py`), ele abre a `InterfaceGrafica` normalmente.
- Se for iniciado com `--headless` (ou com argumentos de linha de comando), o `TradutorLegendas26.py` desvia o fluxo para `tradutor/cli.py`, que instancia o `OrquestradorTraducoes` diretamente, injeta callbacks silenciosos/estruturados e devolve um JSON de resultado ao final.

---

## 2. Argumentos de Linha de Comando (`argparse`)

Exemplo de chamada disparada pelo Omnime:

```powershell
TradutorLegendas26.exe --headless ^
  --input "D:\Torrents\Complete\[SubsPlease] Tensei Shitara Ken Deshita - 05 (1080p) [A1B2C3D4].mkv" ^
  --output-dir "E:\Biblioteca\Animes\Tensei Shitara Ken Deshita" ^
  --src auto ^
  --dest pt ^
  --anime-title "Tensei Shitara Ken Deshita" ^
  --anilist-id 139587 ^
  --skip-if-target-exists ^
  --overwrite ^
  --json-output
```

### Tabela de Parametros

| Argumento | Tipo | Obrigatorio | Padrao | Descricao |
|---|---|---|---|---|
| `--headless` | Flag | Sim (para CLI) | `False` | Ativa a execucao sem interface grafica (CustomTkinter nao e importado/inicializado). |
| `--input`, `-i` | `str` (Path) | Sim | - | Caminho absoluto do arquivo `.mkv`, `.mp4`, `.srt` ou `.ass` de entrada. |
| `--output-dir`, `-o` | `str` (Path) | Nao | Pasta do `--input` | Diretorio onde o arquivo final (`<nome>_PT.mkv`) sera gravado. Essencial para nao conflitar com o seeding do qBittorrent. |
| `--src`, `-s` | `str` | Nao | `auto` | Idioma de origem (ex.: `auto`, `en`, `eng`, `ja`, `jpn`, `es`). |
| `--dest`, `-d` | `str` | Nao | `pt` | Idioma de destino aceito pelo `googletrans` (ex.: `pt`, `en`, `es`). O `TradutorLegendasCliAdapter` normaliza `pt-br`, `pt_br` e `por` para `pt`. |
| `--anime-title` | `str` | Nao | `None` | Titulo canonico do anime fornecido pelo Omnime. Quando informado, substitui a heuristica `limpar_nome_anime()` na resolucao e auto-alimentacao do glossario. |
| `--anilist-id` | `int` | Nao | `None` | ID exato do anime no AniList. Permite ao `tradutor/anilist.py` buscar os personagens diretamente pelo ID sem ambiguidade de busca textual. |
| `--skip-if-target-exists` | Flag | Nao | `False` | Se o contêiner de video ja possuir uma trilha de legenda no idioma `--dest`, encerra imediatamente com `exit code 2` sem retraduzir. |
| `--keep-external-sub` | Flag | Nao | `False` | Mantem o arquivo `.srt`/`.ass` traduzido salvo ao lado do video final. |
| `--enable-whisper` | Flag | Nao | `False` | Habilita o fallback de transcricao de audio via `MotorWhisperfile` caso o video nao possua nenhuma trilha de legenda embutida. |
| `--overwrite`, `-y` | Flag | Nao | `False` | Responde `True` automaticamente ao `ask_overwrite_cb` caso o arquivo de saida ja exista no destino. |
| `--json-output` | Flag | Nao | `False` | Emite na ultima linha do `stdout` um objeto JSON unificado contendo os metadados da execucao. |

---

## 3. Codigos de Saida Padronizados (`Exit Codes`)

Para que o scheduler do **Omnime** saiba exatamente se deve marcar o episodio como concluido, agendar uma nova tentativa (retry) ou alertar o usuario, o `tradutor/cli.py` deve utilizar os seguintes codigos de retorno (`sys.exit(code)`):

| Exit Code | Constante (`IntEnum`) | Significado | Acao do Omnime (`TradutorLegendasCliAdapter`) |
|---|---|---|---|
| `0` | `SUCESSO` | Legenda traduzida e arquivo `.mkv` final gerado com sucesso. | Marca episodio como `Concluido` e registra `processed_file_path`. |
| `2` | `IGNORADO_IDIOMA_EXISTENTE` | O arquivo `.mkv` ja possui trilha de legenda no idioma de destino (`--skip-if-target-exists`). | Marca episodio como `Concluido` usando o proprio arquivo ou copiando-o para a biblioteca. |
| `3` | `ERRO_REDE_OU_DISJUNTOR` | Falha temporaria de rede ou `ExcecaoDisjuntorAberto` (Google Translate rate limit). | Mantem episodio em fila de pos-processamento e agenda retry com backoff (ex.: +15 min). |
| `4` | `SEM_LEGENDA_DISPONIVEL` | O MKV nao possui legendas embutidas e `--enable-whisper` esta desativado. | Marca aviso no card do episodio (`Sem legenda base / Raw`) ou aciona busca alternativa. |
| `5` | `DEPENDENCIA_AUSENTE` | `mkvmerge`, `mkvextract` ou `whisperfile` nao encontrado. | Pausa a fila de pos-processamento e notifica erro de configuracao de ambiente. |
| `1` | `ERRO_FATAL_ARQUIVO` | Arquivo de entrada inexistente, corrompido ou erro de permissao de disco. | Marca episodio com erro permanente e registra no log. |

---

## 4. Contrato do Payload JSON (`--json-output`)

Quando `--json-output` e informado, todos os logs normais de progresso sao direcionados para o `stderr` (e para o arquivo de log rotativo do `TradutorLegendas26`), deixando o `stdout` limpo para emitir **exatamente um documento JSON** ao final da execucao:

```json
{
  "status": "SUCESSO",
  "exit_code": 0,
  "input_path": "D:\\Torrents\\Complete\\[SubsPlease] Tensei Shitara Ken Deshita - 05 (1080p).mkv",
  "output_video_path": "E:\\Biblioteca\\Animes\\Tensei Shitara Ken Deshita\\[SubsPlease] Tensei Shitara Ken Deshita - 05 (1080p)_PT.mkv",
  "output_subtitle_path": null,
  "source_lang_detected": "eng",
  "target_lang": "pt",
  "anime_title_used": "Tensei Shitara Ken Deshita",
  "glossary_terms_count": 48,
  "used_whisper_transcription": false,
  "elapsed_seconds": 14.82,
  "error_message": null
}
```

---

## 5. Esqueleto de Implementacao para o `TradutorLegendas26` (`tradutor/cli.py`)

Abaixo esta a estrutura de referencia para integrar no repositorio `TradutorLegendas26`, respeitando as convencoes do `AGENTS.md` (Value Objects imutaveis, isolamento de processos no Windows e zero dependencia de UI no modo headless):

```python
# tradutor/cli.py
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from dataclasses import asdict, dataclass
from enum import IntEnum
from typing import Optional


class CodigoSaidaCli(IntEnum):
    SUCESSO = 0
    ERRO_FATAL_ARQUIVO = 1
    IGNORADO_IDIOMA_EXISTENTE = 2
    ERRO_REDE_OU_DISJUNTOR = 3
    SEM_LEGENDA_DISPONIVEL = 4
    DEPENDENCIA_AUSENTE = 5


@dataclass(frozen=True, slots=True)
class ResultadoExecucaoCli:
    status: str
    exit_code: int
    input_path: str
    output_video_path: Optional[str]
    output_subtitle_path: Optional[str]
    source_lang_detected: Optional[str]
    target_lang: str
    anime_title_used: Optional[str]
    used_whisper_transcription: bool
    elapsed_seconds: float
    error_message: Optional[str] = None


def construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="TradutorLegendas26",
        description="Interface de linha de comando (Headless) do Tradutor de Legendas.",
    )
    parser.add_argument("--headless", action="store_true", help="Executa sem interface grafica.")
    parser.add_argument("-i", "--input", required=True, help="Caminho do arquivo de video ou legenda.")
    parser.add_argument("-o", "--output-dir", default=None, help="Diretorio de saida opcional.")
    parser.add_argument("-s", "--src", default="auto", help="Idioma de origem (padrao: auto).")
    parser.add_argument("-d", "--dest", default="pt-br", help="Idioma de destino (padrao: pt-br).")
    parser.add_argument("--anime-title", default=None, help="Titulo canonico do anime para o glossario.")
    parser.add_argument("--anilist-id", type=int, default=None, help="ID do anime no AniList.")
    parser.add_argument(
        "--skip-if-target-exists",
        action="store_true",
        help="Retorna codigo 2 se o video ja possuir legenda no idioma de destino.",
    )
    parser.add_argument("--keep-external-sub", action="store_true", help="Mantem arquivo de legenda externo.")
    parser.add_argument("--enable-whisper", action="store_true", help="Ativa transcricao Whisperfile se sem legenda.")
    parser.add_argument("-y", "--overwrite", action="store_true", help="Sobrescreve arquivos de saida sem perguntar.")
    parser.add_argument("--json-output", action="store_true", help="Imprime JSON de resultado no stdout.")
    return parser
```

---

## 6. Esqueleto do Adaptador no `Omnime` (`TradutorLegendasCliAdapter`)

No lado do **Omnime**, a implementacao da porta `PostProcessorPort` encapsula a chamada `subprocess.run` com protecao de janela no Windows (`CREATE_NO_WINDOW`):

```python
# omnime/adapters/tradutor_cli_adapter.py
from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True, slots=True)
class PostProcessRequest:
    input_mkv_path: str
    output_dir: str
    canonical_anime_title: str
    anilist_id: Optional[int] = None
    target_lang: str = "pt-br"
    enable_whisper: bool = False


@dataclass(frozen=True, slots=True)
class PostProcessResult:
    success: bool
    skipped_already_exists: bool
    should_retry: bool
    output_video_path: Optional[str]
    error_message: Optional[str]


class TradutorLegendasCliAdapter:
    """Adaptador que invoca o TradutorLegendas26 como processo independente via CLI."""

    def __init__(self, executable_path: str, python_venv_path: Optional[str] = None) -> None:
        self._executable_path = executable_path
        self._python_venv_path = python_venv_path

    def processar_episodio(self, req: PostProcessRequest) -> PostProcessResult:
        cmd = self._montar_comando(req)
        creation_flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0

        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            creationflags=creation_flags,
            check=False,
        )

        payload = self._extrair_json_stdout(proc.stdout)
        output_video = payload.get("output_video_path") if payload else None
        error_msg = payload.get("error_message") if payload else (proc.stderr.strip() or None)

        if proc.returncode == 0:
            return PostProcessResult(
                success=True,
                skipped_already_exists=False,
                should_retry=False,
                output_video_path=output_video,
                error_message=None,
            )
        if proc.returncode == 2:
            return PostProcessResult(
                success=True,
                skipped_already_exists=True,
                should_retry=False,
                output_video_path=req.input_mkv_path,
                error_message=None,
            )
        if proc.returncode == 3:
            return PostProcessResult(
                success=False,
                skipped_already_exists=False,
                should_retry=True,
                output_video_path=None,
                error_message=error_msg or "Disjuntor aberto ou falha temporaria de rede.",
            )

        return PostProcessResult(
            success=False,
            skipped_already_exists=False,
            should_retry=False,
            output_video_path=None,
            error_message=error_msg or f"Falha no pos-processamento (exit code {proc.returncode}).",
        )

    @staticmethod
    def _normalizar_idioma_destino(target_lang: str) -> str:
        limpo = (target_lang or "").strip().lower()
        if not limpo:
            return "pt"
        mapa = {"pt-br": "pt", "pt_br": "pt", "por": "pt", "eng": "en", "spa": "es", "jpn": "ja"}
        return mapa.get(limpo, limpo)

    def _montar_comando(self, req: PostProcessRequest) -> list[str]:
        if self._python_venv_path:
            base_cmd = [self._python_venv_path, self._executable_path]
        else:
            base_cmd = [self._executable_path]

        cmd = base_cmd + [
            "--headless",
            "--input", req.input_mkv_path,
            "--output-dir", req.output_dir,
            "--dest", self._normalizar_idioma_destino(req.target_lang),
            "--anime-title", req.canonical_anime_title,
            "--json-output",
        ]
        if req.skip_if_target_exists:
            cmd.append("--skip-if-target-exists")
        if req.overwrite:
            cmd.append("--overwrite")
        if req.anilist_id is not None:
            cmd.extend(["--anilist-id", str(req.anilist_id)])
        if req.enable_whisper:
            cmd.append("--enable-whisper")
        return cmd

    @staticmethod
    def _extrair_json_stdout(stdout: str) -> Optional[dict]:
        for linha in reversed(stdout.splitlines()):
            linha_limpa = linha.strip()
            if linha_limpa.startswith("{") and linha_limpa.endswith("}"):
                try:
                    return json.loads(linha_limpa)
                except json.JSONDecodeError:
                    continue
        return None
```