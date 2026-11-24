"""Servico de selecao, ranking e resolucao de releases de episodios."""
from __future__ import annotations

from typing import Callable, Mapping, Optional, Sequence
from ..domain.models import ReleaseCandidate, SearchProfile, TrackedMedia
from ..domain.release_parser import ReleaseParser


class SeletorReleasesService:
    """Responsavel por ranquear releases candidatos e casar com o perfil de busca."""

    @staticmethod
    def combinar_aliases(
        obra: TrackedMedia | Mapping[str, object], aliases_banco: Sequence[str], profile: SearchProfile
    ) -> tuple[str, ...]:
        """Combina aliases do AniList, banco local e perfil de busca em tupla unica."""
        if isinstance(obra, TrackedMedia):
            romaji: object = obra.title_romaji
            english: object = obra.title_english
            native: object = obra.title_native
        else:
            romaji = obra.get("title_romaji")
            english = obra.get("title_english")
            native = obra.get("title_native")
        brutos = [
            romaji,
            english,
            native,
            *aliases_banco,
            *profile.custom_aliases,
        ]
        return tuple(dict.fromkeys(str(a).strip() for a in brutos if a and str(a).strip()))

    @staticmethod
    def gerar_termos_busca(canonical_title: str, aliases: Sequence[str]) -> list[str]:
        """Gera lista deduplicada de termos ASCII de busca priorizando titulo canonico e aliases curtos."""
        termos: list[str] = []
        vistos: set[str] = set()
        for idx, bruto in enumerate((canonical_title, *aliases)):
            termo = (bruto or "").strip()
            if not termo:
                continue
            if idx > 0 and (not termo.isascii() or len(termo) > 80):
                continue
            chave = termo.lower()
            if chave not in vistos:
                vistos.add(chave)
                termos.append(termo)
        return termos

    @staticmethod
    def eh_release_ideal(cand: Optional[ReleaseCandidate], profile: SearchProfile) -> bool:
        """Verifica se o candidato atende integralmente a resolucao, grupo e codec preferidos."""
        if cand is None:
            return False
        res_alvo = (profile.resolution or "").strip().lower()
        if res_alvo and res_alvo != "qualquer":
            if not cand.resolution or cand.resolution.strip().lower() != res_alvo:
                return False
        if profile.preferred_groups:
            grupos = {g.strip().lower() for g in profile.preferred_groups if g and g.strip()}
            if grupos and (not cand.group or cand.group.strip().lower() not in grupos):
                return False
        alvo_codec = ReleaseParser.normalizar_codec(profile.codec)
        if alvo_codec:
            cand_codec = ReleaseParser.normalizar_codec(cand.codec)
            if not cand_codec or cand_codec != alvo_codec:
                return False
        return True

    @classmethod
    def ranquear_melhor_release(
        cls,
        candidatos: Sequence[ReleaseCandidate],
        canonical_title: str,
        aliases: Sequence[str],
        episode_number: float,
        profile: SearchProfile,
    ) -> tuple[Optional[ReleaseCandidate], int]:
        """Avalia lista de candidatos e retorna o melhor release com sua pontuacao."""
        melhor: Optional[ReleaseCandidate] = None
        melhor_score = -1
        for cand in candidatos:
            if abs(cand.episode_number - episode_number) >= 0.001:
                continue
            if not ReleaseParser.corresponde_ao_anime(
                cand.parsed_title, canonical_title, aliases, raw_title=cand.raw_title
            ):
                continue
            score = ReleaseParser.calcular_pontuacao_perfil(cand, profile)
            if score > melhor_score:
                melhor = cand
                melhor_score = score
        return melhor, melhor_score

    @classmethod
    def selecionar_melhor_release(
        cls,
        candidatos: Sequence[ReleaseCandidate],
        canonical_title: str,
        aliases: Sequence[str],
        episode_number: float,
        profile: SearchProfile,
    ) -> Optional[ReleaseCandidate]:
        """Atalho que retorna o melhor candidato encontrado ou None."""
        return cls.ranquear_melhor_release(
            candidatos, canonical_title, aliases, episode_number, profile
        )[0]

    @staticmethod
    def acumular_candidatos_unicos(
        existentes: Sequence[ReleaseCandidate],
        novos: Sequence[ReleaseCandidate],
        filtro_opcional: Optional[Callable[[ReleaseCandidate], bool]] = None,
    ) -> list[ReleaseCandidate]:
        """Mescla listas de releases deduplicando por torrent_hash, magnet_url ou raw_title."""
        acumulados = list(existentes)
        vistos = {c.torrent_hash or c.magnet_url or c.raw_title for c in acumulados}
        for cand in novos:
            chave = cand.torrent_hash or cand.magnet_url or cand.raw_title
            if chave not in vistos and (filtro_opcional is None or filtro_opcional(cand)):
                vistos.add(chave)
                acumulados.append(cand)
        return acumulados
