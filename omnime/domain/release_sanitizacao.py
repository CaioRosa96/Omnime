"""Padroes e funcoes puras de sanitizacao tecnica, batches, temporadas e idiomas de releases."""
from __future__ import annotations

import re
from typing import Optional, Sequence

_MAPA_ROMANOS = {
    "ii": 2,
    "iii": 3,
    "iv": 4,
    "v": 5,
    "vi": 6,
    "vii": 7,
    "viii": 8,
    "ix": 9,
    "x": 10,
}

RE_GRUPO_INICIAL = re.compile(r"^\[([a-zA-Z0-9_\-\.\s]+)\]")
RE_CRC_COLCHETES = re.compile(r"\[[0-9A-Fa-f]{8}\]")

# Numeros tecnicos que causam falsos positivos de episodio (DDP 2.0, AAC 2.0, 5.1, H.264, 10bit, anos)
_RE_AUDIO_CANAIS = re.compile(
    r"(?i)\b(?:ddp|dd\+?|eac3|e-ac-3|ac3|aac|flac|opus|lpcm|pcm|dts(?:-hd)?|truehd|mp3)"
    r"[-\s._]*\d+(?:\.\d+)?(?:\s*ch)?\b"
)
_RE_CANAIS_SOLTOS = re.compile(r"(?i)\b(?:2\.0|2\.1|5\.1|7\.1)(?:\s*ch)?\b|\b\d+(?:\.\d+)?\s*ch(?:annels?)?\b")
_RE_VIDEO_CODECS = re.compile(r"(?i)\b(?:h\.?264|h\.?265|x264|x265|hevc|avc|av1|vp9|mpeg-?[24]|vc-?1)\b")
_RE_BITS_COR = re.compile(r"(?i)\b(?:8|10|12)[-\s]*bits?\b")
_RE_RESOLUCOES_FPS = re.compile(
    r"(?i)\b(?:\d{3,4}x\d{3,4}|2160p|1440p|1080[pi]|720p|576p|480p|360p|4k|\d+(?:\.\d+)?\s*fps)\b"
)
_RE_ANOS = re.compile(r"(?i)(?:\(\s*(?:19[6-9]\d|20[0-3]\d)\s*\)|\[\s*(?:19[6-9]\d|20[0-3]\d)\s*\]|\b(?:19[6-9]\d|20[0-3]\d)\b)")

# Ranges e indicadores de Batch
_RE_MULTI_TEMPORADA = re.compile(
    r"(?i)\b(?:S0?(\d{1,2})\s*(?:[-~]|to)\s*S?0?(\d{1,2})(?!\d)|Seasons?\s*0?(\d{1,2})\s*(?:[-~]|to)\s*0?(\d{1,2}))\b"
)
_RE_BATCH_SE_RANGE = re.compile(
    r"(?i)\bS0?(\d{1,2})\s*E0*(\d+(?:\.\d+)?)\s*(?:[-~]|to)\s*(?:S0?\d{1,2}\s*)?E?0*(\d+(?:\.\d+)?)(?:v\d+)?\b"
)
_RE_BATCH_EP_RANGE = re.compile(
    r"(?i)(?:[-_\s\(\[]|^)(?:ep(?:isode)?s?\s*)?0*(\d{1,4}(?:\.\d+)?)\s*(?:[-~]|to)\s*0*(\d{1,4}(?:\.\d+)?)(?:v\d+)?(?=[\s\)\]\._-]|$)"
)
_RE_BATCH_PALAVRA = re.compile(
    r"(?i)(?:\[\s*batch\s*\]|\(\s*batch\s*\)|\b(?:batch|complete|completa|full\s+season|temporada\s+completa)\b)"
)
_RE_TEMPORADA_EXPLICITA = re.compile(
    r"(?i)(?:\bS0?(\d{1,2})(?:E\d|\b)|\bSeason\s*0?(\d{1,2})\b|\b(\d{1,2})(?:st|nd|rd|th)\s+Season\b|\bTemporada\s*0?(\d{1,2})\b)"
)
_RE_TEMPORADA_SEM_EP = re.compile(
    r"(?i)(?:\bS0?(\d{1,2})\b(?!\s*E\d)|\bSeason\s*0?(\d{1,2})\b|\b(\d{1,2})(?:st|nd|rd|th)\s+Season\b)"
)
_RE_SUFIXO_ROMANO = re.compile(r"(?i)\b(ii|iii|iv|v|vi|vii|viii|ix|x)(?=\s*(?:$|:|-|\(|\[))")

# Flags de idioma e legendas
RE_PT_SUB = re.compile(
    r"(?i)(?:\b(?:pt[-_\s]?br|por[-_\s]?br|portugu[eê]s|legendado|leg[-_\s]?pt|sub[-_\s]?pt)\b|\[pt(?:[-_]br)?\]|\(pt(?:[-_]br)?\))"
)
RE_MULTI_SUB = re.compile(r"(?i)\b(?:multi[-\s_]*subs?|msubs?|multiple\s+subtitles?)\b")
RE_DUAL_AUDIO = re.compile(r"(?i)\b(?:dual[-\s_]*audio|multi[-\s_]*audio|dual)\b")
RE_ENGLISH_DUB = re.compile(
    r"(?i)(?:\b(?:english\s+dub|eng\s+dub|en\s+dub|dubbed)\b|\[\s*(?:english\s+)?dub\s*\]|\(\s*(?:english\s+)?dub\s*\))"
)
RE_ENGLISH_SUB = re.compile(
    r"(?i)(?:\b(?:english[-\s_]*subs?|eng[-\s_]*subs?|en[-\s_]*subs?)\b|\[\s*eng(?:lish)?\s*subs?\s*\])"
)
_RE_CAUDA_TAGS = re.compile(
    r"(?i)\b(?:web-?dl|webrip|bluray|bdrip|crunchyroll|cr|bilibili|b-global|amzn|nf|hidive|"
    r"dual[-\s_]*audio|multi[-\s_]*subs?|english[-\s_]*subs?|english\s+dub|complete|completa|batch)\b.*$"
)


def obter_cabecalho_antes_pipe(raw_title: str) -> str:
    """Retorna a porcao principal do titulo antes do separador de alias '|'."""
    return (raw_title or "").split("|", 1)[0].strip()


def remover_tokens_tecnicos(texto: str) -> str:
    """Remove codecs, canais de audio (2.0/5.1), resolucoes, bits e anos para evitar falsos episodios."""
    limpo = RE_CRC_COLCHETES.sub(" ", texto)
    limpo = _RE_AUDIO_CANAIS.sub(" ", limpo)
    limpo = _RE_CANAIS_SOLTOS.sub(" ", limpo)
    limpo = _RE_VIDEO_CODECS.sub(" ", limpo)
    limpo = _RE_BITS_COR.sub(" ", limpo)
    limpo = _RE_RESOLUCOES_FPS.sub(" ", limpo)
    limpo = _RE_ANOS.sub(" ", limpo)
    return re.sub(r"\s+", " ", limpo).strip()


def extrair_temporadas_release(raw_title: str) -> tuple[int, ...]:
    """Extrai todas as temporadas explicitamente declaradas no release (ex.: S02 -> (2,), S01-S02 -> (1, 2))."""
    cabecalho = obter_cabecalho_antes_pipe(raw_title)
    m_multi = _RE_MULTI_TEMPORADA.search(cabecalho)
    if m_multi:
        ini = int(m_multi.group(1) or m_multi.group(3))
        fim = int(m_multi.group(2) or m_multi.group(4))
        if 1 <= ini <= fim <= 30:
            return tuple(range(ini, fim + 1))

    encontradas: list[int] = []
    for m in _RE_TEMPORADA_EXPLICITA.finditer(cabecalho):
        val = int(next(g for g in m.groups() if g is not None))
        if val not in encontradas:
            encontradas.append(val)
    if encontradas:
        return tuple(encontradas)
    return ()


def extrair_temporada_de_titulo_obra(titulo: str) -> tuple[Optional[int], str]:
    """Extrai o numero da temporada e o titulo-base de um nome/alias de obra (suporta Season X e II..X)."""
    texto = (titulo or "").strip()
    if not texto:
        return None, ""
    m_exp = _RE_TEMPORADA_EXPLICITA.search(texto)
    if m_exp:
        num = int(next(g for g in m_exp.groups() if g is not None))
        base = _RE_TEMPORADA_EXPLICITA.sub(" ", texto)
        return num, base.strip(" -_:")

    m_rom = _RE_SUFIXO_ROMANO.search(texto)
    if m_rom:
        rom_key = m_rom.group(1).lower()
        num = _MAPA_ROMANOS[rom_key]
        base = texto[: m_rom.start()].strip(" -_:")
        if base:
            return num, base
    return None, texto


def extrair_temporada_obra(canonical_title: str, aliases: Sequence[str] = ()) -> Optional[int]:
    """Determina o numero da temporada da obra acompanhada a partir do titulo canonico e aliases."""
    for bruto in (canonical_title, *aliases):
        num, _ = extrair_temporada_de_titulo_obra(bruto)
        if num is not None:
            return num
    return None


def extrair_flags_idioma(raw_title: str) -> tuple[bool, bool, bool, bool, bool]:
    """Retorna (has_pt_sub, has_multi_sub, has_dual_audio, is_english_sub_only, is_english_dub_only)."""
    tem_pt = bool(RE_PT_SUB.search(raw_title))
    tem_multi = bool(RE_MULTI_SUB.search(raw_title))
    tem_dual = bool(RE_DUAL_AUDIO.search(raw_title))
    tem_eng_sub = bool(RE_ENGLISH_SUB.search(raw_title))
    tem_eng_dub = bool(RE_ENGLISH_DUB.search(raw_title))

    eng_sub_only = tem_eng_sub and not tem_multi and not tem_pt
    eng_dub_only = tem_eng_dub and not tem_dual and not tem_multi and not tem_pt
    return tem_pt, tem_multi, tem_dual, eng_sub_only, eng_dub_only


def extrair_metadados_batch(
    raw_title: str, possui_episodio_unico: bool
) -> tuple[bool, Optional[float], Optional[float], Optional[int]]:
    """Detecta se o release e um batch e extrai (is_batch, ep_start, ep_end, season_number)."""
    cabecalho = obter_cabecalho_antes_pipe(raw_title)
    sem_grupo = RE_GRUPO_INICIAL.sub("", cabecalho).strip()

    m_multi = _RE_MULTI_TEMPORADA.search(sem_grupo)
    if m_multi:
        ini_s = int(m_multi.group(1) or m_multi.group(3))
        fim_s = int(m_multi.group(2) or m_multi.group(4))
        if fim_s > ini_s:
            return True, None, None, None

    m_se_range = _RE_BATCH_SE_RANGE.search(sem_grupo)
    if m_se_range:
        s_num = int(m_se_range.group(1))
        ep_ini = float(m_se_range.group(2))
        ep_fim = float(m_se_range.group(3))
        if ep_fim > ep_ini:
            return True, ep_ini, ep_fim, s_num

    temps = extrair_temporadas_release(raw_title)
    season_unica = temps[0] if len(temps) == 1 else None

    sem_tecnicos = remover_tokens_tecnicos( _RE_TEMPORADA_SEM_EP.sub(" ", sem_grupo) )
    for m_range in _RE_BATCH_EP_RANGE.finditer(sem_tecnicos):
        ep_ini = float(m_range.group(1))
        ep_fim = float(m_range.group(2))
        if 0 <= ep_ini < ep_fim <= 2000 and (ep_fim - ep_ini) <= 500:
            return True, ep_ini, ep_fim, season_unica

    if _RE_BATCH_PALAVRA.search(cabecalho):
        return True, None, None, season_unica

    if not possui_episodio_unico and _RE_TEMPORADA_SEM_EP.search(sem_grupo):
        return True, None, None, season_unica

    return False, None, None, season_unica


def limpar_titulo_batch_ou_episodio(sem_grupo: str) -> str:
    """Limpa tags tecnicas, intervalos de batch e sufixos deixando apenas o nome base do anime."""
    base = obter_cabecalho_antes_pipe(sem_grupo)
    base = re.sub(r"\[.*?\]|\(.*?\)", " ", base)
    base = _RE_MULTI_TEMPORADA.sub(" ", base)
    base = _RE_BATCH_SE_RANGE.sub(" ", base)
    base = re.sub(r"(?i)\bS\d+\s*E\d+(?:\.\d+)?(?:v\d+)?\b", " ", base)
    base = _RE_TEMPORADA_SEM_EP.sub(" ", base)
    base = remover_tokens_tecnicos(base)
    base = _RE_BATCH_EP_RANGE.sub(" ", base)
    base = _RE_CAUDA_TAGS.sub(" ", base)
    base = re.sub(r"(?:[-_\s]+)\d+(?:\.\d+)?(?:v\d+)?.*$", " ", base)
    base = base.replace("_", " ").strip(" -_.")
    return re.sub(r"\s+", " ", base).strip()
