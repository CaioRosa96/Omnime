"""Cache persistente em disco de sinopses traduzidas indexado por anilist_id e hash."""
from __future__ import annotations

import hashlib
import json
import os
import threading
from typing import Optional

from .paths import obter_capas_dir_padrao

_NOME_ARQUIVO_CACHE = "sinopses_pt_cache.json"


def _hash_texto(texto: str) -> str:
    return hashlib.sha1(texto.strip().encode("utf-8")).hexdigest()[:12]


class SynopsisCacheStore:
    """Mantem traducoes de sinopses em memoria e em sinopses_pt_cache.json."""

    def __init__(
        self,
        capas_dir: Optional[str] = None,
        cache_file_path: Optional[str] = None,
    ) -> None:
        self._capas_dir = capas_dir or obter_capas_dir_padrao()
        self._cache_file_path = cache_file_path
        self._lock = threading.RLock()
        self._carregado = False
        self._entradas: dict[str, dict[str, str]] = {}

    def definir_capas_dir(self, capas_dir: str) -> None:
        """Atualiza o diretorio onde sinopses_pt_cache.json e armazenado."""
        with self._lock:
            if capas_dir == self._capas_dir:
                return
            self._capas_dir = capas_dir
            self._carregado = False
            self._entradas.clear()

    def resolver_caminho_cache(self) -> Optional[str]:
        """Retorna o caminho completo do arquivo de cache de sinopses."""
        if self._cache_file_path:
            return self._cache_file_path
        if isinstance(self._capas_dir, str) and self._capas_dir:
            return os.path.join(self._capas_dir, _NOME_ARQUIVO_CACHE)
        return None

    def _garantir_carregado(self) -> None:
        if self._carregado:
            return
        self._carregado = True
        caminho = self.resolver_caminho_cache()
        if not caminho or not os.path.isfile(caminho):
            return
        try:
            with open(caminho, "r", encoding="utf-8") as arq:
                bruto = json.load(arq)
            if not isinstance(bruto, dict):
                return
            for chave, val in bruto.items():
                if isinstance(val, dict) and isinstance(val.get("hash"), str) and isinstance(val.get("pt"), str):
                    self._entradas[str(chave)] = {"hash": val["hash"], "pt": val["pt"]}
        except (OSError, ValueError):
            pass

    def _gravar_atomico(self) -> None:
        caminho = self.resolver_caminho_cache()
        if not caminho:
            return
        try:
            pasta = os.path.dirname(os.path.abspath(caminho))
            os.makedirs(pasta, exist_ok=True)
            temporario = f"{caminho}.tmp"
            with open(temporario, "w", encoding="utf-8") as arq:
                json.dump(self._entradas, arq, ensure_ascii=False)
            os.replace(temporario, caminho)
        except OSError:
            pass

    def obter(self, anilist_id: int, texto_original: str) -> Optional[str]:
        """Retorna a sinopse em PT-BR em cache se o hash do texto original coincidir."""
        limpo = (texto_original or "").strip()
        if not limpo:
            return None
        hash_esperado = _hash_texto(limpo)
        with self._lock:
            self._garantir_carregado()
            item = self._entradas.get(str(int(anilist_id)))
            if item is not None and item.get("hash") == hash_esperado:
                return item.get("pt") or None
        return None

    def salvar(self, anilist_id: int, texto_original: str, texto_pt: str) -> None:
        """Registra uma traducao concluida e persiste atomicamente em disco."""
        limpo_orig = (texto_original or "").strip()
        limpo_pt = (texto_pt or "").strip()
        if not limpo_orig or not limpo_pt:
            return
        with self._lock:
            self._garantir_carregado()
            self._entradas[str(int(anilist_id))] = {
                "hash": _hash_texto(limpo_orig),
                "pt": limpo_pt,
            }
            self._gravar_atomico()

    def limpar_disco(self) -> int:
        """Remove sinopses_pt_cache.json do disco e limpa o indice em memoria."""
        with self._lock:
            qtd = len(self._entradas)
            self._entradas.clear()
            self._carregado = True
            caminho = self.resolver_caminho_cache()
            removido = 0
            if caminho:
                for idx, alvo in enumerate((caminho, f"{caminho}.tmp")):
                    if os.path.isfile(alvo):
                        try:
                            os.remove(alvo)
                            if idx == 0:
                                removido = max(1, qtd)
                        except OSError:
                            pass
            return removido
