"""Secao PySide6 de Armazenamento, Biblioteca e otimizacao de hardlinks."""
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
    ConfiguracaoControllerPort,
    LibraryMigrationResultDTO,
    LibraryOptimizationResultDTO,
    resolver_subcontrolador_isp,
)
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
        return f"Espaço livre no volume: {gb:.1f} GB"
    except OSError:
        return ""


def _possui_temp_legado(library_dir: str) -> bool:
    lib = str(library_dir or "").strip()
    if not lib:
        return False
    return os.path.isdir(os.path.join(os.path.abspath(lib), "_temp_downloads"))


def construir_secao_armazenamento_qt(
    parent: QWidget,
    layout_destino: QVBoxLayout,
    config_atual: AppConfigDTO,
    controller: ConfiguracaoControllerPort | None,
) -> dict[str, object]:
    """Cria os campos de Biblioteca com Progressive Disclosure e acoes de disco."""
    config_ctrl: ConfiguracaoControllerPort | None = resolver_subcontrolador_isp(
        controller, "configuracao", ConfiguracaoControllerPort
    )
    card = QFrame(parent)
    card.setProperty("variant", "card")
    box = QVBoxLayout(card)
    box.setContentsMargins(12, 10, 12, 10)
    box.setSpacing(8)

    lbl_secao = QLabel("Armazenamento e Biblioteca", card)
    lbl_secao.setProperty("typo", "titulo_card")
    box.addWidget(lbl_secao)

    lbl_bib = QLabel("Pasta onde os animes prontos serão salvos:", card)
    lbl_bib.setProperty("role", "secundario")
    box.addWidget(lbl_bib)

    linha_bib = QHBoxLayout()
    entry_library = QLineEdit(config_atual.library_dir, card)
    linha_bib.addWidget(entry_library, 1)
    btn_procurar_bib = QPushButton("Procurar", card)
    btn_procurar_bib.clicked.connect(
        lambda: _selecionar_diretorio(parent, "Selecionar Pasta da Biblioteca", entry_library)
    )
    linha_bib.addWidget(btn_procurar_bib)
    box.addLayout(linha_bib)

    lbl_espaco = QLabel(_formatar_espaco_livre_biblioteca(config_atual.library_dir), card)
    lbl_espaco.setProperty("role", "secundario")
    lbl_espaco.setProperty("typo", "meta")
    lbl_espaco.setVisible(bool(lbl_espaco.text()))

    def _atualizar_espaco(txt: str) -> None:
        texto_esp = _formatar_espaco_livre_biblioteca(txt)
        lbl_espaco.setText(texto_esp)
        lbl_espaco.setVisible(bool(texto_esp))

    entry_library.textChanged.connect(_atualizar_espaco)
    box.addWidget(lbl_espaco)

    chk_auto_delete = QCheckBox(
        "Excluir arquivo de vídeo automaticamente após concluir o episódio", card
    )
    chk_auto_delete.setToolTip(
        "Remove o arquivo final da Biblioteca quando o episódio atinge 85% ou mais de reprodução."
    )
    chk_auto_delete.setChecked(bool(config_atual.auto_delete_watched_video))
    box.addWidget(chk_auto_delete)

    chk_traduzir_sinopses = QCheckBox(
        "Traduzir sinopses automaticamente para PT-BR", card
    )
    chk_traduzir_sinopses.setChecked(bool(config_atual.auto_translate_synopses))
    box.addWidget(chk_traduzir_sinopses)

    tem_legado = _possui_temp_legado(config_atual.library_dir)
    btn_mover_temp_legado = QPushButton("Migrar Pasta Temporária Antiga", card)
    btn_mover_temp_legado.setToolTip(
        "Move downloads temporários do antigo diretório _temp_downloads dentro da Biblioteca para a pasta separada."
    )
    if tem_legado:
        box.addWidget(btn_mover_temp_legado)

    secao_avancada = SecaoExpansivelQt(
        card,
        titulo_fechado="Armazenamento avançado e sistema ▸",
        titulo_aberto="Armazenamento avançado e sistema ▾",
        expandida=False,
    )
    av_box = secao_avancada.layout_conteudo

    lbl_temp = QLabel(
        "Pasta temporária de downloads (deixe vazio para gerenciar automaticamente):",
        secao_avancada.conteudo,
    )
    lbl_temp.setProperty("role", "secundario")
    av_box.addWidget(lbl_temp)

    linha_temp = QHBoxLayout()
    entry_temp_downloads = QLineEdit(config_atual.temp_downloads_dir, secao_avancada.conteudo)
    entry_temp_downloads.setPlaceholderText("Automático (ao lado da Biblioteca)")
    linha_temp.addWidget(entry_temp_downloads, 1)
    btn_procurar_temp = QPushButton("Procurar", secao_avancada.conteudo)
    btn_procurar_temp.clicked.connect(
        lambda: _selecionar_diretorio(
            parent, "Selecionar Pasta Temporária de Downloads", entry_temp_downloads
        )
    )
    linha_temp.addWidget(btn_procurar_temp)
    av_box.addLayout(linha_temp)

    linha_acoes = QHBoxLayout()
    btn_deduplicar_hardlinks = QPushButton(
        "Deduplicar Arquivos em Disco", secao_avancada.conteudo
    )
    btn_deduplicar_hardlinks.setToolTip(
        "Cria hardlinks NTFS entre arquivos idênticos na Biblioteca e downloads sem duplicar espaço."
    )
    linha_acoes.addWidget(btn_deduplicar_hardlinks)
    if not tem_legado:
        linha_acoes.addWidget(btn_mover_temp_legado)
    linha_acoes.addStretch(1)
    av_box.addLayout(linha_acoes)

    chk_dev_mode = QCheckBox(
        "Modo Desenvolvedor (logs técnicos, IDs e diagnóstico)", secao_avancada.conteudo
    )
    chk_dev_mode.setChecked(bool(config_atual.dev_mode))
    av_box.addWidget(chk_dev_mode)

    chk_verificar_atualizacoes = QCheckBox(
        "Verificar atualizações automaticamente ao iniciar", secao_avancada.conteudo
    )
    chk_verificar_atualizacoes.setChecked(
        bool(getattr(config_atual, "verificar_atualizacoes_auto", True))
    )
    av_box.addWidget(chk_verificar_atualizacoes)

    box.addWidget(secao_avancada)

    lbl_status_biblioteca = QLabel("", card)
    lbl_status_biblioteca.setProperty("role", "secundario")
    lbl_status_biblioteca.setWordWrap(True)
    lbl_status_biblioteca.setVisible(False)
    box.addWidget(lbl_status_biblioteca)

    def _otimizar() -> None:
        if config_ctrl is None:
            return
        btn_deduplicar_hardlinks.setEnabled(False)
        lbl_status_biblioteca.setText("Verificando arquivos duplicados em disco...")
        lbl_status_biblioteca.setVisible(True)

        def _fim(res: LibraryOptimizationResultDTO) -> None:
            if not (widget_qt_valido(card) and widget_qt_valido(btn_deduplicar_hardlinks)):
                return
            btn_deduplicar_hardlinks.setEnabled(True)
            lbl_status_biblioteca.setText(res.mensagem)
            lbl_status_biblioteca.setVisible(True)

        config_ctrl.otimizar_hardlinks_biblioteca(_fim)

    def _migrar_legado() -> None:
        if config_ctrl is None:
            return
        btn_mover_temp_legado.setEnabled(False)
        lbl_status_biblioteca.setText("Migrando pasta temporária antiga...")
        lbl_status_biblioteca.setVisible(True)

        def _fim(res: LibraryMigrationResultDTO) -> None:
            if not (widget_qt_valido(card) and widget_qt_valido(btn_mover_temp_legado)):
                return
            btn_mover_temp_legado.setEnabled(True)
            lbl_status_biblioteca.setText(res.message)
            lbl_status_biblioteca.setVisible(True)

        config_ctrl.migrar_temp_downloads_legado(_fim)

    btn_deduplicar_hardlinks.clicked.connect(_otimizar)
    btn_mover_temp_legado.clicked.connect(_migrar_legado)
    layout_destino.addWidget(card)

    return {
        "entry_library": entry_library,
        "entry_temp_downloads": entry_temp_downloads,
        "chk_auto_delete": chk_auto_delete,
        "chk_traduzir_sinopses": chk_traduzir_sinopses,
        "chk_dev_mode": chk_dev_mode,
        "chk_verificar_atualizacoes": chk_verificar_atualizacoes,
        "secao_avancada": secao_avancada,
        "btn_deduplicar_hardlinks": btn_deduplicar_hardlinks,
        "btn_mover_temp_legado": btn_mover_temp_legado,
        "lbl_status_biblioteca": lbl_status_biblioteca,
    }


def _selecionar_diretorio(parent: QWidget, titulo: str, entry: QLineEdit) -> None:
    pasta = QFileDialog.getExistingDirectory(parent, titulo, entry.text().strip() or "")
    if pasta:
        entry.setText(pasta)
