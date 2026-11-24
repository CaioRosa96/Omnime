"""Carregador assincrono e cache LRU de imagens de capa em background (Zero-GUI)."""
from __future__ import annotations

from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
import os
import threading
from typing import Any, Callable, Optional
from PIL import Image

ChaveCapa = tuple[str, tuple[int, int]]
CallbackCapa = Callable[[str, Optional[Image.Image]], None]
_RESAMPLING_LANCZOS = getattr(getattr(Image, "Resampling", Image), "LANCZOS", 1)


class CarregadorCapas:
    """Decodifica e redimensiona capas via Pillow em pool dedicado com cache LRU."""

    def __init__(self, limite_cache: int = 250, max_workers: int = 2) -> None:
        self._limite_cache = max(1, int(limite_cache))
        self._max_workers = max(1, int(max_workers))
        self._lock = threading.Lock()
        self._cache_pil: OrderedDict[ChaveCapa, Image.Image] = OrderedDict()
        self._cache_ctk: OrderedDict[ChaveCapa, Any] = OrderedDict()
        self._em_andamento: dict[ChaveCapa, list[CallbackCapa]] = {}
        self._pool: Optional[ThreadPoolExecutor] = None
        self._encerrado = False

    def _obter_pool(self) -> ThreadPoolExecutor:
        if self._pool is None:
            self._pool = ThreadPoolExecutor(
                max_workers=self._max_workers,
                thread_name_prefix="OmnimeImgDecode",
            )
        return self._pool

    def obter_ctk_cache(self, caminho: str, tamanho_fisico: tuple[int, int]) -> Any:
        """Retorna CTkImage em cache promovendo-a no LRU (uso exclusivo na UI thread)."""
        chave = (caminho, tamanho_fisico)
        imagem = self._cache_ctk.get(chave)
        if imagem is not None:
            self._cache_ctk.move_to_end(chave)
        return imagem

    def armazenar_ctk_cache(self, caminho: str, tamanho_fisico: tuple[int, int], imagem_ctk: Any) -> None:
        """Armazena CTkImage no cache LRU respeitando o limite configurado."""
        chave = (caminho, tamanho_fisico)
        if chave in self._cache_ctk:
            self._cache_ctk.move_to_end(chave)
        elif len(self._cache_ctk) >= self._limite_cache:
            self._cache_ctk.popitem(last=False)
        self._cache_ctk[chave] = imagem_ctk

    def obter_pil_cache(self, caminho: str, tamanho_fisico: tuple[int, int]) -> Optional[Image.Image]:
        """Consulta de forma thread-safe o cache LRU de imagens PIL ja redimensionadas."""
        chave = (caminho, tamanho_fisico)
        with self._lock:
            img = self._cache_pil.get(chave)
            if img is not None:
                self._cache_pil.move_to_end(chave)
            return img

    def _registrar_pil_cache(self, chave: ChaveCapa, img: Image.Image) -> None:
        with self._lock:
            if chave in self._cache_pil:
                self._cache_pil.move_to_end(chave)
            elif len(self._cache_pil) >= self._limite_cache:
                self._cache_pil.popitem(last=False)
            self._cache_pil[chave] = img

    @staticmethod
    def decodificar_imagem(caminho: str, tamanho_fisico: tuple[int, int]) -> Optional[Image.Image]:
        """Le, converte para RGBA e redimensiona a imagem no tamanho fisico alvo."""
        if not caminho or not os.path.isfile(caminho):
            return None
        largura = max(1, int(tamanho_fisico[0]))
        altura = max(1, int(tamanho_fisico[1]))
        alvo = (largura, altura)
        try:
            with Image.open(caminho) as img_origem:
                img_rgba = img_origem.convert("RGBA")
                if img_rgba.size != alvo:
                    img_rgba = img_rgba.resize(alvo, _RESAMPLING_LANCZOS)
                return img_rgba
        except Exception:
            return None

    def solicitar_decodificacao(
        self,
        caminho: str,
        tamanho_fisico: tuple[int, int],
        ao_concluir: CallbackCapa,
    ) -> None:
        """Agenda decodificacao assincrona com deduplicacao para requisicoes simultaneas."""
        if not caminho:
            ao_concluir(caminho, None)
            return

        img_cache = self.obter_pil_cache(caminho, tamanho_fisico)
        if img_cache is not None:
            ao_concluir(caminho, img_cache)
            return

        chave = (caminho, tamanho_fisico)
        with self._lock:
            if self._encerrado:
                return
            esperando = self._em_andamento.get(chave)
            if esperando is not None:
                esperando.append(ao_concluir)
                return
            self._em_andamento[chave] = [ao_concluir]
            pool = self._obter_pool()

        def _worker() -> None:
            img = self.decodificar_imagem(caminho, tamanho_fisico)
            if img is not None:
                self._registrar_pil_cache(chave, img)
            with self._lock:
                callbacks = self._em_andamento.pop(chave, [])
                encerrado = self._encerrado
            if encerrado:
                return
            for cb in callbacks:
                try:
                    cb(caminho, img)
                except Exception:
                    pass

        try:
            pool.submit(_worker)
        except RuntimeError:
            with self._lock:
                self._em_andamento.pop(chave, None)

    def limpar_caches(self) -> None:
        """Esvazia os caches em memoria mantendo o pool utilizavel."""
        with self._lock:
            self._cache_pil.clear()
        self._cache_ctk.clear()

    def obter_estatisticas_cache(self) -> dict[str, int]:
        """Retorna estatisticas atuais dos caches LRU em memoria."""
        with self._lock:
            return {
                "pil_entradas": len(self._cache_pil),
                "ctk_entradas": len(self._cache_ctk),
                "limite": self._limite_cache,
                "em_andamento": len(self._em_andamento),
            }

    def encerrar(self) -> None:
        """Cancela pendencias e encerra o pool de decodificacao sem aguardar workers."""
        with self._lock:
            self._encerrado = True
            self._em_andamento.clear()
            pool = self._pool
            self._pool = None
        if pool is not None:
            pool.shutdown(wait=False, cancel_futures=True)


_CARREGADOR_LOCK = threading.Lock()
_CARREGADOR_GLOBAL: Optional[CarregadorCapas] = None


def obter_carregador_capas() -> CarregadorCapas:
    """Retorna a instancia global compartilhada de CarregadorCapas (recriavel apos shutdown)."""
    global _CARREGADOR_GLOBAL
    with _CARREGADOR_LOCK:
        if _CARREGADOR_GLOBAL is None or _CARREGADOR_GLOBAL._encerrado:
            _CARREGADOR_GLOBAL = CarregadorCapas()
        return _CARREGADOR_GLOBAL


def encerrar_carregador_capas() -> None:
    """Encerra a instancia global de CarregadorCapas no fechamento da aplicacao."""
    global _CARREGADOR_GLOBAL
    with _CARREGADOR_LOCK:
        instancia = _CARREGADOR_GLOBAL
        _CARREGADOR_GLOBAL = None
    if instancia is not None:
        instancia.encerrar()
