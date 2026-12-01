"""Testes Zero-GUI e PySide6 para notificacoes e acoes de atualizacao."""
from __future__ import annotations

from PySide6.QtWidgets import QApplication, QLabel, QProgressBar, QPushButton, QVBoxLayout, QWidget

from omnime.presentation.contracts import AppConfigDTO, ToolActionResultDTO, UpdateInfoDTO
from omnime.presentation.update_presenter import (
    apresentar_banner_atualizacao,
    formatar_status_atualizacao_sobre,
)
from omnime.ui.pyside6 import modal_config_sobre
from omnime.ui.pyside6.banner_atualizacao_qt import BannerAtualizacaoQt
from omnime.ui.pyside6.modal_config import ModalConfiguracoesQt
from omnime.ui.pyside6.modal_config_sobre import construir_aba_sobre_qt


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

        btn_ver: QPushButton | None = modal.findChild(QPushButton, "btn_verificar_atualizacoes")
        assert btn_ver is not None
        btn_ver.click()
        assert ctrl.verificacoes == 1

        lbl_app: QLabel | None = modal.findChild(QLabel, "lbl_status_atualizacao_omnime")
        assert lbl_app is not None
        assert "1.8.0" in lbl_app.text()
    finally:
        modal.close()


def test_aba_sobre_qt_fluxos_sem_controller_e_atualizacoes_completas(monkeypatch) -> None:
    _garantir_qapp()

    # 1) Construcao sem controller deve ignorar cliques com seguranca
    host_sem = QWidget()
    layout_sem = QVBoxLayout(host_sem)
    construir_aba_sobre_qt(host_sem, layout_sem, controller=None)
    try:
        for btn in host_sem.findChildren(QPushButton):
            btn.click()
    finally:
        host_sem.close()

    # 2) Fluxos completos com controller fake: repo, verificacao, auto-update, abrir releases e tradutor
    class _CtrlSobreFake:
        def __init__(self) -> None:
            self.urls_abertas: list[str] = []
            self.res_app: UpdateInfoDTO = UpdateInfoDTO(alvo="omnime", versao_atual="1.7.0", disponivel=False)
            self.res_tdl: UpdateInfoDTO | None = None
            self.sucesso_app = True
            self.msg_app = "Reiniciando..."
            self.sucesso_tdl = True
            self.msg_tdl = "Tradutor atualizado."
            self.ultimo_cb_ver = None
            self.ultimo_cb_app_prog = None
            self.ultimo_cb_app_fim = None
            self.ultimo_cb_tdl_prog = None
            self.ultimo_cb_tdl_fim = None

        def abrir_url_externa(self, url: str) -> None:
            self.urls_abertas.append(url)

        def verificar_atualizacoes(self, manual: bool = False, ao_concluir=None) -> None:
            _ = manual
            self.ultimo_cb_ver = ao_concluir
            if callable(ao_concluir):
                ao_concluir(self.res_app, self.res_tdl)

        def aplicar_atualizacao_omnime(self, ao_progredir=None, ao_concluir=None) -> None:
            self.ultimo_cb_app_prog = ao_progredir
            self.ultimo_cb_app_fim = ao_concluir
            if callable(ao_progredir):
                ao_progredir(0.5, "Baixando 50%...")
            if callable(ao_concluir):
                ao_concluir(self.sucesso_app, self.msg_app)

        def atualizar_tradutor_bin(self, ao_progredir=None, ao_concluir=None) -> None:
            self.ultimo_cb_tdl_prog = ao_progredir
            self.ultimo_cb_tdl_fim = ao_concluir
            if callable(ao_progredir):
                ao_progredir(0.6, "Baixando TDL...")
            if callable(ao_concluir):
                ao_concluir(ToolActionResultDTO(sucesso=self.sucesso_tdl, mensagem=self.msg_tdl))

    ctrl = _CtrlSobreFake()
    host = QWidget()
    layout = QVBoxLayout(host)
    construir_aba_sobre_qt(host, layout, controller=ctrl)  # type: ignore[arg-type]
    try:
        btn_ver = host.findChild(QPushButton, "btn_verificar_atualizacoes")
        btn_app = host.findChild(QPushButton, "btn_atualizar_omnime")
        btn_tdl = host.findChild(QPushButton, "btn_atualizar_tradutor_sobre")
        lbl_app = host.findChild(QLabel, "lbl_status_atualizacao_omnime")
        lbl_tdl = host.findChild(QLabel, "lbl_status_atualizacao_tradutor")
        barra = host.findChild(QProgressBar)
        assert btn_ver and btn_app and btn_tdl and lbl_app and lbl_tdl and barra

        # Botao abrir repositorio GitHub
        btn_repo = [b for b in host.findChildren(QPushButton) if "Repositório" in b.text()][0]
        btn_repo.click()
        assert len(ctrl.urls_abertas) == 1

        # Caso A: Sem atualizacao disponivel oculta botoes
        btn_ver.click()
        assert btn_app.isHidden() is True
        assert btn_tdl.isHidden() is True

        # Caso B: Atualizacao disponivel sem auto-update e sem URL nao abre navegador
        ctrl.res_app = UpdateInfoDTO(
            alvo="omnime",
            versao_atual="1.7.0",
            versao_disponivel="1.8.0",
            disponivel=True,
            pode_auto_atualizar=False,
            url_release="",
        )
        btn_ver.click()
        assert btn_app.isHidden() is False
        assert btn_app.text() == "Abrir Releases"
        btn_app.click()
        assert len(ctrl.urls_abertas) == 1

        # Caso C: Atualizacao sem auto-update COM URL abre release externa
        ctrl.res_app = UpdateInfoDTO(
            alvo="omnime",
            versao_atual="1.7.0",
            versao_disponivel="1.8.0",
            disponivel=True,
            pode_auto_atualizar=False,
            url_release="https://github.com/CaioRosa96/Omnime/releases/tag/v1.8.0",
        )
        btn_ver.click()
        btn_app.click()
        assert ctrl.urls_abertas[-1].endswith("/v1.8.0")

        # Caso D: Auto-update Omnime (sucesso e falha) + Tradutor (falha e sucesso)
        ctrl.res_app = UpdateInfoDTO(
            alvo="omnime",
            versao_atual="1.7.0",
            versao_disponivel="1.8.0",
            disponivel=True,
            pode_auto_atualizar=True,
            modo_execucao="frozen",
        )
        ctrl.res_tdl = UpdateInfoDTO(
            alvo="tradutor",
            versao_atual="2.9.0",
            versao_disponivel="2.9.3",
            disponivel=True,
            pode_auto_atualizar=True,
            modo_execucao="portatil",
        )
        btn_ver.click()
        assert btn_app.text() == "Atualizar e Reiniciar"
        assert btn_tdl.isHidden() is False

        ctrl.sucesso_app = True
        ctrl.msg_app = "Pronto para reiniciar."
        btn_app.click()
        assert barra.value() == 1000
        assert lbl_app.text() == "Pronto para reiniciar."

        ctrl.sucesso_app = False
        ctrl.msg_app = "Falha SHA-256."
        btn_app.click()
        assert lbl_app.text() == "Falha SHA-256."

        ctrl.sucesso_tdl = False
        ctrl.msg_tdl = "Erro rede TDL."
        btn_tdl.click()
        assert barra.value() == 0
        assert lbl_tdl.text() == "Erro rede TDL."
        assert btn_tdl.isHidden() is False

        ctrl.sucesso_tdl = True
        ctrl.msg_tdl = "TDL atualizado com sucesso."
        btn_tdl.click()
        assert barra.value() == 1000
        assert lbl_tdl.text() == "TDL atualizado com sucesso."
        assert btn_tdl.isHidden() is True

        # Caso E: Callbacks chegando apos destruicao do widget sao ignorados com seguranca
        monkeypatch.setattr(modal_config_sobre, "widget_qt_valido", lambda _w: False)
        assert callable(ctrl.ultimo_cb_ver)
        ctrl.ultimo_cb_ver(ctrl.res_app, ctrl.res_tdl)
        assert callable(ctrl.ultimo_cb_app_prog)
        ctrl.ultimo_cb_app_prog(0.9, "Ignorado")
        assert callable(ctrl.ultimo_cb_app_fim)
        ctrl.ultimo_cb_app_fim(True, "Ignorado")
        assert callable(ctrl.ultimo_cb_tdl_prog)
        ctrl.ultimo_cb_tdl_prog(0.9, "Ignorado")
        assert callable(ctrl.ultimo_cb_tdl_fim)
        ctrl.ultimo_cb_tdl_fim(ToolActionResultDTO(sucesso=True, mensagem="Ignorado"))
        assert lbl_app.text() == "Falha SHA-256."
    finally:
        host.close()
