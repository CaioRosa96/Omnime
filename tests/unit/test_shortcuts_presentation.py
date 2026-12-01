"""Testes unitarios de atalhos de teclado Zero-GUI e persistencia em preferencias.json."""
from __future__ import annotations

from pathlib import Path

from omnime.infra.config_store import EnvJsonConfigStore
from omnime.presentation.contracts import AppConfigDTO
from omnime.presentation.shortcuts import (
    ATALHOS_PADRAO,
    ESPECIFICACOES_ATALHOS,
    desserializar_atalhos_json,
    detectar_conflitos_atalhos,
    mesclar_atalhos_personalizados,
    normalizar_sequencia_atalho,
    serializar_atalhos_json,
)


def test_atalhos_padrao_sem_conflitos_e_normalizacao() -> None:
    assert len(ESPECIFICACOES_ATALHOS) == 13
    assert detectar_conflitos_atalhos(ATALHOS_PADRAO) == {}
    assert normalizar_sequencia_atalho(" ctrl + shift + c ") == "Ctrl+Shift+C"
    assert normalizar_sequencia_atalho("esc") == "Escape"
    assert normalizar_sequencia_atalho("f5") == "F5"
    assert normalizar_sequencia_atalho("   ") == ""


def test_deteccao_de_conflitos_e_serializacao_atalhos() -> None:
    editado = mesclar_atalhos_personalizados({"busca_global": "Ctrl+F", "abrir_temas": "ctrl+f"})
    conflitos = detectar_conflitos_atalhos(editado)
    assert "Ctrl+F" in conflitos
    assert len(conflitos["Ctrl+F"]) == 3

    sem_conflito = mesclar_atalhos_personalizados({"busca_global": "Ctrl+Shift+K"})
    assert detectar_conflitos_atalhos(sem_conflito) == {}

    bruto = serializar_atalhos_json(sem_conflito)
    assert "busca_global" in bruto
    assert "aba_grade" not in bruto
    restaurado = desserializar_atalhos_json(bruto)
    assert restaurado["busca_global"] == "Ctrl+Shift+K"
    assert restaurado["aba_grade"] == "Ctrl+1"
    assert desserializar_atalhos_json("{json_invalido") == dict(ATALHOS_PADRAO)


def test_config_store_persiste_atalhos_e_recolhidos_sem_poluir_env(tmp_path: Path) -> None:
    store = EnvJsonConfigStore(diretorio_execucao=str(tmp_path), diretorio_projeto=str(tmp_path))
    env_path = tmp_path / ".env"

    cfg = AppConfigDTO(
        library_dir=str(tmp_path / "Biblioteca"),
        tradutor_exe_path="",
        mpchc_exe_path="",
        qb_url="http://127.0.0.1:8080",
        qb_username="admin",
        qb_password="segredo",
        auto_translate_synopses=False,
        shortcuts={"busca_global": "Ctrl+Shift+K"},
    )
    store.salvar(str(env_path), cfg)

    env_txt = env_path.read_text(encoding="utf-8")
    assert "OMNIME_TRANSLATE_SYNOPSES=false" in env_txt
    assert "OMNIME_SHORTCUTS_JSON" not in env_txt

    store_novo = EnvJsonConfigStore(diretorio_execucao=str(tmp_path), diretorio_projeto=str(tmp_path))
    carregado = store_novo.carregar()
    assert carregado.auto_translate_synopses is False
    assert carregado.shortcuts["busca_global"] == "Ctrl+Shift+K"
    assert carregado.shortcuts["aba_grade"] == "Ctrl+1"

    store_novo.salvar_animes_recolhidos([102, 55, 102])
    assert store_novo.obter_animes_recolhidos() == {55, 102}
    assert "OMNIME_WATCHLIST_RECOLHIDOS" not in env_path.read_text(encoding="utf-8")
