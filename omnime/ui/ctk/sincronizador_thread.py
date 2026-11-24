"""Sincronizador seguro de threads de trabalho para a UI thread do CustomTkinter."""
from __future__ import annotations

from collections import deque
import logging
import threading
import tkinter
from typing import Any, Callable, Optional

logger = logging.getLogger(__name__)


def _enfileirar_para_update_tk(mestre: tkinter.Misc, fn: Callable[[], None]) -> None:
    """Enfileira callback para execucao na main thread durante mestre.update() quando sem mainloop."""
    fila: Optional[deque[Callable[[], None]]] = getattr(mestre, "_omnime_ui_queue", None)
    if fila is None:
        fila = deque()
        setattr(mestre, "_omnime_ui_queue", fila)
        update_orig = mestre.update

        def _update_com_fila(*args: Any, **kwargs: Any) -> Any:
            if threading.current_thread() is threading.main_thread():
                while fila:
                    tarefa_ui = fila.popleft()
                    tarefa_ui()
            return update_orig(*args, **kwargs)

        setattr(mestre, "update", _update_com_fila)
    fila.append(fn)


def _widget_foi_destruido(mestre: Any) -> bool:
    """Verifica se o widget foi destruido via winfo_exists() e flags internas."""
    if mestre is None:
        return False
    if getattr(mestre, "_tclCommands", 1) is None:
        return True
    winfo_fn = getattr(mestre, "winfo_exists", None)
    if callable(winfo_fn):
        if isinstance(mestre, tkinter.Misc) and threading.current_thread() is not threading.main_thread():
            return False
        try:
            return not bool(winfo_fn())
        except Exception:
            return True
    return False


class SincronizadorUIThread:
    """Utilitario de despacho seguro para execucao assincrona com callbacks na UI thread."""

    def __init__(self, mestre: Any = None) -> None:
        self._mestre = mestre

    @staticmethod
    def agendar_na_ui(mestre: Any, callback: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
        """Executa callback na UI thread via after(0, ...) se disponivel, ou invoca na thread principal."""
        if not callable(callback):
            return

        if _widget_foi_destruido(mestre):
            logger.debug("Widget mestre destruido; descartando callback.")
            return

        def _executar() -> None:
            if _widget_foi_destruido(mestre):
                logger.debug("Widget mestre destruido; descartando execucao visual.")
                return
            try:
                callback(*args, **kwargs)
            except Exception as exc:
                logger.warning("Falha ao executar callback na UI thread: %s", exc)

        after_fn = getattr(mestre, "after", None)
        if callable(after_fn):
            try:
                after_fn(0, _executar)
                return
            except Exception as exc:
                msg = str(exc).lower()
                if (
                    "main thread is not in main loop" in msg
                    and isinstance(mestre, tkinter.Misc)
                    and not _widget_foi_destruido(mestre)
                ):
                    _enfileirar_para_update_tk(mestre, _executar)
                    return
                if (
                    threading.current_thread() is not threading.main_thread()
                    or isinstance(mestre, tkinter.Misc)
                    or _widget_foi_destruido(mestre)
                    or "destroyed" in msg
                    or "invalid command" in msg
                ):
                    logger.debug("Widget mestre indisponivel; descartando fallback na thread de trabalho: %s", exc)
                    return

        if threading.current_thread() is not threading.main_thread() and (
            isinstance(mestre, tkinter.Misc) or mestre is not None
        ):
            logger.debug("Bloqueado fallback direto fora da main thread.")
            return

        # So executa fallback direto se o widget nao foi destruido
        if not _widget_foi_destruido(mestre):
            _executar()

    @classmethod
    def envelopar_callback(
        cls, mestre: Any, callback: Optional[Callable[..., Any]]
    ) -> Optional[Callable[..., Any]]:
        """Retorna uma funcao wrapper thread-safe que redireciona qualquer chamada para a UI."""
        if callback is None:
            return None

        def _wrapper(*args: Any, **kwargs: Any) -> None:
            cls.agendar_na_ui(mestre, callback, *args, **kwargs)

        return _wrapper

    def agendar(self, callback: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
        """Atalho de instancia para agendar callback na UI thread do mestre associado."""
        self.agendar_na_ui(self._mestre, callback, *args, **kwargs)

    def criar_callback_seguro(
        self, callback: Optional[Callable[..., Any]]
    ) -> Optional[Callable[..., Any]]:
        """Atalho de instancia para envelopar um callback thread-safe no mestre associado."""
        return self.envelopar_callback(self._mestre, callback)

    def executar(
        self,
        tarefa: Callable[..., Any],
        *args: Any,
        ao_concluir: Optional[Callable[[Any], Any]] = None,
        ao_falhar: Optional[Callable[[Exception], Any]] = None,
        **kwargs: Any,
    ) -> threading.Thread:
        """Executa tarefa em thread daemon e despacha resultado/erro na UI thread."""
        return self.executar_assincrono(
            self._mestre,
            tarefa,
            *args,
            ao_concluir=ao_concluir,
            ao_falhar=ao_falhar,
            **kwargs,
        )

    @classmethod
    def executar_assincrono(
        cls,
        mestre: Any,
        tarefa: Callable[..., Any],
        *args: Any,
        ao_concluir: Optional[Callable[[Any], Any]] = None,
        ao_falhar: Optional[Callable[[Exception], Any]] = None,
        **kwargs: Any,
    ) -> threading.Thread:
        """Cria e inicia thread daemon que despacha ao_concluir ou ao_falhar via after(0, ...)."""
        def _trabalhador() -> None:
            try:
                resultado = tarefa(*args, **kwargs)
                if ao_concluir is not None:
                    cls.agendar_na_ui(mestre, cls._invocar_compativel, ao_concluir, resultado)
            except Exception as erro:
                if ao_falhar is not None:
                    cls.agendar_na_ui(mestre, cls._invocar_compativel, ao_falhar, erro)
                else:
                    logger.exception("Excecao nao tratada na tarefa assincrona: %s", erro)

        thread = threading.Thread(target=_trabalhador, daemon=True)
        thread.start()
        return thread

    @staticmethod
    def _invocar_compativel(callback: Callable[..., Any], dado: Any) -> None:
        """Invoca o callback com o dado; se nao aceitar argumentos posicionais, invoca sem argumentos."""
        try:
            callback(dado)
        except TypeError:
            callback()
