"""Testes unitarios do Onboarding 1-Clique (Zero-GUI, persistencia e orquestracao)."""
from __future__ import annotations

import json
from pathlib import Path

from omnime.controlador_configuracao import ControladorConfiguracao
from omnime.detector_ferramentas import DetectorFerramentas
from omnime.domain.downloader_diagnostics import DiagnosticoConexaoDownloader
from omnime.domain.enums import StatusConexaoDownloader
from omnime.infra.config_store import EnvJsonConfigStore
from omnime.orquestrador import OrquestradorOmnime
from omnime.preferencias_portateis import PreferenciasPortateis
from omnime.presentation.contracts import SystemStatusDTO
from omnime.presentation.onboarding_presenter import (
    apresentar_banner_onboarding,
    formatar_status_rodape_completo,
)
from tests.fakes import (
    FakeDownloader,
    FakeIndexer,
    FakeMetadata,
    FakePlayer,
    FakePostProcessor,
    FakeRepository,
    FakeView,
)


class _FakeInstaladorOnboarding:
    WINGET_ID_MPCHC = "clsid2.mpc-hc"
    WINGET_ID_QBITTORRENT = "qBittorrent.qBittorrent"
    WINGET_ID_MKVTOOLNIX = "MoritzBunkus.MKVToolNix"

    def __init__(self, pasta_bin: Path) -> None:
        self._pasta_bin = pasta_bin
        self.chamadas: list[str] = []

    def baixar_tradutor(self, ao_progredir=None, cancelado=None) -> str:
        _ = cancelado
        self.chamadas.append("tradutor")
        if ao_progredir:
            ao_progredir(1.0, "Tradutor baixado")
        exe = self._pasta_bin / "TradutorLegendas" / "TradutorLegendas.exe"
        exe.parent.mkdir(parents=True, exist_ok=True)
        exe.write_bytes(b"MZ")
        return str(exe)

    def baixar_mpchc_portatil(self, ao_progredir=None, cancelado=None) -> str:
        _ = cancelado
        self.chamadas.append("mpchc")
        if ao_progredir:
            ao_progredir(1.0, "MPC-HC baixado")
        exe = self._pasta_bin / "mpc-hc" / "mpc-hc64.exe"
        exe.parent.mkdir(parents=True, exist_ok=True)
        exe.write_bytes(b"MZ")
        return str(exe)

    def instalar_via_winget(self, pacote_id: str) -> bool:
        self.chamadas.append(f"winget:{pacote_id}")
        if pacote_id == self.WINGET_ID_MKVTOOLNIX:
            exe = self._pasta_bin / "mkvtoolnix" / "mkvmerge.exe"
        else:
            exe = self._pasta_bin / "qbittorrent" / "qbittorrent.exe"
        exe.parent.mkdir(parents=True, exist_ok=True)
        exe.write_bytes(b"MZ")
        return True

    def configurar_webserver_mpchc_sistema(self) -> bool:
        self.chamadas.append("mpchc_registro")
        return True


def test_onboarding_presenter_e_alerta_rodape() -> None:
    vm_parcial = apresentar_banner_onboarding(
        SystemStatusDTO(True, False, False, True), dispensado=False
    )
    assert vm_parcial.visivel is True
    assert vm_parcial.prontos_count == 2
    assert vm_parcial.total_count == 4

    vm_pronto = apresentar_banner_onboarding(
        SystemStatusDTO(True, True, True, True), dispensado=False
    )
    assert vm_pronto.visivel is False

    vm_disp = apresentar_banner_onboarding(
        SystemStatusDTO(False, False, False, True), dispensado=True
    )
    assert vm_disp.visivel is False

    alerta = formatar_status_rodape_completo(SystemStatusDTO(True, False, False, True))
    assert alerta is not None and "Player (MPC-HC)" in alerta and "Tradutor" in alerta
    assert formatar_status_rodape_completo(SystemStatusDTO(True, True, True, True)) is None


def test_dispensar_onboarding_e_preparar_todos_servicos(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(DetectorFerramentas, "_buscar_no_sistema", lambda *a: "")
    store = EnvJsonConfigStore(str(tmp_path), str(tmp_path))
    env_path = tmp_path / ".env"

    player = FakePlayer()
    player.esta_disponivel = lambda: False  # type: ignore[method-assign]
    post = FakePostProcessor()
    post.esta_disponivel = lambda: False  # type: ignore[method-assign]

    orq = OrquestradorOmnime(
        repo=FakeRepository(),
        metadata=FakeMetadata(),
        indexer=FakeIndexer(),
        downloader=FakeDownloader(online=False),
        post_processor=post,
        player=player,
        library_dir=str(tmp_path / "Bib"),
        config_store=store,
    )
    orq.garantir_qbittorrent_pronto = lambda **kw: DiagnosticoConexaoDownloader(  # type: ignore[method-assign]
        ok=True, codigo=StatusConexaoDownloader.CONECTADO, mensagem="Conectado"
    )
    orq.obter_status_sistema = lambda: {  # type: ignore[method-assign]
        "qbittorrent_online": True,
        "tradutor_disponivel": True,
        "mpchc_disponivel": True,
        "scheduler_ativo": True,
        "qbittorrent_status_codigo": "conectado",
        "qbittorrent_status_detalhe": "OK",
        "qbittorrent_modo": "gerenciado",
    }

    class _FakeLauncherOnboarding:
        def abrir_pasta(self, caminho: str) -> bool:
            return True

        def abrir_url(self, url: str) -> bool:
            return True

    view = FakeView()
    instalador = _FakeInstaladorOnboarding(tmp_path / "bin")
    ctrl = ControladorConfiguracao(
        caminho_env=str(env_path),
        orquestrador=orq,
        view=view,
        executar_tarefa=lambda fn, _ctx: fn(),
        log_ui=view.log,
        config_store=store,
        system_launcher=_FakeLauncherOnboarding(),
        detector=DetectorFerramentas(str(tmp_path)),
        instalador=instalador,
    )

    progressos: list[tuple[float, str]] = []
    finais: list[tuple[bool, str]] = []
    ctrl.preparar_todos_servicos(
        ao_progredir=lambda f, m: progressos.append((f, m)),
        ao_concluir=lambda ok, m: finais.append((ok, m)),
    )

    assert "tradutor" in instalador.chamadas
    assert "mpchc" in instalador.chamadas
    assert "winget:qBittorrent.qBittorrent" in instalador.chamadas
    assert finais and finais[0][0] is True
    assert progressos[-1][0] == 1.0

    ctrl.dispensar_onboarding()
    assert store.carregar().onboarding_dispensado is True
    prefs = json.loads((tmp_path / "preferencias.json").read_text(encoding="utf-8"))
    assert prefs["OMNIME_ONBOARDING_DISPENSADO"] == "true"
    assert "OMNIME_ONBOARDING_DISPENSADO" in PreferenciasPortateis.CHAVES_PERMITIDAS
