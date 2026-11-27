"""Testes cruzados da Fonte Unica da Verdade (InfoVersao, temas, URLs e chaves de configuracao)."""
from __future__ import annotations

from pathlib import Path
import re
import tomllib

from PySide6.QtWidgets import QApplication

from omnime import InfoVersao, __version__
from omnime.contratos_ui import AppConfigDTO
from omnime.infra.config_store import EnvJsonConfigStore
from omnime.logger import VERSAO_APP
from omnime.preferencias_portateis import PreferenciasPortateis
from omnime.presentation.theme_tokens import CHAVES_TEMAS_VALIDOS, TEMAS
from omnime.services.diagnostico_sistema import coletar_diagnostico_sistema
from omnime.ui.ctk.modal_config_sobre import URL_REPOSITORIO_GITHUB
from omnime.ui.factory import criar_interface
from omnime.ui.pyside6.app import InterfaceGraficaQt
from omnime.ui.pyside6.modal_config import ModalConfiguracoesQt
from omnime.ui.pyside6.modal_config_sidecar import _URL_MPCHC_RELEASES, _URL_TRADUTOR_REPO
from omnime.ui.pyside6.modal_config_sobre import _URL_REPOSITORIO
from tests.fakes import FakeRepository


def test_contrato_info_versao_e_formatadores() -> None:
    """Valida formato SemVer e formatadores centralizados em InfoVersao."""
    assert re.fullmatch(r"\d+\.\d+\.\d+", InfoVersao.NUMERO)
    assert InfoVersao.tag() == f"v{InfoVersao.NUMERO}"
    assert InfoVersao.titulo_janela() == (
        f"{InfoVersao.NOME_APP} - {InfoVersao.DESCRICAO_TITULO} v{InfoVersao.NUMERO}"
    )
    assert InfoVersao.rotulo_sobre() == f"{InfoVersao.NOME_APP} v{InfoVersao.NUMERO}"


def test_sincronizacao_versao_core_diagnostico_e_ui(tmp_path: Path) -> None:
    """Garante que __init__, logger, diagnostico e UI PySide6 exibam exatamente InfoVersao.NUMERO."""
    assert __version__ == InfoVersao.NUMERO
    assert VERSAO_APP == InfoVersao.NUMERO

    store = EnvJsonConfigStore(diretorio_execucao=str(tmp_path), diretorio_projeto=str(tmp_path))
    diag = coletar_diagnostico_sistema(
        repo=FakeRepository(),
        status_sistema={},
        library_dir=str(tmp_path / "Bib"),
        capas_dir_override=str(tmp_path / "Capas"),
        config_store=store,
    )
    assert diag["versao_app"] == InfoVersao.NUMERO

    view = criar_interface("pyside6", tema_inicial="escuro")
    assert isinstance(view, InterfaceGraficaQt)
    try:
        assert InfoVersao.tag() in view.windowTitle()
        assert view.header.badge_versao.text() == InfoVersao.tag()

        modal = ModalConfiguracoesQt(
            view,
            config_atual=AppConfigDTO("", "", "", "http://127.0.0.1:8080", "admin", ""),
        )
        try:
            aba_sobre = modal.tabview.widget(modal.tabview.count() - 1)
            textos_sobre = [lbl.text() for lbl in aba_sobre.findChildren(type(view.header.badge_versao))]
            assert InfoVersao.rotulo_sobre() in textos_sobre
        finally:
            modal.close()
    finally:
        view.close()
        QApplication.processEvents()


def test_pyproject_usa_versao_dinamica_de_omnime() -> None:
    """Garante que pyproject.toml resolve versao dinamicamente a partir de omnime.__version__."""
    raiz = Path(__file__).resolve().parents[2]
    dados = tomllib.loads((raiz / "pyproject.toml").read_text(encoding="utf-8"))
    project = dados["project"]
    assert "version" not in project
    assert "version" in project.get("dynamic", [])
    assert dados["tool"]["setuptools"]["dynamic"]["version"]["attr"] == "omnime.__version__"


def test_ssot_urls_e_temas_validos(tmp_path: Path) -> None:
    """Garante unicidade de URLs oficiais e aceitacao de todos os temas em TEMAS."""
    assert _URL_REPOSITORIO == URL_REPOSITORIO_GITHUB == InfoVersao.URL_REPOSITORIO
    assert _URL_MPCHC_RELEASES == InfoVersao.URL_MPCHC_RELEASES
    assert _URL_TRADUTOR_REPO == InfoVersao.URL_TRADUTOR_REPO

    assert CHAVES_TEMAS_VALIDOS == frozenset(TEMAS.keys())
    pref_path = tmp_path / "preferencias.json"
    store = EnvJsonConfigStore(diretorio_execucao=str(tmp_path), diretorio_projeto=str(tmp_path))

    for chave in TEMAS:
        PreferenciasPortateis.salvar_tema(chave, caminho=str(pref_path), atualizar_ambiente=False)
        assert PreferenciasPortateis.obter_tema(caminho=str(pref_path)) == chave
        store.salvar_tema(chave)
        assert PreferenciasPortateis.obter_tema(caminho=str(tmp_path)) == chave


def test_integridade_chaves_nao_sensiveis_entre_config_store_e_preferencias() -> None:
    """Toda chave nao sensivel do ConfigStore deve estar em CHAVES_PERMITIDAS, e nenhum segredo entra."""
    segredos = {"QBITTORRENT_PASSWORD", "ANIMESCHEDULE_API_KEY"}
    assert segredos.isdisjoint(PreferenciasPortateis.CHAVES_PERMITIDAS)

    cfg = AppConfigDTO("Bib", "trad.exe", "mpc.exe", "http://127.0.0.1:8080", "admin", "segredo")
    serializadas = set(EnvJsonConfigStore._serializar_atualizacoes(cfg).keys()) - segredos
    ausentes = serializadas - set(PreferenciasPortateis.CHAVES_PERMITIDAS)
    assert not ausentes, f"Chaves faltando em PreferenciasPortateis.CHAVES_PERMITIDAS: {ausentes}"
