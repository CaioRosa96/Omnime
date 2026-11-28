"""Testes Zero-GUI e PySide6 para notificacoes e acoes de atualizacao."""
from __future__ import annotations

from typing import Optional

from PySide6.QtWidgets import QApplication, QLabel, QPushButton

from omnime.contratos_ui import AppConfigDTO, UpdateInfoDTO
from omnime.presentation.update_presenter import (
    apresentar_banner_atualizacao,
    formatar_status_atualizacao_sobre,
)
from omnime.ui.pyside6.banner_atualizacao_qt import BannerAtualizacaoQt
from omnime.ui.pyside6.modal_config import ModalConfiguracoesQt


def _garantir_qapp() -> QApplication:
    app = QApplication.instance()
    if not isinstance(app, QApplication):
        app = QApplication(["OmnimeTest"])
    return app


def test_update_presenter_frozen_vs_source_e_sobre() -> None:
    vm_frozen = apresentar_banner_atualizacao(
        UpdateInfoDTO(
            alvo="omnime",
            versao_atual="1.7.0",
            versao_disponivel="1.8.0",
            disponivel=True,
            pode_auto_atualizar=True,
            url_release="https://github.com/CaioRosa96/Omnime/releases/tag/v1.8.0",
            sha256_disponivel=True,
            modo_execucao="frozen",
        )
    )
    assert vm_frozen.visivel is True
    assert vm_frozen.rotulo_acao == "Atualizar e Reiniciar"

    vm_source = apresentar_banner_atualizacao(
        UpdateInfoDTO(
            alvo="omnime",
            versao_atual="1.7.0",
            versao_disponivel="1.8.0",
            disponivel=True,
            pode_auto_atualizar=False,
            url_release="https://github.com/CaioRosa96/Omnime/releases/tag/v1.8.0",
            modo_execucao="source",
        )
    )
    assert vm_source.visivel is True
    assert vm_source.rotulo_acao == "Ver no GitHub"

    txt_app, txt_tdl = formatar_status_atualizacao_sobre(
        UpdateInfoDTO(alvo="omnime", versao_atual="1.7.0", codigo_erro="sem_release", erro="404"),
        UpdateInfoDTO(
            alvo="tradutor",
            versao_atual="2.9.0",
            versao_disponivel="2.9.3",
            disponivel=True,
            pode_auto_atualizar=True,
            modo_execucao="portatil",
        ),
    )
    assert "nenhuma release" in txt_app.lower()
    assert "2.9.3" in txt_tdl


def test_banner_atualizacao_qt_interacoes() -> None:
    _garantir_qapp()
    aplicados: list[bool] = []
    ignorados: list[str] = []
    abertos: list[str] = []

    banner = BannerAtualizacaoQt(
        on_apply_update=lambda p, c: aplicadas_cb(aplicados, p, c),
        on_open_release=lambda url: abertos.append(url),
        on_ignore_version=lambda v: ignorados.append(v),
    )

    def aplicadas_cb(reg: list[bool], prog, concl) -> None:
        reg.append(True)
        prog(1.0, "Pronto")
        concl(True, "Reiniciando...")

    banner.exibir_atualizacao(
        UpdateInfoDTO(
            alvo="omnime",
            versao_atual="1.7.0",
            versao_disponivel="1.8.0",
            disponivel=True,
            pode_auto_atualizar=True,
            url_release="https://github.com/CaioRosa96/Omnime/releases/tag/v1.8.0",
            modo_execucao="frozen",
        )
    )
    assert not banner.isHidden()
    assert banner.btn_acao_principal.text() == "Atualizar e Reiniciar"
    banner.btn_acao_principal.click()
    assert aplicados == [True]

    banner.exibir_atualizacao(
        UpdateInfoDTO(
            alvo="omnime",
            versao_atual="1.7.0",
            versao_disponivel="1.8.0",
            disponivel=True,
            pode_auto_atualizar=False,
            url_release="https://github.com/CaioRosa96/Omnime/releases/tag/v1.8.0",
            modo_execucao="source",
        )
    )
    assert banner.btn_acao_principal.text() == "Ver no GitHub"
    banner.btn_acao_principal.click()
    assert len(abertos) == 1
    banner.btn_ignorar.click()
    assert ignorados == ["1.8.0"]
    assert banner.isHidden()
    banner.close()


def test_modal_config_sobre_dispara_verificacao_e_salva_auto_update() -> None:
    _garantir_qapp()

    class _CtrlFake:
        def __init__(self) -> None:
            self.verificacoes = 0

        def verificar_atualizacoes(self, manual: bool = False, ao_concluir=None) -> None:
            _ = manual
            self.verificacoes += 1
            if callable(ao_concluir):
                ao_concluir(
                    UpdateInfoDTO(
                        alvo="omnime",
                        versao_atual="1.7.0",
                        versao_disponivel="1.8.0",
                        disponivel=True,
                        pode_auto_atualizar=False,
                        url_release="https://github.com/CaioRosa96/Omnime/releases",
                    ),
                    UpdateInfoDTO(
                        alvo="tradutor",
                        versao_atual="2.9.0",
                        versao_disponivel="2.9.3",
                        disponivel=True,
                        pode_auto_atualizar=True,
                        modo_execucao="portatil",
                    ),
                )

        def aplicar_atualizacao_omnime(self, ao_progredir=None, ao_concluir=None) -> None:
            _ = (ao_progredir, ao_concluir)

        def atualizar_tradutor_bin(self, ao_progredir=None, ao_concluir=None) -> None:
            _ = (ao_progredir, ao_concluir)

        def abrir_url_externa(self, url: str) -> None:
            _ = url

    ctrl = _CtrlFake()
    modal = ModalConfiguracoesQt(
        config_atual=AppConfigDTO(
            "Bib", "", "", "http://127.0.0.1:18080", "omnime", "", verificar_atualizacoes_auto=False
        ),
        controller=ctrl,  # type: ignore[arg-type]
    )
    try:
        assert modal.chk_verificar_atualizacoes.isChecked() is False
        modal.chk_verificar_atualizacoes.setChecked(True)
        cfg = modal.obter_config_construida()
        assert cfg.verificar_atualizacoes_auto is True

        btn_ver: Optional[QPushButton] = modal.findChild(QPushButton, "btn_verificar_atualizacoes")
        assert btn_ver is not None
        btn_ver.click()
        assert ctrl.verificacoes == 1

        lbl_app: Optional[QLabel] = modal.findChild(QLabel, "lbl_status_atualizacao_omnime")
        assert lbl_app is not None
        assert "1.8.0" in lbl_app.text()
    finally:
        modal.close()
