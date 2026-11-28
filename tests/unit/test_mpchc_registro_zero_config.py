"""Testes unitarios da configuracao automatica do MPC-HC no Registro HKCU."""
from __future__ import annotations

from omnime.infra.mpchc_registro import (
    CHAVE_REGISTRO_MPCHC,
    VALORES_WEBSERVER_MPCHC,
    garantir_webserver_registro_mpchc,
    mpchc_em_execucao,
)


def test_mpchc_em_execucao_identifica_processo() -> None:
    assert mpchc_em_execucao(lambda: "mpc-hc64.exe  1234 Console") is True
    assert mpchc_em_execucao(lambda: "explorer.exe  999 Console") is False


def test_garantir_webserver_registro_grava_quando_fechado_e_bloqueia_se_aberto() -> None:
    gravacoes: list[tuple[str, dict[str, int]]] = []

    def _gravar(subchave: str, valores) -> bool:
        gravacoes.append((subchave, dict(valores)))
        return True

    assert garantir_webserver_registro_mpchc(_gravar, em_execucao_cb=lambda: True) is False
    assert gravacoes == []

    assert garantir_webserver_registro_mpchc(_gravar, em_execucao_cb=lambda: False) is True
    assert len(gravacoes) == 1
    sub, vals = gravacoes[0]
    assert sub == CHAVE_REGISTRO_MPCHC
    assert vals == VALORES_WEBSERVER_MPCHC
    assert vals["EnableWebServer"] == 1
    assert vals["WebServerPort"] == 13579
    assert vals["WebServerLocalhostOnly"] == 1
    assert vals["RememberFilePos"] == 1
