"""Testes unitarios da camada View PySide6, temas, DTOs e prototipo do Omnime."""
from __future__ import annotations

import ast
import re
import threading
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

from omnime.presentation.contracts import (
    AnimeSeasonCardDTO,
    AppConfigDTO,
    ControladorViewPort,
    EpisodeViewDTO,
    InterfaceGraficaPort,
    LibraryMigrationResultDTO,
    SearchProfileDTO,
    SystemStatusDTO,
    TrackedAnimeDTO,
    UpdateInfoDTO,
)
from omnime.presentation.profile_options import gerar_opcoes_temporada, obter_temporada_atual
from omnime.presentation.theme_tokens import TEMAS, obter_cores_badge, resolver_chave_tema
from omnime.ui import (
    formatar_numero_episodio,
    formatar_tempo_ms,
    obter_rotulo_botao_reproducao,
)
from omnime.ui.factory import criar_interface
from omnime.ui.pyside6.app import InterfaceGraficaQt
from omnime.ui.pyside6.modal_aviso_migracao import ModalAvisoMigracaoQt
from omnime.ui.pyside6.modal_config import ModalConfiguracoesQt
from omnime.ui.pyside6.modal_perfil_anime import ModalPerfilAnimeQt
from omnime.ui.pyside6.modal_temas import ModalTemasQt
from prototipo_interface_omnime import MockControladorApp

_TEMAS_ESPERADOS = ("escuro", "claro", "alto_contraste", "ms_dos")
_TOKENS_OBRIGATORIOS = {
    "nome", "bg_janela", "bg_sidebar", "bg_card", "bg_card_hover",
    "borda_card", "borda_largura", "raio_card", "fonte_ui",
    "destaque_azul", "destaque_azul_hover", "destaque_verde", "destaque_verde_hover",
    "destaque_vermelho", "destaque_vermelho_hover", "destaque_ambar", "destaque_roxo",
    "btn_destaque_txt", "texto_principal", "texto_secundario", "texto_escuro",
    "bg_console", "combo_bg", "combo_btn", "progressbar_bg",
    "badge_aguardando_bg", "badge_aguardando_txt",
    "badge_buscando_bg", "badge_buscando_txt",
    "badge_baixando_bg", "badge_baixando_txt",
    "badge_traduzindo_bg", "badge_traduzindo_txt",
    "badge_pronto_bg", "badge_pronto_txt",
    "badge_em_andamento_bg", "badge_em_andamento_txt",
    "badge_assistido_bg", "badge_assistido_txt",
    "badge_erro_bg", "badge_erro_txt",
}
_CHAVES_NAO_HEX = {"nome", "borda_largura", "raio_card", "fonte_ui"}
_HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


class _ViewEspia:
    """View falsa sincrona para validar o MockControladorApp sem depender do loop grafico."""

    def __init__(self) -> None:
        self.controller = None
        self.grade_atual: list[AnimeSeasonCardDTO] = []
        self.watchlist_atual: list[TrackedAnimeDTO] = []
        self.episodios_atualizados: list[EpisodeViewDTO] = []
        self.capas_atualizadas: list[tuple[int, str]] = []
        self.status_sistema: list[SystemStatusDTO] = []
        self.logs: list[str] = []
        self.progressos: list[tuple[int, int, str | None]] = []
        self.avisos_migracao: list[LibraryMigrationResultDTO] = []
        self.dev_mode: bool = False
        self.destruida = False
        self.closed = False
        self.running = False
        self.evento_ep = threading.Event()

    def set_controller(self, controller: ControladorViewPort) -> None:
        self.controller = controller

    def render_season_schedule(self, cards: list[AnimeSeasonCardDTO]) -> None:
        self.grade_atual = list(cards)

    def render_watchlist(self, animes: list[TrackedAnimeDTO]) -> None:
        self.watchlist_atual = list(animes)

    def update_episode_card(self, episode: EpisodeViewDTO) -> None:
        self.episodios_atualizados.append(episode)
        self.evento_ep.set()

    def update_cover_image(self, anilist_id: int, image_path: str) -> None:
        self.capas_atualizadas.append((anilist_id, image_path))

    def update_synopsis(self, anilist_id: int, synopsis_pt: str) -> None:
        _ = (anilist_id, synopsis_pt)

    def apply_shortcuts(self, shortcuts: Mapping[str, str]) -> None:
        _ = shortcuts

    def update_system_status(self, status: SystemStatusDTO) -> None:
        self.status_sistema.append(status)

    def log(self, msg: str) -> None:
        self.logs.append(msg)

    def update_progress(self, current: int, total: int, status_msg: str | None = None) -> None:
        self.progressos.append((current, total, status_msg))

    def show_library_migration_notice(self, result: LibraryMigrationResultDTO) -> None:
        self.avisos_migracao.append(result)

    def show_update_available(self, info: UpdateInfoDTO) -> None:
        _ = info

    def set_dev_mode(self, enabled: bool) -> None:
        self.dev_mode = bool(enabled)

    def dispatch(self, callback: Callable[[], None]) -> None:
        callback()

    def schedule(self, delay_ms: int, callback: Callable[[], None]) -> Any:
        return callback()

    def run(self) -> None:
        self.running = True

    def close(self) -> None:
        self.destruida = True
        self.closed = True


@pytest.mark.parametrize("nome_tema", _TEMAS_ESPERADOS)
def test_tema_contem_todos_tokens_e_cores_validas(nome_tema: str) -> None:
    assert nome_tema in TEMAS
    paleta = TEMAS[nome_tema]
    assert not (_TOKENS_OBRIGATORIOS - set(paleta.keys()))
    assert isinstance(paleta["borda_largura"], int) and paleta["borda_largura"] >= 1
    assert isinstance(paleta["raio_card"], int) and paleta["raio_card"] >= 0
    for k, v in paleta.items():
        if k not in _CHAVES_NAO_HEX:
            assert isinstance(v, str) and _HEX_RE.match(v), f"Token invalido: {nome_tema}.{k}={v}"


def test_resolver_chave_tema_aplica_fallback_para_escuro() -> None:
    assert resolver_chave_tema("claro") == "claro"
    assert resolver_chave_tema("ms_dos") == "ms_dos"
    assert resolver_chave_tema("inexistente_xyz") == "escuro"
    assert resolver_chave_tema(None) == "escuro"


def calcular_luminancia_relativa(hex_cor: str) -> float:
    """Calcula a luminancia relativa (WCAG 2.x) de uma cor hexadecimal #RRGGBB."""
    hex_limpo = hex_cor.lstrip("#")
    r, g, b = (int(hex_limpo[i : i + 2], 16) / 255.0 for i in (0, 2, 4))

    def linearizar(canal: float) -> float:
        return canal / 12.92 if canal <= 0.04045 else ((canal + 0.055) / 1.055) ** 2.4

    r_lin, g_lin, b_lin = linearizar(r), linearizar(g), linearizar(b)
    return 0.2126 * r_lin + 0.7152 * g_lin + 0.0722 * b_lin


def calcular_razao_contraste(hex_cor1: str, hex_cor2: str) -> float:
    """Retorna a razao de contraste WCAG (1.0 a 21.0) entre duas cores hexadecimais."""
    lum1 = calcular_luminancia_relativa(hex_cor1)
    lum2 = calcular_luminancia_relativa(hex_cor2)
    mais_clara = max(lum1, lum2)
    mais_escura = min(lum1, lum2)
    return (mais_clara + 0.05) / (mais_escura + 0.05)


def test_identidade_visual_ms_dos_retro() -> None:
    """Valida que o tema MS-DOS Retro utiliza Consolas, cantos retos e contraste."""
    ms_dos = TEMAS["ms_dos"]
    assert ms_dos["fonte_ui"] == "Consolas"
    assert ms_dos["raio_card"] == 0
    assert ms_dos["borda_largura"] >= 2
    assert ms_dos["btn_destaque_txt"] == "#000000"
    assert ms_dos["destaque_azul"].lower() != ms_dos["destaque_verde"].lower()


def test_ms_dos_e_monocromatico_fosforo_verde_sem_ambar() -> None:
    """Garante que todas as cores de ms_dos (exceto alerta) tenham canal verde dominante."""
    ms_dos = TEMAS["ms_dos"]
    chaves_excecao = {"destaque_vermelho", "destaque_vermelho_hover", "badge_erro_bg"}
    for chave, valor in ms_dos.items():
        if chave in _CHAVES_NAO_HEX or chave in chaves_excecao:
            continue
        r, g, b = (int(str(valor)[i : i + 2], 16) for i in (1, 3, 5))
        assert g >= r and g >= b, f"Cor fora do fosforo verde em ms_dos['{chave}']: {valor}"
        assert r <= 0x40 and b <= 0x40, f"Cor com matiz nao monocromatico em ms_dos['{chave}']: {valor}"


def test_raio_card_desktop_sobrio() -> None:
    """Valida o padrao de design desktop utilitario sobrio com raio_card=2."""
    assert TEMAS["escuro"]["raio_card"] == 2
    assert TEMAS["claro"]["raio_card"] == 2
    assert TEMAS["alto_contraste"]["raio_card"] == 2
    assert TEMAS["ms_dos"]["raio_card"] == 0


@pytest.mark.parametrize("nome_tema", _TEMAS_ESPERADOS)
@pytest.mark.parametrize("superficie", ["bg_janela", "bg_sidebar", "bg_card", "bg_console", "combo_bg"])
def test_contraste_wcag_texto_principal(nome_tema: str, superficie: str) -> None:
    """Garante contraste AAA (>= 7.0:1) para texto principal em todas as superficies."""
    paleta = TEMAS[nome_tema]
    razao = calcular_razao_contraste(str(paleta["texto_principal"]), str(paleta[superficie]))
    assert razao >= 7.0, (
        f"Contraste insuficiente ({razao:.2f}:1) em '{nome_tema}' "
        f"entre texto_principal ({paleta['texto_principal']}) e {superficie} ({paleta[superficie]})."
    )


@pytest.mark.parametrize("nome_tema", _TEMAS_ESPERADOS)
@pytest.mark.parametrize("superficie", ["bg_sidebar", "bg_card"])
def test_contraste_wcag_texto_secundario(nome_tema: str, superficie: str) -> None:
    """Valida contraste minimo AA (>= 4.5:1) geral e AAA (>= 7.0:1) no Alto Contraste."""
    paleta = TEMAS[nome_tema]
    minimo = 7.0 if nome_tema == "alto_contraste" else 4.5
    razao = calcular_razao_contraste(str(paleta["texto_secundario"]), str(paleta[superficie]))
    assert razao >= minimo, (
        f"Contraste insuficiente ({razao:.2f}:1 < {minimo}:1) em '{nome_tema}' "
        f"entre texto_secundario ({paleta['texto_secundario']}) e {superficie} ({paleta[superficie]})."
    )


@pytest.mark.parametrize(
    ("nome_tema", "minimo_esperado"),
    [("claro", 3.5), ("alto_contraste", 7.0), ("ms_dos", 7.0)],
)
@pytest.mark.parametrize("cor_fundo_btn", ["destaque_azul", "destaque_verde"])
def test_contraste_botoes_acao_primaria(nome_tema: str, minimo_esperado: float, cor_fundo_btn: str) -> None:
    """Impede texto ilegivel sobre botoes de destaque nos temas."""
    paleta = TEMAS[nome_tema]
    razao = calcular_razao_contraste(str(paleta["btn_destaque_txt"]), str(paleta[cor_fundo_btn]))
    assert razao >= minimo_esperado, (
        f"Contraste de botao reprovado ({razao:.2f}:1 < {minimo_esperado}:1) em '{nome_tema}' "
        f"({paleta['btn_destaque_txt']} sobre {paleta[cor_fundo_btn]})."
    )


@pytest.mark.parametrize("nome_tema", _TEMAS_ESPERADOS)
@pytest.mark.parametrize(
    "estado",
    ["aguardando", "buscando", "baixando", "traduzindo", "pronto", "em_andamento", "assistido", "erro"],
)
def test_contraste_badges_todos_estados(nome_tema: str, estado: str) -> None:
    """Verifica legibilidade de todos os badges de status de episodio."""
    paleta = TEMAS[nome_tema]
    bg = str(paleta[f"badge_{estado}_bg"])
    txt = str(paleta[f"badge_{estado}_txt"])
    minimo = 7.0 if nome_tema in ("alto_contraste", "ms_dos") else 4.5
    razao = calcular_razao_contraste(bg, txt)
    assert razao >= minimo, f"Contraste badge_{estado} ({razao:.2f}:1 < {minimo}:1) em '{nome_tema}'."


@pytest.mark.parametrize(
    "status",
    [
        "AGUARDANDO", "AGUARDANDO_EXIBICAO", "BUSCANDO", "NA_JANELA_DE_BUSCA",
        "BAIXANDO", "TRADUZINDO", "TRADUZINDO_LEGENDA",
        "PRONTO", "PRONTO_PARA_ASSISTIR", "EM_ANDAMENTO", "ASSISTIDO", "ERRO", "DESCONHECIDO",
    ],
)
def test_obter_cores_badge_todos_estados(status: str) -> None:
    bg, txt = obter_cores_badge(status, TEMAS["escuro"])
    assert _HEX_RE.match(bg)
    assert _HEX_RE.match(txt)


def test_formatadores_puros_episodio() -> None:
    assert formatar_tempo_ms(0) == "00:00"
    assert formatar_tempo_ms(-1000) == "00:00"
    assert formatar_tempo_ms(702000) == "11:42"
    assert formatar_tempo_ms(1420000) == "23:40"
    assert formatar_numero_episodio(5.0) == "Ep. 05"
    assert formatar_numero_episodio(6.5) == "Ep. 6.5"

    ep_novo = EpisodeViewDTO("1:1", 1, 1.0, "Ep 1", "Seg 10:00", "PRONTO")
    ep_meio = EpisodeViewDTO("1:2", 1, 2.0, "Ep 2", "Seg 10:00", "EM_ANDAMENTO", playback_position_ms=702000, duration_ms=1420000)
    ep_visto = EpisodeViewDTO("1:3", 1, 3.0, "Ep 3", "Seg 10:00", "ASSISTIDO", is_watched=True)

    assert obter_rotulo_botao_reproducao(ep_novo) == "Assistir"
    assert obter_rotulo_botao_reproducao(ep_meio) == "Continuar (11:42)"
    assert obter_rotulo_botao_reproducao(ep_visto) == "Reassistir"


def test_isolamento_mvc_camada_view_e_ausencia_de_emojis() -> None:
    raiz = Path(__file__).resolve().parents[2]
    arquivos_view = list((raiz / "omnime" / "ui").rglob("*.py"))
    imports_proibidos = {"sqlite3", "requests", "httpx", "qbittorrentapi", "subprocess"}

    for arq in arquivos_view:
        codigo = arq.read_text(encoding="utf-8")
        # Verifica caracteres fora do ASCII estendido basico / emojis comuns
        assert not re.search(r"[\U0001F300-\U0001FAFF]", codigo), f"Emoji encontrado em {arq}"
        arvore = ast.parse(codigo)
        for node in ast.walk(arvore):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name.split(".")[0] not in imports_proibidos, f"Import proibido em {arq}: {alias.name}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert node.module.split(".")[0] not in imports_proibidos, f"Import proibido em {arq}: {node.module}"


def test_mock_controlador_protocolo_e_fluxos() -> None:
    espia = _ViewEspia()
    ctrl = MockControladorApp(espia)
    assert isinstance(ctrl, ControladorViewPort)
    assert isinstance(espia, InterfaceGraficaPort)

    ctrl.load_initial_data()
    assert len(espia.grade_atual) == 2
    assert len(espia.watchlist_atual) == 1
    assert espia.status_sistema[-1].scheduler_ativo is True

    # Adiciona Frieren (154587) a Watchlist
    ctrl.add_to_watchlist(154587, SearchProfileDTO(resolution="720p", codec="x265"))
    assert len(espia.watchlist_atual) == 2
    assert any(c.anilist_id == 154587 and c.is_tracked for c in espia.grade_atual)

    # Atualiza perfil e depois remove
    ctrl.update_search_profile(154587, SearchProfileDTO(resolution="2160p"))
    frieren = next(a for a in espia.watchlist_atual if a.anilist_id == 154587)
    assert frieren.profile.resolution == "2160p"

    ctrl.remove_from_watchlist(154587)
    assert len(espia.watchlist_atual) == 1

    ctrl.toggle_episode_watched("139587:ep05", True)
    assert espia.episodios_atualizados[-1].is_watched is True

    ctrl.force_episode_translation("139587:ep05")
    assert espia.episodios_atualizados[-1].status == "PRONTO"
    assert any("Retraducao" in msg for msg in espia.logs)

    ctrl.toggle_scheduler(False)
    assert espia.status_sistema[-1].scheduler_ativo is False

    cfg = ctrl.get_current_settings()
    ctrl.save_settings(AppConfigDTO(
        library_dir="D:\\Animes", tradutor_exe_path=cfg.tradutor_exe_path,
        mpchc_exe_path=cfg.mpchc_exe_path, qb_url=cfg.qb_url,
        qb_username="caio", qb_password="123",
    ))
    assert ctrl.get_current_settings().library_dir == "D:\\Animes"
    assert len(espia.avisos_migracao) == 1 and espia.avisos_migracao[0].new_library_dir == "D:\\Animes"

    espia.evento_ep.clear()
    ctrl.play_episode("139587:ep05")
    assert espia.evento_ep.wait(timeout=4.0)
    assert espia.episodios_atualizados[-1].status == "ASSISTIDO"

    # detectar_ferramenta e obter_ferramenta retornam ResultadoAcaoFerramenta
    from omnime.controlador_ferramentas import ResultadoAcaoFerramenta

    det_res = []
    ctrl.detectar_ferramenta("mpchc", det_res.append)
    assert len(det_res) == 1 and isinstance(det_res[0], ResultadoAcaoFerramenta)

    obt_res = []
    ctrl.obter_ferramenta("tradutor", "portatil", lambda f, m: None, obt_res.append)
    assert len(obt_res) == 1 and isinstance(obt_res[0], ResultadoAcaoFerramenta) and obt_res[0].sucesso is True


def test_interface_grafica_renderizacao_temas_e_modais(qapp_qt, tmp_path: Path) -> None:
    app = criar_interface("pyside6", tema_inicial="escuro")
    assert isinstance(app, InterfaceGraficaQt)
    assert isinstance(app, InterfaceGraficaPort)
    ctrl = MockControladorApp(app)

    try:
        ctrl.load_initial_data()
        qapp_qt.processEvents()
        # Na aba inicial 'grade', Watchlist nao constroi cards antecipadamente (lazy)
        assert app._watchlist_render_pendente is True
        assert app.painel_watchlist._blocos_anime == []

        # Atualiza capa real via Pillow sem HTTP
        capa_tmp = tmp_path / "capa_frieren.png"
        Image.new("RGB", (60, 90), color=(40, 90, 180)).save(capa_tmp)
        app.update_cover_image(154587, str(capa_tmp))
        qapp_qt.processEvents()

        # Navegacao entre abas e filtros (retorna para 'watchlist' para inspecionar todos cards)
        for aba in ("em_andamento", "downloads", "grade", "watchlist"):
            app.sidebar._clicar_aba(aba)
        qapp_qt.processEvents()

        app.painel_grade.selecionar_dia("Qua")
        app.painel_grade.filtrar_por_texto("Tensei")
        app.painel_grade.selecionar_dia("Todos")
        app.painel_grade.filtrar_por_texto("")

        # Atualizacao in-place de card de episodio e console do rodape
        card_ep05 = app.painel_watchlist._cards_episodios["139587:ep05"]
        assert card_ep05.btn_retraduzir.text() == "Retraduzir Legenda"
        assert card_ep05.btn_retraduzir.isHidden() is False
        assert app.painel_watchlist._cards_episodios["139587:ep06"].btn_retraduzir.isHidden() is True
        card_ep05.btn_retraduzir.click()
        qapp_qt.processEvents()

        ctrl.toggle_episode_watched("139587:ep05", True)
        app.update_progress(2, 4, "Verificando torrents")
        app.footer.toggle_logs()
        qapp_qt.processEvents()
        assert app.painel_watchlist._cards_episodios["139587:ep05"].dto.is_watched is True
        assert app.painel_watchlist._cards_episodios["139587:ep05"].btn_primario.text() == "Reassistir"

        # Troca dinamica e modal de temas (delegando persistencia para controller.salvar_tema)
        chamadas_salvar_tema: list[str] = []
        orig_salvar_tema = ctrl.salvar_tema
        ctrl.salvar_tema = lambda t: (chamadas_salvar_tema.append(t), orig_salvar_tema(t))[-1]  # type: ignore[method-assign]
        assert app.alternar_tema("claro") == "claro"
        assert app.tema_ativo == "claro"
        assert chamadas_salvar_tema[-1] == "claro"
        modal_temas = ModalTemasQt(app, on_select_theme=app.alternar_tema, tema_atual=app.tema_ativo)
        try:
            assert set(modal_temas._botoes_tema.keys()) == {"escuro", "claro", "alto_contraste", "ms_dos"}
            modal_temas._selecionar_tema("ms_dos")
            assert app.tema_ativo == "ms_dos"
            assert chamadas_salvar_tema[-1] == "ms_dos"
            assert app.alternar_tema("escuro") == "escuro"
        finally:
            modal_temas.close()

        # Validacao dos modais e construcao dos DTOs
        modal_perfil = ModalPerfilAnimeQt(
            app, 139587, "TenKen", SearchProfileDTO(enable_whisper=True, start_from_episode=7)
        )
        try:
            assert modal_perfil.combo_start_ep.currentText() == "7"
            modal_perfil.combo_start_ep.setCurrentText("12")
            perfil_dto = modal_perfil.obter_perfil_construido()
            assert perfil_dto.enable_whisper is True
            assert perfil_dto.start_from_episode == 12
        finally:
            modal_perfil.close()

        modal_cfg = ModalConfiguracoesQt(app, ctrl.get_current_settings())
        try:
            abas = [modal_cfg.tabview.tabText(i) for i in range(modal_cfg.tabview.count())]
            assert abas == ["Geral", "Integrações", "Atalhos", "Sobre"]
            cfg_dto = modal_cfg.obter_config_construida()
            assert cfg_dto.qb_url == "http://127.0.0.1:8080"
        finally:
            modal_cfg.close()

        modal_ok = ModalAvisoMigracaoQt(
            app,
            LibraryMigrationResultDTO(
                success=True,
                has_enough_space=True,
                old_library_dir="D:\\BibAntiga",
                new_library_dir="E:\\BibNova",
                moved_files_count=3,
                required_bytes=2 * 1024 * 1024,
                available_bytes=50 * 1024 * 1024,
                temp_downloads_dir="E:\\BibNova\\_temp_downloads",
                message="3 arquivo(s) movido(s) com sucesso.",
            ),
        )
        try:
            assert "Biblioteca Atualizada" in modal_ok.lbl_titulo.text()
        finally:
            modal_ok.close()

        modal_erro = ModalAvisoMigracaoQt(
            app,
            LibraryMigrationResultDTO(
                success=False,
                has_enough_space=False,
                old_library_dir="D:\\BibAntiga",
                new_library_dir="E:\\BibNova",
                moved_files_count=0,
                required_bytes=10 * 1024 * 1024 * 1024,
                available_bytes=1 * 1024 * 1024 * 1024,
                temp_downloads_dir="E:\\BibNova\\_temp_downloads",
                message="Espaco insuficiente no novo local.",
            ),
        )
        try:
            assert "Espaco Insuficiente" in modal_erro.lbl_titulo.text()
        finally:
            modal_erro.close()

        # Validacao da visualizacao compacta (>4 eps) e expansao sob demanda
        eps_longos = tuple(
            EpisodeViewDTO(
                episode_id=f"99:ep{i:02d}",
                anilist_id=99,
                episode_number=float(i),
                title=f"Episodio {i:02d}",
                airing_at_local_str="Dom 10:00",
                status="ASSISTIDO" if i <= 3 else ("BAIXANDO" if i == 4 else "AGUARDANDO"),
                is_watched=(i <= 3),
            )
            for i in range(1, 7)
        )
        app.painel_watchlist.definir_modo_filtro("todos", reconstruir=False)
        app.painel_watchlist.renderizar_watchlist([
            TrackedAnimeDTO(
                anilist_id=99,
                canonical_title="Compacto Teste",
                cover_local_path=None,
                total_episodes=6,
                profile=SearchProfileDTO(),
                episodes=eps_longos,
            )
        ])
        assert len(app.painel_watchlist._cards_episodios) == 3
        app.painel_watchlist._alternar_expansao_anime(99)
        assert len(app.painel_watchlist._cards_episodios) == 6

        # Validacao das opcoes dinamicas de temporada na Grade Semanal
        from datetime import datetime

        estacao_esp, ano_esp = obter_temporada_atual()
        assert app.painel_grade.obter_temporada_selecionada() == (estacao_esp.upper(), ano_esp)
        assert gerar_opcoes_temporada(datetime.now().year) == [
            f"Winter {ano_esp}", f"Spring {ano_esp}", f"Summer {ano_esp}", f"Fall {ano_esp}"
        ]

        # Validacao da persistencia imediata de caminho no GestorAcoesSidecarQt sem disparar migracao
        modal_sidecar = ModalConfiguracoesQt(app, ctrl.get_current_settings(), controller=ctrl)
        try:
            modal_sidecar.entry_library.setText("Z:\\EdicaoPendenteNaoSalva")
            assert modal_sidecar._gestor_sidecar is not None
            modal_sidecar._gestor_sidecar._persistir_caminho("tradutor", "C:\\Novo\\TradutorLegendas.exe")
            modal_sidecar._gestor_sidecar._persistir_caminho("mpchc", "C:\\Novo\\mpc-hc64.exe")
            assert ctrl.get_current_settings().mpchc_exe_path == "C:\\Novo\\mpc-hc64.exe"
            assert ctrl.get_current_settings().tradutor_exe_path == "C:\\Novo\\TradutorLegendas.exe"
            assert ctrl.get_current_settings().library_dir == "Biblioteca"
            assert modal_sidecar.entry_library.text() == "Z:\\EdicaoPendenteNaoSalva"
        finally:
            modal_sidecar.close()
    finally:
        app.close()
        qapp_qt.processEvents()
