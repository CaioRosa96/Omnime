"""Painel PySide6 da Watchlist com filtro, ordenacao, recolhimento e 3 abas."""
from __future__ import annotations

from typing import Callable, Mapping, Optional

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ...contratos_ui import (
    BatchReconciliationResultDTO,
    EpisodeViewDTO,
    ReleaseCandidateDTO,
    TrackedAnimeDTO,
    WatchedCleanupResultDTO,
)
from ...presentation.theme_tokens import TEMAS
from ...presentation.watchlist_state import (
    TITULOS_MODO_WATCHLIST,
    atualizar_episodio_em_animes,
    episodio_mudou_criterio_filtro,
    montar_plano_watchlist,
    obter_estado_vazio_watchlist,
    selecionar_episodios_exibicao_watchlist,
)
from ...presentation.watchlist_summary import OPCOES_ORDENACAO_WATCHLIST
from .bloco_anime_watchlist import BlocoAnimeWatchlistQt
from .card_episodio import CardEpisodioQt
from .container_modo_watchlist_qt import ContainerModoWatchlistQt

_MODOS_WATCHLIST = ("todos", "em_andamento", "downloads")
_DEBOUNCE_FILTRO_WL_MS = 200


class PainelWatchlistQt(QWidget):
    """Gerencia os modos Watchlist, Em Andamento e Downloads com containers independentes."""

    def __init__(
        self,
        parent=None,
        on_edit_profile: Optional[Callable[[TrackedAnimeDTO], None]] = None,
        on_remove_anime: Optional[Callable[[TrackedAnimeDTO], None]] = None,
        on_play: Optional[Callable[[str, bool], None]] = None,
        on_toggle_watched: Optional[Callable[[str, bool], None]] = None,
        on_open_conclusion_modal: Optional[Callable[[EpisodeViewDTO], None]] = None,
        on_force_translate: Optional[Callable[[str], None]] = None,
        on_trigger_search: Optional[Callable[[str, bool], None]] = None,
        on_reset_error: Optional[Callable[[str], None]] = None,
        on_open_folder: Optional[Callable[[str], None]] = None,
        on_search_pt: Optional[
            Callable[[str, Callable[[Optional[ReleaseCandidateDTO], Optional[str]], None]], None]
        ] = None,
        on_confirm_pt: Optional[Callable[[str, ReleaseCandidateDTO], None]] = None,
        on_cancel_pt: Optional[Callable[[str], None]] = None,
        on_reconcile_batch: Optional[
            Callable[[int, Callable[[BatchReconciliationResultDTO], None]], None]
        ] = None,
        on_change_collapsed_ids: Optional[Callable[[set[int]], None]] = None,
        on_open_anime_folder: Optional[Callable[[int], None]] = None,
        on_clean_watched: Optional[
            Callable[[int, Callable[[WatchedCleanupResultDTO], None]], None]
        ] = None,
        on_open_grade: Optional[Callable[[], None]] = None,
    ) -> None:
        super().__init__(parent)
        self._on_edit_profile = on_edit_profile
        self._on_remove_anime = on_remove_anime
        self._on_play = on_play
        self._on_toggle_watched = on_toggle_watched
        self._on_open_conclusion_modal = on_open_conclusion_modal
        self._on_force_translate = on_force_translate
        self._on_trigger_search = on_trigger_search
        self._on_reset_error = on_reset_error
        self._on_open_folder = on_open_folder
        self._on_search_pt = on_search_pt
        self._on_confirm_pt = on_confirm_pt
        self._on_cancel_pt = on_cancel_pt
        self._on_reconcile_batch = on_reconcile_batch
        self._on_change_collapsed_ids = on_change_collapsed_ids
        self._on_open_anime_folder = on_open_anime_folder
        self._on_clean_watched = on_clean_watched
        self._on_open_grade = on_open_grade

        self._modo_filtro = "todos"
        self._termo_busca = ""
        self._ordenacao = "padrao"
        self._modo_dev = False
        self._animes: list[TrackedAnimeDTO] = []
        self._expandidos_anilist_ids: set[int] = set()
        self._recolhidos_anilist_ids: set[int] = set()
        self._paleta_atual: Mapping[str, str | int] = TEMAS["escuro"]
        self._containers: dict[str, ContainerModoWatchlistQt] = {}
        self._chave_por_modo: dict[str, Optional[tuple[object, ...]]] = {m: None for m in _MODOS_WATCHLIST}

        self._timer_filtro = QTimer(self)
        self._timer_filtro.setSingleShot(True)
        self._timer_filtro.timeout.connect(self._aplicar_filtro_debounced)
        self._construir_widgets()

    @property
    def _blocos_anime(self) -> list[BlocoAnimeWatchlistQt]:
        return self._containers[self._modo_filtro].blocos_visiveis

    @property
    def _cards_episodios(self) -> dict[str, CardEpisodioQt]:
        return self._containers[self._modo_filtro].cards_visiveis

    def _construir_widgets(self) -> None:
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(14, 12, 10, 8)
        raiz.setSpacing(8)

        topo = QHBoxLayout()
        topo.setSpacing(8)

        self.lbl_titulo = QLabel(TITULOS_MODO_WATCHLIST["todos"], self)
        self.lbl_titulo.setProperty("typo", "titulo_painel")
        topo.addWidget(self.lbl_titulo)

        topo.addStretch(1)

        self.entry_filtro = QLineEdit(self)
        self.entry_filtro.setPlaceholderText("Filtrar na Watchlist...")
        self.entry_filtro.setClearButtonEnabled(True)
        self.entry_filtro.setFixedWidth(210)
        self.entry_filtro.textChanged.connect(self._ao_digitar_filtro)
        topo.addWidget(self.entry_filtro)

        self.combo_ordenacao = QComboBox(self)
        for chave, rotulo in OPCOES_ORDENACAO_WATCHLIST:
            self.combo_ordenacao.addItem(rotulo, userData=chave)
        self.combo_ordenacao.setFixedWidth(128)
        self.combo_ordenacao.currentIndexChanged.connect(self._ao_mudar_ordenacao)
        topo.addWidget(self.combo_ordenacao)

        self.btn_recolher_todos = QPushButton("Recolher todos", self)
        self.btn_recolher_todos.setProperty("variant", "secundario")
        self.btn_recolher_todos.clicked.connect(self.alternar_recolher_todos)
        topo.addWidget(self.btn_recolher_todos)

        raiz.addLayout(topo)

        self._stack = QStackedWidget(self)
        for modo in _MODOS_WATCHLIST:
            cont = ContainerModoWatchlistQt(self._stack, on_open_grade=self._on_open_grade)
            self._stack.addWidget(cont.scroll)
            self._containers[modo] = cont

        raiz.addWidget(self._stack, 1)

    def _criar_bloco(self, parent_widget: QWidget, anime: TrackedAnimeDTO) -> BlocoAnimeWatchlistQt:
        bloco = BlocoAnimeWatchlistQt(
            parent_widget,
            anime=anime,
            on_edit_profile=lambda a: self._on_edit_profile(a) if self._on_edit_profile else None,
            on_remove_anime=lambda a: self._on_remove_anime(a) if self._on_remove_anime else None,
            on_toggle_expand=self._alternar_expansao_anime,
            on_reconcile_batch=lambda aid, cb: (
                self._on_reconcile_batch(aid, cb) if self._on_reconcile_batch else None
            ),
            on_toggle_collapse=self._alternar_recolhimento_anime,
            on_play_quick=lambda eid, fb: self._on_play(eid, fb) if self._on_play else None,
            on_open_anime_folder=lambda aid: (
                self._on_open_anime_folder(aid) if self._on_open_anime_folder else None
            ),
            on_clean_watched=lambda aid, cb: (
                self._on_clean_watched(aid, cb) if self._on_clean_watched else None
            ),
        )
        bloco.definir_modo_desenvolvedor(self._modo_dev)
        return bloco

    def _criar_card(self, parent_widget: QWidget, ep: EpisodeViewDTO) -> CardEpisodioQt:
        return CardEpisodioQt(
            parent_widget,
            dto=ep,
            on_play=lambda eid, fb: self._on_play(eid, fb) if self._on_play else None,
            on_toggle_watched=lambda eid, w: (
                self._on_toggle_watched(eid, w) if self._on_toggle_watched else None
            ),
            on_open_conclusion_modal=lambda e: (
                self._on_open_conclusion_modal(e) if self._on_open_conclusion_modal else None
            ),
            on_force_translate=lambda eid: (
                self._on_force_translate(eid) if self._on_force_translate else None
            ),
            on_trigger_search=lambda eid, ff: (
                self._on_trigger_search(eid, ff) if self._on_trigger_search else None
            ),
            on_reset_error=lambda eid: self._on_reset_error(eid) if self._on_reset_error else None,
            on_open_folder=lambda eid: self._on_open_folder(eid) if self._on_open_folder else None,
            on_search_pt=lambda eid, cb: self._on_search_pt(eid, cb) if self._on_search_pt else None,
            on_confirm_pt=lambda eid, c: (
                self._on_confirm_pt(eid, c) if self._on_confirm_pt else None
            ),
            on_cancel_pt=lambda eid: self._on_cancel_pt(eid) if self._on_cancel_pt else None,
            modo_desenvolvedor=self._modo_dev,
        )

    def _ao_digitar_filtro(self, _texto: str) -> None:
        self._timer_filtro.start(_DEBOUNCE_FILTRO_WL_MS)

    def _aplicar_filtro_debounced(self) -> None:
        self.filtrar_por_texto(self.entry_filtro.text())

    def _ao_mudar_ordenacao(self, idx: int) -> None:
        chave = self.combo_ordenacao.itemData(idx)
        novo = str(chave or "padrao")
        if novo == self._ordenacao:
            return
        self._ordenacao = novo
        for m in _MODOS_WATCHLIST:
            self._chave_por_modo[m] = None
        self.renderizar_watchlist(self._animes)

    def focar_filtro(self) -> None:
        """Move foco e seleciona o texto do filtro da Watchlist."""
        self.entry_filtro.setFocus()
        self.entry_filtro.selectAll()

    def limpar_filtro(self) -> None:
        """Limpa a caixa de pesquisa da Watchlist e libera foco."""
        self._timer_filtro.stop()
        if self.entry_filtro.text():
            self.entry_filtro.clear()
        self.entry_filtro.clearFocus()
        self.filtrar_por_texto("")

    def definir_animes_recolhidos(self, ids: set[int]) -> None:
        """Sincroniza os IDs recolhidos carregados das preferencias locais."""
        novos = {int(i) for i in ids}
        if novos == self._recolhidos_anilist_ids:
            return
        self._recolhidos_anilist_ids = novos
        for m in _MODOS_WATCHLIST:
            self._chave_por_modo[m] = None
        self._atualizar_rotulo_recolher_todos()
        if self._animes:
            self.renderizar_watchlist(self._animes)

    def definir_modo_filtro(self, modo: str, reconstruir: bool = True) -> None:
        """Alterna o filtro ativo entre 'todos', 'em_andamento' e 'downloads'."""
        if modo not in _MODOS_WATCHLIST:
            return
        self._modo_filtro = modo
        self.lbl_titulo.setText(TITULOS_MODO_WATCHLIST.get(modo, "Minha Watchlist"))
        self._stack.setCurrentWidget(self._containers[modo].scroll)
        if reconstruir:
            self.renderizar_watchlist(self._animes)

    def definir_dados_sem_renderizar(self, animes: list[TrackedAnimeDTO]) -> None:
        """Atualiza snapshot em memoria preservando o cache de render quando nao houve mudanca."""
        novos = list(animes)
        if novos == self._animes:
            return
        self._animes = novos
        for modo in _MODOS_WATCHLIST:
            self._chave_por_modo[modo] = None

    def _montar_chave_render(self, animes: list[TrackedAnimeDTO], modo: str) -> tuple[object, ...]:
        return (
            modo,
            self._termo_busca,
            self._ordenacao,
            self._modo_dev,
            tuple(sorted(self._expandidos_anilist_ids)),
            tuple(sorted(self._recolhidos_anilist_ids)),
            tuple(animes),
        )

    def filtrar_por_texto(self, termo: str) -> None:
        """Atualiza filtro textual na Watchlist e recompoe a aba ativa."""
        limpo = termo.strip()
        if limpo == self._termo_busca:
            return
        self._termo_busca = limpo
        for m in _MODOS_WATCHLIST:
            self._chave_por_modo[m] = None
        self.renderizar_watchlist(self._animes)

    def _atualizar_rotulo_recolher_todos(self) -> None:
        blocos = self._containers[self._modo_filtro].blocos_visiveis
        if blocos and all(b.recolhido for b in blocos):
            self.btn_recolher_todos.setText("Expandir todos")
        else:
            self.btn_recolher_todos.setText("Recolher todos")

    def renderizar_watchlist(self, animes: list[TrackedAnimeDTO]) -> None:
        """Renderiza os blocos e cards da visao ativa com reuso in-place por ID."""
        novos = list(animes)
        if novos != self._animes:
            self._animes = novos
            for m in _MODOS_WATCHLIST:
                if m != self._modo_filtro:
                    self._chave_por_modo[m] = None

        modo = self._modo_filtro
        chave = self._montar_chave_render(self._animes, modo)
        if chave == self._chave_por_modo.get(modo):
            return

        planos, _contagem = montar_plano_watchlist(
            self._animes,
            modo,
            self._termo_busca,
            self._expandidos_anilist_ids,
            animes_recolhidos=self._recolhidos_anilist_ids,
            ordenacao=self._ordenacao,
        )
        ids_obras_ativas = {a.anilist_id for a in self._animes}
        ids_episodios_ativos = {ep.episode_id for a in self._animes for ep in a.episodes}
        estado_vazio = obter_estado_vazio_watchlist(
            modo, bool(self._termo_busca.strip()), len(self._animes)
        )

        self._containers[modo].renderizar(
            planos=planos,
            ids_obras_ativas=ids_obras_ativas,
            ids_episodios_ativos=ids_episodios_ativos,
            modo_dev=self._modo_dev,
            paleta=self._paleta_atual,
            criar_bloco=self._criar_bloco,
            criar_card=self._criar_card,
            estado_vazio=estado_vazio,
        )
        tem_blocos = bool(planos)
        self.combo_ordenacao.setEnabled(tem_blocos)
        self.btn_recolher_todos.setEnabled(tem_blocos)
        self.entry_filtro.setEnabled(bool(self._animes) or bool(self._termo_busca.strip()))
        self._chave_por_modo[modo] = chave
        self._atualizar_rotulo_recolher_todos()

    def _notificar_recolhidos_alterados(self) -> None:
        if self._on_change_collapsed_ids is not None:
            self._on_change_collapsed_ids(set(self._recolhidos_anilist_ids))

    def _alternar_recolhimento_anime(self, anilist_id: int) -> None:
        if anilist_id in self._recolhidos_anilist_ids:
            self._recolhidos_anilist_ids.remove(anilist_id)
        else:
            self._recolhidos_anilist_ids.add(anilist_id)
        for m in _MODOS_WATCHLIST:
            self._chave_por_modo[m] = None
        self._notificar_recolhidos_alterados()
        self.renderizar_watchlist(self._animes)

    def alternar_recolher_todos(self) -> None:
        """Recolhe todos os blocos visiveis ou expande todos caso ja estejam recolhidos."""
        blocos = self._containers[self._modo_filtro].blocos_visiveis
        ids_visiveis = {b.anime.anilist_id for b in blocos if b.anime is not None}
        if not ids_visiveis:
            return
        if ids_visiveis.issubset(self._recolhidos_anilist_ids):
            self._recolhidos_anilist_ids -= ids_visiveis
        else:
            self._recolhidos_anilist_ids |= ids_visiveis
        for m in _MODOS_WATCHLIST:
            self._chave_por_modo[m] = None
        self._notificar_recolhidos_alterados()
        self.renderizar_watchlist(self._animes)

    def _alternar_expansao_anime(self, anilist_id: int) -> None:
        if anilist_id in self._expandidos_anilist_ids:
            self._expandidos_anilist_ids.remove(anilist_id)
        else:
            self._expandidos_anilist_ids.add(anilist_id)
        self._chave_por_modo[self._modo_filtro] = None
        self.renderizar_watchlist(self._animes)

    def atualizar_episodio_card(self, episode: EpisodeViewDTO) -> None:
        """Atualiza card individual e cabecalho/resumo do bloco pai in-place."""
        anterior = atualizar_episodio_em_animes(self._animes, episode)
        for m in _MODOS_WATCHLIST:
            if m != self._modo_filtro:
                self._chave_por_modo[m] = None

        if self._modo_filtro != "todos" and episodio_mudou_criterio_filtro(anterior, episode):
            self._chave_por_modo[self._modo_filtro] = None
            self.renderizar_watchlist(self._animes)
            return

        cont = self._containers[self._modo_filtro]
        card = cont.obter_card(episode.episode_id)
        if card is not None:
            card.atualizar_dados(episode, cores=self._paleta_atual)

        anime_atualizado = next(
            (a for a in self._animes if a.anilist_id == episode.anilist_id), None
        )
        bloco = cont.obter_bloco(episode.anilist_id)
        if anime_atualizado is not None and bloco is not None:
            _eps, total_filtrados, mostrar_exp, expandido, recolhido = (
                selecionar_episodios_exibicao_watchlist(
                    anime_atualizado,
                    self._modo_filtro,
                    self._termo_busca,
                    self._expandidos_anilist_ids,
                    animes_recolhidos=self._recolhidos_anilist_ids,
                )
            )
            bloco.atualizar_cabecalho(
                anime_atualizado,
                total_filtrados,
                mostrar_exp,
                expandido,
                recolhido=recolhido,
            )

        bloco_recolhido_vivo = bloco is not None and bloco in cont.blocos_visiveis and bloco.recolhido
        if card is not None or bloco_recolhido_vivo:
            self._chave_por_modo[self._modo_filtro] = self._montar_chave_render(
                self._animes, self._modo_filtro
            )
        else:
            self._chave_por_modo[self._modo_filtro] = None

    def definir_modo_desenvolvedor(self, ativo: bool) -> None:
        """Propaga Modo Desenvolvedor para todos os blocos renderizados."""
        novo = bool(ativo)
        if novo == self._modo_dev:
            return
        self._modo_dev = novo
        for m in _MODOS_WATCHLIST:
            self._chave_por_modo[m] = None
            self._containers[m].definir_modo_desenvolvedor(self._modo_dev)

    def aplicar_tema(self, cores: Mapping[str, str | int]) -> None:
        """Propaga a paleta ativa para os blocos e cards de todas as visoes."""
        self._paleta_atual = cores
        for m in _MODOS_WATCHLIST:
            self._containers[m].aplicar_tema(cores)
