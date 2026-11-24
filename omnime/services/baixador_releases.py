"""Shim de retrocompatibilidade para BaixadorReleasesGithub em omnime.infra."""
from __future__ import annotations

from ..infra.baixador_releases import BaixadorReleasesGithub, ErroDownloadPermanente

__all__ = ["BaixadorReleasesGithub", "ErroDownloadPermanente"]
