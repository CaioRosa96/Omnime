"""Testes de regressao garantindo que episodios futuros nao sejam buscados antes da exibicao."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock
import pytest

from omnime.contratos_ui import EpisodeViewDTO, SearchProfileDTO
from omnime.domain.enums import EpisodeStatus, ModoDownload
from omnime.domain.models import SearchProfile, SeasonCatalogEntry, TrackedEpisode
from omnime.orquestrador import OrquestradorOmnime
from omnime.repositories.sqlite_repository import RepositorioSqlite
from omnime.services.gerenciador_on_demand import GerenciadorOnDemand
from omnime.ui.ctk.card_episodio import CardEpisodio
from omnime.ui.ctk.modal_perfil_anime import ModalPerfilAnime


def _criar_orquestrador(tmp_path: Path) -> tuple[OrquestradorOmnime, RepositorioSqlite, MagicMock, MagicMock]:
    repo = RepositorioSqlite(str(tmp_path / "omnime_bloqueio.db"))
    metadata = MagicMock()
    metadata.obter_calendario_obra.return_value = None
    indexer = MagicMock()
    downloader = MagicMock()
    post_processor = MagicMock()
    player = MagicMock()
    orq = OrquestradorOmnime(
        repo=repo,
        metadata=metadata,
        indexer=indexer,
        downloader=downloader,
        post_processor=post_processor,
        player=player,
        library_dir=str(tmp_path / "Biblioteca"),
    )
    return orq, repo, metadata, indexer


def test_regra_carencia_30_minutos_pos_exibicao() -> None:
    """Episodio so e liberado para busca apos o horario oficial + 30 minutos de carencia."""
    from omnime.domain.formatadores import (
        CARENCIA_POS_EXIBICAO_MINUTOS,
        episodio_liberado_para_busca,
    )

    assert CARENCIA_POS_EXIBICAO_MINUTOS == 30
    agora = datetime(2026, 11, 22, 18, 0, 0, tzinfo=timezone.utc)

    assert episodio_liberado_para_busca((agora + timedelta(minutes=10)).isoformat(), agora_utc=agora) is False
    assert episodio_liberado_para_busca(agora.isoformat(), agora_utc=agora) is False
    assert episodio_liberado_para_busca((agora - timedelta(minutes=29)).isoformat(), agora_utc=agora) is False
    assert episodio_liberado_para_busca((agora - timedelta(minutes=30)).isoformat(), agora_utc=agora) is True
    assert episodio_liberado_para_busca((agora - timedelta(minutes=45)).isoformat(), agora_utc=agora) is True


def test_inicializar_faixa_e_on_demand_respeita_calendario_futuro(tmp_path: Path) -> None:
    """Modos FAIXA e ON_DEMAND devem respeitar airing_schedule e nao fabricar episodios futuros."""
    agora = datetime(2026, 11, 22, 18, 0, 0, tzinfo=timezone.utc)
    ts_ep8 = int((agora - timedelta(hours=2)).timestamp())
    ts_ep9 = int((agora + timedelta(days=6)).timestamp())
    ts_ep10 = int((agora + timedelta(days=13)).timestamp())
    schedule = [
        {"episode": 8, "airingAt": ts_ep8},
        {"episode": 9, "airingAt": ts_ep9},
        {"episode": 10, "airingAt": ts_ep10},
    ]

    # 1. FAIXA (8..12) com obra RELEASING e calendario ate ep 10
    repo_faixa = RepositorioSqlite(str(tmp_path / "faixa.db"))
    perfil_faixa = SearchProfile(modo_download=ModoDownload.FAIXA, faixa_inicio=8, faixa_fim=12)
    repo_faixa.salvar_obra(202250, "Kashita Maryoku", perfil_faixa, total_episodes=12)
    GerenciadorOnDemand.inicializar_episodios_obra(
        anilist_id=202250,
        total_episodes=12,
        profile=perfil_faixa,
        repo=repo_faixa,
        airing_schedule=schedule,
        media_status="RELEASING",
        next_episode_number=9,
        agora_utc=agora,
    )
    eps_faixa = {int(e.episode_number): e for e in repo_faixa.listar_episodios(anilist_id=202250)}
    assert eps_faixa[8].status == EpisodeStatus.NA_JANELA_DE_BUSCA
    assert eps_faixa[9].status == EpisodeStatus.AGUARDANDO_EXIBICAO
    assert eps_faixa[10].status == EpisodeStatus.AGUARDANDO_EXIBICAO
    assert eps_faixa[9].airing_at_utc == datetime.fromtimestamp(ts_ep9, tz=timezone.utc).isoformat()
    assert eps_faixa[10].airing_at_utc == datetime.fromtimestamp(ts_ep10, tz=timezone.utc).isoformat()
    assert 11 not in eps_faixa and 12 not in eps_faixa

    # 2. ON_DEMAND (start=8, janela=3)
    repo_od = RepositorioSqlite(str(tmp_path / "od.db"))
    perfil_od = SearchProfile(modo_download=ModoDownload.ON_DEMAND, start_from_episode=8, on_demand_janela=3)
    repo_od.salvar_obra(202251, "Kashita Maryoku", perfil_od, total_episodes=12)
    GerenciadorOnDemand.inicializar_episodios_obra(
        anilist_id=202251,
        total_episodes=12,
        profile=perfil_od,
        repo=repo_od,
        airing_schedule=schedule,
        media_status="RELEASING",
        next_episode_number=9,
        agora_utc=agora,
    )
    eps_od = {int(e.episode_number): e for e in repo_od.listar_episodios(anilist_id=202251)}
    assert eps_od[8].status == EpisodeStatus.NA_JANELA_DE_BUSCA
    assert eps_od[9].status == EpisodeStatus.AGUARDANDO_EXIBICAO
    assert eps_od[10].status == EpisodeStatus.AGUARDANDO_EXIBICAO


def test_avancar_janela_on_demand_nao_cria_nem_promove_episodios_futuros(tmp_path: Path) -> None:
    """verificar_e_avancar_janela nao deve promover futuros nem criar sinteticos acima deles."""
    agora = datetime(2026, 11, 22, 18, 0, 0, tzinfo=timezone.utc)
    repo1 = RepositorioSqlite(str(tmp_path / "od_fut.db"))
    perfil = SearchProfile(modo_download=ModoDownload.ON_DEMAND, on_demand_janela=3)
    repo1.salvar_obra(202250, "Kashita Maryoku", perfil, total_episodes=12)
    repo1.salvar_episodio(
        TrackedEpisode("202250:ep08", 202250, 8.0, (agora - timedelta(days=1)).isoformat(), status=EpisodeStatus.ASSISTIDO, is_watched=True)
    )
    for num in range(9, 13):
        repo1.salvar_episodio(
            TrackedEpisode(
                f"202250:ep{num:02d}",
                202250,
                float(num),
                (agora + timedelta(days=6 * (num - 8))).isoformat(),
                status=EpisodeStatus.AGUARDANDO_EXIBICAO,
            )
        )

    novos = GerenciadorOnDemand.verificar_e_avancar_janela(202250, repo1, agora_utc=agora)
    assert novos == []
    eps1 = repo1.listar_episodios(anilist_id=202250)
    assert len(eps1) == 5
    assert all(e.status == EpisodeStatus.AGUARDANDO_EXIBICAO for e in eps1 if e.episode_number >= 9)

    # Cenario com lacuna entre ja exibidos (1..8) e futuros cadastrados (9..12): avanca ate 3 e 4 sem tocar >= 9
    repo2 = RepositorioSqlite(str(tmp_path / "od_lacuna.db"))
    repo2.salvar_obra(202252, "Obra Lacuna", perfil, total_episodes=12)
    repo2.salvar_episodio(
        TrackedEpisode("202252:ep01", 202252, 1.0, (agora - timedelta(days=50)).isoformat(), status=EpisodeStatus.ASSISTIDO, is_watched=True)
    )
    repo2.salvar_episodio(
        TrackedEpisode("202252:ep02", 202252, 2.0, (agora - timedelta(days=43)).isoformat(), status=EpisodeStatus.EM_ANDAMENTO, is_watched=False)
    )
    for num in range(9, 13):
        repo2.salvar_episodio(
            TrackedEpisode(
                f"202252:ep{num:02d}",
                202252,
                float(num),
                (agora + timedelta(days=num)).isoformat(),
                status=EpisodeStatus.AGUARDANDO_EXIBICAO,
            )
        )
    avancados = GerenciadorOnDemand.verificar_e_avancar_janela(202252, repo2, agora_utc=agora)
    assert [int(e.episode_number) for e in avancados] == [3, 4]
    assert all(e.episode_number < 9 for e in avancados)


def test_sincronizar_temporada_auto_cura_futuros_em_busca_ou_erro_e_2_cours(tmp_path: Path) -> None:
    """sincronizar_temporada deve reverter futuros em erro/busca para AGUARDANDO_EXIBICAO e curar 2-cours."""
    orq, repo, metadata, _ = _criar_orquestrador(tmp_path)
    agora = datetime.now(timezone.utc)
    ts_fut_9 = int((agora + timedelta(days=5)).timestamp())
    ts_fut_10 = int((agora + timedelta(days=12)).timestamp())
    ts_fut_22 = int((agora + timedelta(days=7)).timestamp())

    # Obra da temporada atual (202250) com ep 9 em ATRASADO_OU_ERRO e ep 10 em NA_JANELA_DE_BUSCA
    repo.salvar_obra(202250, "Kashita Maryoku", SearchProfile(), total_episodes=12)
    repo.salvar_episodio(
        TrackedEpisode(
            "202250:ep09", 202250, 9.0, agora.isoformat(),
            status=EpisodeStatus.ATRASADO_OU_ERRO, retry_count=10, error_message="Nenhum release encontrado",
        )
    )
    repo.salvar_episodio(
        TrackedEpisode(
            "202250:ep10", 202250, 10.0, agora.isoformat(),
            status=EpisodeStatus.NA_JANELA_DE_BUSCA, retry_count=8, error_message="Nenhum release encontrado",
        )
    )

    # Obra 2-cours (180136) ausente da temporada atual, curada via obter_calendario_obra
    repo.salvar_obra(180136, "Tsuihou Sareta Tensei Juukishi", SearchProfile(modo_download=ModoDownload.FAIXA, faixa_inicio=21, faixa_fim=26), total_episodes=26)
    repo.salvar_episodio(
        TrackedEpisode(
            "180136:ep22", 180136, 22.0, agora.isoformat(),
            status=EpisodeStatus.ATRASADO_OU_ERRO, retry_count=10, error_message="Nenhum release encontrado",
        )
    )

    metadata.buscar_temporada.return_value = [
        SeasonCatalogEntry(
            anilist_id=202250,
            canonical_title="Kashita Maryoku",
            episodes=12,
            status="RELEASING",
            airing_schedule=(
                {"episode": 9, "airingAt": ts_fut_9},
                {"episode": 10, "airingAt": ts_fut_10},
            ),
        )
    ]
    metadata.obter_calendario_obra.side_effect = lambda aid: (
        {
            "anilist_id": 180136,
            "episodes": 26,
            "status": "RELEASING",
            "airing_schedule": [{"episode": 22, "airingAt": ts_fut_22}],
        }
        if int(aid) == 180136
        else None
    )

    orq.sincronizar_temporada("FALL", 2026)

    ep9 = repo.obter_episodio("202250:ep09")
    ep10 = repo.obter_episodio("202250:ep10")
    ep22 = repo.obter_episodio("180136:ep22")

    assert ep9 is not None and ep9.status == EpisodeStatus.AGUARDANDO_EXIBICAO
    assert ep9.retry_count == 0 and ep9.error_message is None
    assert ep9.airing_at_utc == datetime.fromtimestamp(ts_fut_9, tz=timezone.utc).isoformat()

    assert ep10 is not None and ep10.status == EpisodeStatus.AGUARDANDO_EXIBICAO
    assert ep10.retry_count == 0 and ep10.error_message is None
    assert ep10.airing_at_utc == datetime.fromtimestamp(ts_fut_10, tz=timezone.utc).isoformat()

    assert ep22 is not None and ep22.status == EpisodeStatus.AGUARDANDO_EXIBICAO
    assert ep22.retry_count == 0 and ep22.error_message is None
    assert ep22.airing_at_utc == datetime.fromtimestamp(ts_fut_22, tz=timezone.utc).isoformat()
    orq.encerrar()


def test_pipeline_bloqueia_busca_episodio_futuro_ou_dentro_da_carencia(tmp_path: Path) -> None:
    """processar_janela_de_busca e buscar_e_enfileirar_episodio bloqueiam futuros e carencia < 30 min."""
    orq, repo, _, indexer = _criar_orquestrador(tmp_path)
    agora = datetime(2026, 11, 22, 18, 0, 0, tzinfo=timezone.utc)
    repo.salvar_obra(202250, "Kashita Maryoku", SearchProfile(), total_episodes=12)

    ep_carencia = TrackedEpisode(
        "202250:ep08", 202250, 8.0, (agora - timedelta(minutes=10)).isoformat(),
        status=EpisodeStatus.NA_JANELA_DE_BUSCA, retry_count=2, error_message="erro antigo",
    )
    ep_futuro = TrackedEpisode(
        "202250:ep09", 202250, 9.0, (agora + timedelta(days=2)).isoformat(),
        status=EpisodeStatus.NA_JANELA_DE_BUSCA, retry_count=1, error_message="erro antigo",
    )
    repo.salvar_episodio(ep_carencia)
    repo.salvar_episodio(ep_futuro)

    resultado = orq.pipeline.processar_janela_de_busca(agora_utc=agora)

    indexer.obter_ultimos_lancamentos.assert_not_called()
    indexer.buscar_por_termo.assert_not_called()
    assert len(resultado) == 2
    for ep_res in resultado:
        assert ep_res.status == EpisodeStatus.AGUARDANDO_EXIBICAO
        assert ep_res.retry_count == 0
        assert ep_res.error_message is None

    # Chamada direta a buscar_e_enfileirar_episodio tambem bloqueia
    ep_futuro_banco = repo.obter_episodio("202250:ep09")
    assert ep_futuro_banco is not None
    retorno_direto = orq.pipeline.buscar_e_enfileirar_episodio(ep_futuro_banco, agora_utc=agora)
    indexer.buscar_por_termo.assert_not_called()
    assert retorno_direto.status == EpisodeStatus.AGUARDANDO_EXIBICAO
    orq.encerrar()


def test_desmarcar_assistido_em_episodio_futuro_volta_para_aguardando(tmp_path: Path) -> None:
    """Desmarcar assistido de episodio nao exibido deve voltar para AGUARDANDO_EXIBICAO."""
    orq, repo, *_ = _criar_orquestrador(tmp_path)
    futuro_iso = (datetime.now(timezone.utc) + timedelta(days=5)).isoformat()
    repo.salvar_obra(202250, "Kashita Maryoku", SearchProfile(), total_episodes=12)
    repo.salvar_episodio(
        TrackedEpisode(
            "202250:ep09", 202250, 9.0, futuro_iso,
            status=EpisodeStatus.ASSISTIDO, is_watched=True, processed_file_path=None,
        )
    )

    desmarcado = orq.alternar_episodio_assistido("202250:ep09", False)
    assert desmarcado is not None
    assert desmarcado.status == EpisodeStatus.AGUARDANDO_EXIBICAO
    assert desmarcado.is_watched is False
    orq.encerrar()


def test_modal_perfil_preserva_modo_download_e_card_aguardando_desabilita_botao(shared_tk_root) -> None:
    """ModalPerfilAnime preserva modo ON_DEMAND/FAIXA e CardEpisodio bloqueia botao em AGUARDANDO."""
    if shared_tk_root is None:
        pytest.skip("Ambiente sem servidor grafico")

    perfil_orig = SearchProfileDTO(
        modo_download="ON_DEMAND",
        on_demand_janela=3,
        faixa_inicio=5,
        faixa_fim=12,
    )
    modal = ModalPerfilAnime(shared_tk_root, 202250, "Kashita Maryoku", initial_profile=perfil_orig)
    try:
        construido = modal.obter_perfil_construido()
        assert construido.modo_download == "ON_DEMAND"
        assert construido.on_demand_janela == 3
        assert construido.faixa_inicio == 5
        assert construido.faixa_fim == 12
    finally:
        modal.destroy()

    for st in ("AGUARDANDO", "AGUARDANDO_EXIBICAO"):
        dto = EpisodeViewDTO(
            episode_id="202250:ep09",
            anilist_id=202250,
            episode_number=9.0,
            title="Episodio 09",
            airing_at_local_str="Sab 28/11 13:30",
            status=st,
        )
        card = CardEpisodio(shared_tk_root, dto=dto, on_search_now=MagicMock())
        try:
            assert card.btn_primario.cget("text") == "Aguardando Exibição"
            assert card.btn_primario.cget("state") == "disabled"
        finally:
            card.destroy()
