"""Armazenamento local em memoria e disco (temporada_cache.json) do catalogo sazonal."""
from __future__ import annotations

from dataclasses import replace
import json
import os
from typing import Any, Mapping, Optional, Sequence

from ..domain.models import SeasonCatalogEntry
from .paths import obter_capas_dir_padrao

_EXTENSOES_CAPA = (".jpg", ".jpeg", ".png", ".webp")


class SeasonCacheStore:
    """Persiste e consulta entradas de catalogo em memoria e no arquivo temporada_cache.json."""

    def __init__(
        self,
        cache_file_path: Optional[str] = None,
        capas_dir: Optional[str] = None,
    ) -> None:
        self._cache_file_path = cache_file_path
        self._capas_dir = capas_dir or obter_capas_dir_padrao()
        self._itens: dict[int, SeasonCatalogEntry] = {}

    def definir_capas_dir(self, capas_dir: str) -> None:
        """Atualiza o diretorio de cache de capas e temporada em disco."""
        self._capas_dir = capas_dir

    def resolver_caminho_cache(self) -> Optional[str]:
        """Retorna o caminho completo de temporada_cache.json ou None se indisponivel."""
        if self._cache_file_path:
            return self._cache_file_path
        if isinstance(self._capas_dir, str) and self._capas_dir:
            return os.path.join(self._capas_dir, "temporada_cache.json")
        return None

    def obter(self, anilist_id: int) -> Optional[SeasonCatalogEntry]:
        """Recupera uma entrada em cache em memoria pelo ID AniList."""
        return self._itens.get(anilist_id)

    def registrar(self, itens: Sequence[SeasonCatalogEntry | Mapping[str, Any]]) -> None:
        """Registra ou atualiza entradas no cache em memoria."""
        for item in itens:
            if isinstance(item, SeasonCatalogEntry):
                self._itens[item.anilist_id] = item
            elif isinstance(item, Mapping) and "anilist_id" in item:
                entry = SeasonCatalogEntry.from_dict(item)
                self._itens[entry.anilist_id] = entry

    def salvar(self, itens: Sequence[SeasonCatalogEntry]) -> None:
        """Grava a lista de entradas da temporada em temporada_cache.json."""
        caminho = self.resolver_caminho_cache()
        if not caminho:
            return
        try:
            os.makedirs(os.path.dirname(os.path.abspath(caminho)), exist_ok=True)
            serializados = [item.to_dict() for item in itens]
            with open(caminho, "w", encoding="utf-8") as arq:
                json.dump(serializados, arq, ensure_ascii=False)
        except OSError:
            pass

    def carregar(self, ids_seguidos: set[int]) -> list[SeasonCatalogEntry]:
        """Carrega rapidamente a ultima grade salva em disco com flags de watchlist atualizadas."""
        caminho = self.resolver_caminho_cache()
        if not caminho or not os.path.isfile(caminho):
            return []
        try:
            with open(caminho, "r", encoding="utf-8") as arq:
                brutos = json.load(arq)
            if not isinstance(brutos, list):
                return []
        except (OSError, ValueError):
            return []

        resultado: list[SeasonCatalogEntry] = []
        for item in brutos:
            if not isinstance(item, Mapping) or "anilist_id" not in item:
                continue
            aid = int(item["anilist_id"])
            capa_local = item.get("cover_local_path")
            if isinstance(capa_local, str) and capa_local and not os.path.isfile(capa_local):
                capa_local = None
            elif capa_local is not None and not isinstance(capa_local, str):
                capa_local = None
            if not capa_local and self._capas_dir:
                cand_capa = os.path.join(self._capas_dir, f"{aid}.jpg")
                if os.path.isfile(cand_capa):
                    capa_local = cand_capa
            entry = replace(
                SeasonCatalogEntry.from_dict(item, default_id=aid),
                is_tracked=aid in ids_seguidos,
                cover_local_path=capa_local,
            )
            self._itens[aid] = entry
            resultado.append(entry)
        return resultado

    def limpar_disco(self) -> dict[str, int]:
        """Remove temporada_cache.json e arquivos de capa em disco sem recursao."""
        cache_temporada_removido = 0
        caminho_cache = self.resolver_caminho_cache()
        if caminho_cache:
            for idx, alvo in enumerate((caminho_cache, f"{caminho_cache}.tmp")):
                if os.path.isfile(alvo):
                    try:
                        os.remove(alvo)
                        if idx == 0:
                            cache_temporada_removido = 1
                    except OSError:
                        pass

        capas_removidas = 0
        if isinstance(self._capas_dir, str) and os.path.isdir(self._capas_dir):
            try:
                for entrada in os.scandir(self._capas_dir):
                    if entrada.is_file() and entrada.name.lower().endswith(_EXTENSOES_CAPA):
                        try:
                            os.remove(entrada.path)
                            capas_removidas += 1
                        except OSError:
                            pass
            except OSError:
                pass

        self._itens.clear()
        return {
            "capas_removidas": capas_removidas,
            "cache_temporada_removido": cache_temporada_removido,
        }
