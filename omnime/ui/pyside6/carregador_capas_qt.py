"""Cache LRU thread-safe de capas para PySide6 usando decodificacao em background."""
from __future__ import annotations

from collections import OrderedDict
from typing import Callable, Optional

from PySide6.QtGui import QImage, QPixmap

from ..carregador_capas import CarregadorCapas, ChaveCapa


class CarregadorCapasQt:
    """Adapta o decodificador assincrono Pillow em cache LRU de QPixmap para a thread Qt."""

    def __init__(self, limite_cache: int = 250, max_workers: int = 2) -> None:
        self._base = CarregadorCapas(limite_cache=limite_cache, max_workers=max_workers)
        self._limite_cache = max(1, int(limite_cache))
        self._cache_pixmap: OrderedDict[ChaveCapa, QPixmap] = OrderedDict()

    def obter_pixmap_cache(self, caminho: str, tamanho: tuple[int, int]) -> Optional[QPixmap]:
        """Retorna QPixmap ja armazenado promovendo-o no cache LRU (uso exclusivo na UI thread)."""
        chave = (caminho, tamanho)
        pixmap = self._cache_pixmap.get(chave)
        if pixmap is not None:
            self._cache_pixmap.move_to_end(chave)
        return pixmap

    def _armazenar_pixmap_cache(self, chave: ChaveCapa, pixmap: QPixmap) -> None:
        if chave in self._cache_pixmap:
            self._cache_pixmap.move_to_end(chave)
        elif len(self._cache_pixmap) >= self._limite_cache:
            self._cache_pixmap.popitem(last=False)
        self._cache_pixmap[chave] = pixmap

    def converter_pil_para_pixmap(self, caminho: str, tamanho: tuple[int, int], img_pil: object) -> Optional[QPixmap]:
        """Converte Pillow RGBA em QPixmap na UI thread usando copia segura do buffer."""
        chave = (caminho, tamanho)
        existente = self.obter_pixmap_cache(caminho, tamanho)
        if existente is not None:
            return existente
        try:
            rgba = getattr(img_pil, "convert")("RGBA")
            largura, altura = rgba.size
            dados = rgba.tobytes("raw", "RGBA")
            qimg = QImage(dados, largura, altura, largura * 4, QImage.Format.Format_RGBA8888).copy()
            pixmap = QPixmap.fromImage(qimg)
            if pixmap.isNull():
                return None
            self._armazenar_pixmap_cache(chave, pixmap)
            return pixmap
        except Exception:
            return None

    def solicitar_imagem(
        self,
        caminho: str,
        tamanho: tuple[int, int],
        ao_concluir: Callable[[str, Optional[object]], None],
    ) -> None:
        """Agenda decodificacao assincrona em pool sem criar QPixmap fora da thread principal."""
        self._base.solicitar_decodificacao(caminho, tamanho, ao_concluir)

    def limpar_caches(self) -> None:
        """Limpa caches PIL e QPixmap mantendo o pool utilizavel."""
        self._base.limpar_caches()
        self._cache_pixmap.clear()

    def obter_estatisticas_cache(self) -> dict[str, int]:
        """Retorna metricas de ocupacao do cache visual de capas."""
        stats = self._base.obter_estatisticas_cache()
        stats["ctk_entradas"] = len(self._cache_pixmap)
        stats["qt_entradas"] = len(self._cache_pixmap)
        return stats

    def encerrar(self) -> None:
        """Finaliza o pool de threads de decodificacao."""
        self._base.encerrar()
        self._cache_pixmap.clear()


_CARREGADOR_QT_GLOBAL: Optional[CarregadorCapasQt] = None


def obter_carregador_capas_qt() -> CarregadorCapasQt:
    """Retorna a instancia singleton de CarregadorCapasQt para a interface PySide6."""
    global _CARREGADOR_QT_GLOBAL
    if _CARREGADOR_QT_GLOBAL is None:
        _CARREGADOR_QT_GLOBAL = CarregadorCapasQt()
    return _CARREGADOR_QT_GLOBAL


def encerrar_carregador_capas_qt() -> None:
    """Encerra o carregador global ao fechar a aplicacao."""
    global _CARREGADOR_QT_GLOBAL
    if _CARREGADOR_QT_GLOBAL is not None:
        _CARREGADOR_QT_GLOBAL.encerrar()
        _CARREGADOR_QT_GLOBAL = None
