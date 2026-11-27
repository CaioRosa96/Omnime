"""Testes unitarios de conformidade arquitetural, portas hexagonais e invariantes DRY."""
from __future__ import annotations

import ast
import os
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from omnime.adapters.qbittorrent_adapter import QBittorrentAdapter
from omnime.contratos_ui import SearchProfileDTO
from omnime.domain.enums import RecapPolicy
from omnime.domain.formatadores import (
    atingiu_limiar_assistido,
    calcular_playback_ratio,
)
from omnime.domain.models import SearchProfile, TrackedEpisode
from omnime.mapeadores_ui import converter_perfil_dominio_para_dto, converter_perfil_dto_para_dominio
from omnime.ports.downloader_port import DownloaderPort
from omnime.ports.repository_port import RepositoryPort
from omnime.repositories.sqlite_repository import RepositorioSqlite
from omnime.services.caminhos_pipeline import pode_modificar_arquivo_biblioteca


class TestConformidadePortasHexagonais:
    """Valida se os adaptadores e repositorios concretos satisfazem seus contratos de porta."""

    def test_repositorio_sqlite_implementa_repository_port(self, tmp_path) -> None:
        db_file = str(tmp_path / "teste_port.db")
        repo = RepositorioSqlite(db_file)
        assert isinstance(repo, RepositoryPort)

    def test_qbittorrent_adapter_implementa_downloader_port(self) -> None:
        adapter = QBittorrentAdapter(
            url="http://127.0.0.1:8080",
            username="admin",
            password="pwd",
            client_factory=MagicMock(),
        )
        assert isinstance(adapter, DownloaderPort)

    def test_qbittorrent_adapter_remover_torrent(self) -> None:
        mock_client = MagicMock()
        adapter = QBittorrentAdapter(
            url="http://127.0.0.1:8080",
            username="admin",
            password="pwd",
            client_factory=lambda **kw: mock_client,
        )

        # Hash vazio deve retornar False
        assert not adapter.remover_torrent("")

        # Hash valido deve chamar torrents_delete
        h = "0123456789abcdef0123456789abcdef01234567"
        sucesso = adapter.remover_torrent(h, apagar_dados=True)
        assert sucesso is True
        mock_client.torrents_delete.assert_called_once_with(delete_files=True, torrent_hashes=h.lower())

        # Falha com excecao deve capturar e retornar False
        mock_client.torrents_delete.side_effect = RuntimeError("Conexao perdida")
        assert adapter.remover_torrent(h) is False


class TestInvariantesDominioEDry:
    """Valida roundtrip de DTO/Dominio, calculo de playback e geracao de IDs."""

    def test_roundtrip_search_profile_dto_e_dominio(self) -> None:
        dto_orig = SearchProfileDTO(
            preferred_groups=("SubsPlease", "Erai-raws"),
            resolution="720p",
            codec="x265",
            target_subtitle_lang="pt-br",
            recap_policy="ignorar",
            enable_whisper=True,
            custom_aliases=("Alias1", "Alias2"),
            start_from_episode=5,
            modo_download="ON_DEMAND",
            on_demand_janela=4,
            faixa_inicio=5,
            faixa_fim=12,
        )

        dominio = converter_perfil_dto_para_dominio(dto_orig)
        assert isinstance(dominio, SearchProfile)
        assert dominio.resolution == "720p"
        assert dominio.recap_policy == RecapPolicy.IGNORAR
        assert dominio.modo_download == "ON_DEMAND"

        serializado = dominio.to_dict()
        assert isinstance(serializado, dict)
        assert serializado["start_from_episode"] == 5

        reconstruido = SearchProfile.from_dict(serializado)
        assert reconstruido == dominio

        dto_final = converter_perfil_dominio_para_dto(reconstruido)
        assert dto_final == dto_orig

    def test_gerar_episode_id_e_playback_ratio(self) -> None:
        assert TrackedEpisode.gerar_id(12345, 1) == "12345:ep01"
        assert TrackedEpisode.gerar_id(12345, 12) == "12345:ep12"
        assert TrackedEpisode.gerar_id(12345, 12.5) == "12345:ep12.5"

        assert calcular_playback_ratio(0, 1000) == 0.0
        assert calcular_playback_ratio(500, 1000) == 0.5
        assert calcular_playback_ratio(1500, 1000) == 1.0
        assert calcular_playback_ratio(100, 0) == 0.0

        assert not atingiu_limiar_assistido(840, 1000)
        assert atingiu_limiar_assistido(850, 1000)
        assert atingiu_limiar_assistido(900, 1000)

    def test_seguranca_modificacao_arquivo_biblioteca(self, tmp_path) -> None:
        lib_dir = str(tmp_path / "biblioteca")
        os.makedirs(lib_dir, exist_ok=True)

        video_proc = os.path.join(lib_dir, "anime", "ep01.mkv")
        video_raw_seed = os.path.join(lib_dir, "anime", "ep01.mkv")
        video_raw_temp = str(tmp_path / "downloads" / "ep01.mkv")
        video_fora = str(tmp_path / "outro" / "ep01.mkv")

        # Bloqueia arquivo quando coincide com o raw (arquivo em seed)
        pode, motivo = pode_modificar_arquivo_biblioteca(video_proc, video_raw_seed, lib_dir)
        assert not pode
        assert "seed" in (motivo or "").lower()

        # Bloqueia arquivo fora da biblioteca
        pode_fora, motivo_fora = pode_modificar_arquivo_biblioteca(video_fora, video_raw_temp, lib_dir)
        assert not pode_fora
        assert "fora" in (motivo_fora or "").lower()

        # Permite quando esta dentro da biblioteca e difere do raw
        pode_ok, motivo_ok = pode_modificar_arquivo_biblioteca(video_proc, video_raw_temp, lib_dir)
        assert pode_ok
        assert motivo_ok is None


class TestIsolamentoArquiteturalCamadasAst:
    """Verifica via AST o desacoplamento estrito entre UI, Apresentacao, Controladores, Nucleo e Infra."""

    @staticmethod
    def _raiz_omnime() -> Path:
        return Path(__file__).resolve().parents[2] / "omnime"

    @staticmethod
    def _coletar_imports(caminho: Path) -> tuple[ast.AST, list[str]]:
        arvore = ast.parse(caminho.read_text(encoding="utf-8"), filename=str(caminho))
        modulos: list[str] = []
        for no in ast.walk(arvore):
            if isinstance(no, ast.Import):
                for alias in no.names:
                    modulos.append(alias.name)
            elif isinstance(no, ast.ImportFrom):
                prefixo = "." * no.level + (no.module or "")
                modulos.append(prefixo)
                for alias in no.names:
                    modulos.append(f"{prefixo}:{alias.name}")
        return arvore, modulos

    def test_nenhum_modulo_fora_de_ui_ctk_importa_toolkit_gui(self) -> None:
        raiz = self._raiz_omnime()
        pasta_ctk = raiz / "ui" / "ctk"
        pasta_qt = raiz / "ui" / "pyside6"
        tk_libs = {"tkinter", "customtkinter"}
        qt_libs = {"PySide6"}
        for arq in raiz.rglob("*.py"):
            na_ctk = pasta_ctk in arq.parents
            na_qt = pasta_qt in arq.parents
            _, imports = self._coletar_imports(arq)
            for mod in imports:
                topo = mod.split(":")[0].lstrip(".").split(".")[0]
                if not na_ctk:
                    assert topo not in tk_libs, f"Violacao toolkit Tk fora de ui/ctk: {arq} -> {mod}"
                if not na_qt:
                    assert topo not in qt_libs, f"Violacao toolkit Qt fora de ui/pyside6: {arq} -> {mod}"

    def test_controladores_nao_importam_adapters_diretamente(self) -> None:
        raiz = self._raiz_omnime()
        for arq in sorted(raiz.glob("controlador*.py")):
            arvore = ast.parse(arq.read_text(encoding="utf-8"), filename=str(arq))
            for no in ast.walk(arvore):
                if isinstance(no, ast.Import):
                    for alias in no.names:
                        assert not alias.name.startswith("omnime.adapters"), (
                            f"Violacao de fronteira: {arq.name} importa {alias.name}"
                        )
                elif isinstance(no, ast.ImportFrom):
                    modulo = no.module or ""
                    if no.level == 1 and modulo == "adapters":
                        pytest.fail(f"Violacao de fronteira: {arq.name} importa de .adapters")
                    if modulo.startswith("omnime.adapters"):
                        pytest.fail(f"Violacao de fronteira: {arq.name} importa de {modulo}")

    def test_servicos_nao_importam_repositorio_concreto(self) -> None:
        pasta_servicos = self._raiz_omnime() / "services"
        for arq in pasta_servicos.rglob("*.py"):
            _, imports = self._coletar_imports(arq)
            for mod in imports:
                assert "sqlite_repository" not in mod and "RepositorioSqlite" not in mod, (
                    f"Violacao DIP em {arq.name}: {mod}"
                )

    def test_orquestrador_nao_importa_adapters_repositorios_ou_usa_isinstance(self) -> None:
        arq = self._raiz_omnime() / "orquestrador.py"
        arvore, imports = self._coletar_imports(arq)
        for mod in imports:
            assert "adapters" not in mod and "repositories" not in mod, (
                f"Violacao hexagonal em orquestrador.py: {mod}"
            )
            assert "GerenciadorConfig" not in mod and "omnime.config" not in mod, (
                f"Violacao config em orquestrador.py: {mod}"
            )
        for no in ast.walk(arvore):
            if isinstance(no, ast.Call) and isinstance(no.func, ast.Name) and no.func.id == "isinstance":
                pytest.fail("orquestrador.py nao deve usar isinstance para checar tipos concretos")

    def test_nucleo_e_adaptadores_nao_importam_gerenciador_config(self) -> None:
        raiz = self._raiz_omnime()
        alvos = [
            *(raiz / "domain").rglob("*.py"),
            *(raiz / "ports").rglob("*.py"),
            *(raiz / "services").rglob("*.py"),
            *(raiz / "adapters").rglob("*.py"),
            *(raiz / "repositories").rglob("*.py"),
            raiz / "orquestrador.py",
            *raiz.glob("controlador*.py"),
        ]
        for arq in alvos:
            _, imports = self._coletar_imports(arq)
            for mod in imports:
                assert "GerenciadorConfig" not in mod and not mod.startswith("omnime.config") and mod != ".config", (
                    f"Violacao config store em {arq.relative_to(raiz)}: {mod}"
                )

    def test_presentation_e_ui_nao_mutam_os_environ(self) -> None:
        raiz = self._raiz_omnime()
        for sub in ("presentation", "ui"):
            for arq in (raiz / sub).rglob("*.py"):
                arvore = ast.parse(arq.read_text(encoding="utf-8"), filename=str(arq))
                for no in ast.walk(arvore):
                    if isinstance(no, ast.Attribute) and no.attr == "environ":
                        if isinstance(no.value, ast.Name) and no.value.id == "os":
                            pytest.fail(f"Violacao: {arq.relative_to(raiz)} referencia os.environ")

    def test_nucleo_e_controladores_nao_referenciam_os_environ(self) -> None:
        raiz = self._raiz_omnime()
        alvos = list((raiz / "services").rglob("*.py"))
        alvos.append(raiz / "orquestrador.py")
        alvos.extend(sorted(raiz.glob("controlador*.py")))
        for arq in alvos:
            arvore = ast.parse(arq.read_text(encoding="utf-8"), filename=str(arq))
            for no in ast.walk(arvore):
                if isinstance(no, ast.Attribute) and no.attr == "environ":
                    if isinstance(no.value, ast.Name) and no.value.id == "os":
                        pytest.fail(f"Violacao: {arq.relative_to(raiz)} referencia os.environ")

    def test_presentation_nao_importa_ui_ou_toolkits(self) -> None:
        raiz = self._raiz_omnime()
        proibidos = {"tkinter", "customtkinter", "PySide6", "PIL"}
        for arq in (raiz / "presentation").rglob("*.py"):
            _, imports = self._coletar_imports(arq)
            for mod in imports:
                base = mod.split(":")[0].lstrip(".")
                topo = base.split(".")[0]
                assert topo not in proibidos and not base.startswith(("omnime.ui", "ui")), (
                    f"Violacao Zero-GUI em {arq.name}: {mod}"
                )

    def test_presentation_e_ui_nao_fazem_io_de_rede_banco_ou_subprocesso(self) -> None:
        raiz = self._raiz_omnime()
        proibidos = {
            "sqlite3",
            "requests",
            "qbittorrentapi",
            "subprocess",
            "webbrowser",
            "winreg",
        }
        modulos_internos = {"adapters", "repositories", "config", "preferencias_portateis"}
        for sub in ("presentation", "ui"):
            for arq in (raiz / sub).rglob("*.py"):
                _, imports = self._coletar_imports(arq)
                for mod in imports:
                    base = mod.split(":")[0]
                    partes = base.lstrip(".").split(".")
                    if partes[0] in proibidos:
                        pytest.fail(f"Violacao I/O proibido em {arq.relative_to(raiz)}: {mod}")
                    if any(p in modulos_internos for p in partes):
                        pytest.fail(f"Violacao de camada em {arq.relative_to(raiz)}: {mod}")
