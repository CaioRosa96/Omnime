"""Formatador puro (Zero-GUI) para relatorios de diagnostico tecnico do sistema."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Union

from ..domain.formatadores import formatar_tamanho_bytes
from .contracts import DiagnosticoSistemaDTO

_CHAVES_SENSIVEIS = ("password", "senha", "token", "api_key")


def _eh_chave_sensivel(chave: str) -> bool:
    chave_low = str(chave).lower()
    return any(termo in chave_low for termo in _CHAVES_SENSIVEIS)


def _formatar_bool_status(valor: Any, sim: str = "SIM", nao: str = "NAO") -> str:
    return sim if bool(valor) else nao


def _para_mapa_diagnostico(dados: Union[DiagnosticoSistemaDTO, Mapping[str, Any]]) -> Mapping[str, Any]:
    if isinstance(dados, Mapping):
        return dados
    return {
        "versao_app": dados.versao_app,
        "sistema_operacional": dados.sistema_operacional,
        "python_versao": dados.python_versao,
        "dev_mode": dados.dev_mode,
        "nivel_log": dados.nivel_log,
        "caminhos": dados.caminhos,
        "arquivos_config": dados.arquivos_config,
        "integracoes": dados.integracoes,
        "banco": dados.banco,
        "cache_disco": dados.cache_disco,
    }


def formatar_relatorio_diagnostico(
    dados: Union[DiagnosticoSistemaDTO, Mapping[str, Any]],
    stats_cache: Mapping[str, int] | None = None,
) -> str:
    """Converte o diagnostico de sistema em relatorio textual legivel e livre de segredos."""
    mapa = _para_mapa_diagnostico(dados)
    linhas: list[str] = []

    linhas.append("=== APLICACAO ===")
    linhas.append(f"Versao           : {mapa.get('versao_app', '--')}")
    linhas.append(f"Sistema          : {mapa.get('sistema_operacional', '--')}")
    linhas.append(f"Python           : {mapa.get('python_versao', '--')}")
    linhas.append(f"Modo Desenv.     : {'ATIVO' if mapa.get('dev_mode') else 'INATIVO'}")
    linhas.append(f"Nivel de Log     : {mapa.get('nivel_log', 'INFO')}")

    integracoes = mapa.get("integracoes")
    if isinstance(integracoes, Mapping):
        linhas.append("")
        linhas.append("=== INTEGRACOES ===")
        linhas.append(f"qBittorrent      : {_formatar_bool_status(integracoes.get('qbittorrent_online'), 'ONLINE', 'OFFLINE')}")
        linhas.append(f"TradutorLegendas : {_formatar_bool_status(integracoes.get('tradutor_disponivel'), 'DISPONIVEL', 'AUSENTE')}")
        linhas.append(f"Player MPC-HC    : {_formatar_bool_status(integracoes.get('mpchc_disponivel'), 'DISPONIVEL', 'AUSENTE')}")
        linhas.append(f"Scheduler        : {_formatar_bool_status(integracoes.get('scheduler_ativo'), 'ATIVO', 'PAUSADO')}")
        ep_ativo = integracoes.get("active_player_episode_id") or "Nenhum"
        linhas.append(f"Reproducao Ativa : {ep_ativo}")

    banco = mapa.get("banco")
    arquivos_cfg = mapa.get("arquivos_config")
    cache_disco = mapa.get("cache_disco")
    linhas.append("")
    linhas.append("=== BANCO DE DADOS E CACHE ===")
    if isinstance(banco, Mapping):
        linhas.append(f"Obras seguidas   : {banco.get('total_obras', 0)}")
        linhas.append(f"Total episodios  : {banco.get('total_episodios', 0)}")
        por_status = banco.get("episodios_por_status")
        if isinstance(por_status, Mapping) and por_status:
            detalhes = ", ".join(f"{st}={qtd}" for st, qtd in sorted(por_status.items()))
            linhas.append(f"Por status       : {detalhes}")
    if isinstance(arquivos_cfg, Mapping):
        banco_bytes = int(arquivos_cfg.get("banco_bytes", 0) or 0)
        linhas.append(
            f"Arquivo SQLite   : {_formatar_bool_status(arquivos_cfg.get('banco_existe'), 'Presente', 'Ausente')} "
            f"({formatar_tamanho_bytes(banco_bytes)})"
        )
        linhas.append(
            f".env / pref.json : .env={_formatar_bool_status(arquivos_cfg.get('env_existe'))} | "
            f"preferencias.json={_formatar_bool_status(arquivos_cfg.get('preferencias_existe'))}"
        )
        linhas.append(
            f"Cache temporada  : {_formatar_bool_status(arquivos_cfg.get('cache_temporada_existe'), 'Presente', 'Ausente')}"
        )
    if isinstance(cache_disco, Mapping):
        capas_qtd = int(cache_disco.get("capas_arquivos", 0) or 0)
        capas_bytes = int(cache_disco.get("capas_bytes", 0) or 0)
        linhas.append(f"Capas em disco   : {capas_qtd} arquivo(s) ({formatar_tamanho_bytes(capas_bytes)})")
    if isinstance(stats_cache, Mapping):
        limite = stats_cache.get("limite", 0)
        linhas.append(
            f"Cache LRU capas  : PIL {stats_cache.get('pil_entradas', 0)}/{limite} | "
            f"Qt {stats_cache.get('qt_entradas', 0)}/{limite} | "
            f"Em andamento={stats_cache.get('em_andamento', 0)}"
        )

    caminhos = mapa.get("caminhos")
    if isinstance(caminhos, Mapping):
        linhas.append("")
        linhas.append("=== CAMINHOS RESOLVIDOS ===")
        for chave, valor in caminhos.items():
            if _eh_chave_sensivel(str(chave)):
                continue
            linhas.append(f"{str(chave):18}: {valor or '--'}")

    return "\n".join(linhas)
