"""Testes unitarios da Etapa 4: PipelineEpisodiosService e OrquestradorOmnime."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock

from omnime.domain.enums import EpisodeStatus, RecapPolicy
from omnime.domain.models import (
    PlayerSessionStatus,
    PostProcessResult,
    ReleaseCandidate,
    SearchProfile,
    SeasonCatalogEntry,
    TrackedEpisode,
)
from omnime.orquestrador import OrquestradorOmnime
from omnime.repositories.sqlite_repository import RepositorioSqlite
from omnime.services.pipeline_episodios import PipelineEpisodiosService, sanitizar_nome_pasta


def _criar_dependencias_mock(tmp_path: Path):
    repo = RepositorioSqlite(str(tmp_path / "omnime_test.db"))
    metadata = MagicMock()
    indexer = MagicMock()
    downloader = MagicMock()
    post_processor = MagicMock()
    player = MagicMock()
    managed_qb = MagicMock()
    managed_qb.detectar_executavel.return_value = str(tmp_path / "qbittorrent.exe")
    managed_qb.encerrar_se_gerenciado.return_value = False
    eventos: list[tuple[str, object]] = []
    lib_dir = tmp_path / "Biblioteca"
    orq = OrquestradorOmnime(
        repo=repo,
        metadata=metadata,
        indexer=indexer,
        downloader=downloader,
        post_processor=post_processor,
        player=player,
        library_dir=str(lib_dir),
        managed_qbittorrent=managed_qb,
        on_event_callback=lambda ev, p: eventos.append((ev, p)),
    )
    return orq, repo, metadata, indexer, downloader, post_processor, player, lib_dir, eventos


def test_sanitizar_nome_pasta() -> None:
    assert sanitizar_nome_pasta('Re:Zero / Kara: "Hajimeru"?') == "Re Zero Kara Hajimeru"
    assert sanitizar_nome_pasta("   ...") == "Anime"


def test_sanitizar_nome_pasta_limita_titulo_longo_contra_max_path_windows() -> None:
    import os

    titulo_longo = (
        "Tsuihou Sareta Cheat Fuyo Majutsushi wa Kimama na Second Life wo Ouka Suru. "
        "Ore wa Buki dake ja Naku, Arayuru Mono ni Kyouka Point wo Fuyo Dekiru shi, "
        "Ore no Ishi de Itsudemo Kouka wo Kaijo Dekiru kedo, Nokotta Hitotachi Daijoubu"
    )
    pasta = sanitizar_nome_pasta(titulo_longo)
    assert len(pasta) <= 80
    assert not pasta.endswith((" ", "."))
    caminho_completo = os.path.join(
        "D:/Animes/temporada/BibliotecaOmnime_temp_downloads",
        pasta,
        "[SubsPlease] Chii Fuyo - 09 (1080p) [556D22F0].mkv",
    )
    assert len(caminho_completo) < 260
    assert sanitizar_nome_pasta(titulo_longo) == pasta
    assert sanitizar_nome_pasta(f"{titulo_longo} Season 2") != pasta
    assert sanitizar_nome_pasta("CON") != "CON"
    assert sanitizar_nome_pasta("nul") != "nul"
    assert sanitizar_nome_pasta("LPT1") != "LPT1"


def test_sincronizar_temporada_e_gerenciar_watchlist_com_recap(tmp_path: Path) -> None:
    orq, repo, metadata, *_ = _criar_dependencias_mock(tmp_path)
    agora = datetime.now(UTC)
    passado_ts = int((agora - timedelta(hours=2)).timestamp())
    futuro_ts = int((agora + timedelta(days=3)).timestamp())

    metadata.buscar_temporada.return_value = [
        SeasonCatalogEntry(
            anilist_id=154587,
            canonical_title="Sousou no Frieren",
            english_title="Frieren",
            aliases=("Sousou no Frieren", "Frieren"),
            episodes=28,
            studio="Madhouse",
            cover_url="https://exemplo.com/frieren.jpg",
            cover_local_path=None,
            airing_schedule=(
                {"episode": 13, "airingAt": passado_ts},
                {"episode": 13.5, "airingAt": passado_ts + 100},
                {"episode": 14, "airingAt": futuro_ts},
            ),
        )
    ]

    temporada = orq.sincronizar_temporada("FALL", 2026)
    assert len(temporada) == 1
    assert temporada[0].is_tracked is False

    perfil = SearchProfile(resolution="1080p", recap_policy=RecapPolicy.IGNORAR)
    orq.adicionar_a_watchlist(154587, perfil)

    # Recap .5 ignorado; ep 13 ja exibido entra em NA_JANELA_DE_BUSCA; ep 14 fica AGUARDANDO_EXIBICAO
    eps = repo.listar_episodios(anilist_id=154587)
    assert [e.episode_number for e in eps] == [13.0, 14.0]
    assert eps[0].status == EpisodeStatus.NA_JANELA_DE_BUSCA
    assert eps[1].status == EpisodeStatus.AGUARDANDO_EXIBICAO

    temporada_pos = orq.sincronizar_temporada("FALL", 2026)
    assert temporada_pos[0].is_tracked is True

    assert orq.atualizar_perfil_busca(154587, SearchProfile(resolution="720p")) is True
    obra_atualizada = repo.obter_obra(154587)
    assert obra_atualizada is not None and obra_atualizada.profile.resolution == "720p"
    assert orq.remover_da_watchlist(154587) is True
    assert repo.obter_obra(154587) is None


def test_ciclo_completo_cenario_a_copia_sem_remover_seeding(tmp_path: Path) -> None:
    orq, repo, metadata, indexer, downloader, post_processor, _player, lib_dir, _ = _criar_dependencias_mock(tmp_path)
    orq.adicionar_a_watchlist(
        139587,
        SearchProfile(preferred_groups=("SubsPlease",), resolution="1080p"),
        dados_obra={
            "canonical_title": "Tensei Shitara Ken Deshita",
            "aliases": ("TenKen",),
            "airing_schedule": [
                {"episode": 5, "airingAt": int((datetime.now(UTC) + timedelta(hours=1)).timestamp())},
            ],
        },
    )

    # 1. Promove episodio cujo horario de exibicao chegou
    futuro = datetime.now(UTC) + timedelta(hours=2)
    promovidos = orq.pipeline.promover_episodios_exibidos(agora_utc=futuro)
    assert len(promovidos) == 1
    assert promovidos[0].status == EpisodeStatus.NA_JANELA_DE_BUSCA

    # 2. Encontra release no Nyaa e envia ao qBittorrent
    hash_hex = "a" * 40
    indexer.obter_ultimos_lancamentos.return_value = [
        ReleaseCandidate(
            raw_title="[SubsPlease] Tensei Shitara Ken Deshita - 05 (1080p) [CRC].mkv",
            parsed_title="Tensei Shitara Ken Deshita",
            episode_number=5.0,
            is_recap=False,
            group="SubsPlease",
            resolution="1080p",
            codec="x264",
            magnet_url=f"magnet:?xt=urn:btih:{hash_hex}",
            torrent_hash=hash_hex,
            pub_date_utc="2026-11-15T12:00:00Z",
        )
    ]
    downloader.adicionar_torrent.return_value = hash_hex
    downloader.esta_concluido_para_processamento.return_value = False

    from omnime.services.caminhos_pipeline import obter_pasta_temp_downloads

    resumo1 = orq.executar_ciclo_scheduler(agora_utc=futuro)
    assert resumo1["buscados"] == 1
    esperado_temp = Path(obter_pasta_temp_downloads(str(lib_dir), "Tensei Shitara Ken Deshita"))
    assert downloader.adicionar_torrent.call_args.kwargs["save_path"] == str(esperado_temp)
    assert esperado_temp.is_dir()
    ep_baixando = repo.obter_episodio("139587:ep05")
    assert ep_baixando.status == EpisodeStatus.BAIXANDO
    assert ep_baixando.torrent_hash == hash_hex

    # 3. qBittorrent conclui em seeding e Tradutor retorna skipped_already_exists=True (Cenario A)
    seed_dir = tmp_path / "qb_downloads"
    seed_dir.mkdir(parents=True)
    raw_mkv = seed_dir / "TenKen_Ep05.mkv"
    raw_mkv.write_bytes(b"conteudo_mkv_original")

    downloader.esta_concluido_para_processamento.return_value = True
    downloader.obter_arquivo_principal.return_value = str(raw_mkv)
    post_processor.processar_episodio.return_value = PostProcessResult(
        success=True,
        exit_code=2,
        skipped_already_exists=True,
        should_retry=False,
        output_video_path=str(raw_mkv),
    )

    resumo2 = orq.executar_ciclo_scheduler()
    assert resumo2["processados"] == 1
    ep_pronto = repo.obter_episodio("139587:ep05")
    assert ep_pronto.status == EpisodeStatus.PRONTO_PARA_ASSISTIR
    esperado_lib = lib_dir / "Tensei Shitara Ken Deshita" / "TenKen_Ep05.mkv"
    assert ep_pronto.processed_file_path == str(esperado_lib)
    assert esperado_lib.is_file()
    assert raw_mkv.is_file()  # Garantia de integridade do arquivo em seeding!


def test_cenario_b_traducao_sucesso_e_retry_ate_erro(tmp_path: Path) -> None:
    repo = RepositorioSqlite(str(tmp_path / "retry.db"))
    indexer = MagicMock()
    downloader = MagicMock()
    post_processor = MagicMock()
    pipeline = PipelineEpisodiosService(
        repo=repo, indexer=indexer, downloader=downloader,
        post_processor=post_processor, library_dir=str(tmp_path / "Bib"), max_busca_retries=2,
    )
    repo.salvar_obra(10, "Obra Teste", SearchProfile())
    ep = TrackedEpisode(
        episode_id="10:ep01", anilist_id=10, episode_number=1.0,
        airing_at_utc="2026-11-15T10:00:00+00:00", status=EpisodeStatus.NA_JANELA_DE_BUSCA,
    )
    repo.salvar_episodio(ep)

    # Sem resultados no Nyaa -> 1a tentativa mantém na janela, 2a marca ATRASADO_OU_ERRO
    indexer.obter_ultimos_lancamentos.return_value = []
    indexer.buscar_por_termo.return_value = []

    res1 = pipeline.processar_janela_de_busca()
    assert res1[0].status == EpisodeStatus.NA_JANELA_DE_BUSCA and res1[0].retry_count == 1
    res2 = pipeline.processar_janela_de_busca()
    assert res2[0].status == EpisodeStatus.ATRASADO_OU_ERRO and res2[0].retry_count == 2

    # Cenario B: Traducao completa com exit code 0 gerando arquivo direto na biblioteca
    raw_file = tmp_path / "qb_ep2.mkv"
    raw_file.write_bytes(b"raw")
    saida_lib = tmp_path / "Bib" / "Obra Teste" / "Obra_Ep02_PT-BR.mkv"
    saida_lib.parent.mkdir(parents=True, exist_ok=True)
    saida_lib.write_bytes(b"remuxado")

    ep2 = TrackedEpisode(
        episode_id="10:ep02", anilist_id=10, episode_number=2.0,
        airing_at_utc="2026-11-15T10:00:00+00:00", status=EpisodeStatus.BAIXANDO, torrent_hash="b" * 40,
    )
    repo.salvar_episodio(ep2)
    downloader.esta_concluido_para_processamento.return_value = True
    downloader.obter_arquivo_principal.return_value = str(raw_file)
    post_processor.processar_episodio.return_value = PostProcessResult(
        success=True, exit_code=0, skipped_already_exists=False, should_retry=False,
        output_video_path=str(saida_lib),
    )

    finais = pipeline.processar_downloads_e_legendas()
    assert finais[0].status == EpisodeStatus.PRONTO_PARA_ASSISTIR
    assert finais[0].processed_file_path == str(saida_lib)


def test_reproducao_mpchc_retomada_e_checkin_85_por_cento(tmp_path: Path) -> None:
    orq, repo, _m, _i, downloader, post_processor, player, lib_dir, _ = _criar_dependencias_mock(tmp_path)
    video = lib_dir / "Frieren" / "Ep01.mkv"
    video.parent.mkdir(parents=True, exist_ok=True)
    video.write_bytes(b"video")

    repo.salvar_obra(154587, "Frieren", SearchProfile())
    repo.salvar_episodio(
        TrackedEpisode(
            episode_id="154587:ep01", anilist_id=154587, episode_number=1.0,
            airing_at_utc="2026-11-15T10:00:00+00:00",
            status=EpisodeStatus.PRONTO_PARA_ASSISTIR,
            processed_file_path=str(video),
        )
    )

    player.reproduzir.return_value = True
    assert orq.reproduzir_episodio("154587:ep01") is True
    player.reproduzir.assert_called_with(str(video), start_ms=0)
    assert repo.obter_episodio("154587:ep01").status == EpisodeStatus.EM_ANDAMENTO

    # Simula usuario pausando aos 49% (702s / 1420s)
    player.obter_status_reproducao.return_value = PlayerSessionStatus(
        is_running=False, filepath=str(video), position_ms=702000, duration_ms=1420000, state=0,
    )
    ep_parcial = orq.monitorar_sessao_player_ativa()
    assert ep_parcial is not None
    assert ep_parcial.playback_position_ms == 702000
    assert ep_parcial.is_watched is False
    assert ep_parcial.status == EpisodeStatus.EM_ANDAMENTO

    # Retomada continua exatamente de 702000ms (e from_beginning=True reinicia do 0)
    assert orq.reproduzir_episodio("154587:ep01", from_beginning=False) is True
    player.reproduzir.assert_called_with(str(video), start_ms=702000)

    # Avanca para >= 85% -> marca ASSISTIDO automaticamente
    player.obter_status_reproducao.return_value = PlayerSessionStatus(
        is_running=False, filepath=str(video), position_ms=1280000, duration_ms=1420000, state=0,
    )
    ep_concluido = orq.monitorar_sessao_player_ativa()
    assert ep_concluido.is_watched is True
    assert ep_concluido.status == EpisodeStatus.ASSISTIDO

    # Status de integracoes e encerramento limpo
    downloader.esta_online.return_value = True
    post_processor.esta_disponivel.return_value = True
    player.esta_disponivel.return_value = True
    status = orq.obter_status_sistema()
    assert status["qbittorrent_online"] is True
    assert status["scheduler_ativo"] is False
    orq.encerrar()


def test_busca_por_aliases_fallback_fansub_codec_e_validacao_arquivo_biblioteca(tmp_path: Path) -> None:
    """Reproduz busca via alias, fallback de grupo/codec, rejeicao de saida inexistente e auto-recuperacao."""
    orq, repo, _m, indexer, downloader, post_processor, _player, lib_dir, _ = _criar_dependencias_mock(tmp_path)

    # 1. Busca via alias e fallback de fansub/codec
    orq.adicionar_a_watchlist(
        186541,
        SearchProfile(preferred_groups=("SubsPlease",), resolution="1080p", codec="x264"),
        dados_obra={
            "canonical_title": "Titulo Longo Romaji Que Nao Tem No Nyaa",
            "aliases": ("Saikyosoubi",),
            "airing_schedule": [
                {"episode": 7, "airingAt": int((datetime.now(UTC) - timedelta(hours=1)).timestamp())},
            ],
        },
    )
    hash_alt = "c" * 40
    cand_alt = ReleaseCandidate(
        raw_title="[ASW] Saikyosoubi - 07 [1080p HEVC x265 10Bit][AAC]",
        parsed_title="Saikyosoubi",
        episode_number=7.0,
        is_recap=False,
        group="ASW",
        resolution="1080p",
        codec="x265",
        magnet_url=f"magnet:?xt=urn:btih:{hash_alt}",
        torrent_hash=hash_alt,
        pub_date_utc="2026-11-15T12:00:00Z",
    )
    indexer.obter_ultimos_lancamentos.return_value = []
    indexer.buscar_por_termo.side_effect = lambda termo, limit=50: [cand_alt] if termo == "Saikyosoubi" else []
    downloader.adicionar_torrent.return_value = hash_alt
    downloader.esta_concluido_para_processamento.return_value = False

    resumo = orq.executar_ciclo_scheduler()
    assert resumo["buscados"] == 1
    ep7 = repo.obter_episodio("186541:ep07")
    assert ep7 is not None and ep7.status == EpisodeStatus.BAIXANDO
    assert ep7.torrent_hash == hash_alt

    # 2. Rejeicao quando post_processor reporta sucesso mas o arquivo final nao existe na Biblioteca
    orq.adicionar_a_watchlist(
        206814,
        SearchProfile(),
        dados_obra={
            "canonical_title": "Dragon Ball Super: Beerus",
            "airing_schedule": [
                {"episode": 4, "airingAt": int((datetime.now(UTC) - timedelta(hours=1)).timestamp())},
            ],
        },
    )
    raw_dir = tmp_path / "qb_downloads"
    raw_dir.mkdir(parents=True, exist_ok=True)
    raw_mkv = raw_dir / "DBS_04.mkv"
    raw_mkv.write_bytes(b"video_mkv_valido")
    hash_dbs = "d" * 40
    repo.salvar_episodio(
        TrackedEpisode(
            episode_id="206814:ep04",
            anilist_id=206814,
            episode_number=4.0,
            airing_at_utc="2026-11-15T10:00:00+00:00",
            status=EpisodeStatus.BAIXANDO,
            torrent_hash=hash_dbs,
        )
    )
    downloader.esta_concluido_para_processamento.side_effect = lambda h: h == hash_dbs
    downloader.obter_arquivo_principal.return_value = str(raw_mkv)
    caminho_inexistente = str(lib_dir / "Dragon Ball Super Beerus" / "DBS_04.mkv")
    post_processor.processar_episodio.return_value = PostProcessResult(
        success=True,
        exit_code=0,
        skipped_already_exists=False,
        should_retry=False,
        output_video_path=caminho_inexistente,
    )
    orq.pipeline.processar_downloads_e_legendas()
    ep_pos_falso = repo.obter_episodio("206814:ep04")
    assert ep_pos_falso is not None
    assert ep_pos_falso.status != EpisodeStatus.PRONTO_PARA_ASSISTIR

    # 3. Auto-recuperacao de episodio marcado PRONTO_PARA_ASSISTIR cujo arquivo sumiu da Biblioteca
    repo.salvar_episodio(
        TrackedEpisode(
            episode_id="206814:ep04",
            anilist_id=206814,
            episode_number=4.0,
            airing_at_utc="2026-11-15T10:00:00+00:00",
            status=EpisodeStatus.PRONTO_PARA_ASSISTIR,
            torrent_hash=hash_dbs,
            raw_file_path=str(raw_mkv),
            processed_file_path=caminho_inexistente,
        )
    )
    post_processor.processar_episodio.return_value = PostProcessResult(
        success=True,
        exit_code=2,
        skipped_already_exists=True,
        should_retry=False,
        output_video_path=str(raw_mkv),
    )
    recuperados = orq.pipeline.processar_downloads_e_legendas()
    assert len(recuperados) >= 1
    ep_rec = repo.obter_episodio("206814:ep04")
    assert ep_rec is not None and ep_rec.status == EpisodeStatus.PRONTO_PARA_ASSISTIR
    assert ep_rec.processed_file_path and Path(ep_rec.processed_file_path).is_file()
    orq.encerrar()


def test_cache_temporada_em_disco_catalogo(tmp_path: Path) -> None:
    """Valida persistencia e recarga rapida de temporada_cache.json com is_tracked atualizado."""
    orq, repo, metadata, *_ = _criar_dependencias_mock(tmp_path)
    capas_dir = tmp_path / "cache_capas"
    capas_dir.mkdir(parents=True)
    orq.definir_capas_dir(str(capas_dir))
    metadata.buscar_temporada.return_value = [
        SeasonCatalogEntry(
            anilist_id=154587,
            canonical_title="Sousou no Frieren",
            aliases=("Sousou no Frieren",),
            episodes=28,
            studio="Madhouse",
            cover_url="https://exemplo.com/frieren.jpg",
            cover_local_path=None,
            airing_schedule=(),
        )
    ]
    orq.sincronizar_temporada("FALL", 2026)
    assert (capas_dir / "temporada_cache.json").is_file()

    repo.salvar_obra(154587, "Sousou no Frieren", SearchProfile())
    cache_itens = orq.catalogo.carregar_temporada_cache()
    assert len(cache_itens) == 1
    assert cache_itens[0].is_tracked is True
    orq.encerrar()


def test_adicionar_anime_a_partir_do_episodio_inicial(tmp_path: Path) -> None:
    """Episodios anteriores ao episodio inicial escolhido nascem ASSISTIDO; os seguintes aguardam busca."""
    orq, repo, *_ = _criar_dependencias_mock(tmp_path)
    ts_passado = int((datetime.now(UTC) - timedelta(hours=2)).timestamp())

    orq.adicionar_a_watchlist(
        555001,
        SearchProfile(start_from_episode=3),
        dados_obra={
            "canonical_title": "Anime Teste Episodio Inicial",
            "airing_schedule": [
                {"episode": 1, "airingAt": ts_passado - 300},
                {"episode": 2, "airingAt": ts_passado - 200},
                {"episode": 3, "airingAt": ts_passado - 100},
                {"episode": 4, "airingAt": ts_passado},
            ],
        },
    )
    eps = {e.episode_id: e for e in repo.listar_episodios(anilist_id=555001)}
    assert eps["555001:ep01"].status == EpisodeStatus.ASSISTIDO and eps["555001:ep01"].is_watched is True
    assert eps["555001:ep02"].status == EpisodeStatus.ASSISTIDO and eps["555001:ep02"].is_watched is True
    assert eps["555001:ep03"].status == EpisodeStatus.NA_JANELA_DE_BUSCA and eps["555001:ep03"].is_watched is False
    assert eps["555001:ep04"].status == EpisodeStatus.NA_JANELA_DE_BUSCA and eps["555001:ep04"].is_watched is False

    # Ao editar perfil avancando start_from_episode para 4, ep 03 passa para ASSISTIDO
    assert orq.atualizar_perfil_busca(555001, SearchProfile(start_from_episode=4)) is True
    ep3_atual = repo.obter_episodio("555001:ep03")
    ep4_atual = repo.obter_episodio("555001:ep04")
    assert ep3_atual is not None and ep3_atual.status == EpisodeStatus.ASSISTIDO and ep3_atual.is_watched is True
    assert ep4_atual is not None and ep4_atual.status == EpisodeStatus.NA_JANELA_DE_BUSCA
    assert repo.obter_obra(555001).profile.start_from_episode == 4

    # Ao reduzir start_from_episode para 2, ep 02 e ep 03 (sem arquivo processado) revertem para NA_JANELA_DE_BUSCA
    assert orq.atualizar_perfil_busca(555001, SearchProfile(start_from_episode=2)) is True
    assert repo.obter_episodio("555001:ep01").status == EpisodeStatus.ASSISTIDO
    assert repo.obter_episodio("555001:ep02").status == EpisodeStatus.NA_JANELA_DE_BUSCA
    assert repo.obter_episodio("555001:ep02").is_watched is False
    assert repo.obter_episodio("555001:ep03").status == EpisodeStatus.NA_JANELA_DE_BUSCA
    assert repo.obter_episodio("555001:ep03").is_watched is False
    orq.encerrar()


def test_sincronizar_temporada_atualiza_total_episodes_e_airing_at_utc(tmp_path: Path) -> None:
    """Regressao MED-02: sincronizar_temporada atualiza total_episodes e airing_at_utc de AGUARDANDO_EXIBICAO."""
    orq, repo, metadata, *_ = _criar_dependencias_mock(tmp_path)
    agora = datetime.now(UTC)
    futuro_1 = int((agora + timedelta(days=2)).timestamp())
    futuro_2 = int((agora + timedelta(days=5)).timestamp())

    orq.adicionar_a_watchlist(
        154587,
        SearchProfile(),
        dados_obra={
            "canonical_title": "Sousou no Frieren",
            "episodes": 12,
            "airing_schedule": [{"episode": 2, "airingAt": futuro_1}],
        },
    )
    assert repo.obter_obra(154587).total_episodes == 12
    ep_antes = repo.obter_episodio("154587:ep02")
    assert ep_antes.status == EpisodeStatus.AGUARDANDO_EXIBICAO

    metadata.buscar_temporada.return_value = [
        SeasonCatalogEntry(
            anilist_id=154587,
            canonical_title="Sousou no Frieren",
            episodes=28,
            airing_schedule=({"episode": 2, "airingAt": futuro_2},),
        )
    ]
    orq.sincronizar_temporada("FALL", 2026)

    assert repo.obter_obra(154587).total_episodes == 28
    ep_depois = repo.obter_episodio("154587:ep02")
    assert ep_depois.airing_at_utc == datetime.fromtimestamp(float(futuro_2), tz=UTC).isoformat()
    orq.encerrar()


def test_forcar_traducao_renomeia_antigo_antes_e_exclui_apos_sucesso(tmp_path: Path) -> None:
    """Regressao: ao retraduzir, renomeia o arquivo com legenda errada antes e so exclui apos criar o novo."""
    orq, repo, _m, _i, _d, post_processor, _p, lib_dir, eventos = _criar_dependencias_mock(tmp_path)
    repo.salvar_obra(186541, "Mezametara Saikyou Soubi", SearchProfile(target_subtitle_lang="pt-br"))

    pasta_seed = tmp_path / "Downloads"
    pasta_seed.mkdir(parents=True)
    raw_mkv = pasta_seed / "[SubsPlease] Saikyosoubi - 07.mkv"
    raw_mkv.write_bytes(b"raw-video")

    pasta_anime = lib_dir / "Mezametara Saikyou Soubi"
    pasta_anime.mkdir(parents=True)
    arquivo_errado = pasta_anime / "[SubsPlease] Saikyosoubi - 07_PT.mkv"
    arquivo_errado.write_bytes(b"legenda-errada")

    repo.salvar_episodio(
        TrackedEpisode(
            episode_id="186541:ep07",
            anilist_id=186541,
            episode_number=7.0,
            airing_at_utc="2026-11-15T10:00:00+00:00",
            status=EpisodeStatus.PRONTO_PARA_ASSISTIR,
            raw_file_path=str(raw_mkv),
            processed_file_path=str(arquivo_errado),
        )
    )

    esperado_renomeado = pasta_anime / "[SubsPlease] Saikyosoubi - 07_PT_legenda_errada.mkv"

    def _simular_tradutor(req):
        assert req.skip_if_target_exists is False
        assert req.input_mkv_path == str(raw_mkv)
        # Antes de gerar o novo, o arquivo antigo ja deve estar renomeado (sem conflito de mesmo nome)
        assert not arquivo_errado.exists()
        assert esperado_renomeado.is_file()
        arquivo_errado.write_bytes(b"legenda-pt-corrigida")
        return PostProcessResult(
            success=True,
            exit_code=0,
            skipped_already_exists=False,
            should_retry=False,
            output_video_path=str(arquivo_errado),
        )

    post_processor.processar_episodio.side_effect = _simular_tradutor

    atualizado = orq.forcar_traducao_episodio("186541:ep07")
    assert atualizado is not None
    assert atualizado.status == EpisodeStatus.PRONTO_PARA_ASSISTIR
    assert atualizado.processed_file_path == str(arquivo_errado)
    assert arquivo_errado.is_file()
    assert arquivo_errado.read_bytes() == b"legenda-pt-corrigida"
    assert not esperado_renomeado.exists()
    assert raw_mkv.is_file()
    assert any(ev == "episodio_atualizado" for ev, _ in eventos)
    orq.encerrar()


def test_forcar_traducao_sem_raw_usa_renomeado_e_limpa_nome_final(tmp_path: Path) -> None:
    """Quando o torrent bruto nao existe mais, retraduz o arquivo renomeado e limpa o marcador do nome final."""
    orq, repo, _m, _i, downloader, post_processor, _p, lib_dir, _ = _criar_dependencias_mock(tmp_path)
    repo.salvar_obra(186541, "Mezametara Saikyou Soubi", SearchProfile(target_subtitle_lang="pt-br"))
    downloader.obter_arquivo_principal.return_value = None

    pasta_anime = lib_dir / "Mezametara Saikyou Soubi"
    pasta_anime.mkdir(parents=True)
    arquivo_errado = pasta_anime / "Saikyosoubi_07_PT-BR.mkv"
    arquivo_errado.write_bytes(b"legenda-ingles-errada")

    repo.salvar_episodio(
        TrackedEpisode(
            episode_id="186541:ep07",
            anilist_id=186541,
            episode_number=7.0,
            airing_at_utc="2026-11-15T10:00:00+00:00",
            status=EpisodeStatus.PRONTO_PARA_ASSISTIR,
            raw_file_path=None,
            processed_file_path=str(arquivo_errado),
        )
    )

    esperado_renomeado = pasta_anime / "Saikyosoubi_07_PT-BR_legenda_errada.mkv"
    saida_tradutor = pasta_anime / "Saikyosoubi_07_PT-BR_legenda_errada_PT.mkv"
    esperado_final = pasta_anime / "Saikyosoubi_07_PT.mkv"

    def _simular_tradutor(req):
        assert req.skip_if_target_exists is False
        assert req.input_mkv_path == str(esperado_renomeado)
        assert esperado_renomeado.is_file()
        saida_tradutor.write_bytes(b"legenda-pt-corrigida")
        return PostProcessResult(
            success=True,
            exit_code=0,
            skipped_already_exists=False,
            should_retry=False,
            output_video_path=str(saida_tradutor),
        )

    post_processor.processar_episodio.side_effect = _simular_tradutor

    atualizado = orq.forcar_traducao_episodio("186541:ep07")
    assert atualizado is not None
    assert atualizado.status == EpisodeStatus.PRONTO_PARA_ASSISTIR
    assert atualizado.processed_file_path == str(esperado_final)
    assert esperado_final.is_file()
    assert esperado_final.read_bytes() == b"legenda-pt-corrigida"
    assert not esperado_renomeado.exists()
    assert not saida_tradutor.exists()
    assert not arquivo_errado.exists()
    orq.encerrar()


def test_forcar_traducao_falha_restaura_arquivo_renomeado_sem_perda(tmp_path: Path) -> None:
    """Se a retraducao falhar, restaura o arquivo renomeado ao nome original e preserva no banco."""
    orq, repo, _m, _i, downloader, post_processor, _p, lib_dir, _ = _criar_dependencias_mock(tmp_path)
    repo.salvar_obra(186541, "Mezametara Saikyou Soubi", SearchProfile(target_subtitle_lang="pt-br"))
    downloader.obter_arquivo_principal.return_value = None

    pasta_anime = lib_dir / "Mezametara Saikyou Soubi"
    pasta_anime.mkdir(parents=True)
    arquivo_original = pasta_anime / "Saikyosoubi_07_PT-BR.mkv"
    arquivo_original.write_bytes(b"conteudo-preservado")

    repo.salvar_episodio(
        TrackedEpisode(
            episode_id="186541:ep07",
            anilist_id=186541,
            episode_number=7.0,
            airing_at_utc="2026-11-15T10:00:00+00:00",
            status=EpisodeStatus.PRONTO_PARA_ASSISTIR,
            raw_file_path=None,
            processed_file_path=str(arquivo_original),
        )
    )

    post_processor.processar_episodio.return_value = PostProcessResult(
        success=False,
        exit_code=1,
        skipped_already_exists=False,
        should_retry=False,
        output_video_path=None,
        error_message="Falha simulada na retraducao",
    )

    atualizado = orq.forcar_traducao_episodio("186541:ep07")
    assert atualizado is not None
    assert atualizado.status == EpisodeStatus.ATRASADO_OU_ERRO
    assert atualizado.error_message == "Falha simulada na retraducao"
    assert atualizado.processed_file_path == str(arquivo_original)
    assert arquivo_original.is_file()
    assert arquivo_original.read_bytes() == b"conteudo-preservado"
    assert not (pasta_anime / "Saikyosoubi_07_PT-BR_legenda_errada.mkv").exists()
    orq.encerrar()
