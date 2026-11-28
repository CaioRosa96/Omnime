"""Testes unitarios deterministicos do modo Zero-Config, INI, PBKDF2 e pipeline."""
from __future__ import annotations

import base64
import json
from pathlib import Path
from unittest.mock import MagicMock

from omnime.detector_ferramentas import DetectorFerramentas
from omnime.domain.enums import EpisodeStatus, ModoDownload
from omnime.domain.models import SearchProfile, TrackedEpisode
from omnime.infra.config_store import EnvJsonConfigStore
from omnime.infra.qbittorrent_ini import (
    garantir_configuracao_ini_qbittorrent,
    ler_linhas_ini_qt,
    ler_valor_chave_ini,
    obter_caminho_ini_perfil,
)
from omnime.infra.qbittorrent_pbkdf2 import (
    gerar_hash_pbkdf2_qbittorrent,
    gerar_senha_webui,
    validar_hash_pbkdf2_qbittorrent,
)
from omnime.infra.qbittorrent_process_manager import (
    PORTA_WEBUI_PADRAO,
    QBittorrentProcessManager,
)
from omnime.preferencias_portateis import PreferenciasPortateis
from omnime.services.diagnostico_sistema import coletar_diagnostico_sistema
from omnime.services.pipeline_episodios import PipelineEpisodiosService
from tests.fakes import FakeDownloader, FakeIndexer, FakePostProcessor, FakeRepository


def test_pbkdf2_qbittorrent_formato_e_validacao() -> None:
    senha = gerar_senha_webui()
    assert len(senha) >= 20
    h1 = gerar_hash_pbkdf2_qbittorrent(senha)
    h2 = gerar_hash_pbkdf2_qbittorrent(senha)
    assert h1 != h2
    assert h1.startswith("@ByteArray(") and h1.endswith(")")
    salt_b64, key_b64 = h1[len("@ByteArray(") : -1].split(":", 1)
    assert len(base64.b64decode(salt_b64)) == 16
    assert len(base64.b64decode(key_b64)) == 64
    assert validar_hash_pbkdf2_qbittorrent(senha, f'"{h1}"') is True
    assert validar_hash_pbkdf2_qbittorrent("errada", h1) is False


def test_qbittorrent_ini_atomico_preserva_secoes_e_grava_legal_notice(tmp_path: Path) -> None:
    perfil = tmp_path / "qbittorrent_profile"
    ini_path = Path(obter_caminho_ini_perfil(str(perfil)))
    ini_path.parent.mkdir(parents=True, exist_ok=True)
    ini_path.write_text(
        "# Comentario original\n"
        "[BitTorrent]\n"
        "Session\\Port=51234\n"
        "[Preferences]\n"
        "WebUI\\Port=8080\n"
        "CustomKey=ValorPreservado\n",
        encoding="utf-8",
    )

    hash_val = gerar_hash_pbkdf2_qbittorrent("SenhaForte123!")
    gravado = garantir_configuracao_ini_qbittorrent(
        str(perfil), porta_webui=18080, usuario="omnime", hash_pbkdf2=hash_val
    )
    assert Path(gravado) == ini_path
    linhas = ler_linhas_ini_qt(gravado)
    assert "# Comentario original" in linhas
    assert ler_valor_chave_ini(linhas, "LegalNotice", "Accepted") == "true"
    assert ler_valor_chave_ini(linhas, "Preferences", r"WebUI\Address") == "127.0.0.1"
    assert ler_valor_chave_ini(linhas, "Preferences", r"WebUI\UseUPnP") == "false"
    assert ler_valor_chave_ini(linhas, "Preferences", r"WebUI\Port") == "18080"
    assert ler_valor_chave_ini(linhas, "Preferences", r"WebUI\Username") == "omnime"
    assert ler_valor_chave_ini(linhas, "Preferences", "CustomKey") == "ValorPreservado"
    assert ler_valor_chave_ini(linhas, "Preferences", r"General\StartMinimized") == "true"
    assert ler_valor_chave_ini(linhas, "Application", "CheckForUpdates") == "false"
    assert ler_valor_chave_ini(linhas, "BitTorrent", r"Session\Port") == "51234"


def test_process_manager_porta_fallback_auto_start_cooldown_e_shutdown(tmp_path: Path) -> None:
    exe = tmp_path / "bin" / "qbittorrent" / "qbittorrent.exe"
    exe.parent.mkdir(parents=True, exist_ok=True)
    exe.write_bytes(b"MZ")

    tempo = [0.0]

    def _relogio() -> float:
        return tempo[0]

    def _sleep(seg: float) -> None:
        tempo[0] += seg

    cmds_lancados: list[list[str]] = []
    proc_fake = MagicMock()
    proc_fake.poll.return_value = None

    def _popen(cmd: list[str]) -> MagicMock:
        cmds_lancados.append(cmd)
        return proc_fake

    mgr = QBittorrentProcessManager(
        detector=DetectorFerramentas(str(tmp_path)),
        popen_factory=_popen,
        verificador_porta=lambda p: p != PORTA_WEBUI_PADRAO,
        relogio=_relogio,
        sleeper=_sleep,
        timeout_inicio_segundos=2.0,
        cooldown_falha_segundos=45.0,
    )
    assert mgr.detectar_executavel() == str(exe)

    perfil = tmp_path / "qbittorrent_profile"
    prep = mgr.garantir_perfil_e_credenciais(str(perfil), "", "", "")
    assert prep.porta == 18081
    assert prep.url == "http://127.0.0.1:18081"
    assert prep.usuario == "omnime"
    assert len(prep.senha) >= 20
    assert prep.alterou_credenciais is True

    # 1. Ja online nao inicia segundo processo
    ok_ja, _ = mgr.garantir_em_execucao(str(exe), str(perfil), prep.url, lambda: True)
    assert ok_ja is True
    assert cmds_lancados == []

    # 2. Offline -> inicia com --profile e aguarda prontidao
    checks = iter([False, False, True])
    ok_ini, _ = mgr.garantir_em_execucao(
        str(exe), str(perfil), prep.url, lambda: next(checks, True)
    )
    assert ok_ini is True
    assert len(cmds_lancados) == 1
    assert f"--profile={perfil.resolve()}" in cmds_lancados[0]
    assert "--no-splash" in cmds_lancados[0]

    # 3. Encerramento gracioso somente quando iniciado pelo Omnime
    api_shutdown = MagicMock(return_value=True)
    assert mgr.encerrar_se_gerenciado(api_shutdown) is True
    api_shutdown.assert_called_once()
    proc_fake.wait.assert_called_once()
    assert mgr.encerrar_se_gerenciado(api_shutdown) is False

    # 4. Falha respeita cooldown e nao spamma subprocessos
    ok_fail, _ = mgr.garantir_em_execucao(str(exe), str(perfil), prep.url, lambda: False)
    assert ok_fail is False
    assert len(cmds_lancados) == 2
    ok_cool, msg_cool = mgr.garantir_em_execucao(str(exe), str(perfil), prep.url, lambda: False)
    assert ok_cool is False
    assert "intervalo" in msg_cool.lower()
    assert len(cmds_lancados) == 2


def test_config_store_inferencia_retrocompativel_e_zero_vazamento_segredo(
    tmp_path: Path, monkeypatch
) -> None:
    for var in (
        "QBITTORRENT_MODO",
        "QBITTORRENT_URL",
        "QBITTORRENT_USERNAME",
        "QBITTORRENT_PASSWORD",
        "QBITTORRENT_EXE_PATH",
        "QBITTORRENT_PROFILE_DIR",
        "QBITTORRENT_ENCERRAR_AO_SAIR",
    ):
        monkeypatch.delenv(var, raising=False)

    # 1. Instalacao limpa assume gerenciado na porta 18080 e sem senha hardcoded
    pasta_nova = tmp_path / "novo"
    pasta_nova.mkdir()
    store_novo = EnvJsonConfigStore(str(pasta_nova), str(pasta_nova))
    cfg_novo = store_novo.carregar()
    assert cfg_novo.qb_modo == "gerenciado"
    assert cfg_novo.qb_url == "http://127.0.0.1:18080"
    assert cfg_novo.qb_username == "omnime"
    assert cfg_novo.qb_password == ""

    # 2. .env legado v1.4 sem QBITTORRENT_MODO infere avancado
    pasta_legado = tmp_path / "legado"
    pasta_legado.mkdir()
    (pasta_legado / ".env").write_text(
        "QBITTORRENT_URL=http://127.0.0.1:8080\n"
        "QBITTORRENT_USERNAME=meuuser\n"
        "QBITTORRENT_PASSWORD=MinhaSenhaUltraSecreta\n",
        encoding="utf-8",
    )
    store_legado = EnvJsonConfigStore(str(pasta_legado), str(pasta_legado))
    cfg_leg = store_legado.carregar()
    assert cfg_leg.qb_modo == "avancado"
    assert cfg_leg.qb_url == "http://127.0.0.1:8080"
    assert cfg_leg.qb_password == "MinhaSenhaUltraSecreta"

    # 3. Salvar nao vaza QBITTORRENT_PASSWORD para preferencias.json nem diagnostico
    store_legado.salvar(str(pasta_legado / ".env"), cfg_leg)
    prefs = json.loads((pasta_legado / "preferencias.json").read_text(encoding="utf-8"))
    assert "QBITTORRENT_PASSWORD" not in prefs
    assert "MinhaSenhaUltraSecreta" not in json.dumps(prefs)
    assert "QBITTORRENT_PASSWORD" not in PreferenciasPortateis.CHAVES_PERMITIDAS

    diag = coletar_diagnostico_sistema(
        repo=FakeRepository(),
        status_sistema={"qbittorrent_online": False},
        config_store=store_legado,
    )
    assert "MinhaSenhaUltraSecreta" not in json.dumps(diag)


def test_pipeline_nao_consome_retries_quando_downloader_offline(tmp_path: Path) -> None:
    repo = FakeRepository()
    repo.salvar_obra(101, "TenKen", SearchProfile(modo_download=ModoDownload.PADRAO))
    ep = TrackedEpisode(
        episode_id="101:ep01",
        anilist_id=101,
        episode_number=1.0,
        airing_at_utc="2020-01-01T00:00:00Z",
        status=EpisodeStatus.NA_JANELA_DE_BUSCA,
        retry_count=0,
    )
    repo.salvar_episodio(ep)

    dl_off = FakeDownloader(online=False)
    pipeline = PipelineEpisodiosService(
        repo=repo,
        indexer=FakeIndexer(),
        downloader=dl_off,
        post_processor=FakePostProcessor(),
        library_dir=str(tmp_path / "Bib"),
        assegurar_downloader_online=lambda: False,
    )

    res = pipeline.processar_janela_de_busca()
    assert len(res) == 1
    ep_salvo = repo.obter_episodio("101:ep01")
    assert ep_salvo is not None
    assert ep_salvo.status == EpisodeStatus.NA_JANELA_DE_BUSCA
    assert ep_salvo.retry_count == 0
    assert "qBittorrent" in (ep_salvo.error_message or "")
