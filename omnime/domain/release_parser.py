"""Parser deterministico de nomenclatura de releases de animes (Nyaa / Fansubs)."""
from __future__ import annotations

import re
from collections.abc import Sequence

from .enums import RecapPolicy
from .models import ReleaseCandidate, SearchProfile
from .release_sanitizacao import (
    RE_GRUPO_INICIAL,
    extrair_flags_idioma,
    extrair_metadados_batch,
    extrair_temporada_de_titulo_obra,
    extrair_temporada_obra,
    extrair_temporadas_release,
    limpar_titulo_batch_ou_episodio,
    obter_cabecalho_antes_pipe,
    remover_tokens_tecnicos,
)


class ReleaseParser:
    """Extrai metadados estruturados de titulos de torrents e realiza matching com a Watchlist."""

    _RE_GRUPO = RE_GRUPO_INICIAL
    _RE_RESOLUCAO = re.compile(r"(?i)\b(2160p|1080p|720p|480p)\b")
    _RE_CODEC = re.compile(r"(?i)\b(x264|x265|h\.?264|h\.?265|hevc|avc)\b")
    _RE_TEMPORADA_EP = re.compile(r"(?i)\bS\d+\s*E(\d+(?:\.\d+)?)(?:v\d+)?\b(?!\s*(?:[-~]|to)\s*(?:S\d+\s*)?E?\d)")
    _RE_EPISODIO_SIMPLES = re.compile(r"(?:[-_\s]+|^)(\d+(?:\.\d+)?)(?:v\d+)?(?=[\s\(\[_]|\.mkv|\.mp4|$)")
    _RE_RECAP = re.compile(r"(?i)\b(recap|special|sp)\b|\.5\b")
    _RE_TEMPORADA_ISOLADA = re.compile(
        r"(?i)(?:\bS0?\d{1,2}\b(?!\s*E\d)|\bSeasons?\s*0?\d{1,2}(?:\s*[-~]\s*0?\d{1,2})?\b"
        r"|\b\d{1,2}(?:st|nd|rd|th)\s+Season\b)"
    )

    extrair_temporada_obra = staticmethod(extrair_temporada_obra)
    extrair_temporadas_release = staticmethod(extrair_temporadas_release)
    extrair_temporada_de_titulo_obra = staticmethod(extrair_temporada_de_titulo_obra)

    @classmethod
    def normalizar_texto(cls, texto: str) -> str:
        """Remove pontuacao, acentos e espacos multiplos para comparacao resiliente."""
        limpo = re.sub(r"[^\w\s]", " ", texto.lower())
        return re.sub(r"\s+", " ", limpo).strip()

    @classmethod
    def extrair_grupo(cls, raw_title: str) -> str | None:
        match = cls._RE_GRUPO.match(raw_title.strip())
        return match.group(1).strip() if match else None

    @classmethod
    def extrair_resolucao(cls, raw_title: str) -> str | None:
        match = cls._RE_RESOLUCAO.search(raw_title)
        return match.group(1).lower() if match else None

    @classmethod
    def normalizar_codec(cls, codec: str | None) -> str | None:
        """Normaliza H.264/AVC para x264 e H.265/HEVC para x265."""
        if not codec:
            return None
        limpo = re.sub(r"[\s._-]+", "", codec.strip().lower())
        if not limpo or limpo == "qualquer":
            return None
        if limpo in ("x264", "h264", "avc"):
            return "x264"
        if limpo in ("x265", "h265", "hevc"):
            return "x265"
        return codec.strip().lower()

    @classmethod
    def extrair_codec(cls, raw_title: str) -> str | None:
        match = cls._RE_CODEC.search(raw_title)
        return cls.normalizar_codec(match.group(1)) if match else None

    @classmethod
    def _extrair_episodio_bruto(cls, raw_title: str) -> float | None:
        cabecalho = obter_cabecalho_antes_pipe(raw_title)
        match_s_e = cls._RE_TEMPORADA_EP.search(cabecalho)
        if match_s_e:
            try:
                return float(match_s_e.group(1))
            except ValueError:
                pass

        sem_grupo = cls._RE_GRUPO.sub("", cabecalho).strip()
        sem_tags = re.sub(r"\[.*?\]|\(.*?\)", " ", sem_grupo)
        sem_temp = cls._RE_TEMPORADA_ISOLADA.sub(" ", sem_tags)
        limpo = remover_tokens_tecnicos(sem_temp)

        candidatos: list[float] = []
        for match in cls._RE_EPISODIO_SIMPLES.finditer(limpo):
            try:
                candidatos.append(float(match.group(1)))
            except ValueError:
                continue
        return candidatos[-1] if candidatos else None

    @classmethod
    def extrair_numero_episodio(cls, raw_title: str) -> float | None:
        """Extrai o numero do episodio individual; retorna None se o titulo for um Batch ou sem episodio."""
        ep_cand = cls._extrair_episodio_bruto(raw_title)
        eh_batch, _, _, _ = extrair_metadados_batch(raw_title, possui_episodio_unico=ep_cand is not None)
        if eh_batch:
            return None
        return ep_cand

    @classmethod
    def extrair_titulo_limpo(cls, raw_title: str) -> str:
        """Remove tags de grupo, resolucao, hash, batch e episodio, deixando o nome do anime."""
        sem_grupo = cls._RE_GRUPO.sub("", raw_title).strip()
        return limpar_titulo_batch_ou_episodio(sem_grupo)

    @classmethod
    def is_recap(cls, raw_title: str, episode_number: float | None = None) -> bool:
        if episode_number is not None and (episode_number % 1.0) == 0.5:
            return True
        return bool(cls._RE_RECAP.search(obter_cabecalho_antes_pipe(raw_title)))

    @classmethod
    def parse_release(
        cls,
        raw_title: str,
        magnet_url: str = "",
        torrent_hash: str = "",
        pub_date_utc: str = "",
        size_bytes: int = 0,
    ) -> ReleaseCandidate | None:
        """Realiza o parse completo de uma string de release do Nyaa (episodio unico ou Batch)."""
        ep_bruto = cls._extrair_episodio_bruto(raw_title)
        eh_batch, ep_ini, ep_fim, season_num = extrair_metadados_batch(
            raw_title, possui_episodio_unico=ep_bruto is not None
        )
        if not eh_batch and ep_bruto is None:
            return None

        ep_num = 0.0 if eh_batch else float(ep_bruto or 0.0)
        parsed_title = cls.extrair_titulo_limpo(raw_title)
        group = cls.extrair_grupo(raw_title)
        resolution = cls.extrair_resolucao(raw_title)
        codec = cls.extrair_codec(raw_title)
        recap = False if eh_batch else cls.is_recap(raw_title, ep_num)
        tem_pt, tem_multi, _, _, eng_dub_only = extrair_flags_idioma(raw_title)

        return ReleaseCandidate(
            raw_title=raw_title,
            parsed_title=parsed_title,
            episode_number=ep_num,
            is_recap=recap,
            group=group,
            resolution=resolution,
            codec=codec,
            magnet_url=magnet_url,
            torrent_hash=torrent_hash,
            pub_date_utc=pub_date_utc,
            size_bytes=size_bytes,
            is_batch=eh_batch,
            episode_start=ep_ini,
            episode_end=ep_fim,
            season_number=season_num,
            has_multi_sub=tem_multi,
            has_pt_sub=tem_pt,
            is_english_dub_only=eng_dub_only,
        )

    @classmethod
    def corresponde_ao_anime(
        cls,
        candidate_title: str,
        canonical_title: str,
        aliases: Sequence[str] = (),
        raw_title: str = "",
    ) -> bool:
        """Verifica se o titulo corresponde ao anime/aliases validando estritamente a temporada."""
        fonte_marcador = raw_title or candidate_title
        temps_rel = extrair_temporadas_release(fonte_marcador)
        temp_obra = extrair_temporada_obra(canonical_title, aliases)
        if temps_rel:
            temp_esperada = temp_obra if temp_obra is not None else 1
            if temp_esperada not in temps_rel:
                return False

        textos_cand = [t for t in (cls.normalizar_texto(candidate_title), cls.normalizar_texto(raw_title)) if t]
        for alvo_bruto in (canonical_title, *aliases):
            alvo = cls.normalizar_texto(alvo_bruto)
            if not alvo:
                continue
            padrao_alvo = rf"\b{re.escape(alvo)}\b"
            if any(t == alvo or re.search(padrao_alvo, t) for t in textos_cand):
                return True

            num_temp, base_bruta = extrair_temporada_de_titulo_obra(alvo_bruto)
            if num_temp is not None and base_bruta:
                base_alvo = cls.normalizar_texto(base_bruta)
                if base_alvo and num_temp in temps_rel:
                    padrao_base = rf"\b{re.escape(base_alvo)}\b"
                    if any(t == base_alvo or re.search(padrao_base, t) for t in textos_cand):
                        return True
        return False

    @classmethod
    def atende_perfil(
        cls,
        candidate: ReleaseCandidate,
        profile: SearchProfile,
        estrito: bool = True,
    ) -> bool:
        """Verifica se o candidato satisfaz os criterios tecnicos (ou obrigatorios se estrito=False)."""
        if candidate.is_recap and profile.recap_policy == RecapPolicy.IGNORAR:
            return False
        if profile.resolution and profile.resolution != "Qualquer":
            if candidate.resolution and candidate.resolution.lower() != profile.resolution.lower():
                return False
        if not estrito:
            return True
        if profile.preferred_groups:
            grupos_alvo = [g.lower() for g in profile.preferred_groups if g]
            if candidate.group and candidate.group.lower() not in grupos_alvo:
                return False
        alvo_codec = cls.normalizar_codec(profile.codec)
        cand_codec = cls.normalizar_codec(candidate.codec)
        if alvo_codec and cand_codec and cand_codec != alvo_codec:
            return False
        return True

    @classmethod
    def calcular_pontuacao_perfil(
        cls,
        candidate: ReleaseCandidate,
        profile: SearchProfile,
    ) -> int:
        """Pontua candidato priorizando PT-BR/Multi-Sub e penalizando English-Sub/English Dub."""
        if not cls.atende_perfil(candidate, profile, estrito=False):
            return -1

        score = 10
        if profile.resolution and profile.resolution != "Qualquer":
            if candidate.resolution and candidate.resolution.lower() == profile.resolution.lower():
                score += 20

        if profile.preferred_groups and candidate.group:
            grupos_alvo = [g.lower() for g in profile.preferred_groups if g.strip()]
            grp_low = candidate.group.lower()
            if grp_low in grupos_alvo:
                score += max(50, 100 - grupos_alvo.index(grp_low) * 10)

        score += cls._pontuar_codec(candidate, profile)
        score += cls._pontuar_idioma(candidate, profile)
        return max(1, score)

    @classmethod
    def _pontuar_codec(cls, candidate: ReleaseCandidate, profile: SearchProfile) -> int:
        alvo_codec = cls.normalizar_codec(profile.codec)
        if not alvo_codec:
            return 0
        cand_codec = cls.normalizar_codec(candidate.codec)
        if cand_codec == alvo_codec:
            return 30
        if cand_codec is None:
            return 10
        return 0

    @staticmethod
    def _pontuar_idioma(candidate: ReleaseCandidate, profile: SearchProfile) -> int:
        tem_pt, tem_multi, tem_dual, eng_sub_only, eng_dub_only = extrair_flags_idioma(candidate.raw_title)
        tem_pt = tem_pt or candidate.has_pt_sub
        tem_multi = tem_multi or candidate.has_multi_sub
        eng_dub_only = eng_dub_only or candidate.is_english_dub_only
        alvo_pt = str(profile.target_subtitle_lang or "").strip().lower().startswith("pt")

        bonus = 0
        if tem_pt and alvo_pt:
            bonus += 35
        elif tem_multi:
            bonus += 25
        elif tem_dual and not eng_dub_only:
            bonus += 3

        if eng_sub_only and alvo_pt:
            bonus -= 10
        if eng_dub_only:
            bonus -= 30
        return bonus
