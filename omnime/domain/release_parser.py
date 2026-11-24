"""Parser deterministico de nomenclatura de releases de animes (Nyaa / Fansubs)."""
from __future__ import annotations

import re
from typing import Optional, Sequence
from .enums import RecapPolicy
from .models import ReleaseCandidate, SearchProfile


class ReleaseParser:
    """Extrai metadados estruturados de titulos de torrents e realiza matching com a Watchlist."""

    # Regex para grupo inicial [SubsPlease], [Erai-raws], etc.
    _RE_GRUPO = re.compile(r"^\[([a-zA-Z0-9_\-\.\s]+)\]")

    # Regex para resolucao (1080p, 720p, 2160p, 480p)
    _RE_RESOLUCAO = re.compile(r"(?i)\b(2160p|1080p|720p|480p)\b")

    # Regex para codec (x264, x265, H.264, H264, H.265, H265, hevc, avc)
    _RE_CODEC = re.compile(r"(?i)\b(x264|x265|h\.?264|h\.?265|hevc|avc)\b")

    # Regex para episodio no formato S01E05, S02E12
    _RE_TEMPORADA_EP = re.compile(r"(?i)\bS\d+\s*E(\d+(?:\.\d+)?)(?:v\d+)?\b")

    # Regex para episodio simples com traco ou espaco: " - 05", " - 06.5", " - 14v2", " 05 (1080p)"
    _RE_EPISODIO_SIMPLES = re.compile(r"(?:[-_\s]+|^)(\d+(?:\.\d+)?)(?:v\d+)?(?=[\s\(\[_]|\.mkv|\.mp4|$)")

    # Regex para identificar recaps explicitos
    _RE_RECAP = re.compile(r"(?i)\b(recap|special|sp)\b|\.5\b")
    _RE_SUFIXO_TEMPORADA = re.compile(r"(?i)(?:\bseason\s+(\d+)|(\d+)(?:st|nd|rd|th)\s+season)\b")
    _RE_ENGLISH_DUB = re.compile(r"(?i)\benglish\s+dub\b")
    _RE_MULTI_AUDIO_SUB = re.compile(r"(?i)\b(multi[-\s]?sub|dual[-\s]?audio)\b")

    @classmethod
    def normalizar_texto(cls, texto: str) -> str:
        """Remove pontuacao, acentos e espacos multiplos para comparacao resiliente."""
        limpo = re.sub(r"[^\w\s]", " ", texto.lower())
        return re.sub(r"\s+", " ", limpo).strip()

    @classmethod
    def extrair_grupo(cls, raw_title: str) -> Optional[str]:
        match = cls._RE_GRUPO.match(raw_title.strip())
        return match.group(1).strip() if match else None

    @classmethod
    def extrair_resolucao(cls, raw_title: str) -> Optional[str]:
        match = cls._RE_RESOLUCAO.search(raw_title)
        return match.group(1).lower() if match else None

    @classmethod
    def normalizar_codec(cls, codec: Optional[str]) -> Optional[str]:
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
    def extrair_codec(cls, raw_title: str) -> Optional[str]:
        match = cls._RE_CODEC.search(raw_title)
        return cls.normalizar_codec(match.group(1)) if match else None

    @classmethod
    def extrair_numero_episodio(cls, raw_title: str) -> Optional[float]:
        """Extrai o numero do episodio, suportando notacoes absolutas (05), recaps (06.5) e S01E05."""
        # 1. Tenta formato de temporada SxxExx
        match_s_e = cls._RE_TEMPORADA_EP.search(raw_title)
        if match_s_e:
            try:
                return float(match_s_e.group(1))
            except ValueError:
                pass

        # 2. Remove grupo inicial para nao confundir numeros do nome do grupo
        sem_grupo = cls._RE_GRUPO.sub("", raw_title).strip()

        # Remove sufixos de resolucao/hash [1080p] [CRC32]
        sem_tags = re.sub(r"\[.*?\]|\(.*?\)", "", sem_grupo).strip()

        # Procura ocorrencias de numeros no corpo do texto
        candidatos = []
        for match in cls._RE_EPISODIO_SIMPLES.finditer(sem_tags):
            try:
                num = float(match.group(1))
                candidatos.append(num)
            except ValueError:
                continue

        # Retorna o ultimo numero encontrado antes da extensao (padrao de animes)
        return candidatos[-1] if candidatos else None

    @classmethod
    def extrair_titulo_limpo(cls, raw_title: str) -> str:
        """Remove tags de grupo, resolucao, hash e numero de episodio, deixando o nome do anime."""
        sem_grupo = cls._RE_GRUPO.sub("", raw_title).strip()
        sem_tags = re.sub(r"\[.*?\]|\(.*?\)", "", sem_grupo).strip()

        # Remove marcadores de episodio no final
        limpo = cls._RE_TEMPORADA_EP.sub("", sem_tags)
        limpo = re.sub(r"(?:[-_\s]+)\d+(?:\.\d+)?(?:v\d+)?.*$", "", limpo)
        limpo = limpo.replace("_", " ").strip(" -_")
        return re.sub(r"\s+", " ", limpo).strip()

    @classmethod
    def is_recap(cls, raw_title: str, episode_number: Optional[float] = None) -> bool:
        if episode_number is not None and (episode_number % 1.0) == 0.5:
            return True
        return bool(cls._RE_RECAP.search(raw_title))

    @classmethod
    def parse_release(
        cls,
        raw_title: str,
        magnet_url: str = "",
        torrent_hash: str = "",
        pub_date_utc: str = "",
        size_bytes: int = 0,
    ) -> Optional[ReleaseCandidate]:
        """Realiza o parse completo de uma string de release do Nyaa."""
        ep_num = cls.extrair_numero_episodio(raw_title)
        if ep_num is None:
            return None

        parsed_title = cls.extrair_titulo_limpo(raw_title)
        group = cls.extrair_grupo(raw_title)
        resolution = cls.extrair_resolucao(raw_title)
        codec = cls.extrair_codec(raw_title)
        recap = cls.is_recap(raw_title, ep_num)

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
        )

    @classmethod
    def corresponde_ao_anime(
        cls,
        candidate_title: str,
        canonical_title: str,
        aliases: Sequence[str] = (),
        raw_title: str = "",
    ) -> bool:
        """Verifica se o titulo do release corresponde ao anime, aliases ou temporada."""
        textos_cand = [t for t in (cls.normalizar_texto(candidate_title), cls.normalizar_texto(raw_title)) if t]
        fonte_marcador = raw_title or candidate_title
        for alvo_bruto in (canonical_title, *aliases):
            alvo = cls.normalizar_texto(alvo_bruto)
            if not alvo:
                continue
            padrao_alvo = rf"\b{re.escape(alvo)}\b"
            if any(t == alvo or re.search(padrao_alvo, t) for t in textos_cand):
                return True
            m_temp = cls._RE_SUFIXO_TEMPORADA.search(alvo)
            if m_temp:
                num_temp = int(m_temp.group(1) or m_temp.group(2))
                base_alvo = cls.normalizar_texto(cls._RE_SUFIXO_TEMPORADA.sub("", alvo))
                padrao_temp = (
                    rf"(?i)(?:\bS0?{num_temp}(?:E\d+|\b)|\bSeason\s*{num_temp}\b"
                    rf"|\b{num_temp}(?:st|nd|rd|th)\s+Season\b)"
                )
                if base_alvo and re.search(padrao_temp, fonte_marcador):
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
        """Pontua candidato tratando fansubs e codec como preferencias com fallback."""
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

        alvo_codec = cls.normalizar_codec(profile.codec)
        if alvo_codec:
            cand_codec = cls.normalizar_codec(candidate.codec)
            if cand_codec == alvo_codec:
                score += 30
            elif cand_codec is None:
                score += 10

        if cls._RE_MULTI_AUDIO_SUB.search(candidate.raw_title):
            score += 5
        elif cls._RE_ENGLISH_DUB.search(candidate.raw_title):
            score -= 15

        return max(1, score)
