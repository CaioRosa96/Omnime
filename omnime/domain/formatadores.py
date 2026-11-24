"""Formatadores, constantes e funcoes puras de calculo do dominio do Omnime."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

LIMIAR_ASSISTIDO_RATIO: float = 0.85
CARENCIA_POS_EXIBICAO_MINUTOS: int = 30
DIAS_SEMANA_ABREV: tuple[str, ...] = ("Seg", "Ter", "Qua", "Qui", "Sex", "Sab", "Dom")
ESTACOES_ANO: tuple[str, ...] = ("Winter", "Spring", "Summer", "Fall")


def calcular_playback_ratio(position_ms: int, duration_ms: int) -> float:
    """Calcula a razao de progresso de reproducao no intervalo fechado [0.0, 1.0]."""
    if duration_ms <= 0:
        return 0.0
    return min(1.0, max(0.0, float(position_ms) / float(duration_ms)))


def atingiu_limiar_assistido(
    position_ms: int, duration_ms: int, limiar: float = LIMIAR_ASSISTIDO_RATIO
) -> bool:
    """Verifica se a reproducao atual atingiu ou superou o limiar de conclusao."""
    if duration_ms <= 0:
        return False
    return calcular_playback_ratio(position_ms, duration_ms) >= limiar


def gerar_episode_id(anilist_id: int, episode_number: float) -> str:
    """Gera o identificador canônico de episodio no padrao {anilist_id}:ep{num}."""
    num = float(episode_number)
    if num.is_integer():
        return f"{anilist_id}:ep{int(num):02d}"
    return f"{anilist_id}:ep{num:g}"


def formatar_tamanho_bytes(num_bytes: int) -> str:
    """Formata uma quantidade de bytes em unidade legivel (B, KB, MB, GB, TB)."""
    valor = float(max(0, int(num_bytes)))
    for unidade in ("B", "KB", "MB", "GB", "TB"):
        if valor < 1024.0 or unidade == "TB":
            return f"{int(valor)} B" if unidade == "B" else f"{valor:.2f} {unidade}"
        valor /= 1024.0
    return f"{int(valor)} B"


def parse_iso_utc(iso_str: Optional[str]) -> Optional[datetime]:
    """Converte string ISO-8601 em datetime timezone-aware em UTC."""
    if not iso_str:
        return None
    try:
        dt = datetime.fromisoformat(str(iso_str).replace("Z", "+00:00"))
        return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
    except (ValueError, TypeError):
        return None


def episodio_liberado_para_busca(
    airing_at_utc: Optional[str | datetime],
    agora_utc: Optional[datetime] = None,
    carencia_minutos: int = CARENCIA_POS_EXIBICAO_MINUTOS,
) -> bool:
    """Indica se o horario oficial do episodio acrescido da carencia pos-exibicao ja passou."""
    dt_ep: Optional[datetime]
    if isinstance(airing_at_utc, datetime):
        dt_ep = airing_at_utc if airing_at_utc.tzinfo is not None else airing_at_utc.replace(tzinfo=timezone.utc)
    else:
        dt_ep = parse_iso_utc(airing_at_utc)
    if dt_ep is None:
        return True
    ref = agora_utc or datetime.now(timezone.utc)
    if ref.tzinfo is None:
        ref = ref.replace(tzinfo=timezone.utc)
    return (dt_ep + timedelta(minutes=max(0, int(carencia_minutos)))) <= ref


def obter_estacao_e_ano_atuais(
    referencia: Optional[datetime] = None, uppercase: bool = False
) -> tuple[str, int]:
    """Retorna a estacao (Winter/Spring/Summer/Fall) e o ano da data de referencia."""
    ref = referencia or datetime.now(timezone.utc)
    estacao = ESTACOES_ANO[(ref.month - 1) // 3]
    return (estacao.upper() if uppercase else estacao), ref.year
