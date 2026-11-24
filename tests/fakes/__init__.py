"""Dubles determinísticos (Fakes) reutilizaveis para testes unitarios do Omnime."""
from __future__ import annotations

from .fake_adapters import (
    FakeDownloader,
    FakeIndexer,
    FakeMetadata,
    FakePlayer,
    FakePostProcessor,
)
from .fake_repository import FakeRepository
from .fake_view import FakeView

__all__ = [
    "FakeView",
    "FakeRepository",
    "FakeMetadata",
    "FakeIndexer",
    "FakeDownloader",
    "FakePostProcessor",
    "FakePlayer",
]
