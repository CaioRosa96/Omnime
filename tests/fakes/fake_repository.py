"""Duble em memoria de RepositoryPort para testes rapidos sem I/O SQLite."""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace

from omnime.domain.enums import EpisodeStatus
from omnime.domain.formatadores import atingiu_limiar_assistido
from omnime.domain.models import SearchProfile, TrackedEpisode, TrackedMedia


class FakeRepository:
    """Implementacao deterministica em memoria do contrato RepositoryPort."""

    def __init__(self) -> None:
        self.obras: dict[int, TrackedMedia] = {}
        self.aliases: dict[int, list[str]] = {}
        self.episodios: dict[str, TrackedEpisode] = {}

    def salvar_obra(
        self,
        anilist_id: int,
        canonical_title: str,
        profile: SearchProfile,
        title_romaji: str | None = None,
        title_english: str | None = None,
        title_native: str | None = None,
        total_episodes: int | None = None,
        studio: str | None = None,
        cover_url: str | None = None,
        cover_local_path: str | None = None,
    ) -> None:
        existente = self.obras.get(anilist_id)
        self.obras[anilist_id] = TrackedMedia(
            anilist_id=anilist_id,
            canonical_title=canonical_title,
            profile=profile,
            title_romaji=title_romaji,
            title_english=title_english,
            title_native=title_native,
            total_episodes=total_episodes,
            studio=studio,
            cover_url=cover_url,
            cover_local_path=cover_local_path or (existente.cover_local_path if existente else None),
        )
        if profile.custom_aliases:
            self.adicionar_aliases(anilist_id, profile.custom_aliases)

    def remover_obra(self, anilist_id: int) -> bool:
        existed = anilist_id in self.obras
        self.obras.pop(anilist_id, None)
        self.aliases.pop(anilist_id, None)
        for eid in [k for k, v in self.episodios.items() if v.anilist_id == anilist_id]:
            self.episodios.pop(eid, None)
        return existed

    def obter_obra(self, anilist_id: int) -> TrackedMedia | None:
        return self.obras.get(anilist_id)

    def listar_obras(self) -> list[TrackedMedia]:
        return sorted(self.obras.values(), key=lambda x: x.canonical_title)

    def adicionar_aliases(self, anilist_id: int, aliases: Sequence[str]) -> None:
        atuais = self.aliases.setdefault(anilist_id, [])
        for alias in aliases:
            limpo = alias.strip()
            if limpo and limpo not in atuais:
                atuais.append(limpo)

    def obter_aliases(self, anilist_id: int) -> list[str]:
        return list(self.aliases.get(anilist_id, []))

    def salvar_episodio(self, ep: TrackedEpisode) -> None:
        existente = self.episodios.get(ep.episode_id)
        if existente is not None:
            ep = replace(
                ep,
                torrent_hash=ep.torrent_hash or existente.torrent_hash,
                raw_file_path=ep.raw_file_path or existente.raw_file_path,
                processed_file_path=ep.processed_file_path or existente.processed_file_path,
            )
        self.episodios[ep.episode_id] = ep

    def obter_episodio(self, episode_id: str) -> TrackedEpisode | None:
        return self.episodios.get(episode_id)

    def obter_episodio_por_numero(self, anilist_id: int, episode_number: float) -> TrackedEpisode | None:
        for ep in self.episodios.values():
            if ep.anilist_id == anilist_id and abs(ep.episode_number - episode_number) < 0.001:
                return ep
        return None

    def listar_episodios(
        self,
        anilist_id: int | None = None,
        status: EpisodeStatus | None = None,
    ) -> list[TrackedEpisode]:
        res = [
            ep
            for ep in self.episodios.values()
            if (anilist_id is None or ep.anilist_id == anilist_id)
            and (status is None or ep.status == status)
        ]
        return sorted(res, key=lambda e: e.episode_number)

    def listar_episodios_agrupados(self) -> dict[int, list[TrackedEpisode]]:
        agrupados: dict[int, list[TrackedEpisode]] = {}
        for ep in sorted(self.episodios.values(), key=lambda e: (e.anilist_id, e.episode_number)):
            agrupados.setdefault(ep.anilist_id, []).append(ep)
        return agrupados

    def atualizar_reproducao(
        self,
        episode_id: str,
        position_ms: int,
        duration_ms: int,
        is_watched: bool | None = None,
    ) -> bool:
        ep = self.episodios.get(episode_id)
        if ep is None:
            return False
        watched_efetivo = (
            is_watched
            if is_watched is not None
            else (True if atingiu_limiar_assistido(position_ms, duration_ms) else ep.is_watched)
        )
        novo_status = EpisodeStatus.ASSISTIDO if watched_efetivo else ep.status
        self.episodios[episode_id] = replace(
            ep,
            playback_position_ms=position_ms,
            duration_ms=duration_ms,
            is_watched=watched_efetivo,
            status=novo_status,
        )
        return True

    def limpar_arquivo_processado(self, episode_id: str, limpar_raw: bool = False) -> bool:
        ep = self.episodios.get(episode_id)
        if ep is None:
            return False
        if limpar_raw:
            self.episodios[episode_id] = replace(
                ep, processed_file_path=None, raw_file_path=None, torrent_hash=None
            )
        else:
            self.episodios[episode_id] = replace(ep, processed_file_path=None)
        return True

    def checkpoint_wal(self) -> None:
        pass

    def encerrar(self) -> None:
        self.checkpoint_wal()
