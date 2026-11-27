"""Utilitarios de seguranca para ciclo de vida de objetos C++/Qt (Shiboken)."""
from __future__ import annotations

from typing import Optional


def widget_qt_valido(widget: Optional[object]) -> bool:
    """Retorna True somente se o widget/QObject Qt ainda possuir wrapper C++ valido."""
    if widget is None:
        return False
    try:
        import shiboken6

        return bool(shiboken6.isValid(widget))
    except ImportError:
        pass
    except TypeError:
        return True
    try:
        getattr(widget, "objectName", lambda: "")()
        return True
    except RuntimeError:
        return False
