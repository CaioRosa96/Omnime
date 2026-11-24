"""Adaptador de cache em disco de imagens de capa usando Pillow com gravacao atomica."""
from __future__ import annotations

from io import BytesIO
import os
import threading
from typing import Optional

from PIL import Image

from ..logger import app_logger
from ..ports.cover_cache_port import CoverCachePort


class CoverCacheAdapter(CoverCachePort):
    """Armazena miniaturas JPEG de capas em disco de forma atomica e thread-safe."""

    def __init__(self, capas_dir: str) -> None:
        self._capas_dir = capas_dir

    @property
    def capas_dir(self) -> str:
        return self._capas_dir

    def obter_caminho_capa(self, anilist_id: int) -> Optional[str]:
        """Retorna o caminho local se a capa ja estiver em cache no disco."""
        destino = os.path.join(self._capas_dir, f"{anilist_id}.jpg")
        return destino if os.path.isfile(destino) else None

    def armazenar_capa(self, anilist_id: int, conteudo_bytes: bytes) -> Optional[str]:
        """Converte, redimensiona (220x310) e grava a capa de forma atomica."""
        os.makedirs(self._capas_dir, exist_ok=True)
        destino = os.path.join(self._capas_dir, f"{anilist_id}.jpg")
        if os.path.isfile(destino):
            return destino
        tmp_destino = f"{destino}.{threading.get_ident()}.tmp"
        try:
            with Image.open(BytesIO(conteudo_bytes)) as img:
                img_rgb = img.convert("RGB")
                img_rgb.thumbnail((220, 310))
                img_rgb.save(tmp_destino, format="JPEG", quality=88)
            os.replace(tmp_destino, destino)
            return destino
        except Exception as exc:
            if os.path.isfile(tmp_destino):
                try:
                    os.remove(tmp_destino)
                except OSError:
                    pass
            app_logger.warning("[CAPA] Falha ao processar capa %s: %s", anilist_id, exc, exc_info=True)
            return None
