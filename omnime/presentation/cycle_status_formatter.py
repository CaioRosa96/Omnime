"""Formatador puro (Zero-GUI) de status humano do ciclo de automacao para o rodape."""
from __future__ import annotations

from datetime import datetime
from typing import Optional


def formatar_status_ciclo_ui(
    buscados: int,
    processados: int,
    horario_local: Optional[str] = None,
) -> str:
    """Converte o resumo numerico do ciclo em mensagem legivel com horario da verificacao."""
    hora = (horario_local or "").strip() or datetime.now().strftime("%H:%M")
    qtd_buscados = max(0, int(buscados))
    qtd_processados = max(0, int(processados))
    if qtd_buscados == 0 and qtd_processados == 0:
        return f"Última verificação às {hora} • Nenhuma novidade"

    partes: list[str] = []
    if qtd_buscados > 0:
        rotulo_b = "busca" if qtd_buscados == 1 else "buscas"
        partes.append(f"{qtd_buscados} {rotulo_b}")
    if qtd_processados > 0:
        rotulo_p = "episódio preparado" if qtd_processados == 1 else "episódios preparados"
        partes.append(f"{qtd_processados} {rotulo_p}")
    return f"Última verificação às {hora} • {', '.join(partes)}"
