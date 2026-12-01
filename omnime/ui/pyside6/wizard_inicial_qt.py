"""Assistente PySide6 de Configuracao Inicial Bloqueante (First-Run Setup Wizard)."""
from __future__ import annotations

import os
import shutil
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ...presentation.contracts import (
    TOOL_MKVTOOLNIX,
    TOOL_MODE_PORTATIL,
    TOOL_MODE_WINGET,
    TOOL_MPCHC,
    TOOL_QBITTORRENT,
    TOOL_TRADUTOR,
    AppConfigDTO,
    SystemStatusDTO,
)
from ...presentation.wizard_inicial_presenter import (
    PASSO_BOAS_VINDAS,
    PASSO_CONCLUIDO,
    PASSO_DEPENDENCIAS,
    PERFIL_PERSONALIZADO,
    PERFIL_RECOMENDADO,
    aplicar_perfil_inicial_em_config,
    avaliar_wizard_inicial,
    listar_perfis_iniciais,
)
from .seguranca_qt import widget_qt_valido
from .tema_qss import aplicar_propriedade

_DESCRICOES_DEPENDENCIAS: tuple[tuple[str, str, str], ...] = (
    ("qb", "Downloads (qBittorrent)", "Gerencia os torrents isolados em segundo plano."),
    ("mpchc", "Player de Vídeo (MPC-HC)", "Reproduz episódios e salva seu progresso automaticamente."),
    ("tdl", "Tradutor de Legendas", "Baixa ou traduz legendas automaticamente para PT-BR."),
    ("mkv", "Empacotador MKV (MKVToolNix)", "Necessário para unir a legenda traduzida ao vídeo."),
)


def _texto_espaco_volume(caminho: str) -> str:
    alvo = os.path.abspath(caminho.strip()) if str(caminho or "").strip() else ""
    while alvo and not os.path.exists(alvo):
        pai = os.path.dirname(alvo)
        if pai == alvo:
            break
        alvo = pai
    if not alvo or not os.path.exists(alvo):
        return ""
    try:
        livre_gb = shutil.disk_usage(alvo).free / (1024**3)
        return f"Espaço livre neste disco: {livre_gb:.1f} GB"
    except OSError:
        return ""


class WizardConfiguracaoInicialQt(QWidget):
    """Tela inicial bloqueante em 3 passos ate que as 4 dependencias estejam prontas."""

    def __init__(
        self,
        parent: QWidget | None = None,
        on_get_config: Callable[[], AppConfigDTO | None] | None = None,
        on_save_config: Callable[[AppConfigDTO], None] | None = None,
        on_prepare_all: Callable[[Callable[[float, str], None], Callable[[bool, str], None]], None] | None = None,
        on_refresh_status: Callable[[], None] | None = None,
        on_open_manual_integrations: Callable[[], None] | None = None,
        on_finish_wizard: Callable[[], None] | None = None,
        on_obtain_tool: Callable[[str, str, Callable[[float, str], None], Callable[[Any], None]], None] | None = None,
        on_detect_tool: Callable[[str, Callable[[Any], None]], None] | None = None,
        on_prepare_qb: Callable[[Callable[[bool, str], None]], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self._on_get_config = on_get_config
        self._on_save_config = on_save_config
        self._on_prepare_all = on_prepare_all
        self._on_refresh_status = on_refresh_status
        self._on_open_manual_integrations = on_open_manual_integrations
        self._on_finish_wizard = on_finish_wizard
        self._on_obtain_tool = on_obtain_tool
        self._on_detect_tool = on_detect_tool
        self._on_prepare_qb = on_prepare_qb
        self._perfil_selecionado = PERFIL_RECOMENDADO
        self._radios_perfil: dict[str, QRadioButton] = {}
        self._chips_dep: dict[str, QLabel] = {}
        self._botoes_acao: list[QPushButton] = []
        self._ocupado = False
        self._bloqueado_atual = False
        self._construir_ui()

    def _construir_ui(self) -> None:
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(36, 24, 36, 24)
        raiz.addStretch(1)

        cartao = QFrame(self)
        cartao.setProperty("variant", "card")
        cartao.setMaximumWidth(820)
        box = QVBoxLayout(cartao)
        box.setContentsMargins(24, 22, 24, 22)
        box.setSpacing(12)

        self._stack = QStackedWidget(cartao)
        self._stack.addWidget(self._criar_passo_boas_vindas())
        self._stack.addWidget(self._criar_passo_dependencias())
        self._stack.addWidget(self._criar_passo_concluido())
        box.addWidget(self._stack)

        linha_centro = QHBoxLayout()
        linha_centro.addStretch(1)
        linha_centro.addWidget(cartao, 1)
        linha_centro.addStretch(1)
        raiz.addLayout(linha_centro)
        raiz.addStretch(1)

    def _criar_passo_boas_vindas(self) -> QWidget:
        pag = QWidget(self)
        box = QVBoxLayout(pag)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(10)

        lbl_tit = QLabel("Bem-vindo ao Omnime", pag)
        lbl_tit.setProperty("typo", "titulo_card")
        box.addWidget(lbl_tit)

        lbl_sub = QLabel(
            "Antes de buscar e baixar seus animes, escolha onde salvar sua Biblioteca "
            "e o perfil inicial de funcionamento.",
            pag,
        )
        lbl_sub.setProperty("role", "secundario")
        lbl_sub.setWordWrap(True)
        box.addWidget(lbl_sub)

        box.addWidget(QLabel("Pasta onde os animes prontos serão salvos:", pag))
        linha_lib = QHBoxLayout()
        self.entry_library = QLineEdit(pag)
        linha_lib.addWidget(self.entry_library, 1)
        btn_bib = QPushButton("Procurar", pag)
        btn_bib.clicked.connect(lambda: self._selecionar_pasta(self.entry_library, "Pasta da Biblioteca"))
        linha_lib.addWidget(btn_bib)
        box.addLayout(linha_lib)

        self.lbl_espaco_livre = QLabel("", pag)
        self.lbl_espaco_livre.setProperty("role", "secundario")
        self.lbl_espaco_livre.setProperty("typo", "meta")
        self.entry_library.textChanged.connect(self._atualizar_espaco_livre)
        box.addWidget(self.lbl_espaco_livre)

        box.addWidget(QLabel("Escolha como deseja começar:", pag))
        self._grupo_perfis = QButtonGroup(pag)
        for opc in listar_perfis_iniciais():
            radio = QRadioButton(opc.titulo, pag)
            radio.setChecked(opc.chave == PERFIL_RECOMENDADO)
            radio.toggled.connect(lambda chk, k=opc.chave: self._ao_selecionar_perfil(k, chk))
            self._grupo_perfis.addButton(radio)
            self._radios_perfil[opc.chave] = radio
            box.addWidget(radio)

            desc = QLabel(opc.descricao, pag)
            desc.setProperty("role", "secundario")
            desc.setProperty("typo", "meta")
            desc.setWordWrap(True)
            desc.setContentsMargins(22, 0, 0, 4)
            box.addWidget(desc)

        self.box_personalizado = QWidget(pag)
        lay_pers = QVBoxLayout(self.box_personalizado)
        lay_pers.setContentsMargins(22, 4, 0, 4)
        lay_pers.addWidget(QLabel("Pasta de downloads em andamento (opcional):", self.box_personalizado))
        linha_temp = QHBoxLayout()
        self.entry_temp_downloads = QLineEdit(self.box_personalizado)
        self.entry_temp_downloads.setPlaceholderText("Automático (ao lado da Biblioteca)")
        linha_temp.addWidget(self.entry_temp_downloads, 1)
        btn_tmp = QPushButton("Procurar", self.box_personalizado)
        btn_tmp.clicked.connect(
            lambda: self._selecionar_pasta(self.entry_temp_downloads, "Pasta de Downloads em Andamento")
        )
        linha_temp.addWidget(btn_tmp)
        lay_pers.addLayout(linha_temp)
        self.box_personalizado.setVisible(False)
        box.addWidget(self.box_personalizado)

        box.addStretch(1)
        rodape = QHBoxLayout()
        rodape.addStretch(1)
        self.btn_continuar_passo1 = QPushButton("Continuar →", pag)
        self.btn_continuar_passo1.setProperty("variant", "primario")
        self.btn_continuar_passo1.clicked.connect(self._avancar_para_dependencias)
        rodape.addWidget(self.btn_continuar_passo1)
        box.addLayout(rodape)
        return pag

    def _criar_botoes_item_dependencia(self, chave: str, pai: QWidget) -> QHBoxLayout:
        linha_btns = QHBoxLayout()
        linha_btns.setSpacing(6)
        specs = {
            "qb": (
                ("Preparar / Conectar", self._clicar_preparar_qb),
                ("Instalar (Winget)", lambda: self._clicar_obter(TOOL_QBITTORRENT, TOOL_MODE_WINGET)),
                ("Detectar", lambda: self._clicar_detectar(TOOL_QBITTORRENT)),
            ),
            "mpchc": (
                ("Baixar Portátil", lambda: self._clicar_obter(TOOL_MPCHC, TOOL_MODE_PORTATIL)),
                ("Instalar (Winget)", lambda: self._clicar_obter(TOOL_MPCHC, TOOL_MODE_WINGET)),
                ("Detectar", lambda: self._clicar_detectar(TOOL_MPCHC)),
            ),
            "tdl": (
                ("Baixar Portátil", lambda: self._clicar_obter(TOOL_TRADUTOR, TOOL_MODE_PORTATIL)),
                ("Detectar", lambda: self._clicar_detectar(TOOL_TRADUTOR)),
            ),
            "mkv": (
                ("Instalar (Winget)", lambda: self._clicar_obter(TOOL_MKVTOOLNIX, TOOL_MODE_WINGET)),
                ("Detectar", lambda: self._clicar_detectar(TOOL_MKVTOOLNIX)),
            ),
        }
        for texto, cb in specs.get(chave, ()):
            btn = QPushButton(texto, pai)
            btn.setProperty("variant", "secundario")
            btn.clicked.connect(cb)
            linha_btns.addWidget(btn)
            self._botoes_acao.append(btn)
        linha_btns.addStretch(1)
        return linha_btns

    def _criar_passo_dependencias(self) -> QWidget:
        pag = QWidget(self)
        box = QVBoxLayout(pag)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(10)

        self.lbl_dep_titulo = QLabel("Preparar ferramentas essenciais (0/4 prontos)", pag)
        self.lbl_dep_titulo.setProperty("typo", "titulo_card")
        box.addWidget(self.lbl_dep_titulo)

        self.lbl_dep_subtitulo = QLabel(
            "Instale tudo automaticamente em 1 clique ou configure cada ferramenta abaixo como preferir.",
            pag,
        )
        self.lbl_dep_subtitulo.setProperty("role", "secundario")
        self.lbl_dep_subtitulo.setWordWrap(True)
        box.addWidget(self.lbl_dep_subtitulo)

        for chave, rotulo, desc in _DESCRICOES_DEPENDENCIAS:
            item_card = QFrame(pag)
            item_card.setProperty("variant", "card")
            item_box = QVBoxLayout(item_card)
            item_box.setContentsMargins(10, 8, 10, 8)
            item_box.setSpacing(4)

            topo = QHBoxLayout()
            lbl_nome = QLabel(rotulo, item_card)
            badge = QLabel("● Verificando...", item_card)
            badge.setProperty("variant", "chip")
            badge.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            topo.addWidget(lbl_nome, 1)
            topo.addWidget(badge)
            item_box.addLayout(topo)

            lbl_desc = QLabel(desc, item_card)
            lbl_desc.setProperty("role", "secundario")
            lbl_desc.setProperty("typo", "meta")
            lbl_desc.setWordWrap(True)
            item_box.addWidget(lbl_desc)
            item_box.addLayout(self._criar_botoes_item_dependencia(chave, item_card))
            box.addWidget(item_card)
            self._chips_dep[chave] = badge

        self.progressbar = QProgressBar(pag)
        self.progressbar.setRange(0, 1000)
        self.progressbar.setFixedHeight(8)
        self.progressbar.setTextVisible(False)
        self.progressbar.setVisible(False)
        box.addWidget(self.progressbar)

        self.lbl_feedback = QLabel("", pag)
        self.lbl_feedback.setProperty("role", "secundario")
        self.lbl_feedback.setWordWrap(True)
        self.lbl_feedback.setVisible(False)
        box.addWidget(self.lbl_feedback)

        acoes = QHBoxLayout()
        self.btn_voltar = QPushButton("← Voltar", pag)
        self.btn_voltar.setProperty("variant", "secundario")
        self.btn_voltar.clicked.connect(lambda: self.exibir_passo(PASSO_BOAS_VINDAS))
        acoes.addWidget(self.btn_voltar)

        self.btn_preparar_tudo = QPushButton("Instalar e Preparar Tudo", pag)
        self.btn_preparar_tudo.setProperty("variant", "sucesso")
        self.btn_preparar_tudo.clicked.connect(self._clicar_preparar_tudo)
        acoes.addWidget(self.btn_preparar_tudo)

        self.btn_verificar_novamente = QPushButton("Verificar Novamente", pag)
        self.btn_verificar_novamente.setProperty("variant", "secundario")
        self.btn_verificar_novamente.clicked.connect(self._clicar_verificar)
        acoes.addWidget(self.btn_verificar_novamente)

        self.btn_avancar_concluido = QPushButton("Continuar →", pag)
        self.btn_avancar_concluido.setProperty("variant", "sucesso")
        self.btn_avancar_concluido.setVisible(False)
        self.btn_avancar_concluido.clicked.connect(lambda: self.exibir_passo(PASSO_CONCLUIDO))
        acoes.addWidget(self.btn_avancar_concluido)
        acoes.addStretch(1)
        box.addLayout(acoes)

        self.btn_config_manual = QPushButton("Já tenho instalado — indicar pastas manualmente", pag)
        self.btn_config_manual.setProperty("variant", "secundario")
        self.btn_config_manual.clicked.connect(self._clicar_config_manual)
        box.addWidget(self.btn_config_manual, alignment=Qt.AlignmentFlag.AlignLeft)
        self._botoes_acao.extend(
            [self.btn_voltar, self.btn_preparar_tudo, self.btn_verificar_novamente, self.btn_config_manual]
        )
        return pag

    def _criar_passo_concluido(self) -> QWidget:
        pag = QWidget(self)
        box = QVBoxLayout(pag)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(12)

        lbl_tit = QLabel("Tudo pronto!", pag)
        lbl_tit.setProperty("typo", "titulo_card")
        box.addWidget(lbl_tit)

        lbl_txt = QLabel(
            "Todas as 4 ferramentas essenciais estão instaladas e verificadas. "
            "Você já pode explorar a temporada e acompanhar seus animes.",
            pag,
        )
        lbl_txt.setProperty("role", "secundario")
        lbl_txt.setWordWrap(True)
        box.addWidget(lbl_txt)

        box.addStretch(1)
        linha = QHBoxLayout()
        linha.addStretch(1)
        self.btn_concluir = QPushButton("Começar a Usar o Omnime", pag)
        self.btn_concluir.setProperty("variant", "sucesso")
        self.btn_concluir.clicked.connect(self._clicar_concluir)
        linha.addWidget(self.btn_concluir)
        box.addLayout(linha)
        return pag

    def _selecionar_pasta(self, destino: QLineEdit, titulo: str) -> None:
        pasta = QFileDialog.getExistingDirectory(self, titulo, destino.text().strip() or "")
        if pasta:
            destino.setText(pasta)

    def _atualizar_espaco_livre(self, texto: str) -> None:
        msg = _texto_espaco_volume(texto)
        self.lbl_espaco_livre.setText(msg)
        self.lbl_espaco_livre.setVisible(bool(msg))

    def _ao_selecionar_perfil(self, chave: str, marcado: bool) -> None:
        if not marcado:
            return
        self._perfil_selecionado = chave
        self.box_personalizado.setVisible(chave == PERFIL_PERSONALIZADO)

    def _avancar_para_dependencias(self) -> None:
        if callable(self._on_get_config) and callable(self._on_save_config):
            cfg_atual = self._on_get_config()
            if cfg_atual is not None:
                nova = aplicar_perfil_inicial_em_config(
                    cfg_atual,
                    self._perfil_selecionado,
                    self.entry_library.text().strip(),
                    self.entry_temp_downloads.text().strip(),
                )
                self._on_save_config(nova)
        self.exibir_passo(PASSO_DEPENDENCIAS)
        self.btn_avancar_concluido.setVisible(not self._bloqueado_atual)

    def _clicar_preparar_tudo(self) -> None:
        if self._ocupado or self._on_prepare_all is None:
            return
        self.definir_ocupado(True)
        self.progressbar.setValue(0)
        self.progressbar.setVisible(True)
        self._mostrar_feedback("Iniciando instalação e verificação das dependências...")

        def _fim(ok: bool, msg: str) -> None:
            if not widget_qt_valido(self):
                return
            self.definir_ocupado(False)
            self._mostrar_feedback(msg)
            if ok:
                self.exibir_passo(PASSO_CONCLUIDO)

        self._on_prepare_all(self._atualizar_progresso, _fim)

    def _clicar_obter(self, tipo: str, modo: str) -> None:
        if self._ocupado or self._on_obtain_tool is None:
            return
        self.definir_ocupado(True)
        self.progressbar.setValue(0)
        self.progressbar.setVisible(True)
        self._mostrar_feedback(f"Preparando {tipo} ({modo})...")

        def _fim(res: Any) -> None:
            if not widget_qt_valido(self):
                return
            self.definir_ocupado(False)
            self.progressbar.setValue(1000 if getattr(res, "sucesso", False) else 0)
            self._mostrar_feedback(str(getattr(res, "mensagem", "") or ""))
            self._clicar_verificar()

        self._on_obtain_tool(tipo, modo, self._atualizar_progresso, _fim)

    def _clicar_detectar(self, tipo: str) -> None:
        if self._ocupado or self._on_detect_tool is None:
            return
        self.definir_ocupado(True)
        self._mostrar_feedback(f"Procurando {tipo} no sistema...")

        def _fim(res: Any) -> None:
            if not widget_qt_valido(self):
                return
            self.definir_ocupado(False)
            self._mostrar_feedback(str(getattr(res, "mensagem", "") or ""))
            self._clicar_verificar()

        self._on_detect_tool(tipo, _fim)

    def _clicar_preparar_qb(self) -> None:
        if self._ocupado or self._on_prepare_qb is None:
            return
        self.definir_ocupado(True)
        self._mostrar_feedback("Configurando e conectando ao qBittorrent...")

        def _fim(_ok: bool, msg: str) -> None:
            if not widget_qt_valido(self):
                return
            self.definir_ocupado(False)
            self._mostrar_feedback(msg)
            self._clicar_verificar()

        self._on_prepare_qb(_fim)

    def _atualizar_progresso(self, frac: float, msg: str) -> None:
        if not widget_qt_valido(self):
            return
        self.progressbar.setValue(max(0, min(1000, int(frac * 1000))))
        self._mostrar_feedback(msg)

    def _mostrar_feedback(self, msg: str) -> None:
        if msg:
            self.lbl_feedback.setText(msg)
            self.lbl_feedback.setVisible(True)

    def _clicar_verificar(self) -> None:
        if not self._ocupado and self._on_refresh_status is not None:
            self._on_refresh_status()

    def _clicar_config_manual(self) -> None:
        if self._on_open_manual_integrations is not None:
            self._on_open_manual_integrations()

    def _clicar_concluir(self) -> None:
        if self._on_finish_wizard is not None:
            self._on_finish_wizard()

    def definir_ocupado(self, ocupado: bool) -> None:
        """Habilita ou bloqueia controles durante a instalacao automatica."""
        self._ocupado = bool(ocupado)
        for btn in self._botoes_acao:
            btn.setEnabled(not self._ocupado)

    def exibir_passo(self, passo: int) -> None:
        """Alterna o passo visivel no assistente inicial."""
        self._stack.setCurrentIndex(max(PASSO_BOAS_VINDAS, min(PASSO_CONCLUIDO, int(passo))))

    def preencher_config(self, cfg: AppConfigDTO) -> None:
        """Preenche os campos iniciais com a configuracao carregada."""
        self.entry_library.setText(cfg.library_dir)
        self.entry_temp_downloads.setText(cfg.temp_downloads_dir)
        self._atualizar_espaco_livre(cfg.library_dir)

    def atualizar_status(self, status: SystemStatusDTO) -> bool:
        """Atualiza o checklist 4/4 e retorna True se o app deve permanecer bloqueado."""
        vm = avaliar_wizard_inicial(status)
        estava_bloqueado = self._bloqueado_atual
        self._bloqueado_atual = vm.bloqueado
        self.lbl_dep_titulo.setText(vm.titulo)
        self.lbl_dep_subtitulo.setText(vm.subtitulo)
        for item in vm.itens:
            chip = self._chips_dep.get(item.chave)
            if chip is not None:
                chip.setText(f"● {item.detalhe}")
                aplicar_propriedade(chip, "variant", "chip_sucesso" if item.pronto else "chip")
        self.btn_avancar_concluido.setVisible(not vm.bloqueado)
        if not vm.bloqueado and estava_bloqueado and self._stack.currentIndex() == PASSO_DEPENDENCIAS:
            self.exibir_passo(PASSO_CONCLUIDO)
        return vm.bloqueado
