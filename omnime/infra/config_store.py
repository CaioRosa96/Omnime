"""Armazenamento desacoplado de configuracoes (.env + preferencias.json) sem mutar os.environ."""
from __future__ import annotations

from dataclasses import dataclass, field
import json
import os
import sys
from types import MappingProxyType
from typing import Any, Mapping, Optional, Sequence

from ..detector_ferramentas import DetectorFerramentas, resolver_python_venv
from ..ports.config_store_port import ConfigStorePort
from ..preferencias_portateis import PreferenciasPortateis
from ..presentation.shortcuts import (
    desserializar_atalhos_json,
    mesclar_atalhos_personalizados,
    serializar_atalhos_json,
)
from ..presentation.theme_tokens import CHAVES_TEMAS_VALIDOS
from .paths import (
    obter_capas_dir_padrao,
    obter_db_path_padrao,
    obter_diretorio_execucao,
    obter_library_dir_padrao,
    obter_log_dir_padrao,
    obter_qbittorrent_profile_dir_padrao,
)
from .qbittorrent_ini import obter_caminho_ini_perfil


def ler_arquivo_env(diretorio_base: str) -> dict[str, str]:
    """Le pares chave=valor de .env no diretorio informado sem alterar os.environ."""
    caminho_env = os.path.join(diretorio_base, ".env")
    dados: dict[str, str] = {}
    if not os.path.isfile(caminho_env):
        return dados
    try:
        with open(caminho_env, "r", encoding="utf-8") as f:
            for linha in f:
                limpa = linha.strip()
                if not limpa or limpa.startswith("#") or "=" not in limpa:
                    continue
                chave, valor = limpa.split("=", 1)
                chave_limpa = chave.strip()
                valor_limpo = valor.strip().strip("\"'")
                if chave_limpa and chave_limpa not in dados:
                    dados[chave_limpa] = valor_limpo
    except Exception:
        pass
    return dados


@dataclass(frozen=True, slots=True)
class ConfiguracaoSistema:
    """Value object contendo as configuracoes ativas do sistema."""

    library_dir: str
    db_path: str
    log_dir: str
    capas_dir: str
    tradutor_exe_path: str
    tradutor_python_path: Optional[str]
    mpchc_exe_path: str
    qb_url: str
    qb_username: str
    qb_password: str
    qb_category: str
    anilist_api_url: str
    nyaa_rss_url: str
    animeschedule_api_key: Optional[str]
    auto_delete_watched_video: bool = False
    dev_mode: bool = False
    temp_downloads_dir: str = ""
    auto_translate_synopses: bool = True
    shortcuts: Mapping[str, str] = field(default_factory=dict)
    qb_modo: str = "gerenciado"
    qb_exe_path: str = ""
    qb_profile_dir: str = ""
    qb_encerrar_ao_sair: bool = True
    onboarding_dispensado: bool = False
    verificar_atualizacoes_auto: bool = True
    versao_atualizacao_ignorada: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "shortcuts", MappingProxyType(dict(self.shortcuts or {})))
        modo_norm = str(self.qb_modo or "gerenciado").strip().lower()
        if modo_norm not in ("gerenciado", "avancado"):
            modo_norm = "gerenciado"
        object.__setattr__(self, "qb_modo", modo_norm)


class EnvJsonConfigStore(ConfigStorePort):
    """Gerencia leitura/escrita de .env e preferencias.json mantendo snapshot isolado."""

    def __init__(
        self,
        diretorio_execucao: Optional[str] = None,
        diretorio_projeto: Optional[str] = None,
    ) -> None:
        base = diretorio_execucao or obter_diretorio_execucao()
        self._dir_execucao = base
        self._dir_projeto = diretorio_projeto or base
        self._dir_projeto_explicito = diretorio_projeto is not None or diretorio_execucao is not None
        self._overrides: dict[str, str] = {}

    def obter_diretorio_execucao(self) -> str:
        return self._dir_execucao

    def obter_diretorio_projeto(self) -> str:
        return self._dir_projeto

    def criar_detector(self) -> DetectorFerramentas:
        return DetectorFerramentas(self._dir_execucao)

    def resetar(self) -> None:
        """Limpa cache/overrides em memoria para reler preferencias.json e .env na proxima carga."""
        self._overrides.clear()

    def _montar_mapa_efetivo(self) -> dict[str, str]:
        mapa: dict[str, str] = {}
        diretorios = [self._dir_projeto]
        if getattr(sys, "frozen", False):
            pai_dev = os.path.dirname(os.path.dirname(self._dir_execucao))
            if pai_dev != self._dir_projeto:
                diretorios.append(pai_dev)

        for pasta in reversed(diretorios):
            for k, v in ler_arquivo_env(pasta).items():
                mapa[k] = v
            pref = PreferenciasPortateis.carregar(PreferenciasPortateis.caminho_no_diretorio(pasta))
            for k, v in pref.items():
                mapa[k] = v

        # Precedencia maior: overrides locais salvos em memoria + ambiente externo explicito
        for k, v in os.environ.items():
            mapa[k] = v
        mapa.update(self._overrides)
        return mapa

    def obter_db_path(self) -> str:
        return obter_db_path_padrao(self._dir_projeto, env=self._montar_mapa_efetivo())

    def obter_capas_dir(self) -> str:
        pasta = obter_capas_dir_padrao(self._dir_projeto)
        os.makedirs(pasta, exist_ok=True)
        return pasta

    def obter_log_dir(self) -> str:
        return obter_log_dir_padrao(self._dir_projeto, env=self._montar_mapa_efetivo())

    def _resolver_tradutor(self, mapa: Mapping[str, str]) -> tuple[str, Optional[str]]:
        exe = mapa.get("TRADUTOR_EXE_PATH", "").strip()
        py_venv = mapa.get("TRADUTOR_PYTHON_PATH", "").strip() or None
        if not exe or not os.path.isfile(exe):
            deteccao = self.criar_detector().detectar_tradutor()
            if deteccao.encontrado:
                exe = deteccao.caminho
                if not py_venv and deteccao.python_path:
                    py_venv = deteccao.python_path
        if not exe.lower().endswith(".py"):
            return exe, None
        if not py_venv:
            py_venv = resolver_python_venv(exe)
        return exe, py_venv

    def _resolver_mpchc(self, mapa: Mapping[str, str]) -> str:
        mpc_env = mapa.get("MPCHC_EXE_PATH", "").strip()
        if mpc_env and os.path.isfile(mpc_env):
            return os.path.abspath(mpc_env)
        deteccao = self.criar_detector().detectar_mpchc()
        if deteccao.encontrado:
            return deteccao.caminho
        return mpc_env or ""

    def _resolver_qbittorrent_exe(self, mapa: Mapping[str, str]) -> str:
        qb_env = mapa.get("QBITTORRENT_EXE_PATH", "").strip()
        if qb_env and os.path.isfile(qb_env):
            return os.path.abspath(qb_env)
        deteccao = self.criar_detector().detectar_qbittorrent()
        if deteccao.encontrado:
            return deteccao.caminho
        return qb_env or ""

    @staticmethod
    def _resolver_qb_modo(mapa: Mapping[str, str], profile_dir: str) -> str:
        modo_explicito = mapa.get("QBITTORRENT_MODO", "").strip().lower()
        if modo_explicito in ("gerenciado", "avancado"):
            return modo_explicito
        tem_cfg_manual = bool(
            mapa.get("QBITTORRENT_URL", "").strip() or mapa.get("QBITTORRENT_PASSWORD", "").strip()
        )
        if tem_cfg_manual and not os.path.isfile(obter_caminho_ini_perfil(profile_dir)):
            return "avancado"
        return "gerenciado"

    @staticmethod
    def _parse_bool(valor: str) -> bool:
        return valor.strip().lower() in ("1", "true", "sim", "yes")

    def carregar(self) -> ConfiguracaoSistema:
        """Retorna ConfiguracaoSistema completa sem mutar os.environ."""
        mapa = self._montar_mapa_efetivo()
        tradutor_exe, tradutor_py = self._resolver_tradutor(mapa)
        qb_profile_dir = obter_qbittorrent_profile_dir_padrao(self._dir_projeto, env=mapa)
        qb_modo = self._resolver_qb_modo(mapa, qb_profile_dir)
        url_padrao = "http://127.0.0.1:18080" if qb_modo == "gerenciado" else "http://127.0.0.1:8080"
        user_padrao = "omnime" if qb_modo == "gerenciado" else "admin"
        return ConfiguracaoSistema(
            library_dir=obter_library_dir_padrao(self._dir_projeto, env=mapa),
            db_path=obter_db_path_padrao(self._dir_projeto, env=mapa),
            log_dir=obter_log_dir_padrao(self._dir_projeto, env=mapa),
            capas_dir=self.obter_capas_dir(),
            tradutor_exe_path=tradutor_exe,
            tradutor_python_path=tradutor_py,
            mpchc_exe_path=self._resolver_mpchc(mapa),
            qb_url=mapa.get("QBITTORRENT_URL", "").strip() or url_padrao,
            qb_username=mapa.get("QBITTORRENT_USERNAME", "").strip() or user_padrao,
            qb_password=mapa.get("QBITTORRENT_PASSWORD", ""),
            qb_category=mapa.get("QBITTORRENT_CATEGORY", "omnime"),
            anilist_api_url=mapa.get("ANILIST_API_URL", "https://graphql.anilist.co"),
            nyaa_rss_url=mapa.get("NYAA_RSS_URL", "https://nyaa.si/?page=rss&c=1_2&f=0"),
            animeschedule_api_key=mapa.get("ANIMESCHEDULE_API_KEY") or None,
            auto_delete_watched_video=self._parse_bool(mapa.get("OMNIME_AUTO_DELETE_WATCHED", "false")),
            dev_mode=self._parse_bool(mapa.get("OMNIME_DEV_MODE", "false")),
            temp_downloads_dir=mapa.get("OMNIME_TEMP_DOWNLOADS_DIR", "").strip(),
            auto_translate_synopses=self._parse_bool(mapa.get("OMNIME_TRANSLATE_SYNOPSES", "true")),
            shortcuts=mesclar_atalhos_personalizados(
                desserializar_atalhos_json(mapa.get("OMNIME_SHORTCUTS_JSON", ""))
            ),
            qb_modo=qb_modo,
            qb_exe_path=self._resolver_qbittorrent_exe(mapa),
            qb_profile_dir=qb_profile_dir,
            qb_encerrar_ao_sair=self._parse_bool(mapa.get("QBITTORRENT_ENCERRAR_AO_SAIR", "true")),
            onboarding_dispensado=self._parse_bool(mapa.get("OMNIME_ONBOARDING_DISPENSADO", "false")),
            verificar_atualizacoes_auto=self._parse_bool(
                mapa.get("OMNIME_VERIFICAR_ATUALIZACOES", "true")
            ),
            versao_atualizacao_ignorada=mapa.get("OMNIME_ATUALIZACAO_IGNORADA", "").strip(),
        )

    @staticmethod
    def _serializar_atualizacoes(config: Any) -> dict[str, str]:
        exe_trad = str(getattr(config, "tradutor_exe_path", "")).strip()
        py_trad = getattr(config, "tradutor_python_path", None)
        if exe_trad.lower().endswith(".py") and not py_trad:
            py_trad = resolver_python_venv(exe_trad)
        py_trad_str = str(py_trad or "").strip() if exe_trad.lower().endswith(".py") else ""
        modo_raw = str(getattr(config, "qb_modo", "gerenciado") or "gerenciado").strip().lower()
        modo_norm = modo_raw if modo_raw in ("gerenciado", "avancado") else "gerenciado"
        return {
            "OMNIME_LIBRARY_DIR": str(getattr(config, "library_dir", "")).strip(),
            "OMNIME_TEMP_DOWNLOADS_DIR": str(getattr(config, "temp_downloads_dir", "")).strip(),
            "TRADUTOR_EXE_PATH": exe_trad,
            "TRADUTOR_PYTHON_PATH": py_trad_str,
            "MPCHC_EXE_PATH": str(getattr(config, "mpchc_exe_path", "")).strip(),
            "QBITTORRENT_URL": str(getattr(config, "qb_url", "")).strip(),
            "QBITTORRENT_USERNAME": str(getattr(config, "qb_username", "")).strip(),
            "QBITTORRENT_PASSWORD": str(getattr(config, "qb_password", "")),
            "QBITTORRENT_MODO": modo_norm,
            "QBITTORRENT_EXE_PATH": str(getattr(config, "qb_exe_path", "") or "").strip(),
            "QBITTORRENT_PROFILE_DIR": str(getattr(config, "qb_profile_dir", "") or "").strip(),
            "QBITTORRENT_ENCERRAR_AO_SAIR": (
                "true" if getattr(config, "qb_encerrar_ao_sair", True) else "false"
            ),
            "OMNIME_AUTO_DELETE_WATCHED": "true" if getattr(config, "auto_delete_watched_video", False) else "false",
            "OMNIME_DEV_MODE": "true" if getattr(config, "dev_mode", False) else "false",
            "OMNIME_TRANSLATE_SYNOPSES": (
                "true" if getattr(config, "auto_translate_synopses", True) else "false"
            ),
            "OMNIME_ONBOARDING_DISPENSADO": (
                "true" if getattr(config, "onboarding_dispensado", False) else "false"
            ),
            "OMNIME_VERIFICAR_ATUALIZACOES": (
                "true" if getattr(config, "verificar_atualizacoes_auto", True) else "false"
            ),
            "OMNIME_ATUALIZACAO_IGNORADA": str(
                getattr(config, "versao_atualizacao_ignorada", "") or ""
            ).strip(),
        }

    def salvar(self, caminho_env: str, config: Any) -> None:
        """Persiste configuracoes em .env, preferencias.json e snapshot interno sem mutar os.environ."""
        atualizacoes = self._serializar_atualizacoes(config)
        atalhos_json = serializar_atalhos_json(getattr(config, "shortcuts", {}) or {})
        self._overrides.update(atualizacoes)
        self._overrides["OMNIME_SHORTCUTS_JSON"] = atalhos_json

        linhas_existentes: list[str] = []
        if os.path.isfile(caminho_env):
            with open(caminho_env, "r", encoding="utf-8") as arq:
                linhas_existentes = arq.read().splitlines()

        chaves_gravadas, novas_linhas = set(), []
        for linha in linhas_existentes:
            bruta = linha.strip()
            if bruta and not bruta.startswith("#") and "=" in linha:
                chave = linha.split("=", 1)[0].strip()
                if chave in atualizacoes:
                    novas_linhas.append(f"{chave}={atualizacoes[chave]}")
                    chaves_gravadas.add(chave)
                    continue
            novas_linhas.append(linha)

        for chave, valor in atualizacoes.items():
            if chave not in chaves_gravadas:
                novas_linhas.append(f"{chave}={valor}")

        pasta_pai = os.path.dirname(os.path.abspath(caminho_env))
        if pasta_pai:
            os.makedirs(pasta_pai, exist_ok=True)
        with open(caminho_env, "w", encoding="utf-8") as arq:
            arq.write("\n".join(novas_linhas) + "\n")

        prefs = dict(atualizacoes)
        prefs["OMNIME_SHORTCUTS_JSON"] = atalhos_json
        PreferenciasPortateis.salvar(PreferenciasPortateis.caminho_no_diretorio(pasta_pai), prefs)

    def obter_animes_recolhidos(self) -> set[int]:
        """Recupera os anilist_id recolhidos na Watchlist a partir das preferencias locais."""
        bruto = self._montar_mapa_efetivo().get("OMNIME_WATCHLIST_RECOLHIDOS", "")
        if not bruto or not bruto.strip():
            return set()
        try:
            dados = json.loads(bruto)
        except (ValueError, TypeError):
            return set()
        if not isinstance(dados, list):
            return set()
        ids: set[int] = set()
        for item in dados:
            try:
                ids.add(int(item))
            except (TypeError, ValueError):
                continue
        return ids

    def salvar_animes_recolhidos(self, ids: Sequence[int]) -> None:
        """Persiste os anilist_id recolhidos apenas em preferencias.json e overrides."""
        ordenados = sorted({int(item) for item in ids})
        payload = json.dumps(ordenados, separators=(",", ":"))
        self._overrides["OMNIME_WATCHLIST_RECOLHIDOS"] = payload
        PreferenciasPortateis.salvar(
            PreferenciasPortateis.caminho_no_diretorio(self._dir_projeto),
            {"OMNIME_WATCHLIST_RECOLHIDOS": payload},
        )

    def salvar_tema(self, tema: str) -> None:
        """Persiste o tema escolhido em preferencias.json e overrides sem mutar os.environ."""
        if tema not in CHAVES_TEMAS_VALIDOS:
            return
        self._overrides["OMNIME_TEMA"] = tema
        self._overrides["tema"] = tema
        caminho = self._dir_projeto if self._dir_projeto_explicito else None
        PreferenciasPortateis.salvar_tema(
            tema, caminho=caminho, atualizar_ambiente=False
        )
