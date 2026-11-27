"""Testes unitarios do adaptador GoogleTranslate, cache de sinopses e servico."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from omnime.adapters.google_translate_adapter import GoogleTranslateAdapter
from omnime.infra.synopsis_cache_store import SynopsisCacheStore
from omnime.ports.synopsis_translator_port import SynopsisTranslatorPort
from omnime.services.tradutor_sinopses_service import TradutorSinopsesService


class _FakeResponse:
    def __init__(self, status_code: int, payload: Any = None) -> None:
        self.status_code = status_code
        self._payload = payload

    def json(self) -> Any:
        return self._payload

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


class _FakeSession:
    def __init__(self, respostas: list[_FakeResponse]) -> None:
        self._respostas = list(respostas)
        self.chamadas = 0
        self.fechada = False

    def get(self, url: str, params=None, timeout: float = 8.0) -> _FakeResponse:
        _ = (url, params, timeout)
        idx = min(self.chamadas, len(self._respostas) - 1)
        self.chamadas += 1
        return self._respostas[idx]

    def close(self) -> None:
        self.fechada = True


def test_google_translate_adapter_retry_403_e_disjuntor() -> None:
    relogio = [100.0]
    sleeps: list[float] = []
    sessao_retry = _FakeSession([
        _FakeResponse(503),
        _FakeResponse(200, [[["Ola mundo.", "Hello world.", None, None]]]),
    ])
    adapt = GoogleTranslateAdapter(
        max_retries=3,
        session_factory=lambda: sessao_retry,
        sleep_fn=sleeps.append,
        time_fn=lambda: relogio[0],
    )
    assert isinstance(adapt, SynopsisTranslatorPort)
    assert adapt.traduzir_texto("Hello world.") == "Ola mundo."
    assert sleeps == [0.5]
    assert sessao_retry.chamadas == 2
    adapt.fechar()
    assert sessao_retry.fechada is True

    # 403 nao deve retentar
    sessao_403 = _FakeSession([_FakeResponse(403)])
    adapt_403 = GoogleTranslateAdapter(
        max_retries=3, session_factory=lambda: sessao_403, sleep_fn=lambda _: None
    )
    assert adapt_403.traduzir_texto("Blocked") is None
    assert sessao_403.chamadas == 1

    # 429 abre disjuntor imediatamente e recupera apos cooldown
    sessao_429 = _FakeSession([
        _FakeResponse(429),
        _FakeResponse(200, [[["Recuperado", "Recovered", None, None]]]),
    ])
    adapt_429 = GoogleTranslateAdapter(
        cooldown_segundos=60.0,
        session_factory=lambda: sessao_429,
        sleep_fn=lambda _: None,
        time_fn=lambda: relogio[0],
    )
    assert adapt_429.traduzir_texto("A") is None
    assert adapt_429.esta_disponivel() is False
    assert adapt_429.traduzir_texto("B") is None
    assert sessao_429.chamadas == 1
    relogio[0] += 61.0
    assert adapt_429.esta_disponivel() is True
    assert adapt_429.traduzir_texto("Recovered") == "Recuperado"


def test_synopsis_cache_store_e_servico_deduplicacao(tmp_path: Path) -> None:
    store = SynopsisCacheStore(capas_dir=str(tmp_path))

    class _TradutorFake:
        def __init__(self) -> None:
            self.calls = 0

        def traduzir_texto(self, texto: str, idioma_destino: str = "pt") -> str:
            self.calls += 1
            return f"[PT:{idioma_destino}] {texto}"

        def esta_disponivel(self) -> bool:
            return True

        def fechar(self) -> None:
            pass

    fake = _TradutorFake()
    svc = TradutorSinopsesService(fake, cache_store=store)
    pt1 = svc.traduzir_sinopse(154587, "Frieren story.")
    assert pt1 == "[PT:pt] Frieren story."
    assert fake.calls == 1

    # Segunda chamada vem do cache sem chamar tradutor
    pt2 = svc.traduzir_sinopse(154587, "Frieren story.")
    assert pt2 == pt1
    assert fake.calls == 1

    # Mudanca do texto original invalida cache pelo hash
    pt3 = svc.traduzir_sinopse(154587, "Frieren updated story.")
    assert pt3 == "[PT:pt] Frieren updated story."
    assert fake.calls == 2

    # Novo store carrega do disco
    store_disco = SynopsisCacheStore(capas_dir=str(tmp_path))
    assert store_disco.obter(154587, "Frieren updated story.") == pt3
    assert store_disco.limpar_disco() >= 1
    assert store_disco.obter(154587, "Frieren updated story.") is None
