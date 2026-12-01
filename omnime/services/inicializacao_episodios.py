"""Logica de inicializacao de episodios conforme modo de download e calendario."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

from ..domain.enums import EpisodeStatus, ModoDownload, RecapPolicy
from ..domain.formatadores import CARENCIA_POS_EXIBICAO_MINUTOS, episodio_liberado_para_busca, parse_iso_utc
from ..domain.models import SearchProfile, TrackedEpisode
from ..logger import app_logger
from ..ports.repository_port import RepositoryPort


def montar_mapa_calendario(
    airing_schedule: Sequence[Mapping[str, Any]] | None,
    next_episode_number: int | None,
    next_airing_at_utc: str | None,
) -> dict[float, datetime]:
    """Converte a grade de exibicao em mapa episodio -> datetime UTC."""
    mapa: dict[float, datetime] = {}
    for node in airing_schedule or ():
        if not isinstance(node, Mapping):
            continue
        num, ts = node.get("episode"), node.get("airingAt")
        if num is None or ts is None:
            continue
        try:
            mapa[float(num)] = datetime.fromtimestamp(float(ts), tz=UTC)
        except (TypeError, ValueError, OSError):
            continue
    if next_episode_number is not None and next_airing_at_utc:
        dt_prox = parse_iso_utc(next_airing_at_utc)
        if dt_prox is not None and float(next_episode_number) not in mapa:
            mapa[float(next_episode_number)] = dt_prox
    return mapa


def calcular_menor_ep_nao_liberado(
    mapa: dict[float, datetime],
    next_episode_number: int | None,
    media_status: str | None,
    ref: datetime,
) -> float | None:
    """Identifica o menor numero de episodio ainda nao liberado para busca."""
    candidatos = [num for num, dt in mapa.items() if not episodio_liberado_para_busca(dt, ref)]
    if next_episode_number is not None and str(media_status or "").upper() == "RELEASING":
        num_prox = float(next_episode_number)
        dt_prox = mapa.get(num_prox)
        if dt_prox is None or not episodio_liberado_para_busca(dt_prox, ref):
            candidatos.append(num_prox)
    return min(candidatos) if candidatos else None


def eh_modo_on_demand(profile: SearchProfile) -> bool:
    """Indica se o perfil de busca opera no modo de janela deslizante ON_DEMAND."""
    return str(profile.modo_download).upper() in ("ON_DEMAND", ModoDownload.ON_DEMAND.value)


def _criar_e_salvar_episodio(
    repo: RepositoryPort,
    anilist_id: int,
    numero: float,
    airing_at_utc: str,
    status: EpisodeStatus,
) -> TrackedEpisode:
    """Instancia e persiste um episodio rastreado no repositorio."""
    ep = TrackedEpisode(
        episode_id=TrackedEpisode.gerar_id(anilist_id, numero),
        anilist_id=anilist_id,
        episode_number=float(numero),
        airing_at_utc=airing_at_utc,
        status=status,
    )
    repo.salvar_episodio(ep)
    return ep


def _inicializar_on_demand_com_calendario(
    anilist_id: int,
    profile: SearchProfile,
    repo: RepositoryPort,
    mapa: dict[float, datetime],
    ref: datetime,
    ep_ini: int,
    limite_ini: int,
) -> list[TrackedEpisode]:
    """Cria episodios iniciais no modo ON_DEMAND quando ha calendario AniList disponivel."""
    pares = sorted(
        (num, dt)
        for num, dt in mapa.items()
        if num >= ep_ini and not ((num % 1.0) == 0.5 and profile.recap_policy == RecapPolicy.IGNORAR)
    )
    liberados = [(num, dt) for num, dt in pares if episodio_liberado_para_busca(dt, ref)]
    futuros = [(num, dt) for num, dt in pares if not episodio_liberado_para_busca(dt, ref)]
    criados = [
        _criar_e_salvar_episodio(
            repo, anilist_id, num, dt.isoformat(), EpisodeStatus.NA_JANELA_DE_BUSCA
        )
        for num, dt in liberados[:limite_ini]
    ]
    criados.extend(
        _criar_e_salvar_episodio(
            repo, anilist_id, num, dt.isoformat(), EpisodeStatus.AGUARDANDO_EXIBICAO
        )
        for num, dt in futuros
    )
    app_logger.info(
        "[ON_DEMAND] Inicializada obra %d: %d liberado(s) e %d futuro(s).",
        anilist_id,
        len(liberados[:limite_ini]),
        len(futuros),
    )
    return criados


def _inicializar_on_demand(
    anilist_id: int,
    total_episodes: int | None,
    profile: SearchProfile,
    repo: RepositoryPort,
    mapa: dict[float, datetime],
    menor_nao_lib: float | None,
    eh_releasing: bool,
    ref: datetime,
    liberado_iso: str,
) -> list[TrackedEpisode]:
    """Inicializa episodios iniciais respeitando a janela deslizante ON_DEMAND."""
    ep_ini = max(1, int(profile.start_from_episode))
    janela = max(1, int(profile.on_demand_janela or 3))
    limite_ini = min(janela, 2)
    if mapa:
        return _inicializar_on_demand_com_calendario(
            anilist_id, profile, repo, mapa, ref, ep_ini, limite_ini
        )

    max_inicial = min(ep_ini + limite_ini, (total_episodes + 1) if total_episodes else ep_ini + 2)
    if eh_releasing and menor_nao_lib is not None:
        max_inicial = min(max_inicial, int(menor_nao_lib))
    criados = [
        _criar_e_salvar_episodio(
            repo, anilist_id, num, liberado_iso, EpisodeStatus.NA_JANELA_DE_BUSCA
        )
        for num in range(ep_ini, max(ep_ini, max_inicial))
    ]
    app_logger.info(
        "[ON_DEMAND] Inicializada janela para %d com %d episodio(s) iniciais.",
        anilist_id,
        len(criados),
    )
    return criados


def _inicializar_faixa(
    anilist_id: int,
    total_episodes: int | None,
    profile: SearchProfile,
    repo: RepositoryPort,
    mapa: dict[float, datetime],
    menor_nao_lib: float | None,
    eh_releasing: bool,
    ref: datetime,
    liberado_iso: str,
) -> list[TrackedEpisode]:
    """Inicializa episodios dentro da faixa [faixa_inicio, faixa_fim] sem fabricar futuros."""
    ini = max(1, int(profile.faixa_inicio or 1))
    fim = max(ini, int(profile.faixa_fim) if profile.faixa_fim else (total_episodes or ini))
    criados: list[TrackedEpisode] = []
    for num in range(ini, fim + 1):
        dt = mapa.get(float(num))
        if dt is not None:
            st = (
                EpisodeStatus.NA_JANELA_DE_BUSCA
                if episodio_liberado_para_busca(dt, ref)
                else EpisodeStatus.AGUARDANDO_EXIBICAO
            )
            airing_str = dt.isoformat()
        elif (menor_nao_lib is not None and float(num) >= menor_nao_lib) or eh_releasing:
            continue
        else:
            st = EpisodeStatus.NA_JANELA_DE_BUSCA
            airing_str = liberado_iso
        criados.append(_criar_e_salvar_episodio(repo, anilist_id, num, airing_str, st))
    app_logger.info(
        "[FAIXA] Criados %d episodios (faixa %d a %d) para %d.",
        len(criados),
        ini,
        fim,
        anilist_id,
    )
    return criados


def _inicializar_padrao(
    anilist_id: int,
    total_episodes: int | None,
    profile: SearchProfile,
    repo: RepositoryPort,
    mapa: dict[float, datetime],
    menor_nao_lib: float | None,
    eh_releasing: bool,
    liberado_iso: str,
) -> list[TrackedEpisode]:
    """Inicializa episodios no modo PADRAO quando nao ha calendario completo disponivel."""
    ep_ini = max(1, int(profile.start_from_episode))
    limite = (total_episodes + 1) if (total_episodes and total_episodes <= 30) else (ep_ini + 1)
    if eh_releasing and menor_nao_lib is not None:
        limite = min(limite, int(menor_nao_lib))
    elif eh_releasing and not mapa:
        return []
    return [
        _criar_e_salvar_episodio(
            repo, anilist_id, num, liberado_iso, EpisodeStatus.NA_JANELA_DE_BUSCA
        )
        for num in range(ep_ini, max(ep_ini, limite))
    ]


def inicializar_episodios_obra(
    anilist_id: int,
    total_episodes: int | None,
    profile: SearchProfile,
    repo: RepositoryPort,
    airing_schedule: Sequence[Mapping[str, Any]] | None = None,
    media_status: str | None = None,
    next_episode_number: int | None = None,
    next_airing_at_utc: str | None = None,
    agora_utc: datetime | None = None,
) -> list[TrackedEpisode]:
    """Cria os episodios iniciais conforme o modo escolhido, sem enfileirar episodios futuros."""
    ref = agora_utc or datetime.now(UTC)
    liberado_iso = (ref - timedelta(minutes=CARENCIA_POS_EXIBICAO_MINUTOS)).isoformat()
    mapa = montar_mapa_calendario(airing_schedule, next_episode_number, next_airing_at_utc)
    menor_nao_lib = calcular_menor_ep_nao_liberado(mapa, next_episode_number, media_status, ref)
    eh_releasing = str(media_status or "").upper() == "RELEASING"

    if eh_modo_on_demand(profile):
        return _inicializar_on_demand(
            anilist_id, total_episodes, profile, repo, mapa, menor_nao_lib, eh_releasing, ref, liberado_iso
        )
    if str(profile.modo_download).upper() == "FAIXA":
        return _inicializar_faixa(
            anilist_id, total_episodes, profile, repo, mapa, menor_nao_lib, eh_releasing, ref, liberado_iso
        )
    return _inicializar_padrao(
        anilist_id, total_episodes, profile, repo, mapa, menor_nao_lib, eh_releasing, liberado_iso
    )
