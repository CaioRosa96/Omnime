"""Leitura e atualizacao atomica linha-a-linha de qBittorrent.ini sem usar configparser."""
from __future__ import annotations

import os
import secrets
from collections.abc import Mapping, Sequence


def obter_caminho_ini_perfil(profile_dir: str) -> str:
    """Retorna o caminho real onde o qBittorrent (--profile=<pasta>) grava o qBittorrent.ini."""
    return os.path.join(os.path.abspath(profile_dir), "qBittorrent", "config", "qBittorrent.ini")


def ler_linhas_ini_qt(caminho_ini: str) -> list[str]:
    """Le linhas de um arquivo INI do Qt tolerando UTF-8 com BOM e Latin-1."""
    if not os.path.isfile(caminho_ini):
        return []
    for enc in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            with open(caminho_ini, encoding=enc) as arq:
                texto = arq.read()
            if "\x00" in texto:
                continue
            return texto.splitlines()
        except OSError:
            return []
        except UnicodeError:
            continue
    return []


def ler_valor_chave_ini(linhas: Sequence[str], secao: str, chave: str) -> str | None:
    """Retorna o valor bruto de uma chave dentro de uma secao INI preservando casing."""
    secao_alvo = f"[{secao.strip().lower()}]"
    chave_alvo = chave.strip().lower()
    em_secao = False
    for linha in linhas:
        limpa = linha.strip()
        if limpa.startswith("[") and limpa.endswith("]"):
            em_secao = limpa.lower() == secao_alvo
            continue
        if em_secao and "=" in limpa and not limpa.startswith((";", "#")):
            k, v = limpa.split("=", 1)
            if k.strip().lower() == chave_alvo:
                return v.strip()
    return None


def _formatar_valor_ini_qt(valor: str) -> str:
    """Envolve valores @ByteArray(...) entre aspas como gravado pelo QSettings do qBittorrent."""
    if valor.startswith("@ByteArray(") and not (valor.startswith('"') and valor.endswith('"')):
        return f'"{valor}"'
    return valor


def _emitir_chaves_faltantes(
    sec_low: str,
    mapa_secoes: Mapping[str, Mapping[str, str]],
    mapa_ausentes: Mapping[str, Mapping[str, str]],
    gravadas_por_secao: dict[str, set[str]],
    saida: list[str],
) -> None:
    gravadas = gravadas_por_secao.setdefault(sec_low, set())
    for origem in (mapa_secoes.get(sec_low, {}), mapa_ausentes.get(sec_low, {})):
        for ch, val in origem.items():
            if ch.lower() not in gravadas:
                saida.append(f"{ch}={_formatar_valor_ini_qt(val)}")
                gravadas.add(ch.lower())


def _reescrever_linha_chave_secao(
    linha: str,
    limpa: str,
    secao_atual: str,
    mapa_secoes: Mapping[str, Mapping[str, str]],
    mapa_ausentes: Mapping[str, Mapping[str, str]],
    gravadas: set[str],
) -> str:
    chave_low = limpa.split("=", 1)[0].strip().lower()
    alvo_map = {k.lower(): (k, v) for k, v in mapa_secoes.get(secao_atual, {}).items()}
    if chave_low in alvo_map:
        ch_orig, novo_val = alvo_map[chave_low]
        gravadas.add(chave_low)
        return f"{ch_orig}={_formatar_valor_ini_qt(novo_val)}"
    if any(k.lower() == chave_low for k in mapa_ausentes.get(secao_atual, {})):
        gravadas.add(chave_low)
    return linha


def _atualizar_linhas_por_secao(
    linhas_existentes: Sequence[str],
    atualizacoes_por_secao: Mapping[str, Mapping[str, str]],
    somente_se_ausente: Mapping[str, Mapping[str, str]],
) -> list[str]:
    mapa_secoes = {sec.lower(): dict(chaves) for sec, chaves in atualizacoes_por_secao.items()}
    mapa_ausentes = {sec.lower(): dict(chaves) for sec, chaves in somente_se_ausente.items()}
    todas_secoes = set(mapa_secoes) | set(mapa_ausentes)

    secoes_vistas: set[str] = set()
    gravadas_por_secao: dict[str, set[str]] = {sec: set() for sec in todas_secoes}
    secao_atual: str | None = None
    saida: list[str] = []

    for linha in linhas_existentes:
        limpa = linha.strip()
        if limpa.startswith("[") and limpa.endswith("]"):
            if secao_atual in todas_secoes:
                _emitir_chaves_faltantes(secao_atual, mapa_secoes, mapa_ausentes, gravadas_por_secao, saida)
            secao_atual = limpa[1:-1].strip().lower()
            secoes_vistas.add(secao_atual)
            saida.append(linha)
            continue

        if secao_atual in todas_secoes and "=" in limpa and not limpa.startswith((";", "#")):
            assert secao_atual is not None
            gravadas = gravadas_por_secao.setdefault(secao_atual, set())
            saida.append(
                _reescrever_linha_chave_secao(linha, limpa, secao_atual, mapa_secoes, mapa_ausentes, gravadas)
            )
            continue
        saida.append(linha)

    if secao_atual in todas_secoes:
        _emitir_chaves_faltantes(secao_atual, mapa_secoes, mapa_ausentes, gravadas_por_secao, saida)

    nomes_originais = {sec.lower(): sec for sec in (*atualizacoes_por_secao, *somente_se_ausente)}
    for sec_low in sorted(todas_secoes - secoes_vistas):
        if saida and saida[-1].strip():
            saida.append("")
        saida.append(f"[{nomes_originais[sec_low]}]")
        _emitir_chaves_faltantes(sec_low, mapa_secoes, mapa_ausentes, gravadas_por_secao, saida)

    return saida


def garantir_configuracao_ini_qbittorrent(
    profile_dir: str,
    porta_webui: int,
    usuario: str,
    hash_pbkdf2: str,
    porta_bt: int | None = None,
) -> str:
    """Atualiza o qBittorrent.ini do perfil isolado de forma idempotente e atomica."""
    caminho_ini = obter_caminho_ini_perfil(profile_dir)
    pasta_cfg = os.path.dirname(caminho_ini)
    os.makedirs(pasta_cfg, exist_ok=True)

    linhas = ler_linhas_ini_qt(caminho_ini)
    porta_bt_resolvida = porta_bt if porta_bt is not None else (49152 + secrets.randbelow(16384))

    obrigatorias: dict[str, dict[str, str]] = {
        "LegalNotice": {"Accepted": "true"},
        "Preferences": {
            r"WebUI\Enabled": "true",
            r"WebUI\Address": "127.0.0.1",
            r"WebUI\Port": str(int(porta_webui)),
            r"WebUI\UseUPnP": "false",
            r"WebUI\Username": usuario.strip() or "omnime",
            r"WebUI\Password_PBKDF2": hash_pbkdf2,
            r"WebUI\LocalHostAuth": "true",
            r"General\StartMinimized": "true",
            r"General\Systray": "true",
            r"General\MinimizeToTray": "true",
            r"General\NoSplashScreen": "true",
            r"General\CloseToTray": "true",
        },
        "Application": {"CheckForUpdates": "false"},
    }
    se_ausente: dict[str, dict[str, str]] = {
        "BitTorrent": {r"Session\Port": str(int(porta_bt_resolvida))},
    }

    novas_linhas = _atualizar_linhas_por_secao(linhas, obrigatorias, se_ausente)
    caminho_tmp = f"{caminho_ini}.tmp"
    with open(caminho_tmp, "w", encoding="utf-8") as arq:
        arq.write("\n".join(novas_linhas) + "\n")
    os.replace(caminho_tmp, caminho_ini)
    return caminho_ini
