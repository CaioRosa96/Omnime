"""Servico de aplicacao para traducao sob demanda e cache de sinopses."""
from __future__ import annotations

import threading

from ..ports.synopsis_cache_port import SynopsisCachePort
from ..ports.synopsis_translator_port import SynopsisTranslatorPort


class _SynopsisCacheEmMemoria:
    """Fallback em memoria sem I/O quando nenhum SynopsisCachePort persistente e injetado."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._dados: dict[tuple[int, str], str] = {}

    def definir_capas_dir(self, capas_dir: str) -> None:
        _ = capas_dir

    def obter(self, anilist_id: int, texto_original: str) -> str | None:
        chave = (int(anilist_id), (texto_original or "").strip())
        with self._lock:
            return self._dados.get(chave)

    def salvar(self, anilist_id: int, texto_original: str, texto_pt: str) -> None:
        orig = (texto_original or "").strip()
        pt = (texto_pt or "").strip()
        if not orig or not pt:
            return
        with self._lock:
            self._dados[(int(anilist_id), orig)] = pt

    def limpar_disco(self) -> int:
        with self._lock:
            qtd = len(self._dados)
            self._dados.clear()
            return qtd


class TradutorSinopsesService:
    """Coordena cache persistente local e SynopsisTranslatorPort sem chamadas duplicadas."""

    def __init__(
        self,
        translator: SynopsisTranslatorPort,
        cache_store: SynopsisCachePort | None = None,
    ) -> None:
        self._translator = translator
        self._cache: SynopsisCachePort = cache_store or _SynopsisCacheEmMemoria()
        self._em_voo_lock = threading.Lock()
        self._condicao = threading.Condition(self._em_voo_lock)
        self._em_voo: set[int] = set()

    def definir_capas_dir(self, capas_dir: str) -> None:
        """Atualiza o diretorio base onde o cache de sinopses e salvo."""
        self._cache.definir_capas_dir(capas_dir)

    def definir_translator(self, translator: SynopsisTranslatorPort) -> None:
        """Substitui o adaptador de traducao ativo."""
        self._translator = translator

    def obter_traducao_cache(self, anilist_id: int, texto_original: str) -> str | None:
        """Consulta apenas o cache local de forma O(1) sem acionar rede."""
        return self._cache.obter(anilist_id, texto_original)

    def traduzir_sinopse(
        self, anilist_id: int, texto_original: str, idioma_destino: str = "pt"
    ) -> str | None:
        """Retorna traducao do cache ou traduz via porta deduplicando requisicoes concorrentes."""
        limpo = (texto_original or "").strip()
        if not limpo:
            return None
        em_cache = self._cache.obter(anilist_id, limpo)
        if em_cache is not None:
            return em_cache

        with self._condicao:
            while anilist_id in self._em_voo:
                self._condicao.wait()
            em_cache = self._cache.obter(anilist_id, limpo)
            if em_cache is not None:
                return em_cache
            self._em_voo.add(anilist_id)

        try:
            traduzido = self._translator.traduzir_texto(limpo, idioma_destino=idioma_destino)
            if traduzido:
                self._cache.salvar(anilist_id, limpo, traduzido)
            return traduzido
        finally:
            with self._condicao:
                self._em_voo.discard(anilist_id)
                self._condicao.notify_all()

    def limpar_cache_disco(self) -> int:
        """Remove o cache persistido de sinopses traduzidas."""
        return self._cache.limpar_disco()
