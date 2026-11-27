"""Definicoes puras (Zero-GUI) de atalhos de teclado, validacao de conflitos e serializacao."""
from __future__ import annotations

from dataclasses import dataclass
import json
from types import MappingProxyType
from typing import Mapping, Optional


@dataclass(frozen=True, slots=True)
class ShortcutSpec:
    """Especificacao imutavel de um atalho configuravel do Omnime."""

    acao_id: str
    categoria: str
    rotulo: str
    padrao: str


ESPECIFICACOES_ATALHOS: tuple[ShortcutSpec, ...] = (
    ShortcutSpec("aba_grade", "Navegacao", "Ir para Grade Semanal", "Ctrl+1"),
    ShortcutSpec("aba_watchlist", "Navegacao", "Ir para Minha Watchlist", "Ctrl+2"),
    ShortcutSpec("aba_em_andamento", "Navegacao", "Ir para Prontos / Continuar", "Ctrl+3"),
    ShortcutSpec("aba_downloads", "Navegacao", "Ir para Downloads e Pipeline", "Ctrl+4"),
    ShortcutSpec("focar_filtro", "Busca e Catalogo", "Focar filtro da tela atual", "Ctrl+F"),
    ShortcutSpec("busca_global", "Busca e Catalogo", "Abrir Busca Global AniList", "Ctrl+K"),
    ShortcutSpec("sincronizar_temporada", "Busca e Catalogo", "Sincronizar temporada selecionada", "F5"),
    ShortcutSpec("limpar_busca", "Busca e Catalogo", "Limpar filtro da tela atual", "Escape"),
    ShortcutSpec("executar_ciclo", "Watchlist e Automacao", "Executar ciclo do scheduler agora", "Ctrl+R"),
    ShortcutSpec(
        "alternar_recolher_todos",
        "Watchlist e Automacao",
        "Recolher / Expandir todos na Watchlist",
        "Ctrl+Shift+C",
    ),
    ShortcutSpec("abrir_configuracoes", "Sistema", "Abrir Configuracoes", "Ctrl+,"),
    ShortcutSpec("abrir_temas", "Sistema", "Abrir seletor de Temas", "Ctrl+T"),
    ShortcutSpec("alternar_logs", "Sistema", "Alternar Console de Logs (Modo Dev)", "Ctrl+L"),
)

_SPEC_POR_ID: Mapping[str, ShortcutSpec] = MappingProxyType(
    {spec.acao_id: spec for spec in ESPECIFICACOES_ATALHOS}
)

ATALHOS_PADRAO: Mapping[str, str] = MappingProxyType(
    {spec.acao_id: spec.padrao for spec in ESPECIFICACOES_ATALHOS}
)


def normalizar_sequencia_atalho(seq: Optional[str]) -> str:
    """Normaliza uma string de combinacao de teclas removendo espacos extras."""
    if seq is None:
        return ""
    limpa = str(seq).strip()
    if not limpa:
        return ""
    partes = [p.strip() for p in limpa.split("+") if p.strip()]
    if not partes:
        return ""
    normalizadas: list[str] = []
    mapa_mod = {
        "ctrl": "Ctrl",
        "control": "Ctrl",
        "shift": "Shift",
        "alt": "Alt",
        "meta": "Meta",
        "esc": "Escape",
        "escape": "Escape",
    }
    for parte in partes:
        chave = parte.lower()
        if chave in mapa_mod:
            normalizadas.append(mapa_mod[chave])
        elif len(parte) == 1:
            normalizadas.append(parte.upper())
        elif chave.startswith("f") and chave[1:].isdigit():
            normalizadas.append(f"F{chave[1:]}")
        else:
            normalizadas.append(parte)
    return "+".join(normalizadas)


def mesclar_atalhos_personalizados(custom: Optional[Mapping[str, str]]) -> dict[str, str]:
    """Combina o mapa padrao com sobrescritas validas do usuario."""
    resultado = dict(ATALHOS_PADRAO)
    if not custom:
        return resultado
    for acao_id, seq in custom.items():
        if acao_id in _SPEC_POR_ID:
            resultado[acao_id] = normalizar_sequencia_atalho(seq)
    return resultado


def detectar_conflitos_atalhos(mapa: Mapping[str, str]) -> dict[str, tuple[str, ...]]:
    """Detecta combinacoes duplicadas nao vazias e retorna sequencia -> rotulos em conflito."""
    agrupado: dict[str, list[str]] = {}
    rotulo_seq: dict[str, str] = {}
    for spec in ESPECIFICACOES_ATALHOS:
        seq = normalizar_sequencia_atalho(mapa.get(spec.acao_id, spec.padrao))
        if not seq:
            continue
        chave = seq.casefold()
        agrupado.setdefault(chave, []).append(spec.rotulo)
        rotulo_seq.setdefault(chave, seq)
    return {
        rotulo_seq[chave]: tuple(rotulos)
        for chave, rotulos in agrupado.items()
        if len(rotulos) >= 2
    }


def serializar_atalhos_json(mapa: Mapping[str, str]) -> str:
    """Serializa apenas atalhos diferentes do padrao em JSON compacto."""
    mesclado = mesclar_atalhos_personalizados(mapa)
    diferencas = {
        acao_id: seq
        for acao_id, seq in mesclado.items()
        if seq != ATALHOS_PADRAO.get(acao_id, "")
    }
    if not diferencas:
        return ""
    return json.dumps(diferencas, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def desserializar_atalhos_json(raw: Optional[str]) -> dict[str, str]:
    """Carrega JSON de atalhos personalizados mesclando com os padroes de fabrica."""
    if not raw or not str(raw).strip():
        return dict(ATALHOS_PADRAO)
    try:
        dados = json.loads(str(raw))
    except (ValueError, TypeError):
        return dict(ATALHOS_PADRAO)
    if not isinstance(dados, Mapping):
        return dict(ATALHOS_PADRAO)
    filtrado = {
        str(k): str(v)
        for k, v in dados.items()
        if isinstance(k, str) and isinstance(v, str)
    }
    return mesclar_atalhos_personalizados(filtrado)
