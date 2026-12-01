"""Funcoes puras de mapeamento entre modelos de dominio e DTOs da camada de apresentacao."""
from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from typing import Any

from ..domain.enums import EpisodeStatus, RecapPolicy
from ..domain.formatadores import DIAS_SEMANA_ABREV, parse_iso_utc
from ..domain.models import (
    DiagnosticoArmazenamentoDisco,
    ReleaseCandidate,
    ResultadoLimpezaSobrasDisco,
    ResultadoMigracaoBiblioteca,
    ResultadoOtimizacaoBiblioteca,
    ResultadoReconciliacaoBatch,
    SearchProfile,
    SeasonCatalogEntry,
    TrackedEpisode,
    TrackedMedia,
)
from .contracts import (
    AnimeSeasonCardDTO,
    BatchReconciliationResultDTO,
    DiagnosticoSistemaDTO,
    DiskStorageSummaryDTO,
    EpisodeUiStatus,
    EpisodeViewDTO,
    LibraryMigrationResultDTO,
    LibraryOptimizationResultDTO,
    OrphanCleanupResultDTO,
    ReleaseCandidateDTO,
    SearchProfileDTO,
    TrackedAnimeDTO,
    WatchedCleanupResultDTO,
)

_DIAS_SEMANA = DIAS_SEMANA_ABREV

_STATUS_CONCLUIDO_DL = frozenset({
    EpisodeStatus.TRADUZINDO_LEGENDA,
    EpisodeStatus.PRONTO_PARA_ASSISTIR,
    EpisodeStatus.EM_ANDAMENTO,
    EpisodeStatus.ASSISTIDO,
})

_MAPA_STATUS_UI: dict[EpisodeStatus, EpisodeUiStatus] = {
    EpisodeStatus.AGUARDANDO_EXIBICAO: EpisodeUiStatus.AGUARDANDO,
    EpisodeStatus.NA_JANELA_DE_BUSCA: EpisodeUiStatus.BUSCANDO,
    EpisodeStatus.BAIXANDO: EpisodeUiStatus.BAIXANDO,
    EpisodeStatus.TRADUZINDO_LEGENDA: EpisodeUiStatus.TRADUZINDO,
    EpisodeStatus.PRONTO_PARA_ASSISTIR: EpisodeUiStatus.PRONTO,
    EpisodeStatus.EM_ANDAMENTO: EpisodeUiStatus.EM_ANDAMENTO,
    EpisodeStatus.ASSISTIDO: EpisodeUiStatus.ASSISTIDO,
    EpisodeStatus.ATRASADO_OU_ERRO: EpisodeUiStatus.ERRO,
}


def converter_perfil_dto_para_dominio(dto: SearchProfileDTO) -> SearchProfile:
    """Converte o SearchProfileDTO vindo da interface para Value Object de dominio."""
    recap = (
        RecapPolicy.BAIXAR_SEPARADO
        if str(dto.recap_policy or "").strip().lower() == RecapPolicy.BAIXAR_SEPARADO.value
        else RecapPolicy.IGNORAR
    )
    return SearchProfile(
        preferred_groups=dto.preferred_groups,
        resolution=dto.resolution,
        codec=dto.codec,
        target_subtitle_lang=dto.target_subtitle_lang,
        recap_policy=recap,
        enable_whisper=bool(dto.enable_whisper),
        custom_aliases=dto.custom_aliases,
        start_from_episode=dto.start_from_episode,
        modo_download=dto.modo_download,
        on_demand_janela=dto.on_demand_janela,
        faixa_inicio=dto.faixa_inicio,
        faixa_fim=dto.faixa_fim,
        preferir_batch=dto.preferir_batch,
    )


def converter_perfil_dominio_para_dto(profile: SearchProfile) -> SearchProfileDTO:
    """Converte o SearchProfile de dominio para o DTO imutavel da camada de UI."""
    return SearchProfileDTO(
        preferred_groups=profile.preferred_groups,
        resolution=profile.resolution,
        codec=profile.codec,
        target_subtitle_lang=profile.target_subtitle_lang,
        recap_policy=profile.recap_policy.value,
        enable_whisper=profile.enable_whisper,
        custom_aliases=profile.custom_aliases,
        start_from_episode=profile.start_from_episode,
        modo_download=str(profile.modo_download),
        on_demand_janela=profile.on_demand_janela,
        faixa_inicio=profile.faixa_inicio,
        faixa_fim=profile.faixa_fim,
        preferir_batch=profile.preferir_batch,
    )


def converter_release_dominio_para_dto(cand: ReleaseCandidate) -> ReleaseCandidateDTO:
    """Converte um ReleaseCandidate de dominio em ReleaseCandidateDTO para a UI."""
    return ReleaseCandidateDTO(
        raw_title=cand.raw_title,
        parsed_title=cand.parsed_title,
        episode_number=cand.episode_number,
        is_recap=cand.is_recap,
        group=cand.group,
        resolution=cand.resolution,
        codec=cand.codec,
        magnet_url=cand.magnet_url,
        torrent_hash=cand.torrent_hash,
        pub_date_utc=cand.pub_date_utc,
        size_bytes=cand.size_bytes,
        is_batch=cand.is_batch,
        episode_start=cand.episode_start,
        episode_end=cand.episode_end,
        season_number=cand.season_number,
        has_multi_sub=cand.has_multi_sub,
        has_pt_sub=cand.has_pt_sub,
        is_english_dub_only=cand.is_english_dub_only,
    )


def converter_release_dto_para_dominio(
    dto: ReleaseCandidateDTO | ReleaseCandidate,
) -> ReleaseCandidate:
    """Converte ReleaseCandidateDTO recebido da UI para o Value Object de dominio."""
    if isinstance(dto, ReleaseCandidate):
        return dto
    return ReleaseCandidate(
        raw_title=dto.raw_title,
        parsed_title=dto.parsed_title,
        episode_number=dto.episode_number,
        is_recap=dto.is_recap,
        group=dto.group,
        resolution=dto.resolution,
        codec=dto.codec,
        magnet_url=dto.magnet_url,
        torrent_hash=dto.torrent_hash,
        pub_date_utc=dto.pub_date_utc,
        size_bytes=dto.size_bytes,
        is_batch=dto.is_batch,
        episode_start=dto.episode_start,
        episode_end=dto.episode_end,
        season_number=dto.season_number,
        has_multi_sub=dto.has_multi_sub,
        has_pt_sub=dto.has_pt_sub,
        is_english_dub_only=dto.is_english_dub_only,
    )


def formatar_horario_exibicao_local(iso_utc: str | None) -> str:
    """Formata um timestamp ISO-8601 UTC para o fuso local no formato 'Seg 05/11 11:30'."""
    dt = parse_iso_utc(iso_utc)
    if dt is None:
        return "--:--"
    dt_local = dt.astimezone()
    return f"{DIAS_SEMANA_ABREV[dt_local.weekday()]} {dt_local.strftime('%d/%m %H:%M')}"


def converter_episodio_para_dto(
    ep: TrackedEpisode,
    download_progress: float = 0.0,
    em_batch: bool = False,
    file_size_bytes: int = 0,
    anime_disk_usage_bytes: int | None = None,
    anime_watched_disk_usage_bytes: int | None = None,
) -> EpisodeViewDTO:
    """Converte um TrackedEpisode de dominio no DTO exibido pelo card de episodio."""
    progresso = 1.0 if ep.status in _STATUS_CONCLUIDO_DL else max(0.0, min(1.0, float(download_progress)))
    num = float(ep.episode_number)
    titulo = f"Episodio {int(num):02d}" if num.is_integer() else f"Episodio {num:g}"
    pode_buscar_pt = (
        (ep.fonte_legenda in ("TDL", "SEM_LEGENDA_PT", "PENDENTE"))
        and ep.status in (EpisodeStatus.PRONTO_PARA_ASSISTIR, EpisodeStatus.ASSISTIDO, EpisodeStatus.EM_ANDAMENTO)
        and bool(ep.processed_file_path or ep.raw_file_path)
    )
    status_ui = _MAPA_STATUS_UI.get(ep.status, ep.status.value)
    return EpisodeViewDTO(
        episode_id=ep.episode_id,
        anilist_id=ep.anilist_id,
        episode_number=num,
        title=titulo,
        airing_at_local_str=formatar_horario_exibicao_local(ep.airing_at_utc),
        status=status_ui,
        download_progress=progresso,
        playback_position_ms=ep.playback_position_ms,
        duration_ms=ep.duration_ms,
        is_watched=ep.is_watched,
        processed_file_path=ep.processed_file_path,
        error_message=ep.error_message,
        raw_file_path=ep.raw_file_path,
        fonte_legenda=ep.fonte_legenda,
        em_substituicao=ep.em_substituicao,
        pode_buscar_pt=pode_buscar_pt,
        retry_count=ep.retry_count,
        torrent_hash=ep.torrent_hash,
        airing_at_utc=ep.airing_at_utc or "",
        em_batch=bool(em_batch),
        file_size_bytes=max(0, int(file_size_bytes or 0)),
        anime_disk_usage_bytes=(
            None if anime_disk_usage_bytes is None else max(0, int(anime_disk_usage_bytes))
        ),
        anime_watched_disk_usage_bytes=(
            None
            if anime_watched_disk_usage_bytes is None
            else max(0, int(anime_watched_disk_usage_bytes))
        ),
    )


def converter_item_temporada_para_dto(
    item: SeasonCatalogEntry | Mapping[str, Any],
    synopsis_pt: str | None = None,
) -> AnimeSeasonCardDTO:
    """Converte uma entrada de catalogo da temporada no DTO da Grade Semanal."""
    entry = item if isinstance(item, SeasonCatalogEntry) else SeasonCatalogEntry.from_dict(item)
    return AnimeSeasonCardDTO(
        anilist_id=entry.anilist_id,
        canonical_title=entry.canonical_title or f"AniList {entry.anilist_id}",
        subtitle_romaji=entry.subtitle_romaji,
        studio=entry.studio,
        weekday_index=entry.weekday_index,
        airing_time_local=entry.airing_time_local or "--:--",
        next_episode_number=entry.next_episode_number,
        total_episodes=entry.episodes,
        cover_local_path=entry.cover_local_path,
        is_tracked=entry.is_tracked,
        is_delayed=entry.is_delayed,
        synopsis_short=entry.synopsis_short,
        synopsis_pt=synopsis_pt,
    )


def mapear_obra_para_dto(
    obra: TrackedMedia | Mapping[str, Any],
    episodios: Sequence[EpisodeViewDTO] = (),
    disk_usage_bytes: int = 0,
    watched_disk_usage_bytes: int = 0,
) -> TrackedAnimeDTO:
    """Mapeia os dados de uma obra acompanhada e seus episodios DTOs para TrackedAnimeDTO."""
    if isinstance(obra, TrackedMedia):
        return TrackedAnimeDTO(
            anilist_id=obra.anilist_id,
            canonical_title=obra.canonical_title,
            cover_local_path=obra.cover_local_path,
            total_episodes=obra.total_episodes,
            profile=converter_perfil_dominio_para_dto(obra.profile),
            episodes=tuple(episodios),
            disk_usage_bytes=max(0, int(disk_usage_bytes or 0)),
            watched_disk_usage_bytes=max(0, int(watched_disk_usage_bytes or 0)),
        )
    aid = int(obra["anilist_id"])
    perfil = obra["profile"]
    perfil_dto = (
        converter_perfil_dominio_para_dto(perfil)
        if isinstance(perfil, SearchProfile)
        else perfil
    )
    return TrackedAnimeDTO(
        anilist_id=aid,
        canonical_title=str(obra["canonical_title"]),
        cover_local_path=obra.get("cover_local_path"),
        total_episodes=obra.get("total_episodes"),
        profile=perfil_dto,
        episodes=tuple(episodios),
        disk_usage_bytes=max(0, int(disk_usage_bytes or 0)),
        watched_disk_usage_bytes=max(0, int(watched_disk_usage_bytes or 0)),
    )


def montar_watchlist_dtos(
    obras: Sequence[TrackedMedia | Mapping[str, Any]],
    episodios_por_obra: Mapping[int, Sequence[TrackedEpisode]] | None = None,
    progresso_por_episodio: Mapping[str, float] | None = None,
    bytes_por_obra: Mapping[int, int] | None = None,
    bytes_assistidos_por_obra: Mapping[int, int] | None = None,
    bytes_por_episodio: Mapping[str, int] | None = None,
) -> list[TrackedAnimeDTO]:
    """Mapeia obras acompanhadas e seus episodios para DTOs (funcao pura em memoria)."""
    resultado: list[TrackedAnimeDTO] = []
    eps_map = episodios_por_obra or {}
    prog_map = progresso_por_episodio or {}
    obra_bytes_map = bytes_por_obra or {}
    obra_watch_map = bytes_assistidos_por_obra or {}
    ep_bytes_map = bytes_por_episodio or {}
    for obra in obras:
        aid = obra.anilist_id if isinstance(obra, TrackedMedia) else int(obra["anilist_id"])
        eps_raw = eps_map.get(aid, ())
        contagem_hashes = Counter(
            ep.torrent_hash.strip().lower()
            for ep in eps_raw
            if ep.torrent_hash and ep.torrent_hash.strip()
        )
        eps = tuple(
            converter_episodio_para_dto(
                ep,
                download_progress=prog_map.get(ep.episode_id, prog_map.get(ep.torrent_hash or "", 0.0)),
                em_batch=bool(ep.torrent_hash and contagem_hashes.get(ep.torrent_hash.strip().lower(), 0) >= 2),
                file_size_bytes=ep_bytes_map.get(ep.episode_id, 0),
            )
            for ep in eps_raw
        )
        resultado.append(
            mapear_obra_para_dto(
                obra,
                eps,
                disk_usage_bytes=obra_bytes_map.get(aid, 0),
                watched_disk_usage_bytes=obra_watch_map.get(aid, 0),
            )
        )
    return resultado


def mapear_resultado_limpeza_assistidos_para_dto(
    resultado: Any,
) -> WatchedCleanupResultDTO:
    """Converte ResultadoLimpezaAssistidos de servico em WatchedCleanupResultDTO."""
    return WatchedCleanupResultDTO(
        anilist_id=int(getattr(resultado, "anilist_id", 0)),
        arquivos_removidos=int(getattr(resultado, "arquivos_removidos", 0)),
        bytes_liberados=int(getattr(resultado, "bytes_liberados", 0)),
        mensagem=str(getattr(resultado, "mensagem", "")),
    )


def mapear_resultado_reconciliacao_para_dto(
    resultado: ResultadoReconciliacaoBatch,
) -> BatchReconciliationResultDTO:
    """Converte ResultadoReconciliacaoBatch de dominio em DTO da apresentacao."""
    return BatchReconciliationResultDTO(
        anilist_id=resultado.anilist_id,
        arquivos_mapeados=resultado.arquivos_mapeados,
        episodios_corrigidos=resultado.episodios_corrigidos,
        episodios_atualizados_pt=resultado.episodios_atualizados_pt,
        episodios_vinculados=resultado.episodios_vinculados,
        mensagem=resultado.mensagem,
    )


def mapear_resultado_migracao_para_dto(
    resultado: ResultadoMigracaoBiblioteca,
) -> LibraryMigrationResultDTO:
    """Converte a entidade de dominio de migracao em DTO da camada visual."""
    return LibraryMigrationResultDTO(
        success=resultado.success,
        has_enough_space=resultado.has_enough_space,
        old_library_dir=resultado.old_library_dir,
        new_library_dir=resultado.new_library_dir,
        moved_files_count=resultado.moved_files_count,
        required_bytes=resultado.required_bytes,
        available_bytes=resultado.available_bytes,
        temp_downloads_dir=resultado.temp_downloads_dir,
        message=resultado.message,
        errors=resultado.errors,
    )


def mapear_resultado_otimizacao_para_dto(
    resultado: ResultadoOtimizacaoBiblioteca,
) -> LibraryOptimizationResultDTO:
    """Converte o resultado de deduplicacao de hardlinks em DTO da camada visual."""
    return LibraryOptimizationResultDTO(
        arquivos_verificados=resultado.arquivos_verificados,
        hardlinks_criados=resultado.hardlinks_criados,
        bytes_economizados=resultado.bytes_economizados,
        ja_hardlinks=resultado.ja_hardlinks,
        ignorados_diferentes=resultado.ignorados_diferentes,
        erros=resultado.erros,
        mensagem=resultado.mensagem,
    )


def mapear_diagnostico_para_dto(dados: Mapping[str, Any]) -> DiagnosticoSistemaDTO:
    """Converte snapshot tecnico coletado no nucleo para DiagnosticoSistemaDTO imutavel."""
    return DiagnosticoSistemaDTO(
        versao_app=str(dados.get("versao_app") or ""),
        sistema_operacional=str(dados.get("sistema_operacional") or ""),
        python_versao=str(dados.get("python_versao") or ""),
        dev_mode=bool(dados.get("dev_mode", False)),
        nivel_log=str(dados.get("nivel_log") or "INFO"),
        caminhos=dict(dados.get("caminhos") or {}),
        arquivos_config=dict(dados.get("arquivos_config") or {}),
        integracoes=dict(dados.get("integracoes") or {}),
        banco=dict(dados.get("banco") or {}),
        cache_disco=dict(dados.get("cache_disco") or {}),
    )


def mapear_diagnostico_armazenamento_para_dto(
    resumo: DiagnosticoArmazenamentoDisco,
) -> DiskStorageSummaryDTO:
    """Converte diagnostico deduplicado de disco para DTO de apresentacao."""
    return DiskStorageSummaryDTO(
        bytes_biblioteca=int(resumo.bytes_biblioteca),
        bytes_downloads=int(resumo.bytes_downloads),
        bytes_livres_volume=int(resumo.bytes_livres_volume),
        arquivos_temp_assistidos=int(resumo.arquivos_temp_assistidos),
        bytes_temp_assistidos=int(resumo.bytes_temp_assistidos),
        arquivos_temp_orfaos=int(resumo.arquivos_temp_orfaos),
        bytes_temp_orfaos=int(resumo.bytes_temp_orfaos),
        arquivos_biblioteca_orfaos=int(resumo.arquivos_biblioteca_orfaos),
        bytes_biblioteca_orfaos=int(resumo.bytes_biblioteca_orfaos),
        possui_temp_legado=bool(resumo.possui_temp_legado),
    )


def mapear_resultado_limpeza_sobras_para_dto(
    resultado: ResultadoLimpezaSobrasDisco,
) -> OrphanCleanupResultDTO:
    """Converte resultado da limpeza seletiva de sobras e orfaos para DTO."""
    return OrphanCleanupResultDTO(
        arquivos_temp_removidos=int(resultado.arquivos_temp_removidos),
        bytes_temp_liberados=int(resultado.bytes_temp_liberados),
        arquivos_biblioteca_removidos=int(resultado.arquivos_biblioteca_removidos),
        bytes_biblioteca_liberados=int(resultado.bytes_biblioteca_liberados),
        episodios_atualizados=int(resultado.episodios_atualizados),
        pastas_vazias_removidas=int(resultado.pastas_vazias_removidas),
        bloqueados=tuple(resultado.bloqueados),
        erros=tuple(resultado.erros),
        mensagem=resultado.mensagem,
    )
