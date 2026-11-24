# Especificacao Tecnica: Interface Desktop MVC e Contrato de Apresentacao (`Omnime`)

Este documento define o contrato formal de comunicacao entre a camada de apresentacao (**View** em `CustomTkinter`, `omnime/interface.py` + `omnime/ui/*`) e a camada de controle/negocio (**Controller/Model**, `ControladorApp` + `OrquestradorOmnime`) do **Omnime**.

O objetivo deste contrato e permitir que o Front-end desktop seja desenvolvido e prototipado de forma independente (inclusive no Argon Web) com dados simulados, conectando-se depois ao Back-end real sem refatoracao.

---

## 1. Principio Arquitetural (Padrao `TradutorLegendas26`)

O **Omnime** e um aplicativo desktop standalone em Python 3.11+ construido sobre o mesmo padrao **MVC** e empacotamento do **TradutorLegendas26**:

```python
# Omnime.py (Ponto de Entrada)
from omnime.orquestrador import OrquestradorOmnime
from omnime.controlador import ControladorApp
from omnime.interface import InterfaceGrafica


def main() -> None:
    model = OrquestradorOmnime()
    view = InterfaceGrafica()
    ControladorApp(view, model)
    view.mainloop()


if __name__ == "__main__":
    main()
```

### Regras de Isolamento da Camada View
1. **Zero logica de negocio na View:** `InterfaceGrafica` e os modulos em `omnime/ui/` nunca importam `sqlite3`, `requests`, `httpx`, `qbittorrentapi`, `subprocess` ou adaptadores externos. Importam apenas `customtkinter`, `PIL` (`Image`, `CTkImage`), biblioteca padrao (`os`, `threading`, `tkinter`) e os DTOs em `omnime/contratos_ui.py`.
2. **Thread-Safety obrigatorio:** O `OrquestradorOmnime` e o `ControladorApp` executam buscas no AniList/Nyaa, monitoramento do qBittorrent e polling do MPC-HC em threads/tasks de background. Portanto, **todos os metodos publicos da `InterfaceGrafica` chamados pelo controlador DEVEM agendar alteracoes visuais via `self.after(0, ...)`**.
3. **Confirmacoes sincronas (se houver):** Acoes destrutivas (como remover anime com historico ou sobrescrever configuracao) usam `threading.Event()` com `self.after(0, ...)` para responder ao thread chamador sem travar o loop do Tkinter.
4. **Arquivos enxutos (`perfil_caio §1`):** Manter cada modulo visual abaixo de ~200 linhas. Caso um painel e seu card ultrapassem esse limite, extrair o card para um arquivo proprio (ex.: `card_anime.py`, `card_episodio.py`).
5. **Execucao sem tela preta para o usuario final:**
   - **Ambiente de desenvolvimento:** iniciado via `iniciar.bat` (`python Omnime.py`), mantendo o terminal aberto para inspecao imediata junto a gaveta retratil de logs no `FooterView`.
   - **Distribuicao final:** empacotado via `packaging/build.py` com `PyInstaller --windowed`, abrindo diretamente a janela desktop sem janela de console.
6. **Performance visual de capas:** A Grade Semanal divide os animes em abas por dia da semana (`Seg` a `Dom`) para renderizar poucos cards por vez (~6 a 12 por aba). Capas sao recebidas via caminho local em cache (`cover_local_path`) e convertidas para `ctk.CTkImage` sem chamadas HTTP na thread da UI.

---

## 2. Design System e Paleta Compartilhada (`omnime/ui/tema.py`)

A identidade visual espelha a paleta do `TradutorLegendas26` (base escura grafite/ardosia `#111218`), acrescida de tokens de cor para os estados dos episodios no fluxo do Omnime:

```python
# omnime/ui/tema.py
TEMAS = {
    "escuro": {
        "nome": "Escuro (Ardosia)",
        "ctk_mode": "Dark",
        "bg_janela": "#111218",
        "bg_sidebar": "#1a1b26",
        "bg_card": "#242636",
        "bg_card_hover": "#2e3146",
        "borda_card": "#383a52",
        "borda_largura": 1,
        "raio_card": 6,
        "fonte_ui": "Segoe UI",
        "destaque_azul": "#3b82f6",
        "destaque_azul_hover": "#2563eb",
        "destaque_verde": "#10b981",
        "destaque_verde_hover": "#059669",
        "destaque_vermelho": "#ef4444",
        "destaque_vermelho_hover": "#dc2626",
        "destaque_ambar": "#f59e0b",
        "destaque_roxo": "#8b5cf6",
        "btn_destaque_txt": "#ffffff",
        "texto_principal": "#f8fafc",
        "texto_secundario": "#94a3b8",
        "texto_escuro": "#64748b",
        "bg_console": "#0c0d12",
        "combo_bg": "#161722",
        "combo_btn": "#2a2c3d",
        "progressbar_bg": "#161722",
        # Badges de estado do episodio no Omnime
        "badge_aguardando_bg": "#1e293b",
        "badge_aguardando_txt": "#94a3b8",
        "badge_buscando_bg": "#312e81",
        "badge_buscando_txt": "#a5b4fc",
        "badge_baixando_bg": "#1e3a8a",
        "badge_baixando_txt": "#60a5fa",
        "badge_traduzindo_bg": "#4c1d95",
        "badge_traduzindo_txt": "#c4b5fd",
        "badge_pronto_bg": "#064e3b",
        "badge_pronto_txt": "#34d399",
        "badge_em_andamento_bg": "#78350f",
        "badge_em_andamento_txt": "#fbbf24",
        "badge_assistido_bg": "#14532d",
        "badge_assistido_txt": "#86efac",
        "badge_erro_bg": "#7f1d1d",
        "badge_erro_txt": "#fca5a5",
    },
    "claro": {
        "nome": "Claro (Clean)",
        "ctk_mode": "Light",
        "bg_janela": "#f1f5f9",
        "bg_sidebar": "#ffffff",
        "bg_card": "#f8fafc",
        "bg_card_hover": "#e2e8f0",
        "borda_card": "#cbd5e1",
        "borda_largura": 1,
        "raio_card": 6,
        "fonte_ui": "Segoe UI",
        "destaque_azul": "#2563eb",
        "destaque_azul_hover": "#1d4ed8",
        "destaque_verde": "#059669",
        "destaque_verde_hover": "#047857",
        "destaque_vermelho": "#dc2626",
        "destaque_vermelho_hover": "#b91c1c",
        "destaque_ambar": "#d97706",
        "destaque_roxo": "#7c3aed",
        "btn_destaque_txt": "#ffffff",
        "texto_principal": "#0f172a",
        "texto_secundario": "#475569",
        "texto_escuro": "#64748b",
        "bg_console": "#f8fafc",
        "combo_bg": "#ffffff",
        "combo_btn": "#e2e8f0",
        "progressbar_bg": "#cbd5e1",
        "badge_aguardando_bg": "#e2e8f0",
        "badge_aguardando_txt": "#475569",
        "badge_buscando_bg": "#e0e7ff",
        "badge_buscando_txt": "#3730a3",
        "badge_baixando_bg": "#dbeafe",
        "badge_baixando_txt": "#1e40af",
        "badge_traduzindo_bg": "#ede9fe",
        "badge_traduzindo_txt": "#5b21b6",
        "badge_pronto_bg": "#d1fae5",
        "badge_pronto_txt": "#065f46",
        "badge_em_andamento_bg": "#fef3c7",
        "badge_em_andamento_txt": "#92400e",
        "badge_assistido_bg": "#dcfce7",
        "badge_assistido_txt": "#166534",
        "badge_erro_bg": "#fee2e2",
        "badge_erro_txt": "#991b1b",
    },
}
```

---

## 3. Estrutura de Arquivos e Componentes Visuais (`omnime/ui/`)

```text
omnime/
├── contratos_ui.py              # DTOs imutaveis e Protocols View/Controller
├── interface.py                 # Classe InterfaceGrafica (orquestra frames e callbacks)
└── ui/
    ├── __init__.py
    ├── tema.py                  # Paleta TEMAS / CORES e helpers de tema
    ├── header.py                # HeaderView: marca OMNIME, seletor temporada, busca, botoes
    ├── sidebar.py               # SidebarView: navegacao, contadores e status de servicos
    ├── grade_semanal.py         # PainelGradeSemanalView + abas Seg..Dom
    ├── card_anime.py            # CardAnimeTemporada (capa 120x170, horario local, botao Acompanhar)
    ├── watchlist.py             # PainelWatchlistView (animes seguidos + filtro de status)
    ├── card_episodio.py         # CardEpisodio (badge estado, barra MPC-HC, Assistir/Continuar)
    ├── footer.py                # FooterView (status scheduler, progresso, gaveta retratil de logs)
    ├── modal_perfil_anime.py    # ModalPerfilAnime (grupo, resolucao, codec, idioma, recap, aliases)
    └── modal_config.py          # ModalConfiguracoes (Biblioteca, Tradutor26, MPC-HC, qBittorrent)
```

### Comportamento Esperado por Componente

1. **`HeaderView` (`header.py`):**
   - Lado esquerdo: titulo `OMNIME`, subtitulo `Gerenciador de Temporada`, badge de versao (`v1.0.0`).
   - Centro/Direita: seletor de temporada (`Spring 2026`, `Summer 2026`, etc.), campo `CTkEntry` de busca instantanea por titulo, botoes `Sincronizar`, `Tema` e `Config`.
2. **`SidebarView` (`sidebar.py`):**
   - Navegacao por abas principais (`Grade Semanal`, `Minha Watchlist`, `Prontos / Continuar`, `Downloads Ativos`).
   - Card compacto de **Status das Integracoes** com indicadores visuais (verde/vermelho/cinza):
     - `qBittorrent WebUI`
     - `TradutorLegendas26`
     - `Player MPC-HC`
     - `Scheduler` (Ativo / Pausado + botao Pausar/Retomar).
3. **`PainelGradeSemanalView` + `CardAnimeTemporada` (`grade_semanal.py` / `card_anime.py`):**
   - `CTkSegmentedButton` no topo com os 7 dias (`Seg`, `Ter`, `Qua`, `Qui`, `Sex`, `Sab`, `Dom`) + opcao `Todos`.
   - `CTkScrollableFrame` em grade (2 ou 3 colunas responsivas conforme largura).
   - Cada `CardAnimeTemporada` exibe:
     - Capa (`CTkImage`, `110x155`) ou placeholder estilizado enquanto a imagem e baixada em background.
     - Titulo canonico (truncado em 2 linhas), estudio e horario local (`Exibicao: Sab 13:30`).
     - Badge do proximo episodio (`Ep. 06 em 2d 04h` ou `Atrasado`).
     - Botao `Acompanhar` (abre `ModalPerfilAnime`) ou `Na Watchlist` / `Editar Perfil`.
4. **`PainelWatchlistView` + `CardEpisodio` (`watchlist.py` / `card_episodio.py`):**
   - Exibe os animes acompanhados com expansao dos episodios rastreados.
   - Cada `CardEpisodio` mostra:
     - Numero e titulo do episodio (ex.: `Ep. 05 - Titulo`), data/hora local de exibicao e badge colorido do status atual.
     - Quando baixando: barra de progresso de download (`download_progress`, ex.: `Baixando 64%`).
     - Quando pronto/em andamento/assistido:
       - Barra de progresso de reproducao do MPC-HC (`playback_position_ms / duration_ms`) + texto `Parou em 11:42 / 23:40 (49%)`.
       - Botao primario **`Assistir`** (se `playback_position_ms == 0`) ou **`Continuar (11:42)`** (se `0 < progresso < 85%`) ou **`Reassistir`** (se `is_watched == True`).
       - Botoes secundarios compactos: `Recomecar do 00:00` (quando houver progresso parcial), `Marcar Assistido` / `Desmarcar` e `Pasta`.
     - Quando em `Atrasado/Erro`: botao `Buscar Agora` e tooltip/subtitulo com o resumo do erro.
5. **`FooterView` (`footer.py`):**
   - Mesma estrutura sanfonada do `TradutorLegendas26`:
     - Linha superior com mensagem de status atual do scheduler e contador/porcentagem de atividade.
     - `CTkProgressBar` fina.
     - Botoes `Console de Logs` (abre/fecha a gaveta inferior `CTkTextbox` com fonte `Consolas 10`) e `Verificar Agora` (dispara ciclo imediato do scheduler).
6. **`ModalPerfilAnime` (`modal_perfil_anime.py`):**
   - Campos:
     - Grupos preferidos (ex.: `SubsPlease, Erai-raws, Judas`)
     - Resolucao alvo (`1080p`, `720p`, `2160p`)
     - Codec (`Qualquer`, `x264`, `x265`)
     - Idioma de legenda desejado (`pt-br`, `en`, `es`)
     - Politica de recaps `.5` (`ignorar`, `baixar_separado`)
     - Aliases customizados separados por virgula (para casos de *Anime Title Hell*)
     - Checkbox `Ativar Whisperfile se o video vier sem legenda`
7. **`ModalConfiguracoes` (`modal_config.py`):**
   - Pasta da Biblioteca Final de Animes (`library_dir`)
   - Caminho do executavel/script do `TradutorLegendas26` (`tradutor_exe_path`)
   - Caminho do executavel `mpc-hc64.exe` (`mpchc_exe_path`)
   - Configuracoes do `qBittorrent` (`qb_url`, `qb_username`, `qb_password` mascarada com `show="*"`)

---

## 4. Contrato Oficial de DTOs e Metodos (`omnime/contratos_ui.py`)

O codigo Python abaixo e a interface formal entre **Back-end** e **Front-end**. Qualquer componente gerado no Argon Web deve consumir exatamente estas estruturas de dados e metodos:

```python
# omnime/contratos_ui.py
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional, Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class SearchProfileDTO:
    preferred_groups: tuple[str, ...] = ("SubsPlease", "Erai-raws")
    resolution: str = "1080p"
    codec: str = "Qualquer"
    target_subtitle_lang: str = "pt-br"
    recap_policy: str = "ignorar"  # "ignorar" | "baixar_separado"
    enable_whisper: bool = False
    custom_aliases: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class AnimeSeasonCardDTO:
    anilist_id: int
    canonical_title: str
    subtitle_romaji: Optional[str]
    studio: Optional[str]
    weekday_index: int              # 0=Seg .. 6=Dom (no fuso local do usuario)
    airing_time_local: str          # Ex.: "13:30"
    next_episode_number: Optional[int]
    total_episodes: Optional[int]
    cover_local_path: Optional[str] # Caminho em disco no cache local (ou None)
    is_tracked: bool = False
    is_delayed: bool = False
    synopsis_short: str = ""


@dataclass(frozen=True, slots=True)
class EpisodeViewDTO:
    episode_id: str                 # Ex.: "139587:ep05"
    anilist_id: int
    episode_number: float           # Suporta 6.5 para recaps
    title: str
    airing_at_local_str: str        # Ex.: "Sab 14/11 13:30"
    status: str                     # "AGUARDANDO" | "BUSCANDO" | "BAIXANDO" | "TRADUZINDO" | "PRONTO" | "EM_ANDAMENTO" | "ASSISTIDO" | "ERRO"
    download_progress: float = 0.0  # 0.0 a 1.0
    playback_position_ms: int = 0
    duration_ms: int = 0
    is_watched: bool = False
    processed_file_path: Optional[str] = None
    error_message: Optional[str] = None

    @property
    def playback_ratio(self) -> float:
        if self.duration_ms <= 0:
            return 0.0
        return min(1.0, max(0.0, self.playback_position_ms / self.duration_ms))


@dataclass(frozen=True, slots=True)
class TrackedAnimeDTO:
    anilist_id: int
    canonical_title: str
    cover_local_path: Optional[str]
    total_episodes: Optional[int]
    profile: SearchProfileDTO
    episodes: tuple[EpisodeViewDTO, ...] = field(default_factory=tuple)


@dataclass(frozen=True, slots=True)
class SystemStatusDTO:
    qbittorrent_online: bool
    tradutor_disponivel: bool
    mpchc_disponivel: bool
    scheduler_ativo: bool
    active_player_episode_id: Optional[str] = None


@dataclass(frozen=True, slots=True)
class AppConfigDTO:
    library_dir: str
    tradutor_exe_path: str
    mpchc_exe_path: str
    qb_url: str
    qb_username: str
    qb_password: str


@runtime_checkable
class ControladorViewPort(Protocol):
    """Metodos que a InterfaceGrafica chama no ControladorApp."""

    def load_initial_data(self) -> None: ...
    def sync_season(self, season: str | None = None, year: int | None = None) -> None: ...
    def add_to_watchlist(self, anilist_id: int, profile: SearchProfileDTO) -> None: ...
    def update_search_profile(self, anilist_id: int, profile: SearchProfileDTO) -> None: ...
    def remove_from_watchlist(self, anilist_id: int) -> None: ...
    def trigger_episode_search(self, episode_id: str) -> None: ...
    def trigger_scheduler_cycle(self) -> None: ...
    def toggle_scheduler(self, enabled: bool) -> None: ...
    def play_episode(self, episode_id: str, from_beginning: bool = False) -> None: ...
    def toggle_episode_watched(self, episode_id: str, watched: bool) -> None: ...
    def open_episode_folder(self, episode_id: str) -> None: ...
    def save_settings(self, config: AppConfigDTO) -> None: ...
    def get_current_settings(self) -> AppConfigDTO: ...
    def refresh_system_status(self) -> None: ...
    def on_closing(self) -> None: ...


@runtime_checkable
class InterfaceGraficaPort(Protocol):
    """Metodos thread-safe que o ControladorApp chama na InterfaceGrafica."""

    def set_controller(self, controller: ControladorViewPort) -> None: ...
    def render_season_schedule(self, cards: list[AnimeSeasonCardDTO]) -> None: ...
    def render_watchlist(self, animes: list[TrackedAnimeDTO]) -> None: ...
    def update_episode_card(self, episode: EpisodeViewDTO) -> None: ...
    def update_cover_image(self, anilist_id: int, image_path: str) -> None: ...
    def update_system_status(self, status: SystemStatusDTO) -> None: ...
    def log(self, msg: str) -> None: ...
    def update_progress(self, current: int, total: int, status_msg: str | None = None) -> None: ...
```

---

## 5. Stub de Simulacao para Desenvolvimento Isolado no Argon Web

Para construir e testar visualmente toda a interface no Argon Web antes de conectar o Back-end real, utilize o stub abaixo (em um arquivo temporario de prototipo `prototipo_interface_omnime.py`, nunca dentro de `omnime/ui/`):

```python
# prototipo_interface_omnime.py (Apenas para preview/desenvolvimento visual no Argon Web)
import threading
import time
from omnime.contratos_ui import (
    AnimeSeasonCardDTO,
    AppConfigDTO,
    EpisodeViewDTO,
    SearchProfileDTO,
    SystemStatusDTO,
    TrackedAnimeDTO,
)


class MockControladorApp:
    """Simula o Back-end para validar a interface CustomTkinter isoladamente."""

    def __init__(self, view) -> None:
        self._view = view
        self._view.set_controller(self)
        self._scheduler_ativo = True
        self._season_cards = [
            AnimeSeasonCardDTO(
                anilist_id=139587,
                canonical_title="Tensei Shitara Ken Deshita",
                subtitle_romaji="Reincarnated as a Sword",
                studio="C2C",
                weekday_index=2,
                airing_time_local="11:30",
                next_episode_number=6,
                total_episodes=12,
                cover_local_path=None,
                is_tracked=True,
                synopsis_short="Aventura de Fran e da espada inteligente.",
            ),
            AnimeSeasonCardDTO(
                anilist_id=154587,
                canonical_title="Sousou no Frieren",
                subtitle_romaji="Frieren: Beyond Journey's End",
                studio="Madhouse",
                weekday_index=4,
                airing_time_local="12:00",
                next_episode_number=14,
                total_episodes=28,
                cover_local_path=None,
                is_tracked=False,
                synopsis_short="Jornada apos a derrota do Rei Demonio.",
            ),
        ]
        self._watchlist = [
            TrackedAnimeDTO(
                anilist_id=139587,
                canonical_title="Tensei Shitara Ken Deshita",
                cover_local_path=None,
                total_episodes=12,
                profile=SearchProfileDTO(),
                episodes=(
                    EpisodeViewDTO(
                        episode_id="139587:ep04",
                        anilist_id=139587,
                        episode_number=4.0,
                        title="Episodio 04",
                        airing_at_local_str="Qua 05/11 11:30",
                        status="ASSISTIDO",
                        download_progress=1.0,
                        playback_position_ms=1380000,
                        duration_ms=1420000,
                        is_watched=True,
                        processed_file_path="E:\\Biblioteca\\Animes\\TenKen\\Ep04_PT-BR.mkv",
                    ),
                    EpisodeViewDTO(
                        episode_id="139587:ep05",
                        anilist_id=139587,
                        episode_number=5.0,
                        title="Episodio 05",
                        airing_at_local_str="Qua 12/11 11:30",
                        status="EM_ANDAMENTO",
                        download_progress=1.0,
                        playback_position_ms=702000,   # 11:42
                        duration_ms=1420000,           # 23:40
                        is_watched=False,
                        processed_file_path="E:\\Biblioteca\\Animes\\TenKen\\Ep05_PT-BR.mkv",
                    ),
                    EpisodeViewDTO(
                        episode_id="139587:ep06",
                        anilist_id=139587,
                        episode_number=6.0,
                        title="Episodio 06",
                        airing_at_local_str="Qua 19/11 11:30",
                        status="TRADUZINDO",
                        download_progress=1.0,
                    ),
                ),
            )
        ]

    def load_initial_data(self) -> None:
        self._view.log("[MOCK] Carregando temporada e watchlist simulada...")
        self._view.render_season_schedule(self._season_cards)
        self._view.render_watchlist(self._watchlist)
        self.refresh_system_status()

    def sync_season(self, season: str | None = None, year: int | None = None) -> None:
        self._view.log(f"[MOCK] Sincronizando temporada {season or 'atual'} {year or ''}...")
        self._view.update_progress(1, 1, "Grade sincronizada")
        self._view.render_season_schedule(self._season_cards)

    def add_to_watchlist(self, anilist_id: int, profile: SearchProfileDTO) -> None:
        self._view.log(f"[MOCK] Anime {anilist_id} adicionado a Watchlist ({profile.resolution}).")

    def update_search_profile(self, anilist_id: int, profile: SearchProfileDTO) -> None:
        self._view.log(f"[MOCK] Perfil de busca do anime {anilist_id} atualizado.")

    def remove_from_watchlist(self, anilist_id: int) -> None:
        self._view.log(f"[MOCK] Anime {anilist_id} removido da Watchlist.")

    def trigger_episode_search(self, episode_id: str) -> None:
        self._view.log(f"[MOCK] Busca manual disparada para {episode_id}.")

    def trigger_scheduler_cycle(self) -> None:
        self._view.log("[MOCK] Ciclo manual do scheduler executado.")

    def toggle_scheduler(self, enabled: bool) -> None:
        self._scheduler_ativo = enabled
        self.refresh_system_status()

    def play_episode(self, episode_id: str, from_beginning: bool = False) -> None:
        inicio = "00:00" if from_beginning else "ponto salvo"
        self._view.log(f"[MOCK] Abrindo {episode_id} no MPC-HC a partir de {inicio}...")

        def _simular_reproducao():
            time.sleep(1.5)
            ep_atualizado = EpisodeViewDTO(
                episode_id=episode_id,
                anilist_id=139587,
                episode_number=5.0,
                title="Episodio 05",
                airing_at_local_str="Qua 12/11 11:30",
                status="ASSISTIDO",
                download_progress=1.0,
                playback_position_ms=1320000,
                duration_ms=1420000,
                is_watched=True,
                processed_file_path="E:\\Biblioteca\\Animes\\TenKen\\Ep05_PT-BR.mkv",
            )
            self._view.update_episode_card(ep_atualizado)
            self._view.log(f"[MOCK] Episodio {episode_id} atingiu 92% e foi marcado como ASSISTIDO.")

        threading.Thread(target=_simular_reproducao, daemon=True).start()

    def toggle_episode_watched(self, episode_id: str, watched: bool) -> None:
        self._view.log(f"[MOCK] Episodio {episode_id} -> assistido={watched}.")

    def open_episode_folder(self, episode_id: str) -> None:
        self._view.log(f"[MOCK] Abrindo pasta do episodio {episode_id}.")

    def save_settings(self, config: AppConfigDTO) -> None:
        self._view.log(f"[MOCK] Configuracoes salvas (Biblioteca: {config.library_dir}).")

    def get_current_settings(self) -> AppConfigDTO:
        return AppConfigDTO(
            library_dir="E:\\Biblioteca\\Animes",
            tradutor_exe_path="D:\\programas\\TaradutorLegendas26\\dist\\TradutorLegendas.exe",
            mpchc_exe_path="C:\\Program Files\\MPC-HC\\mpc-hc64.exe",
            qb_url="http://127.0.0.1:8080",
            qb_username="admin",
            qb_password="",
        )

    def refresh_system_status(self) -> None:
        self._view.update_system_status(
            SystemStatusDTO(
                qbittorrent_online=True,
                tradutor_disponivel=True,
                mpchc_disponivel=True,
                scheduler_ativo=self._scheduler_ativo,
            )
        )

    def on_closing(self) -> None:
        self._view.destroy()
```

---

## 6. Convencoes Obrigatorias para o Codigo Gerado (`perfil_caio`)

1. **Idioma:** Todos os textos visiveis na UI, docstrings e comentarios em **Portugues do Brasil**.
2. **Sem emojis na documentacao/comentarios:** Manter labels e textos da UI limpos e sobrios (usar badges de texto como `[OK]`, `[ERRO]`, `Config`, `Tema`).
3. **Sem logica de infraestrutura na View:** Nenhum modulo de `omnime/ui/` pode ler `.env`, abrir `sqlite3` ou chamar `requests`/`subprocess`.
4. **Responsabilidade unica por arquivo:** Cada classe visual principal no seu proprio arquivo abaixo de ~200 linhas.
