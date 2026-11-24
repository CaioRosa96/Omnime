"""Subpacote de entidades e regras de dominio puras do Omnime."""

from .enums import EpisodeStatus, MediaType, RecapPolicy, CodigoSaidaCli
from .formatadores import (
    DIAS_SEMANA_ABREV,
    ESTACOES_ANO,
    LIMIAR_ASSISTIDO_RATIO,
    atingiu_limiar_assistido,
    calcular_playback_ratio,
    formatar_tamanho_bytes,
    gerar_episode_id,
    obter_estacao_e_ano_atuais,
    parse_iso_utc,
)
from .models import (
    MediaIdentity,
    SearchProfile,
    ReleaseCandidate,
    TrackedEpisode,
    PostProcessRequest,
    PostProcessResult,
    PlayerSessionStatus,
    ResultadoMigracaoBiblioteca,
    normalizar_campos_perfil,
)
from .release_parser import ReleaseParser

__all__ = [
    "MediaType",
    "EpisodeStatus",
    "RecapPolicy",
    "CodigoSaidaCli",
    "MediaIdentity",
    "SearchProfile",
    "ReleaseCandidate",
    "TrackedEpisode",
    "PostProcessRequest",
    "PostProcessResult",
    "PlayerSessionStatus",
    "ResultadoMigracaoBiblioteca",
    "ReleaseParser",
    "DIAS_SEMANA_ABREV",
    "ESTACOES_ANO",
    "LIMIAR_ASSISTIDO_RATIO",
    "atingiu_limiar_assistido",
    "calcular_playback_ratio",
    "formatar_tamanho_bytes",
    "gerar_episode_id",
    "obter_estacao_e_ano_atuais",
    "parse_iso_utc",
    "normalizar_campos_perfil",
]
