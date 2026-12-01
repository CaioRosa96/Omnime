"""Agendador em thread de segundo plano para execucao periodica de ciclos do Omnime."""
from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any


class AgendadorCiclos:
    """Gerencia thread daemon de scheduler com intervalo configuravel e cancelamento seguro."""

    def __init__(self, callback_ciclo: Callable[[], Any]) -> None:
        self._callback = callback_ciclo
        self._ativo = False
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    @property
    def ativo(self) -> bool:
        return self._ativo

    def iniciar(self, intervalo_segundos: float = 60.0, atraso_inicial_segundos: float = 5.0) -> None:
        """Inicia a thread daemon sem duplicar execucoes simultaneas."""
        if self._thread is not None and self._thread.is_alive():
            self._ativo = True
            return
        self._stop_event.clear()
        self._ativo = True

        def _loop() -> None:
            if atraso_inicial_segundos > 0 and self._stop_event.wait(timeout=atraso_inicial_segundos):
                return
            while not self._stop_event.is_set():
                if self._ativo:
                    try:
                        self._callback()
                    except Exception:
                        pass
                self._stop_event.wait(timeout=max(1.0, intervalo_segundos))

        self._thread = threading.Thread(target=_loop, name="OmnimeScheduler", daemon=True)
        self._thread.start()

    def parar(self) -> None:
        """Sinaliza parada do loop em background."""
        self._ativo = False
        self._stop_event.set()

    def alternar(self, ativo: bool) -> None:
        """Pausa ou retoma o disparo de novos ciclos do scheduler."""
        self._ativo = bool(ativo)
        if self._ativo and (self._thread is None or not self._thread.is_alive()):
            self.iniciar()
