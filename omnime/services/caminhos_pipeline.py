"""Utilitarios de caminhos, pastas e normalizacao de nomes para o pipeline."""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import threading

from ..domain.formatadores import parse_iso_utc as parse_iso_utc

NOME_PASTA_TEMP_DOWNLOADS = "_temp_downloads"
LIMITE_NOME_PASTA_WINDOWS = 80
_NOMES_RESERVADOS_WINDOWS = frozenset({
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
})
_CHUNK_HASH_BYTES = 1024 * 1024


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
    processed_path: str | None,
    raw_path: str | None,
    library_dir: str,
    temp_downloads_dir: str | None = None,
) -> tuple[bool, str | None]:
    """Valida se o arquivo processado pode ser excluido/renomeado sem violar seed ou sair da biblioteca.

    Retorna (pode_modificar: bool, motivo_bloqueio: Optional[str]).
    """
    if not processed_path:
        return True, None
    proc_abs = os.path.normcase(os.path.abspath(processed_path))
    raw_abs = os.path.normcase(os.path.abspath(raw_path)) if raw_path else None
    if raw_abs and proc_abs == raw_abs:
        return False, "arquivo aponta para o torrent em seed."
    if esta_em_pasta_temp_downloads(proc_abs, library_dir, temp_downloads_dir):
        return False, "arquivo dentro da pasta temporaria de downloads."
    if not esta_dentro_de(proc_abs, library_dir):
        return False, "arquivo fora da pasta da Biblioteca."
    return True, None


def arquivos_compartilham_inode(caminho_a: str | None, caminho_b: str | None) -> bool:
    """Indica se dois caminhos apontam para o mesmo arquivo fisico/inode em disco."""
    if not caminho_a or not caminho_b:
        return False
    try:
        return bool(os.path.samefile(caminho_a, caminho_b))
    except OSError:
        return False


def _validar_arquivo_final(caminho: str) -> None:
    if not os.path.isfile(caminho) or os.path.getsize(caminho) <= 0:
        raise OSError(f"Copia nao validada em disco: {caminho}")


def _tentar_criar_hardlink_atomico(origem_abs: str, destino_final: str) -> bool:
    tmp_link: str | None = None
    try:
        if not os.path.exists(destino_final):
            os.link(origem_abs, destino_final)
            return True
        tmp_link = f"{destino_final}.{os.getpid()}.{threading.get_ident()}.omnime_hl.tmp"
        if os.path.exists(tmp_link):
            os.remove(tmp_link)
        os.link(origem_abs, tmp_link)
        os.replace(tmp_link, destino_final)
        return True
    except (OSError, NotImplementedError):
        if tmp_link and os.path.exists(tmp_link):
            try:
                os.remove(tmp_link)
            except OSError:
                pass
        return False


def vincular_ou_copiar_video_para_biblioteca(
    origem_path: str,
    pasta_destino: str,
    preferir_hardlink: bool = True,
) -> tuple[str, bool]:
    """Disponibiliza o video na biblioteca via hardlink NTFS atomico com fallback para copia.

    Retorna (caminho_final, usou_hardlink). Lanca OSError caso falhe ou resulte em arquivo vazio.
    """
    os.makedirs(os.path.abspath(pasta_destino), exist_ok=True)
    origem_abs = os.path.abspath(origem_path)
    nome_arq = os.path.basename(origem_abs)
    destino_final = os.path.normpath(os.path.join(os.path.abspath(pasta_destino), nome_arq))

    if os.path.normcase(origem_abs) == os.path.normcase(destino_final):
        _validar_arquivo_final(destino_final)
        return destino_final, False

    if os.path.exists(destino_final) and arquivos_compartilham_inode(origem_abs, destino_final):
        _validar_arquivo_final(destino_final)
        return destino_final, True

    usou_hardlink = _tentar_criar_hardlink_atomico(origem_abs, destino_final) if preferir_hardlink else False
    if not usou_hardlink:
        shutil.copy2(origem_abs, destino_final)

    _validar_arquivo_final(destino_final)
    return destino_final, usou_hardlink


def copiar_video_para_biblioteca(
    origem_path: str,
    pasta_destino: str,
    preferir_hardlink: bool = True,
) -> str:
    """Disponibiliza o video na biblioteca (hardlink NTFS ou copia fallback) e valida integridade.

    Retorna o caminho final validado em disco. Lanca OSError caso falhe ou resulte em arquivo vazio.
    """
    destino_final, _ = vincular_ou_copiar_video_para_biblioteca(
        origem_path, pasta_destino, preferir_hardlink=preferir_hardlink
    )
    return destino_final


def _truncar_nome_pasta_deterministico(limpo: str, max_len: int) -> str:
    if len(limpo) <= max_len:
        return limpo
    digest = hashlib.sha256(limpo.lower().encode("utf-8")).hexdigest()[:6]
    sufixo = f"_{digest}"
    orcamento = max(1, max_len - len(sufixo))
    bruto = limpo[:orcamento]
    if " " in bruto:
        ultimo_espaco = bruto.rfind(" ")
        if ultimo_espaco >= orcamento // 2:
            bruto = bruto[:ultimo_espaco]
    prefixo = bruto.rstrip(" .,-_") or limpo[:orcamento].rstrip(" .")
    return f"{prefixo}{sufixo}" if prefixo else f"Anime{sufixo}"


def sanitizar_nome_pasta(titulo: str, max_len: int = LIMITE_NOME_PASTA_WINDOWS) -> str:
    """Remove caracteres invalidos, nomes reservados e excesso de tamanho para evitar MAX_PATH."""
    limpo = re.sub(r'[<>:"/\\|?*]+', " ", titulo or "Anime")
    limpo = re.sub(r"\s+", " ", limpo).strip(" .") or "Anime"
    if limpo.upper() in _NOMES_RESERVADOS_WINDOWS:
        limpo = f"{limpo}_anime"
    return _truncar_nome_pasta_deterministico(limpo, max(16, int(max_len)))


def obter_pasta_temp_downloads_legada(
    library_dir: str, titulo_anime: str | None = None
) -> str:
    """Retorna o caminho legado (<library_dir>/_temp_downloads) para leitura/migracao."""
    base = os.path.join(os.path.abspath(library_dir), NOME_PASTA_TEMP_DOWNLOADS)
    if titulo_anime:
        return os.path.join(base, sanitizar_nome_pasta(titulo_anime))
    return base


def obter_pasta_temp_downloads(
    library_dir: str,
    titulo_anime: str | None = None,
    temp_downloads_dir: str | None = None,
) -> str:
    """Retorna o caminho da pasta temporaria de downloads (irma da Biblioteca ou customizada)."""
    custom = str(temp_downloads_dir or "").strip()
    if custom:
        base = os.path.abspath(custom)
    else:
        lib_abs = os.path.abspath(library_dir)
        pai = os.path.dirname(lib_abs)
        nome = os.path.basename(lib_abs)
        if pai and pai != lib_abs and nome:
            base = os.path.join(pai, f"{nome}{NOME_PASTA_TEMP_DOWNLOADS}")
        else:
            base = os.path.join(lib_abs, NOME_PASTA_TEMP_DOWNLOADS)
    if titulo_anime:
        return os.path.join(base, sanitizar_nome_pasta(titulo_anime))
    return base


def listar_raizes_temp_downloads(
    library_dir: str, temp_downloads_dir: str | None = None
) -> tuple[str, ...]:
    """Retorna as raizes temp validas (ativa + legada dentro da Biblioteca) sem duplicatas."""
    candidatos = (
        obter_pasta_temp_downloads(library_dir, temp_downloads_dir=temp_downloads_dir),
        obter_pasta_temp_downloads_legada(library_dir),
    )
    vistos: set[str] = set()
    resultado: list[str] = []
    for cam in candidatos:
        chave = os.path.normcase(os.path.abspath(cam))
        if chave not in vistos:
            vistos.add(chave)
            resultado.append(os.path.abspath(cam))
    return tuple(resultado)


def esta_em_pasta_temp_downloads(
    caminho: str | None,
    library_dir: str,
    temp_downloads_dir: str | None = None,
) -> bool:
    """Indica se um caminho reside em alguma pasta temporaria (irma, customizada ou legada)."""
    if not caminho:
        return False
    return any(
        esta_dentro_de(caminho, raiz)
        for raiz in listar_raizes_temp_downloads(library_dir, temp_downloads_dir)
    )


def _sha256_arquivo(caminho: str) -> str:
    hasher = hashlib.sha256()
    with open(caminho, "rb") as arq:
        while bloco := arq.read(_CHUNK_HASH_BYTES):
            hasher.update(bloco)
    return hasher.hexdigest()


def substituir_por_hardlink_se_identico(
    origem_raw: str, destino_biblioteca: str
) -> tuple[bool, int, str]:
    """Substitui copia duplicada na Biblioteca por hardlink NTFS quando conteudo e identico ao raw."""
    if not origem_raw or not destino_biblioteca:
        return False, 0, "diferente"
    orig_abs = os.path.abspath(origem_raw)
    dest_abs = os.path.abspath(destino_biblioteca)
    if os.path.normcase(orig_abs) == os.path.normcase(dest_abs):
        return False, 0, "diferente"
    if not os.path.isfile(orig_abs) or not os.path.isfile(dest_abs):
        return False, 0, "diferente"
    if arquivos_compartilham_inode(orig_abs, dest_abs):
        return False, 0, "ja_hardlink"
    try:
        tam_orig = os.path.getsize(orig_abs)
        tam_dest = os.path.getsize(dest_abs)
    except OSError:
        return False, 0, "diferente"
    if tam_orig <= 0 or tam_orig != tam_dest:
        return False, 0, "diferente"
    try:
        if _sha256_arquivo(orig_abs) != _sha256_arquivo(dest_abs):
            return False, 0, "diferente"
    except OSError:
        return False, 0, "diferente"
    if _tentar_criar_hardlink_atomico(orig_abs, dest_abs) and arquivos_compartilham_inode(orig_abs, dest_abs):
        return True, int(tam_orig), "hardlink_criado"
    return False, 0, "falha_hardlink"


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
