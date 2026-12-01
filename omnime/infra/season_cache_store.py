"""Armazenamento local em memoria e disco (temporada_cache.json) do catalogo sazonal."""
from __future__ import annotations

import json
import os
from collections.abc import Mapping, Sequence
from dataclasses import replace
from typing import Any

from ..domain.formatadores import obter_estacao_e_ano_atuais
from ..domain.models import SeasonCatalogEntry
from .paths import obter_capas_dir_padrao

_EXTENSOES_CAPA = (".jpg", ".jpeg", ".png", ".webp")


class SeasonCacheStore:
    """Persiste e consulta entradas de catalogo em memoria e arquivos JSON por temporada."""

    def __init__(
        self,
        cache_file_path: str | None = None,
        capas_dir: str | None = None,
    ) -> None:
        self._cache_file_path = cache_file_path
        self._capas_dir = capas_dir or obter_capas_dir_padrao()
        self._itens: dict[int, SeasonCatalogEntry] = {}
        self._temporadas: dict[tuple[str, int], list[SeasonCatalogEntry]] = {}

    def definir_capas_dir(self, capas_dir: str) -> None:
        """Atualiza o diretorio de cache de capas e temporada em disco."""
        self._capas_dir = capas_dir

    def resolver_caminho_cache(
        self, season: str | None = None, year: int | None = None
    ) -> str | None:
        """Retorna o caminho completo do JSON de cache (geral ou especifico por temporada/ano)."""
        if self._cache_file_path and season is None and year is None:
            return self._cache_file_path
        if season and year is not None:
            if isinstance(self._capas_dir, str) and self._capas_dir:
                return os.path.join(
                    self._capas_dir, f"temporada_cache_{season.strip().upper()}_{int(year)}.json"
                )
            if self._cache_file_path:
                pasta = os.path.dirname(os.path.abspath(self._cache_file_path))
                return os.path.join(
                    pasta, f"temporada_cache_{season.strip().upper()}_{int(year)}.json"
                )
            return None
        if self._cache_file_path:
            return self._cache_file_path
        if isinstance(self._capas_dir, str) and self._capas_dir:
            return os.path.join(self._capas_dir, "temporada_cache.json")
        return None

    def obter(self, anilist_id: int) -> SeasonCatalogEntry | None:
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

    def _gravar_json(self, caminho: str, itens: Sequence[SeasonCatalogEntry]) -> None:
        try:
            os.makedirs(os.path.dirname(os.path.abspath(caminho)), exist_ok=True)
            serializados = [item.to_dict() for item in itens]
            temporario = f"{caminho}.tmp"
            with open(temporario, "w", encoding="utf-8") as arq:
                json.dump(serializados, arq, ensure_ascii=False)
            os.replace(temporario, caminho)
        except OSError:
            pass

    def salvar(
        self,
        itens: Sequence[SeasonCatalogEntry],
        season: str | None = None,
        year: int | None = None,
    ) -> None:
        """Grava a lista de entradas da temporada no cache especifico e no cache principal quando atual."""
        lista = list(itens)
        if season and year is not None:
            chave = (season.strip().upper(), int(year))
            self._temporadas[chave] = lista
            caminho_temp = self.resolver_caminho_cache(season=chave[0], year=chave[1])
            if caminho_temp:
                self._gravar_json(caminho_temp, lista)
            est_atual, ano_atual = obter_estacao_e_ano_atuais(uppercase=True)
            if chave != (est_atual, ano_atual):
                return
        caminho = self.resolver_caminho_cache()
        if caminho:
            self._gravar_json(caminho, lista)

    def _hidratar_lista(
        self, brutos: Sequence[Any], ids_seguidos: set[int]
    ) -> list[SeasonCatalogEntry]:
        resultado: list[SeasonCatalogEntry] = []
        for item in brutos:
            if isinstance(item, SeasonCatalogEntry):
                aid = item.anilist_id
                capa_local = item.cover_local_path
                entry_base = item
            elif isinstance(item, Mapping) and "anilist_id" in item:
                aid = int(item["anilist_id"])
                capa_local = item.get("cover_local_path")
                entry_base = SeasonCatalogEntry.from_dict(item, default_id=aid)
            else:
                continue
            if isinstance(capa_local, str) and capa_local and not os.path.isfile(capa_local):
                capa_local = None
            elif capa_local is not None and not isinstance(capa_local, str):
                capa_local = None
            if not capa_local and self._capas_dir:
                cand_capa = os.path.join(self._capas_dir, f"{aid}.jpg")
                if os.path.isfile(cand_capa):
                    capa_local = cand_capa
            entry = replace(
                entry_base,
                is_tracked=aid in ids_seguidos,
                cover_local_path=capa_local,
            )
            self._itens[aid] = entry
            resultado.append(entry)
        return resultado

    def carregar(
        self,
        ids_seguidos: set[int],
        season: str | None = None,
        year: int | None = None,
    ) -> list[SeasonCatalogEntry]:
        """Carrega rapidamente a grade salva em memoria/disco com flags de watchlist atualizadas."""
        if season and year is not None:
            chave = (season.strip().upper(), int(year))
            em_memoria = self._temporadas.get(chave)
            if em_memoria:
                return self._hidratar_lista(em_memoria, ids_seguidos)
        caminho = self.resolver_caminho_cache(season=season, year=year)
        if not caminho or not os.path.isfile(caminho):
            return []
        try:
            with open(caminho, encoding="utf-8") as arq:
                brutos = json.load(arq)
            if not isinstance(brutos, list):
                return []
        except (OSError, ValueError):
            return []
        hidratados = self._hidratar_lista(brutos, ids_seguidos)
        if season and year is not None and hidratados:
            self._temporadas[(season.strip().upper(), int(year))] = hidratados
        return hidratados

    def limpar_disco(self) -> dict[str, int]:
        """Remove caches de temporada JSON e arquivos de capa em disco sem recursao."""
        caminhos_json: list[str] = []
        caminho_cache = self.resolver_caminho_cache()
        if caminho_cache:
            caminhos_json.extend((caminho_cache, f"{caminho_cache}.tmp"))

        capas_removidas = self._limpar_capas_e_coletar_jsons(caminhos_json)
        cache_temporada_removido = self._remover_arquivos_json(caminhos_json)

        self._itens.clear()
        self._temporadas.clear()
        return {
            "capas_removidas": capas_removidas,
            "cache_temporada_removido": cache_temporada_removido,
        }

    def _limpar_capas_e_coletar_jsons(self, caminhos_json: list[str]) -> int:
        if not isinstance(self._capas_dir, str) or not os.path.isdir(self._capas_dir):
            return 0
        capas_removidas = 0
        try:
            for entrada in os.scandir(self._capas_dir):
                if not entrada.is_file():
                    continue
                nome_low = entrada.name.lower()
                if nome_low.endswith(_EXTENSOES_CAPA):
                    capas_removidas += int(self._tentar_remover(entrada.path))
                elif nome_low.startswith("temporada_cache") and (
                    nome_low.endswith(".json") or nome_low.endswith(".json.tmp")
                ):
                    caminhos_json.append(entrada.path)
        except OSError:
            pass
        return capas_removidas

    @classmethod
    def _remover_arquivos_json(cls, caminhos_json: list[str]) -> int:
        removidos = 0
        vistos: set[str] = set()
        for alvo in caminhos_json:
            norm = os.path.normcase(os.path.abspath(alvo))
            if norm in vistos or not os.path.isfile(alvo):
                continue
            vistos.add(norm)
            if cls._tentar_remover(alvo) and alvo.lower().endswith(".json"):
                removidos += 1
        return removidos

    @staticmethod
    def _tentar_remover(caminho: str) -> bool:
        try:
            os.remove(caminho)
            return True
        except OSError:
            return False
