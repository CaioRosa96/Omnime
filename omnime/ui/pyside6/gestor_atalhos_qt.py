"""Gerenciador dinamico de atalhos QShortcut na janela principal PySide6."""
from __future__ import annotations

from collections.abc import Callable, Mapping

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QWidget

from ...presentation.shortcuts import (
    ESPECIFICACOES_ATALHOS,
    mesclar_atalhos_personalizados,
    normalizar_sequencia_atalho,
)


class GestorAtalhosQt:
    """Registra e atualiza ao vivo os QShortcut da InterfaceGraficaQt."""

    def __init__(
        self,
        janela: QWidget,
        acoes: Mapping[str, Callable[[], None]],
    ) -> None:
        self._janela = janela
        self._acoes = dict(acoes)
        self._atalhos: dict[str, QShortcut] = {}
        self._mapa_ativo: dict[str, str] = {}
        self._inicializar_atalhos()

    def _inicializar_atalhos(self) -> None:
        for spec in ESPECIFICACOES_ATALHOS:
            atalho = QShortcut(self._janela)
            atalho.setContext(Qt.ShortcutContext.WindowShortcut)
            cb = self._acoes.get(spec.acao_id)
            if cb is not None:
                atalho.activated.connect(cb)
            self._atalhos[spec.acao_id] = atalho
        self.aplicar_atalhos({})

    def aplicar_atalhos(self, mapa: Mapping[str, str]) -> dict[str, str]:
        """Reaplica sequencias de teclas ao vivo sem recriar a janela."""
        mesclado = mesclar_atalhos_personalizados(mapa)
        for acao_id, seq in mesclado.items():
            atalho = self._atalhos.get(acao_id)
            if atalho is None:
                continue
            norm = normalizar_sequencia_atalho(seq)
            if norm:
                atalho.setKey(QKeySequence(norm))
                atalho.setEnabled(True)
            else:
                atalho.setKey(QKeySequence())
                atalho.setEnabled(False)
        self._mapa_ativo = mesclado
        return dict(self._mapa_ativo)

    def obter_mapa_ativo(self) -> dict[str, str]:
        """Retorna copia do mapeamento de atalhos atualmente aplicado."""
        return dict(self._mapa_ativo)
