"""Modal PySide6 para edicao de perfil de busca e preferencias de um anime."""
from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

from ...presentation.contracts import SearchProfileDTO
from ...presentation.profile_options import (
    CODECS_PERFIL,
    IDIOMAS_LEGENDA,
    OPCOES_EPISODIO_INICIAL,
    POLITICAS_RECAP,
    RESOLUCOES_PERFIL,
    construir_perfil_edicao,
    resolver_preferir_batch_dto,
)
from .secao_expansivel_qt import SecaoExpansivelQt


class ModalPerfilAnimeQt(QDialog):
    """Edita filtros de release, idioma, aliases, Whisper e prioridade de Batch."""

    def __init__(
        self,
        parent=None,
        anilist_id: int = 0,
        title: str = "",
        profile: SearchProfileDTO | None = None,
        on_save: Callable[[int, SearchProfileDTO], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Perfil de Busca - {title}" if title else "Perfil de Busca")
        self.setModal(True)
        self.setMinimumWidth(460)
        self._anilist_id = anilist_id
        self._title = title
        self._profile = profile or SearchProfileDTO()
        self._on_save = on_save
        self._construir_widgets()
        self._preencher_campos()

    def _construir_widgets(self) -> None:
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(16, 16, 16, 16)
        raiz.setSpacing(10)

        self.lbl_titulo = QLabel(self._title or "Editar Perfil", self)
        self.lbl_titulo.setWordWrap(True)
        self.lbl_titulo.setProperty("typo", "titulo_modal")
        raiz.addWidget(self.lbl_titulo)

        form_basico = QFormLayout()
        form_basico.setSpacing(8)

        self.combo_res = QComboBox(self)
        self.combo_res.addItems(RESOLUCOES_PERFIL)
        form_basico.addRow("Resolução:", self.combo_res)

        self.combo_lang = QComboBox(self)
        self.combo_lang.addItems(IDIOMAS_LEGENDA)
        form_basico.addRow("Idioma da Legenda:", self.combo_lang)

        self.combo_start_ep = QComboBox(self)
        self.combo_start_ep.setEditable(True)
        self.combo_start_ep.addItems(OPCOES_EPISODIO_INICIAL)
        form_basico.addRow("Episódio Inicial:", self.combo_start_ep)
        raiz.addLayout(form_basico)

        self.secao_avancada = SecaoExpansivelQt(
            self,
            titulo_fechado="Filtros avançados de busca ▸",
            titulo_aberto="Filtros avançados de busca ▾",
            expandida=False,
        )
        av_box = self.secao_avancada.layout_conteudo
        form_av = QFormLayout()
        form_av.setSpacing(8)

        self.entry_grupos = QLineEdit(self.secao_avancada.conteudo)
        self.entry_grupos.setPlaceholderText("Ex: SubsPlease, Erai-raws")
        form_av.addRow("Grupos Preferidos:", self.entry_grupos)

        self.combo_codec = QComboBox(self.secao_avancada.conteudo)
        self.combo_codec.addItems(CODECS_PERFIL)
        form_av.addRow("Codec:", self.combo_codec)

        self.combo_recap = QComboBox(self.secao_avancada.conteudo)
        self.combo_recap.addItems(POLITICAS_RECAP)
        form_av.addRow("Episódios especiais / Recap:", self.combo_recap)

        self.entry_aliases = QLineEdit(self.secao_avancada.conteudo)
        self.entry_aliases.setPlaceholderText("Ex: Nome Alternativo 1, Nome Alternativo 2")
        form_av.addRow("Nomes Alternativos:", self.entry_aliases)
        av_box.addLayout(form_av)

        self.chk_whisper = QCheckBox(
            "Transcrever áudio automaticamente se não houver legenda", self.secao_avancada.conteudo
        )
        av_box.addWidget(self.chk_whisper)

        self.chk_preferir_batch = QCheckBox(
            "Priorizar pacotes completos (temporada inteira)", self.secao_avancada.conteudo
        )
        av_box.addWidget(self.chk_preferir_batch)
        raiz.addWidget(self.secao_avancada)

        rodape = QHBoxLayout()
        rodape.addStretch(1)
        self.btn_cancelar = QPushButton("Cancelar", self)
        self.btn_cancelar.setProperty("variant", "secundario")
        self.btn_cancelar.clicked.connect(self.reject)
        rodape.addWidget(self.btn_cancelar)

        self.btn_salvar = QPushButton("Salvar Perfil", self)
        self.btn_salvar.setProperty("variant", "sucesso")
        self.btn_salvar.clicked.connect(self._salvar)
        rodape.addWidget(self.btn_salvar)
        raiz.addLayout(rodape)

    def _preencher_campos(self) -> None:
        p = self._profile
        self.entry_grupos.setText(", ".join(p.preferred_groups))
        self._definir_combo(self.combo_res, p.resolution)
        self._definir_combo(self.combo_codec, p.codec)
        self._definir_combo(self.combo_lang, p.target_subtitle_lang)
        self._definir_combo(self.combo_recap, p.recap_policy)
        self.combo_start_ep.setCurrentText(str(p.start_from_episode))
        self.entry_aliases.setText(", ".join(p.custom_aliases))
        self.chk_whisper.setChecked(bool(p.enable_whisper))
        self.chk_preferir_batch.setChecked(resolver_preferir_batch_dto(p))

    @staticmethod
    def _definir_combo(combo: QComboBox, valor: str) -> None:
        if combo.findText(valor) < 0 and valor:
            combo.addItem(valor)
        combo.setCurrentText(valor)

    def obter_perfil_construido(self) -> SearchProfileDTO:
        """Constroi SearchProfileDTO mantendo configuracoes de modo do perfil original."""
        return construir_perfil_edicao(
            self._profile,
            self.entry_grupos.text(),
            self.combo_res.currentText(),
            self.combo_codec.currentText(),
            self.combo_lang.currentText(),
            self.combo_recap.currentText(),
            self.chk_whisper.isChecked(),
            self.entry_aliases.text(),
            self.combo_start_ep.currentText(),
            preferir_batch=self.chk_preferir_batch.isChecked(),
        )

    def _salvar(self) -> None:
        perfil = self.obter_perfil_construido()
        if self._on_save is not None:
            self._on_save(self._anilist_id, perfil)
        self.accept()
