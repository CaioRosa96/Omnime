"""Opcoes padrao, parsers e formatadores puros de perfil de busca e temporada (Zero-GUI)."""
from __future__ import annotations

from datetime import datetime
import re
from typing import Optional

from ..domain.formatadores import ESTACOES_ANO, obter_estacao_e_ano_atuais
from ..domain.models import resolver_preferir_batch
from .contracts import SearchProfileDTO

RESOLUCOES_PERFIL: tuple[str, ...] = ("1080p", "720p", "2160p")
RESOLUCOES_SELECAO_DOWNLOAD: tuple[str, ...] = ("1080p", "720p", "480p")
CODECS_PERFIL: tuple[str, ...] = ("Qualquer", "H.264", "H.265", "x264", "x265")
CODECS_SELECAO_DOWNLOAD: tuple[str, ...] = ("Qualquer", "x264", "HEVC", "x265", "AV1")
IDIOMAS_LEGENDA: tuple[str, ...] = ("pt-br", "en", "es")
POLITICAS_RECAP: tuple[str, ...] = ("ignorar", "baixar_separado")
MODOS_DOWNLOAD: tuple[str, ...] = ("ON_DEMAND", "FAIXA", "PADRAO")
OPCOES_EPISODIO_INICIAL: tuple[str, ...] = tuple(str(i) for i in range(1, 26))
ANO_MINIMO_TEMPORADA: int = 1970
ESTACOES_TRIMESTRE_PT: tuple[tuple[str, str], ...] = (
    ("WINTER", "Jan–Mar"),
    ("SPRING", "Abr–Jun"),
    ("SUMMER", "Jul–Set"),
    ("FALL", "Out–Dez"),
)
_MAPA_ESTACAO_PT: dict[str, str] = dict(ESTACOES_TRIMESTRE_PT)
_MAPA_NORMALIZACAO_ESTACAO: dict[str, str] = {
    "WINTER": "WINTER",
    "JAN–MAR": "WINTER",
    "JAN-MAR": "WINTER",
    "SPRING": "SPRING",
    "ABR–JUN": "SPRING",
    "ABR-JUN": "SPRING",
    "SUMMER": "SUMMER",
    "JUL–SET": "SUMMER",
    "JUL-SET": "SUMMER",
    "FALL": "FALL",
    "OUT–DEZ": "FALL",
    "OUT-DEZ": "FALL",
}


def parse_lista_csv(texto: str) -> tuple[str, ...]:
    """Converte string separada por virgulas em tupla limpa sem itens vazios."""
    return tuple(item.strip() for item in str(texto or "").split(",") if item.strip())


def parse_episodio_inicial(texto: str, padrao: int = 1) -> int:
    """Extrai o primeiro inteiro positivo de uma string de episodio inicial."""
    match = re.search(r"\d+", str(texto or ""))
    if not match:
        return max(1, int(padrao))
    return max(1, int(match.group(0)))


def parse_inteiro_opcional(texto: str, minimo: Optional[int] = None) -> Optional[int]:
    """Converte texto em inteiro opcional respeitando limite inferior quando informado."""
    limpo = str(texto or "").strip()
    if not limpo:
        return None
    try:
        valor = int(limpo)
    except ValueError:
        return None
    return max(minimo, valor) if minimo is not None else valor


def preferir_batch_padrao_por_modo(modo: str) -> bool:
    """Retorna o valor padrao coerente de preferir_batch conforme o modo de download."""
    return resolver_preferir_batch(modo, None)


def resolver_preferir_batch_dto(profile: Optional[SearchProfileDTO]) -> bool:
    """Resolve preferir_batch efetivo de um SearchProfileDTO com fallback por modo."""
    alvo = profile or SearchProfileDTO()
    return resolver_preferir_batch(alvo.modo_download, alvo.preferir_batch)


def construir_perfil_edicao(
    base: Optional[SearchProfileDTO],
    grupos_texto: str,
    resolucao: str,
    codec: str,
    idioma_legenda: str,
    politica_recap: str,
    whisper_ativo: bool,
    aliases_texto: str,
    episodio_inicial_texto: str,
    preferir_batch: Optional[bool] = None,
) -> SearchProfileDTO:
    """Constroi SearchProfileDTO preservando configuracoes de modo do perfil inicial."""
    inicial = base or SearchProfileDTO()
    pref_batch_final = inicial.preferir_batch if preferir_batch is None else bool(preferir_batch)
    return SearchProfileDTO(
        preferred_groups=parse_lista_csv(grupos_texto),
        resolution=resolucao,
        codec=codec,
        target_subtitle_lang=idioma_legenda,
        recap_policy=politica_recap,
        enable_whisper=bool(whisper_ativo),
        custom_aliases=parse_lista_csv(aliases_texto),
        start_from_episode=parse_episodio_inicial(episodio_inicial_texto),
        modo_download=inicial.modo_download,
        on_demand_janela=inicial.on_demand_janela,
        faixa_inicio=inicial.faixa_inicio,
        faixa_fim=inicial.faixa_fim,
        preferir_batch=pref_batch_final,
    )


def construir_perfil_selecao_download(
    base: Optional[SearchProfileDTO],
    modo: str,
    faixa_inicio_texto: str,
    faixa_fim_texto: str,
    resolucao: str,
    codec: str,
    preferir_batch: Optional[bool] = None,
) -> SearchProfileDTO:
    """Constroi SearchProfileDTO para selecao de acompanhamento (On Demand, Faixa ou Padrao)."""
    inicial = base or SearchProfileDTO()
    ini = parse_inteiro_opcional(faixa_inicio_texto, minimo=1) or 1
    fim = parse_inteiro_opcional(faixa_fim_texto)
    pref_batch_final = (
        bool(preferir_batch)
        if preferir_batch is not None
        else (
            inicial.preferir_batch
            if inicial.preferir_batch is not None
            else preferir_batch_padrao_por_modo(modo)
        )
    )
    return SearchProfileDTO(
        preferred_groups=inicial.preferred_groups,
        resolution=resolucao,
        codec=codec,
        target_subtitle_lang=inicial.target_subtitle_lang,
        recap_policy=inicial.recap_policy,
        enable_whisper=inicial.enable_whisper,
        custom_aliases=inicial.custom_aliases,
        start_from_episode=ini if modo == "FAIXA" else inicial.start_from_episode,
        modo_download=modo,
        on_demand_janela=3,
        faixa_inicio=ini,
        faixa_fim=fim,
        preferir_batch=pref_batch_final,
    )


def obter_temporada_atual(referencia: Optional[datetime] = None) -> tuple[str, int]:
    """Retorna a estacao atual ('Winter', 'Spring', 'Summer', 'Fall') e o ano corrente."""
    return obter_estacao_e_ano_atuais(referencia=referencia or datetime.now())


def gerar_opcoes_temporada(ano: Optional[int] = None) -> list[str]:
    """Gera a lista de opcoes de temporada para o ano informado ou corrente."""
    ano_ref = ano if ano is not None else datetime.now().year
    return [f"{estacao} {ano_ref}" for estacao in ESTACOES_ANO]


def gerar_opcoes_anos(
    ano_referencia: Optional[int] = None, ano_minimo: int = ANO_MINIMO_TEMPORADA
) -> list[str]:
    """Gera lista decrescente de anos disponiveis de ano_referencia + 1 ate ano_minimo."""
    ano_ref = ano_referencia if ano_referencia is not None else datetime.now().year
    topo = ano_ref + 1
    piso = min(topo, int(ano_minimo))
    return [str(a) for a in range(topo, piso - 1, -1)]


def temporada_eh_atual(
    season: str, year: int, referencia: Optional[datetime] = None
) -> bool:
    """Indica se (season, year) corresponde a temporada em exibicao corrente."""
    estacao_atual, ano_atual = obter_temporada_atual(referencia=referencia)
    return str(season or "").strip().upper() == estacao_atual.upper() and int(year) == ano_atual


def rotulo_estacao_pt(season: str) -> str:
    """Converte codigo ou rotulo de estacao AniList para o intervalo trimestral em PT-BR."""
    codigo = normalizar_codigo_estacao(season) or "WINTER"
    return _MAPA_ESTACAO_PT.get(codigo, "Jan–Mar")


def normalizar_codigo_estacao(valor: str) -> Optional[str]:
    """Normaliza codigo AniList ('SPRING') ou rotulo trimestral ('Abr–Jun') para codigo oficial."""
    chave = str(valor or "").strip().upper()
    return _MAPA_NORMALIZACAO_ESTACAO.get(chave)


def parsear_temporada_selecionada(
    texto: str, referencia: Optional[datetime] = None
) -> tuple[str, int]:
    """Converte 'Abr–Jun 2026' ou 'Spring 2026' em ('SPRING', 2026) com fallback atual."""
    partes = str(texto or "").split()
    if len(partes) == 2 and partes[1].isdigit():
        codigo = normalizar_codigo_estacao(partes[0])
        if codigo is not None:
            return codigo, int(partes[1])
    estacao, ano = obter_temporada_atual(referencia=referencia)
    return estacao.upper(), ano
