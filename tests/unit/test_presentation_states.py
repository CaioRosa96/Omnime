"""Testes unitarios Zero-GUI dos estados, filtros, temas, opcoes e isolamento de presentation."""
from __future__ import annotations

import ast
from datetime import datetime
from pathlib import Path

from omnime.presentation.contracts import (
    AnimeSeasonCardDTO,
    EpisodeViewDTO,
    SearchProfileDTO,
    SystemStatusDTO,
    TrackedAnimeDTO,
)
from omnime.presentation.cycle_status_formatter import formatar_status_ciclo_ui
from omnime.presentation.mappers import montar_watchlist_dtos
from omnime.presentation.profile_options import (
    ESTACOES_TRIMESTRE_PT,
    construir_perfil_edicao,
    construir_perfil_selecao_download,
    parsear_temporada_selecionada,
    rotulo_estacao_pt,
)
from omnime.presentation.season_grid_state import (
    atualizar_capa_em_lista_grade,
    filtrar_animes_grade,
    formatar_contagem_grade,
)
from omnime.presentation.sidebar_counters import (
    apresentar_status_sidebar,
    calcular_contadores_sidebar,
    formatar_rotulo_aba_sidebar,
)
from omnime.presentation.theme_tokens import (
    TEMAS,
    TEMAS_SUPORTADOS,
    obter_cores_badge,
    obter_paleta_tema,
    resolver_chave_tema,
)
from omnime.presentation.watchlist_state import (
    atualizar_episodio_em_animes,
    episodio_mudou_criterio_filtro,
    montar_plano_watchlist,
    obter_estado_vazio_watchlist,
)


def _ep(idx: int, status: str, watched: bool = False, pos_ms: int = 0) -> EpisodeViewDTO:
    return EpisodeViewDTO(
        episode_id=f"1:ep{idx:02d}",
        anilist_id=1,
        episode_number=float(idx),
        title=f"Episodio {idx:02d}",
        airing_at_local_str="Dom 10:00",
        status=status,
        is_watched=watched,
        playback_position_ms=pos_ms,
        duration_ms=1000 if pos_ms else 0,
    )


def test_watchlist_state_compactacao_filtros_e_atualizacao_in_place() -> None:
    eps = tuple([_ep(1, "ASSISTIDO", True), _ep(2, "ASSISTIDO", True), _ep(3, "ASSISTIDO", True), _ep(4, "BAIXANDO"), _ep(5, "AGUARDANDO"), _ep(6, "AGUARDANDO")])
    anime = TrackedAnimeDTO(1, "Anime Longo", None, 6, SearchProfileDTO(), eps)
    lista = [anime]

    plano_compacto, contagem = montar_plano_watchlist(lista, "todos", "", set())
    assert contagem == "1 anime"
    assert [e.episode_id for e in plano_compacto[0].episodios] == ["1:ep03", "1:ep04", "1:ep05"]
    assert plano_compacto[0].mostrar_expandir is True
    assert plano_compacto[0].expandido is False

    plano_expandido, _ = montar_plano_watchlist(lista, "todos", "", {1})
    assert len(plano_expandido[0].episodios) == 6
    assert plano_expandido[0].expandido is True

    plano_dl, _ = montar_plano_watchlist(lista, "downloads", "", set())
    assert [e.episode_id for e in plano_dl[0].episodios] == ["1:ep04"]

    antigo = atualizar_episodio_em_animes(lista, _ep(4, "PRONTO"))
    assert antigo is not None and antigo.status == "BAIXANDO"
    assert episodio_mudou_criterio_filtro(antigo, _ep(4, "PRONTO")) is True


def test_sidebar_counters_e_status_vm() -> None:
    anime = TrackedAnimeDTO(
        1,
        "Anime Teste",
        None,
        3,
        SearchProfileDTO(),
        (_ep(1, "PRONTO"), _ep(2, "AGUARDANDO", pos_ms=120), _ep(3, "TRADUZINDO")),
    )
    contadores = calcular_contadores_sidebar(10, [anime])
    assert contadores.como_mapa() == {
        "grade": 10,
        "watchlist": 1,
        "em_andamento": 2,
        "downloads": 1,
    }
    assert formatar_rotulo_aba_sidebar("Grade Semanal", 0) == "Grade Semanal"
    assert formatar_rotulo_aba_sidebar("Downloads em Andamento", 3) == "Downloads em Andamento (3)"

    vm = apresentar_status_sidebar(SystemStatusDTO(True, False, True, False), TEMAS["escuro"])
    assert vm.badges["qb"][0] == "● Conectado"
    assert vm.badges["tdl"][0] == "● Ausente"
    assert vm.badges["scheduler"][0] == "● Pausada"
    assert vm.botao_scheduler_texto == "Retomar Automação"
    assert vm.algum_servico_indisponivel is True

    vm_ok = apresentar_status_sidebar(SystemStatusDTO(True, True, True, True), TEMAS["escuro"])
    assert vm_ok.algum_servico_indisponivel is False


def test_season_grid_state_filtro_paginacao_e_capa() -> None:
    cards = [
        AnimeSeasonCardDTO(10, "Alpha", "Arufa", "Studio A", 0, "10:00", 1, 12, None),
        AnimeSeasonCardDTO(20, "Beta", None, "Studio B", 1, "11:00", 2, 12, None),
    ]
    assert [c.anilist_id for c in filtrar_animes_grade(cards, "Seg", "")] == [10]
    assert [c.anilist_id for c in filtrar_animes_grade(cards, "Todos", "arufa")] == [10]
    assert formatar_contagem_grade(2, 5) == ("Exibindo 2 de 5 animes", "Carregar mais (3 restantes)")
    assert formatar_contagem_grade(1, 1) == ("1 anime", None)
    assert atualizar_capa_em_lista_grade(cards, 20, "C:/capas/20.jpg") is True
    assert cards[1].cover_local_path == "C:/capas/20.jpg"


def test_profile_options_temas_e_mappers_puros() -> None:
    perfil = construir_perfil_edicao(
        SearchProfileDTO(modo_download="FAIXA", faixa_inicio=2, faixa_fim=8),
        "SubsPlease, Erai-raws",
        "1080p",
        "x265",
        "pt-br",
        "ignorar",
        True,
        "Alias A, Alias B",
        "Ep 4",
    )
    assert perfil.start_from_episode == 4
    assert perfil.modo_download == "FAIXA"
    assert perfil.custom_aliases == ("Alias A", "Alias B")

    perfil_faixa = construir_perfil_selecao_download(None, "FAIXA", "3", "9", "720p", "x264")
    assert perfil_faixa.start_from_episode == 3
    assert perfil_faixa.faixa_fim == 9

    assert ESTACOES_TRIMESTRE_PT == (
        ("WINTER", "Jan–Mar"),
        ("SPRING", "Abr–Jun"),
        ("SUMMER", "Jul–Set"),
        ("FALL", "Out–Dez"),
    )
    assert rotulo_estacao_pt("SPRING") == "Abr–Jun"
    assert rotulo_estacao_pt("FALL") == "Out–Dez"
    assert parsear_temporada_selecionada("Spring 2026") == ("SPRING", 2026)
    assert parsear_temporada_selecionada("Abr–Jun 2026") == ("SPRING", 2026)
    assert parsear_temporada_selecionada("Out-Dez 2026") == ("FALL", 2026)
    assert parsear_temporada_selecionada("invalido", referencia=datetime(2026, 1, 15)) == ("WINTER", 2026)

    vazio_wl = obter_estado_vazio_watchlist("todos", tem_busca=False, total_animes=0)
    assert vazio_wl.acao_texto == "Explorar Grade da Temporada"
    assert obter_estado_vazio_watchlist("downloads", tem_busca=False, total_animes=2).acao_texto is None
    assert formatar_status_ciclo_ui(0, 0, "17:30") == "Última verificação às 17:30 • Nenhuma novidade"
    assert "2 buscas" in formatar_status_ciclo_ui(2, 1, "17:35")

    assert len(TEMAS_SUPORTADOS) == 4
    assert resolver_chave_tema("nao_existe") == "escuro"
    assert obter_paleta_tema("claro")["nome"] == TEMAS["claro"]["nome"]
    assert len(obter_cores_badge("PRONTO", TEMAS["escuro"])) == 2
    assert montar_watchlist_dtos([]) == []


def test_camada_presentation_zero_gui_e_zero_io_direto() -> None:
    raiz_pres = Path(__file__).resolve().parents[2] / "omnime" / "presentation"
    proibidos = {
        "tkinter", "customtkinter", "PySide6", "PIL",
        "sqlite3", "requests", "webbrowser", "preferencias_portateis",
    }
    arquivos = list(raiz_pres.rglob("*.py"))
    assert arquivos
    for arq in arquivos:
        arvore = ast.parse(arq.read_text(encoding="utf-8"))
        for node in ast.walk(arvore):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name.split(".")[0] not in proibidos, f"{arq}: import proibido {alias.name}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert node.module.split(".")[0] not in proibidos, f"{arq}: import proibido {node.module}"
