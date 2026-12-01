"""Testes unitarios de Presentation Zero-GUI, Sidebar e UI PySide6 do qBittorrent."""
from __future__ import annotations

from PySide6.QtWidgets import QApplication

from omnime.presentation.contracts import AppConfigDTO, SystemStatusDTO
from omnime.presentation.qbittorrent_presenter import (
    apresentar_config_qbittorrent,
    formatar_diagnostico_qbittorrent_ui,
    formatar_status_rodape_integracoes,
)
from omnime.presentation.sidebar_counters import apresentar_status_sidebar
from omnime.ui.pyside6.modal_config import ModalConfiguracoesQt
from prototipo_interface_omnime import MockControladorApp


def test_qbittorrent_presenter_e_sidebar_zero_gui() -> None:
    vm_ger = apresentar_config_qbittorrent(
        "gerenciado",
        "",
        SystemStatusDTO(False, True, True, True, qbittorrent_status_codigo="nao_instalado"),
    )
    assert vm_ger.modo_gerenciado is True
    assert vm_ger.exibir_campos_manuais is False
    assert vm_ger.acao_primaria_gerenciado == "instalar"
    assert vm_ger.badge_texto == "● Não instalado"

    vm_av = apresentar_config_qbittorrent(
        "avancado",
        "C:\\qBittorrent\\qbittorrent.exe",
        SystemStatusDTO(True, True, True, True, qbittorrent_status_codigo="conectado"),
    )
    assert vm_av.modo_gerenciado is False
    assert vm_av.exibir_campos_manuais is True
    assert vm_av.badge_texto == "● Conectado"

    badge_auth, msg_auth, _ = formatar_diagnostico_qbittorrent_ui("auth_invalida", "", "avancado", False)
    assert badge_auth == "● Erro de login"
    assert "Usuário ou senha" in msg_auth

    st_ban = SystemStatusDTO(False, True, True, True, qbittorrent_status_codigo="ip_banido")
    sb_vm = apresentar_status_sidebar(st_ban)
    assert sb_vm.badges["qb"][0] == "● IP bloqueado"
    assert formatar_status_rodape_integracoes(st_ban) is not None


def test_modal_config_alternancia_gerenciado_avancado_e_progressive_disclosure() -> None:
    _ = QApplication.instance() or QApplication(["Omnime"])
    cfg_ger = AppConfigDTO(
        library_dir="Bib",
        tradutor_exe_path="tdl.exe",
        mpchc_exe_path="mpc.exe",
        qb_url="http://127.0.0.1:18080",
        qb_username="omnime",
        qb_password="",
        qb_modo="gerenciado",
        qb_exe_path="C:\\Program Files\\qBittorrent\\qbittorrent.exe",
        qb_encerrar_ao_sair=True,
    )
    ctrl = MockControladorApp(view=type("_DummyView", (), {"set_controller": lambda *a: None})())  # type: ignore[arg-type]
    modal = ModalConfiguracoesQt(config_atual=cfg_ger, controller=ctrl, aba_inicial=1)
    try:
        assert modal.secao_qb.radio_qb_gerenciado.isChecked() is True
        assert modal.secao_qb.container_qb_gerenciado.isHidden() is False
        assert modal.secao_qb.container_qb_avancado.isHidden() is True
        assert modal.secao_qb.btn_qb_preparar.isHidden() is False
        assert modal.secao_qb.btn_qb_winget.isHidden() is True
        assert modal.obter_config_construida().qb_modo == "gerenciado"
        assert modal.obter_config_construida().qb_encerrar_ao_sair is True

        modal.secao_qb.chk_qb_manter_seeding.setChecked(True)
        assert modal.obter_config_construida().qb_encerrar_ao_sair is False

        modal.secao_qb.radio_qb_avancado.setChecked(True)
        QApplication.processEvents()
        assert modal.secao_qb.container_qb_gerenciado.isHidden() is True
        assert modal.secao_qb.container_qb_avancado.isHidden() is False
        assert modal.obter_config_construida().qb_modo == "avancado"
    finally:
        modal.close()
