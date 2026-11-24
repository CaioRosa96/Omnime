"""Exportacoes publicas do backend visual CustomTkinter (omnime.ui.ctk)."""
from __future__ import annotations

from ..carregador_capas import CarregadorCapas, encerrar_carregador_capas, obter_carregador_capas
from ..formatadores_episodio import (
    formatar_numero_episodio,
    formatar_tempo_ms,
    obter_rotulo_botao_reproducao,
)
from .app import InterfaceGrafica
from .bloco_anime_watchlist import BlocoAnimeWatchlist
from .card_anime import CardAnimeTemporada
from .card_episodio import CardEpisodio
from .fabrica_componentes import (
    criar_botao,
    criar_campo_caminho,
    criar_campo_texto,
    criar_combobox,
    criar_dropdown,
    criar_frame_card,
    criar_label_secao,
    criar_switch,
)
from .footer import FooterView
from .grade_semanal import PainelGradeSemanalView
from .header import HeaderView
from .modal_aviso_migracao import ModalAvisoMigracao
from .modal_config import ModalConfiguracoes
from .modal_confirmacao_conclusao import ModalConfirmacaoConclusao
from .modal_ferramentas_dev import ModalFerramentasDev
from .modal_perfil_anime import ModalPerfilAnime
from .modal_temas import ModalTemas
from .sidebar import SidebarView
from .sincronizador_thread import SincronizadorUIThread
from .tema import (
    CORES,
    TEMAS,
    definir_tema,
    inicializar_tema,
    obter_cores_badge,
    obter_tema_ativo,
)
from .watchlist import PainelWatchlistView

__all__ = [
    "BlocoAnimeWatchlist",
    "CORES",
    "CardAnimeTemporada",
    "CardEpisodio",
    "CarregadorCapas",
    "FooterView",
    "HeaderView",
    "InterfaceGrafica",
    "ModalAvisoMigracao",
    "ModalConfiguracoes",
    "ModalConfirmacaoConclusao",
    "ModalFerramentasDev",
    "ModalPerfilAnime",
    "ModalTemas",
    "PainelGradeSemanalView",
    "PainelWatchlistView",
    "SidebarView",
    "SincronizadorUIThread",
    "TEMAS",
    "criar_botao",
    "criar_campo_caminho",
    "criar_campo_texto",
    "criar_combobox",
    "criar_dropdown",
    "criar_frame_card",
    "criar_label_secao",
    "criar_switch",
    "definir_tema",
    "encerrar_carregador_capas",
    "formatar_numero_episodio",
    "formatar_tempo_ms",
    "inicializar_tema",
    "obter_carregador_capas",
    "obter_cores_badge",
    "obter_rotulo_botao_reproducao",
    "obter_tema_ativo",
]
