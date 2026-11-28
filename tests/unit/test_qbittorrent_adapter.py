"""Testes unitarios isolados do QBittorrentAdapter (DownloaderPort)."""
from __future__ import annotations

import base64
from pathlib import Path
from unittest.mock import MagicMock

from qbittorrentapi import exceptions as qb_exc
import requests

from omnime.adapters.qbittorrent_adapter import QBittorrentAdapter, extrair_hash_de_magnet
from omnime.domain.enums import StatusConexaoDownloader
from omnime.ports.downloader_port import DownloaderDiagnosticsPort, DownloaderPort


def _criar_adapter_com_mock() -> tuple[QBittorrentAdapter, MagicMock]:
    cliente = MagicMock()
    cliente.torrents_add.return_value = "Ok."
    factory = MagicMock(return_value=cliente)
    adapter = QBittorrentAdapter(
        url="http://127.0.0.1:8080",
        username="admin",
        password="segredo_nao_logar",
        category="omnime",
        client_factory=factory,
    )
    return adapter, cliente


def test_qbittorrent_adapter_satisfaz_contrato_downloader_port() -> None:
    adapter, _ = _criar_adapter_com_mock()
    assert isinstance(adapter, DownloaderPort)
    assert isinstance(adapter, DownloaderDiagnosticsPort)


def test_extrair_hash_de_magnet_hex_e_base32() -> None:
    hex_esperado = "a1b2c3d4e5f60718293a4b5c6d7e8f9011223344"
    assert extrair_hash_de_magnet(f"magnet:?xt=urn:btih:{hex_esperado.upper()}&dn=Anime") == hex_esperado

    b32 = base64.b32encode(bytes.fromhex(hex_esperado)).decode("ascii")
    assert extrair_hash_de_magnet(f"magnet:?xt=urn:btih:{b32}") == hex_esperado
    assert extrair_hash_de_magnet("https://exemplo.com/file.torrent") is None


def test_esta_online_e_adicionar_torrent() -> None:
    adapter, cliente = _criar_adapter_com_mock()
    assert adapter.esta_online() is True
    cliente.auth_log_in.assert_called_once()
    cliente.app_version.assert_called_once()

    hash_hex = "a1b2c3d4e5f60718293a4b5c6d7e8f9011223344"
    res = adapter.adicionar_torrent(f"magnet:?xt=urn:btih:{hash_hex}&dn=Teste", save_path="D:\\Downloads")
    assert res == hash_hex
    assert cliente.torrents_add.call_args.kwargs["tags"] == "omnime"
    assert cliente.torrents_add.call_args.kwargs["category"] == "omnime"
    assert cliente.torrents_add.call_args.kwargs["save_path"] == "D:\\Downloads"
    assert cliente.torrents_add.call_args.kwargs["use_auto_torrent_management"] is False
    assert cliente.torrents_add.call_args.kwargs["use_download_path"] is False

    assert adapter.mover_torrent(hash_hex, "E:\\Biblioteca\\_temp_downloads\\Anime") is True
    cliente.torrents_set_location.assert_called_once_with(
        location="E:\\Biblioteca\\_temp_downloads\\Anime",
        torrent_hashes=hash_hex,
    )
    assert adapter.mover_torrent("", "E:\\Destino") is False
    cliente.torrents_set_location.side_effect = RuntimeError("erro webui")
    assert adapter.mover_torrent(hash_hex, "E:\\Destino") is False

    cliente.torrents_add.return_value = "Fails."
    assert adapter.adicionar_torrent(f"magnet:?xt=urn:btih:{hash_hex}") is None

    cliente.app_version.side_effect = RuntimeError("conexao recusada")
    assert adapter.esta_online() is False


def test_obter_arquivo_principal_seleciona_maior_video_e_valida_conclusao(tmp_path: Path) -> None:
    adapter, cliente = _criar_adapter_com_mock()
    hash_hex = "a1b2c3d4e5f60718293a4b5c6d7e8f9011223344"
    arquivo_mkv = tmp_path / "PastaAnime" / "Ep05.mkv"
    arquivo_mkv.parent.mkdir(parents=True, exist_ok=True)

    cliente.torrents_files.return_value = [
        {"name": "PastaAnime/readme.txt", "size": 500},
        {"name": "PastaAnime/sample.mp4", "size": 10_000},
        {"name": "PastaAnime/Ep05.mkv", "size": 500_000_000},
    ]

    # 1. Ainda em download
    cliente.torrents_info.return_value = [
        {
            "hash": hash_hex,
            "name": "Anime Ep 05",
            "state": "downloading",
            "progress": 0.65,
            "save_path": str(tmp_path),
            "content_path": str(arquivo_mkv),
            "amount_left": 1000,
        }
    ]
    assert adapter.obter_arquivo_principal(hash_hex) == str(arquivo_mkv)
    assert adapter.esta_concluido_para_processamento(hash_hex) is False

    # 2. Progresso 100% em estado 'moving' -> ainda bloqueado
    cliente.torrents_info.return_value[0].update({"state": "moving", "progress": 1.0, "amount_left": 0})
    assert adapter.esta_concluido_para_processamento(hash_hex) is False

    # 3. Estado em seed mas arquivo ausente em disco -> ainda False
    cliente.torrents_info.return_value[0]["state"] = "uploading"
    assert adapter.esta_concluido_para_processamento(hash_hex) is False

    # 4. Arquivo presente e nao vazio em disco + estado uploading -> True
    arquivo_mkv.write_bytes(b"dados_video_mkv")
    assert adapter.esta_concluido_para_processamento(hash_hex) is True


def test_diagnostico_granular_conexao_e_shutdown_sem_vazar_senha(caplog) -> None:
    adapter, cliente = _criar_adapter_com_mock()
    cliente.app_version.return_value = "v5.0.3"
    ok_diag = adapter.diagnosticar_conexao()
    assert ok_diag.ok is True
    assert ok_diag.codigo == StatusConexaoDownloader.CONECTADO
    assert ok_diag.versao_app == "v5.0.3"

    adapter._resetar_cliente()
    cliente.auth_log_in.side_effect = qb_exc.LoginFailed("Fails.")
    auth_diag = adapter.diagnosticar_conexao()
    assert auth_diag.ok is False
    assert auth_diag.codigo == StatusConexaoDownloader.AUTH_INVALIDA

    cliente.auth_log_in.side_effect = qb_exc.Forbidden403Error("Your IP is banned for too many failed login attempts")
    ban_diag = adapter.diagnosticar_conexao()
    assert ban_diag.ok is False
    assert ban_diag.codigo == StatusConexaoDownloader.IP_BANIDO

    cliente.auth_log_in.side_effect = requests.Timeout("timed out")
    to_diag = adapter.diagnosticar_conexao()
    assert to_diag.ok is False
    assert to_diag.codigo == StatusConexaoDownloader.TIMEOUT

    cliente.auth_log_in.side_effect = qb_exc.APIConnectionError("Connection refused")
    off_diag = adapter.diagnosticar_conexao()
    assert off_diag.ok is False
    assert off_diag.codigo == StatusConexaoDownloader.OFFLINE_RECUSADO

    cliente.auth_log_in.side_effect = qb_exc.HTTP404Error("Not Found")
    porta_diag = adapter.diagnosticar_conexao()
    assert porta_diag.ok is False
    assert porta_diag.codigo == StatusConexaoDownloader.PORTA_OUTRO_SERVICO

    assert "segredo_nao_logar" not in caplog.text

    cliente.auth_log_in.side_effect = None
    assert adapter.encerrar_aplicacao() is True
    cliente.app_shutdown.assert_called_once()

    cliente.app_shutdown.side_effect = RuntimeError("ja fechado")
    assert adapter.encerrar_aplicacao() is False
