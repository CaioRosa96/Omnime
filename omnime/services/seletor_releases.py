"""Servico de selecao, ranking e resolucao de releases de episodios e batches."""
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

        def _registrar(valor: str, exigir_ascii: bool) -> None:
            termo = (valor or "").strip()
            if not termo:
                return
            if exigir_ascii and (not termo.isascii() or len(termo) > 80):
                return
            chave = termo.lower()
            if chave not in vistos:
                vistos.add(chave)
                termos.append(termo)

        for idx, bruto in enumerate((canonical_title, *aliases)):
            _registrar(bruto, exigir_ascii=idx > 0)
            num_temp, base = ReleaseParser.extrair_temporada_de_titulo_obra(bruto)
            if num_temp is not None and base:
                _registrar(f"{base} S{num_temp:02d}", exigir_ascii=True)
        return termos

    @classmethod
    def gerar_termos_busca_episodio(
        cls,
        canonical_title: str,
        aliases: Sequence[str],
        episode_number: float,
        season_number: Optional[int] = None,
    ) -> list[str]:
        """Gera queries direcionadas para um episodio especifico (ex.: 'Clevatess S02E01', 'Clevatess II 01')."""
        ep_num = float(episode_number)
        ep_str = f"{int(ep_num):02d}" if ep_num.is_integer() else f"{ep_num:g}"
        temp = season_number if season_number is not None else ReleaseParser.extrair_temporada_obra(canonical_title, aliases)

        termos: list[str] = []
        vistos: set[str] = set()

        def _add(cand_termo: str) -> None:
            limpo = cand_termo.strip()
            if not limpo or len(limpo) > 90:
                return
            chave = limpo.lower()
            if chave not in vistos:
                vistos.add(chave)
                termos.append(limpo)

        for idx, bruto in enumerate((canonical_title, *aliases)):
            txt = (bruto or "").strip()
            if not txt or (idx > 0 and not txt.isascii()):
                continue
            num_local, base = ReleaseParser.extrair_temporada_de_titulo_obra(txt)
            temp_efetiva = num_local or temp
            if temp_efetiva and temp_efetiva >= 2 and base and base.isascii():
                _add(f"{base} S{temp_efetiva:02d}E{ep_str}")
            if len(txt) <= 65:
                _add(f"{txt} {ep_str}")
                if not temp_efetiva or temp_efetiva == 1:
                    _add(f"{txt} S01E{ep_str}")
            if len(termos) >= 4:
                break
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
        """Avalia lista de candidatos de episodio unico (nunca batches) e retorna o melhor."""
        melhor: Optional[ReleaseCandidate] = None
        melhor_score = -1
        for cand in candidatos:
            if cand.is_batch:
                continue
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
        """Atalho que retorna o melhor candidato de episodio unico encontrado ou None."""
        return cls.ranquear_melhor_release(
            candidatos, canonical_title, aliases, episode_number, profile
        )[0]

    @staticmethod
    def batch_cobre_episodio(cand: ReleaseCandidate, episode_number: float) -> bool:
        """Verifica se um ReleaseCandidate batch cobre o numero de episodio desejado."""
        if not cand.is_batch:
            return False
        if cand.episode_start is not None and cand.episode_end is not None:
            return (cand.episode_start - 0.001) <= episode_number <= (cand.episode_end + 0.001)
        return True

    @classmethod
    def ranquear_melhor_batch(
        cls,
        candidatos: Sequence[ReleaseCandidate],
        canonical_title: str,
        aliases: Sequence[str],
        profile: SearchProfile,
        episodios_desejados: Sequence[float] = (),
    ) -> tuple[Optional[ReleaseCandidate], int]:
        """Avalia candidatos de temporada/faixa completa (Batch) e retorna o melhor com pontuacao."""
        melhor: Optional[ReleaseCandidate] = None
        melhor_score = -1
        alvos = tuple(float(ep) for ep in episodios_desejados)
        for cand in candidatos:
            if not cand.is_batch:
                continue
            if alvos and not any(cls.batch_cobre_episodio(cand, ep) for ep in alvos):
                continue
            if not ReleaseParser.corresponde_ao_anime(
                cand.parsed_title, canonical_title, aliases, raw_title=cand.raw_title
            ):
                continue
            score = ReleaseParser.calcular_pontuacao_perfil(cand, profile)
            if score < 0:
                continue
            if alvos and all(cls.batch_cobre_episodio(cand, ep) for ep in alvos):
                score += 15
            if score > melhor_score:
                melhor = cand
                melhor_score = score
        return melhor, melhor_score

    @classmethod
    def selecionar_melhor_batch(
        cls,
        candidatos: Sequence[ReleaseCandidate],
        canonical_title: str,
        aliases: Sequence[str],
        profile: SearchProfile,
        episodios_desejados: Sequence[float] = (),
    ) -> Optional[ReleaseCandidate]:
        """Atalho que retorna o melhor candidato Batch compativel ou None."""
        return cls.ranquear_melhor_batch(
            candidatos, canonical_title, aliases, profile, episodios_desejados=episodios_desejados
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
