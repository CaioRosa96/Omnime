"""Modal PySide6 de Ferramentas Dev: diagnostico sem segredos e limpeza segura de cache."""
from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from ...presentation.contracts import (
    CacheCleanupResultDTO,
    DiagnosticoControllerPort,
    DiagnosticoSistemaDTO,
    resolver_subcontrolador_isp,
)
from ...presentation.diagnostic_formatter import formatar_relatorio_diagnostico
from .seguranca_qt import widget_qt_valido
from .tema_qss import aplicar_propriedade


class ModalFerramentasDevQt(QDialog):
    """Exibe diagnostico do sistema, atalhos de disco e limpeza de cache confirmada inline."""

    def __init__(
        self,
        parent=None,
        controller: DiagnosticoControllerPort | None = None,
        on_clear_visual_cache: Callable[[], None] | None = None,
        get_visual_cache_stats: Callable[[], dict[str, int]] | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Ferramentas de Desenvolvedor")
        self.setModal(True)
        self.resize(700, 560)
        self.setMinimumSize(560, 420)
        self._controller: DiagnosticoControllerPort | None = resolver_subcontrolador_isp(
            controller, "diagnostico", DiagnosticoControllerPort
        )
        self._on_clear_visual_cache = on_clear_visual_cache
        self._get_visual_cache_stats = get_visual_cache_stats
        self._confirmando_limpeza = False
        self._construir_widgets()
        self.atualizar_diagnostico()

    def _construir_widgets(self) -> None:
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(14, 14, 14, 14)
        raiz.setSpacing(10)

        topo = QHBoxLayout()
        lbl = QLabel("Diagnostico do Ambiente (sem credenciais)", self)
        lbl.setProperty("typo", "titulo_bloco")
        topo.addWidget(lbl, 1)

        self.btn_atualizar = QPushButton("Atualizar Diagnostico", self)
        self.btn_atualizar.setProperty("variant", "primario")
        self.btn_atualizar.clicked.connect(self.atualizar_diagnostico)
        topo.addWidget(self.btn_atualizar)
        raiz.addLayout(topo)

        self.txt_diagnostico = QPlainTextEdit(self)
        self.txt_diagnostico.setReadOnly(True)
        raiz.addWidget(self.txt_diagnostico, 1)

        atalhos = QHBoxLayout()
        self.btn_pasta_banco = QPushButton("Abrir Pasta do Banco", self)
        self.btn_pasta_banco.clicked.connect(
            lambda: self._controller.abrir_pasta_banco() if self._controller is not None else None
        )
        atalhos.addWidget(self.btn_pasta_banco)

        self.btn_pasta_cache = QPushButton("Abrir Pasta de Cache", self)
        self.btn_pasta_cache.clicked.connect(
            lambda: self._controller.abrir_pasta_cache() if self._controller is not None else None
        )
        atalhos.addWidget(self.btn_pasta_cache)

        self.btn_limpar_cache = QPushButton("Limpar Cache Temporada e Capas", self)
        self.btn_limpar_cache.setProperty("variant", "ambar")
        self.btn_limpar_cache.clicked.connect(self._ao_clicar_limpar_cache)
        atalhos.addWidget(self.btn_limpar_cache)

        self.btn_cancelar_limpeza = QPushButton("Cancelar", self)
        self.btn_cancelar_limpeza.setProperty("variant", "secundario")
        self.btn_cancelar_limpeza.setVisible(False)
        self.btn_cancelar_limpeza.clicked.connect(self._cancelar_confirmacao_limpeza)
        atalhos.addWidget(self.btn_cancelar_limpeza)
        atalhos.addStretch(1)
        raiz.addLayout(atalhos)

        rodape = QHBoxLayout()
        self.lbl_feedback = QLabel("", self)
        self.lbl_feedback.setProperty("role", "secundario")
        self.lbl_feedback.setWordWrap(True)
        rodape.addWidget(self.lbl_feedback, 1)

        self.btn_fechar = QPushButton("Fechar", self)
        self.btn_fechar.setProperty("variant", "secundario")
        self.btn_fechar.clicked.connect(self.close)
        rodape.addWidget(self.btn_fechar)
        raiz.addLayout(rodape)

    def atualizar_diagnostico(self) -> None:
        """Coleta diagnostico do sistema via controller e atualiza o painel texto."""
        if self._controller is None:
            self.txt_diagnostico.setPlainText("Controlador indisponivel.")
            return
        self.btn_atualizar.setEnabled(False)
        self.lbl_feedback.setText("Coletando diagnostico do sistema...")
        self._controller.obter_diagnostico_sistema(self._ao_receber_diagnostico)

    def _ao_receber_diagnostico(self, dto: DiagnosticoSistemaDTO) -> None:
        if not (widget_qt_valido(self) and widget_qt_valido(self.txt_diagnostico)):
            return
        self.btn_atualizar.setEnabled(True)
        stats = self._get_visual_cache_stats() if self._get_visual_cache_stats is not None else None
        self.txt_diagnostico.setPlainText(formatar_relatorio_diagnostico(dto, stats_cache=stats))
        self.lbl_feedback.setText("Diagnostico atualizado.")

    def _ao_clicar_limpar_cache(self) -> None:
        if not self._confirmando_limpeza:
            self._confirmando_limpeza = True
            self.btn_limpar_cache.setText("Confirmar Limpeza de Cache")
            aplicar_propriedade(self.btn_limpar_cache, "variant", "perigo")
            self.btn_cancelar_limpeza.setVisible(True)
            self.lbl_feedback.setText(
                "Clique novamente para confirmar remocao das capas e cache da temporada."
            )
            return

        self._cancelar_confirmacao_limpeza()
        if self._on_clear_visual_cache is not None:
            self._on_clear_visual_cache()
        if self._controller is None:
            return
        self.btn_limpar_cache.setEnabled(False)
        self.lbl_feedback.setText("Limpando cache de temporada e capas...")
        self._controller.limpar_cache_temporada_e_capas(self._ao_concluir_limpeza)

    def _cancelar_confirmacao_limpeza(self) -> None:
        self._confirmando_limpeza = False
        self.btn_limpar_cache.setText("Limpar Cache Temporada e Capas")
        aplicar_propriedade(self.btn_limpar_cache, "variant", "ambar")
        self.btn_cancelar_limpeza.setVisible(False)

    def _ao_concluir_limpeza(self, res: CacheCleanupResultDTO) -> None:
        if not (widget_qt_valido(self) and widget_qt_valido(self.lbl_feedback)):
            return
        self.btn_limpar_cache.setEnabled(True)
        self.lbl_feedback.setText(
            f"Cache limpo: {res.capas_removidas} capa(s), "
            f"temporada={res.cache_temporada_removido}, "
            f"sinopses={res.sinopses_removidas}."
        )
        self.atualizar_diagnostico()
