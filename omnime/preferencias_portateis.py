"""Persistencia portatil de preferencias nao sensiveis em preferencias.json."""
from __future__ import annotations

import json
import os
from collections.abc import Mapping

from .infra.paths import obter_diretorio_execucao
from .presentation.theme_tokens import CHAVES_TEMAS_VALIDOS


class PreferenciasPortateis:
    """Le e grava preferencias.json ao lado do .env, sem jamais persistir credenciais."""

    NOME_ARQUIVO = "preferencias.json"
    CHAVES_PERMITIDAS = frozenset({
        "OMNIME_LIBRARY_DIR",
        "TRADUTOR_EXE_PATH",
        "TRADUTOR_PYTHON_PATH",
        "MPCHC_EXE_PATH",
        "QBITTORRENT_URL",
        "QBITTORRENT_USERNAME",
        "QBITTORRENT_MODO",
        "QBITTORRENT_EXE_PATH",
        "QBITTORRENT_PROFILE_DIR",
        "QBITTORRENT_ENCERRAR_AO_SAIR",
        "OMNIME_AUTO_DELETE_WATCHED",
        "OMNIME_DEV_MODE",
        "OMNIME_TEMP_DOWNLOADS_DIR",
        "OMNIME_TRANSLATE_SYNOPSES",
        "OMNIME_ONBOARDING_DISPENSADO",
        "OMNIME_VERIFICAR_ATUALIZACOES",
        "OMNIME_ATUALIZACAO_IGNORADA",
        "OMNIME_SHORTCUTS_JSON",
        "OMNIME_WATCHLIST_RECOLHIDOS",
        "OMNIME_TEMA",
        "tema",
    })

    @classmethod
    def obter_caminho_padrao(cls) -> str:
        return cls.caminho_no_diretorio(obter_diretorio_execucao())

    @classmethod
    def obter_tema(cls, caminho: str | None = None, padrao: str = "escuro") -> str:
        """Recupera o tema persistido ou retorna o padrao."""
        caminho_final = caminho or cls.obter_caminho_padrao()
        if os.path.isdir(caminho_final):
            caminho_final = cls.caminho_no_diretorio(caminho_final)
        dados = cls.carregar(caminho_final)
        tema = dados.get("OMNIME_TEMA") or dados.get("tema") or os.environ.get("OMNIME_TEMA")
        return str(tema) if tema in CHAVES_TEMAS_VALIDOS else padrao

    @classmethod
    def salvar_tema(
        cls, tema: str, caminho: str | None = None, atualizar_ambiente: bool = True
    ) -> None:
        """Persiste o tema escolhido em preferencias.json e atualiza a variavel de ambiente opcionalmente."""
        if tema not in CHAVES_TEMAS_VALIDOS:
            return
        caminho_final = caminho or cls.obter_caminho_padrao()
        if os.path.isdir(caminho_final):
            caminho_final = cls.caminho_no_diretorio(caminho_final)
        cls.salvar(caminho_final, {"OMNIME_TEMA": tema, "tema": tema})
        if atualizar_ambiente:
            os.environ["OMNIME_TEMA"] = tema

    @classmethod
    def caminho_no_diretorio(cls, diretorio: str) -> str:
        return os.path.join(diretorio, cls.NOME_ARQUIVO)

    @classmethod
    def _filtrar(cls, valores: Mapping[str, object]) -> dict[str, str]:
        return {
            chave: str(valor)
            for chave, valor in valores.items()
            if chave in cls.CHAVES_PERMITIDAS and isinstance(valor, (str, int, float, bool))
        }

    @classmethod
    def carregar(cls, caminho: str) -> dict[str, str]:
        """Retorna as preferencias validas do arquivo ou dicionario vazio se ausente/corrompido."""
        if not os.path.isfile(caminho):
            return {}
        try:
            with open(caminho, encoding="utf-8") as arq:
                dados = json.load(arq)
        except (OSError, ValueError):
            return {}
        return cls._filtrar(dados) if isinstance(dados, dict) else {}

    @classmethod
    def salvar(cls, caminho: str, valores: Mapping[str, object]) -> None:
        """Mescla os valores permitidos com os existentes e grava de forma atomica."""
        atuais = cls.carregar(caminho)
        atuais.update(cls._filtrar(valores))
        pasta = os.path.dirname(os.path.abspath(caminho))
        os.makedirs(pasta, exist_ok=True)
        temporario = f"{caminho}.tmp"
        with open(temporario, "w", encoding="utf-8") as arq:
            json.dump(atuais, arq, indent=4, ensure_ascii=False)
        os.replace(temporario, caminho)

    @classmethod
    def aplicar_no_ambiente(cls, caminho: str) -> None:
        """Injeta as preferencias no ambiente sem sobrescrever variaveis ja definidas."""
        for chave, valor in cls.carregar(caminho).items():
            if chave not in os.environ:
                os.environ[chave] = valor
