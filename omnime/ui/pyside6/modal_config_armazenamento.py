"""Secao PySide6 de Armazenamento, Biblioteca, limpeza de sobras e espaco em disco."""
from __future__ import annotations

import os
import shutil

from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ...presentation.contracts import (
    AppConfigDTO,
    ArmazenamentoControllerPort,
    ConfiguracaoControllerPort,
    DiskStorageSummaryDTO,
    LibraryMigrationResultDTO,
    LibraryOptimizationResultDTO,
    OrphanCleanupResultDTO,
    resolver_subcontrolador_isp,
)
from ...presentation.storage_presenter import (
    formatar_resultado_limpeza_sobras,
    formatar_resultado_otimizacao,
    formatar_resumo_armazenamento,
)
from .painel_limpeza_sobras_qt import PainelLimpezaSobrasQt
from .secao_expansivel_qt import SecaoExpansivelQt
from .seguranca_qt import widget_qt_valido


def _formatar_espaco_livre_biblioteca(caminho: str) -> str:
    alvo = os.path.abspath(caminho.strip()) if str(caminho or "").strip() else ""
    while alvo and not os.path.exists(alvo):
        pai = os.path.dirname(alvo)
        if pai == alvo:
            break
        alvo = pai
    if not alvo or not os.path.exists(alvo):
        return ""
    try:
        livre = shutil.disk_usage(alvo).free
        gb = livre / (1024**3)
        return f"Livre no disco: {gb:.1f} GB"
    except OSError:
        return ""


def _possui_temp_legado(library_dir: str) -> bool:
    lib = str(library_dir or "").strip()
    if not lib:
        return False
    return os.path.isdir(os.path.join(os.path.abspath(lib), "_temp_downloads"))


def _selecionar_diretorio(parent: QWidget, titulo: str, entry: QLineEdit) -> None:
    pasta = QFileDialog.getExistingDirectory(parent, titulo, entry.text().strip() or "")
    if pasta:
        entry.setText(pasta)


class SecaoArmazenamentoQt(QFrame):
    """Card da aba Geral para Biblioteca, uso em disco, limpeza seletiva e otimizacao."""

    def __init__(
        self,
        parent: QWidget,
        config_atual: AppConfigDTO,
        config_ctrl: ConfiguracaoControllerPort | None,
        armazenamento_ctrl: ArmazenamentoControllerPort | None = None,
    ) -> None:
        super().__init__(parent)
        self._parent_dialog = parent
        self._config_atual = config_atual
        self._config_ctrl = config_ctrl
        self._armazenamento_ctrl = (
            armazenamento_ctrl
            if armazenamento_ctrl is not None
            else (
                config_ctrl
                if isinstance(config_ctrl, ArmazenamentoControllerPort)
                else None
            )
        )
        self.setProperty("variant", "card")
        self._construir_ui()
        self.atualizar_resumo_disco()

    def _construir_ui(self) -> None:
        box = QVBoxLayout(self)
        box.setContentsMargins(12, 10, 12, 10)
        box.setSpacing(8)

        lbl_secao = QLabel("Armazenamento e Biblioteca", self)
        lbl_secao.setProperty("typo", "titulo_card")
        box.addWidget(lbl_secao)

        lbl_bib = QLabel("Pasta onde os animes prontos serão salvos:", self)
        lbl_bib.setProperty("role", "secundario")
        box.addWidget(lbl_bib)

        linha_bib = QHBoxLayout()
        self.entry_library = QLineEdit(self._config_atual.library_dir, self)
        self.entry_library.textChanged.connect(self._ao_alterar_pasta_biblioteca)
        linha_bib.addWidget(self.entry_library, 1)
        btn_bib = QPushButton("Procurar", self)
        btn_bib.clicked.connect(
            lambda: _selecionar_diretorio(
                self._parent_dialog, "Selecionar Pasta da Biblioteca", self.entry_library
            )
        )
        linha_bib.addWidget(btn_bib)
        box.addLayout(linha_bib)

        self.lbl_espaco = QLabel(_formatar_espaco_livre_biblioteca(self._config_atual.library_dir), self)
        self.lbl_espaco.setProperty("role", "secundario")
        self.lbl_espaco.setProperty("typo", "meta")
        self.lbl_espaco.setVisible(bool(self.lbl_espaco.text()))
        box.addWidget(self.lbl_espaco)

        self.chk_auto_delete = QCheckBox(
            "Excluir arquivo de vídeo automaticamente após concluir o episódio", self
        )
        self.chk_auto_delete.setToolTip(
            "Remove o arquivo final da Biblioteca quando o episódio atinge 85% ou mais de reprodução."
        )
        self.chk_auto_delete.setChecked(bool(self._config_atual.auto_delete_watched_video))
        box.addWidget(self.chk_auto_delete)

        self.chk_traduzir_sinopses = QCheckBox(
            "Traduzir sinopses automaticamente para PT-BR", self
        )
        self.chk_traduzir_sinopses.setChecked(bool(self._config_atual.auto_translate_synopses))
        box.addWidget(self.chk_traduzir_sinopses)

        tem_legado = _possui_temp_legado(self._config_atual.library_dir)
        self.btn_mover_temp_legado = QPushButton("Mover Pasta Temporária Antiga", self)
        self.btn_mover_temp_legado.setToolTip(
            "Move downloads temporários da pasta antiga dentro da Biblioteca para o diretório separado."
        )
        self.btn_mover_temp_legado.setVisible(tem_legado)
        self.btn_mover_temp_legado.clicked.connect(self._migrar_legado)

        self.btn_limpar_sobras = QPushButton("Limpar Sobras e Órfãos", self)
        self.btn_limpar_sobras.setToolTip(
            "Inspeciona sobras temporárias e vídeos fora da Watchlist para liberar espaço com segurança."
        )
        self.btn_limpar_sobras.clicked.connect(self._abrir_previa_sobras)

        linha_principal = QHBoxLayout()
        linha_principal.addWidget(self.btn_limpar_sobras)
        linha_principal.addWidget(self.btn_mover_temp_legado)
        linha_principal.addStretch(1)
        box.addLayout(linha_principal)

        self.painel_limpeza_sobras = PainelLimpezaSobrasQt(
            self,
            ao_confirmar=self._executar_limpeza_sobras,
            ao_cancelar=self._cancelar_limpeza_sobras,
        )
        box.addWidget(self.painel_limpeza_sobras)

        self._construir_secao_avancada(box)

        self.lbl_status_biblioteca = QLabel("", self)
        self.lbl_status_biblioteca.setProperty("role", "secundario")
        self.lbl_status_biblioteca.setWordWrap(True)
        self.lbl_status_biblioteca.setVisible(False)
        box.addWidget(self.lbl_status_biblioteca)

    def _construir_secao_avancada(self, box: QVBoxLayout) -> None:
        self.secao_avancada = SecaoExpansivelQt(
            self,
            titulo_fechado="Opções avançadas de armazenamento e sistema ▸",
            titulo_aberto="Opções avançadas de armazenamento e sistema ▾",
            expandida=False,
        )
        av_box = self.secao_avancada.layout_conteudo
        lbl_temp = QLabel(
            "Pasta para arquivos temporários de download (deixe vazio para gerenciar automaticamente):",
            self.secao_avancada.conteudo,
        )
        lbl_temp.setProperty("role", "secundario")
        av_box.addWidget(lbl_temp)

        linha_temp = QHBoxLayout()
        self.entry_temp_downloads = QLineEdit(
            self._config_atual.temp_downloads_dir, self.secao_avancada.conteudo
        )
        self.entry_temp_downloads.setPlaceholderText("Automático (ao lado da Biblioteca)")
        linha_temp.addWidget(self.entry_temp_downloads, 1)
        btn_temp = QPushButton("Procurar", self.secao_avancada.conteudo)
        btn_temp.clicked.connect(
            lambda: _selecionar_diretorio(
                self._parent_dialog,
                "Selecionar Pasta Temporária de Downloads",
                self.entry_temp_downloads,
            )
        )
        linha_temp.addWidget(btn_temp)
        av_box.addLayout(linha_temp)

        linha_acoes = QHBoxLayout()
        self.btn_deduplicar_hardlinks = QPushButton(
            "Otimizar Espaço em Disco", self.secao_avancada.conteudo
        )
        self.btn_deduplicar_hardlinks.setToolTip(
            "Compartilha arquivos idênticos com a Biblioteca sem duplicar o espaço ocupado em disco."
        )
        self.btn_deduplicar_hardlinks.clicked.connect(self._otimizar)
        linha_acoes.addWidget(self.btn_deduplicar_hardlinks)
        linha_acoes.addStretch(1)
        av_box.addLayout(linha_acoes)

        self.chk_dev_mode = QCheckBox(
            "Modo Desenvolvedor (logs técnicos, IDs e diagnóstico)", self.secao_avancada.conteudo
        )
        self.chk_dev_mode.setChecked(bool(self._config_atual.dev_mode))
        av_box.addWidget(self.chk_dev_mode)

        self.chk_verificar_atualizacoes = QCheckBox(
            "Verificar atualizações automaticamente ao iniciar", self.secao_avancada.conteudo
        )
        self.chk_verificar_atualizacoes.setChecked(
            bool(getattr(self._config_atual, "verificar_atualizacoes_auto", True))
        )
        av_box.addWidget(self.chk_verificar_atualizacoes)
        box.addWidget(self.secao_avancada)

    def _ao_alterar_pasta_biblioteca(self, txt: str) -> None:
        texto_esp = _formatar_espaco_livre_biblioteca(txt)
        self.lbl_espaco.setText(texto_esp)
        self.lbl_espaco.setVisible(bool(texto_esp))

    def atualizar_resumo_disco(self) -> None:
        """Consulta espaco real em background sem bloquear a abertura da aba Geral."""
        if self._armazenamento_ctrl is None:
            return
        self._armazenamento_ctrl.inspecionar_armazenamento_disco(self._aplicar_resumo_disco)

    def _aplicar_resumo_disco(self, res: DiskStorageSummaryDTO) -> None:
        if not (widget_qt_valido(self) and widget_qt_valido(self.lbl_espaco)):
            return
        self.lbl_espaco.setText(formatar_resumo_armazenamento(res))
        self.lbl_espaco.setVisible(True)
        self.btn_mover_temp_legado.setVisible(bool(res.possui_temp_legado))

    def _otimizar(self) -> None:
        if self._config_ctrl is None:
            return
        self.btn_deduplicar_hardlinks.setEnabled(False)
        self._mostrar_status("Verificando arquivos repetidos para economizar espaço...")
        self._config_ctrl.otimizar_hardlinks_biblioteca(self._ao_concluir_otimizacao)

    def _ao_concluir_otimizacao(self, res: LibraryOptimizationResultDTO) -> None:
        if not (widget_qt_valido(self) and widget_qt_valido(self.btn_deduplicar_hardlinks)):
            return
        self.btn_deduplicar_hardlinks.setEnabled(True)
        self._mostrar_status(formatar_resultado_otimizacao(res))
        self.atualizar_resumo_disco()

    def _migrar_legado(self) -> None:
        if self._config_ctrl is None:
            return
        self.btn_mover_temp_legado.setEnabled(False)
        self._mostrar_status("Movendo downloads da pasta temporária antiga...")
        self._config_ctrl.migrar_temp_downloads_legado(self._ao_concluir_migracao)

    def _ao_concluir_migracao(self, res: LibraryMigrationResultDTO) -> None:
        if not (widget_qt_valido(self) and widget_qt_valido(self.btn_mover_temp_legado)):
            return
        self.btn_mover_temp_legado.setEnabled(True)
        self._mostrar_status(res.message)
        bib = self.entry_library.text().strip() or self._config_atual.library_dir
        if res.success and not _possui_temp_legado(bib):
            self.btn_mover_temp_legado.setVisible(False)
        self.atualizar_resumo_disco()

    def _abrir_previa_sobras(self) -> None:
        if self._armazenamento_ctrl is None:
            return
        self.btn_limpar_sobras.setEnabled(False)
        self.painel_limpeza_sobras.exibir_carregando()
        self._armazenamento_ctrl.inspecionar_armazenamento_disco(self._ao_inspecionar_sobras)

    def _ao_inspecionar_sobras(self, res: DiskStorageSummaryDTO) -> None:
        if not (widget_qt_valido(self) and widget_qt_valido(self.painel_limpeza_sobras)):
            return
        self.btn_limpar_sobras.setEnabled(True)
        self.painel_limpeza_sobras.aplicar_previa(res)
        self.lbl_espaco.setText(formatar_resumo_armazenamento(res))
        self.lbl_espaco.setVisible(True)

    def _executar_limpeza_sobras(self, incluir_temp: bool, incluir_orfaos_bib: bool) -> None:
        if self._armazenamento_ctrl is None:
            return
        self._mostrar_status("Limpando arquivos selecionados com segurança...")
        self._armazenamento_ctrl.limpar_sobras_armazenamento(
            incluir_sobras_temp=incluir_temp,
            incluir_orfaos_biblioteca=incluir_orfaos_bib,
            ao_concluir=self._ao_limpar_sobras,
        )

    def _ao_limpar_sobras(self, res: OrphanCleanupResultDTO) -> None:
        if not (widget_qt_valido(self) and widget_qt_valido(self.painel_limpeza_sobras)):
            return
        self.painel_limpeza_sobras.reabilitar_apos_conclusao()
        self.btn_limpar_sobras.setEnabled(True)
        self._mostrar_status(formatar_resultado_limpeza_sobras(res))
        self.atualizar_resumo_disco()

    def _cancelar_limpeza_sobras(self) -> None:
        self.btn_limpar_sobras.setEnabled(True)

    def _mostrar_status(self, texto: str) -> None:
        self.lbl_status_biblioteca.setText(texto)
        self.lbl_status_biblioteca.setVisible(True)


def construir_secao_armazenamento_qt(
    parent: QWidget,
    layout_destino: QVBoxLayout,
    config_atual: AppConfigDTO,
    controller: ConfiguracaoControllerPort | None,
) -> dict[str, object]:
    """Cria os campos de Biblioteca com Progressive Disclosure e retorna referencias."""
    config_ctrl: ConfiguracaoControllerPort | None = resolver_subcontrolador_isp(
        controller, "configuracao", ConfiguracaoControllerPort
    )
    armazenamento_ctrl: ArmazenamentoControllerPort | None = resolver_subcontrolador_isp(
        controller, "configuracao", ArmazenamentoControllerPort
    )
    secao = SecaoArmazenamentoQt(parent, config_atual, config_ctrl, armazenamento_ctrl)
    layout_destino.addWidget(secao)
    return {
        "entry_library": secao.entry_library,
        "entry_temp_downloads": secao.entry_temp_downloads,
        "chk_auto_delete": secao.chk_auto_delete,
        "chk_traduzir_sinopses": secao.chk_traduzir_sinopses,
        "chk_dev_mode": secao.chk_dev_mode,
        "chk_verificar_atualizacoes": secao.chk_verificar_atualizacoes,
        "secao_avancada": secao.secao_avancada,
        "btn_deduplicar_hardlinks": secao.btn_deduplicar_hardlinks,
        "btn_mover_temp_legado": secao.btn_mover_temp_legado,
        "btn_limpar_sobras": secao.btn_limpar_sobras,
        "painel_limpeza_sobras": secao.painel_limpeza_sobras,
        "lbl_espaco": secao.lbl_espaco,
        "lbl_status_biblioteca": secao.lbl_status_biblioteca,
    }
