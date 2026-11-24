"""Utilitarios de caminhos, pastas e normalizacao de nomes para o pipeline."""
from __future__ import annotations

import os
import re
import shutil
from typing import Optional

from ..domain.formatadores import parse_iso_utc as parse_iso_utc

NOME_PASTA_TEMP_DOWNLOADS = "_temp_downloads"


def esta_dentro_de(caminho: str, diretorio_base: str) -> bool:
    """Verifica se um caminho esta localizado dentro do diretorio base de forma segura."""
    if not caminho or not diretorio_base:
        return False
    try:
        c_abs = os.path.normcase(os.path.abspath(caminho))
        d_abs = os.path.normcase(os.path.abspath(diretorio_base))
        return os.path.commonpath([c_abs, d_abs]) == d_abs
    except ValueError:
        return False


def pode_modificar_arquivo_biblioteca(
    processed_path: Optional[str], raw_path: Optional[str], library_dir: str
) -> tuple[bool, Optional[str]]:
    """Valida se o arquivo processado pode ser excluido/renomeado sem violar seed ou sair da biblioteca.

    Retorna (pode_modificar: bool, motivo_bloqueio: Optional[str]).
    """
    if not processed_path:
        return True, None
    proc_abs = os.path.normcase(os.path.abspath(processed_path))
    raw_abs = os.path.normcase(os.path.abspath(raw_path)) if raw_path else None
    if raw_abs and proc_abs == raw_abs:
        return False, "arquivo aponta para o torrent em seed."
    if not esta_dentro_de(proc_abs, library_dir):
        return False, "arquivo fora da pasta da Biblioteca."
    return True, None


def copiar_video_para_biblioteca(origem_path: str, pasta_destino: str) -> str:
    """Copia o arquivo de video para a pasta de destino na biblioteca e valida integridade.

    Retorna o caminho final validado em disco. Lanca OSError caso falhe ou resulte em arquivo vazio.
    """
    os.makedirs(os.path.abspath(pasta_destino), exist_ok=True)
    nome_arq = os.path.basename(origem_path)
    destino_copia = os.path.normpath(os.path.join(os.path.abspath(pasta_destino), nome_arq))
    if os.path.abspath(origem_path) != os.path.abspath(destino_copia):
        shutil.copy2(origem_path, destino_copia)
    if not os.path.isfile(destino_copia) or os.path.getsize(destino_copia) <= 0:
        raise OSError(f"Copia nao validada em disco: {destino_copia}")
    return destino_copia


def sanitizar_nome_pasta(titulo: str) -> str:
    """Remove caracteres invalidos no sistema de arquivos Windows mantendo leitura limpa."""
    limpo = re.sub(r'[<>:"/\\|?*]+', " ", titulo or "Anime")
    limpo = re.sub(r"\s+", " ", limpo).strip(" .")
    return limpo or "Anime"


def obter_pasta_temp_downloads(library_dir: str, titulo_anime: Optional[str] = None) -> str:
    """Retorna o caminho da pasta temporaria de downloads (geral ou por anime) dentro da Biblioteca."""
    base = os.path.join(os.path.abspath(library_dir), NOME_PASTA_TEMP_DOWNLOADS)
    if titulo_anime:
        return os.path.join(base, sanitizar_nome_pasta(titulo_anime))
    return base


def gerar_caminho_legenda_errada(caminho_atual: str) -> str:
    """Gera caminho temporario com sufixo _legenda_errada evitando colisoes em disco."""
    pasta = os.path.dirname(caminho_atual)
    base, ext = os.path.splitext(os.path.basename(caminho_atual))
    candidato = os.path.join(pasta, f"{base}_legenda_errada{ext}")
    indice = 1
    while os.path.exists(candidato):
        candidato = os.path.join(pasta, f"{base}_legenda_errada_{indice}{ext}")
        indice += 1
    return candidato


def limpar_nome_pos_retraducao(caminho_saida: str) -> str:
    """Remove o marcador _legenda_errada e sufixos de idioma duplicados do arquivo final."""
    pasta = os.path.dirname(caminho_saida)
    nome, ext = os.path.splitext(os.path.basename(caminho_saida))
    nome_limpo = re.sub(
        r"(?:_(?:PT-BR|PT_BR|PT|EN|ES|JA|FR|DE|IT|RU|KO|ZH-CN))?_legenda_errada(?:_\d+)?(?=_[A-Z]{2}(?:-[A-Z]{2})?$)",
        "",
        nome,
        flags=re.IGNORECASE,
    )
    if nome_limpo == nome:
        nome_limpo = re.sub(r"_legenda_errada(?:_\d+)?", "", nome, flags=re.IGNORECASE)
    return os.path.join(pasta, f"{nome_limpo}{ext}")
