"""Testes unitarios de conformidade arquitetural, portas hexagonais e invariantes DRY."""
from __future__ import annotations

import ast
import importlib
import os
import re
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from omnime import InfoVersao
from omnime.adapters.anilist_adapter import AniListAdapter
from omnime.adapters.cover_cache_adapter import CoverCacheAdapter
from omnime.adapters.google_translate_adapter import GoogleTranslateAdapter
from omnime.adapters.mpchc_adapter import MpcHcAdapter
from omnime.adapters.nyaa_rss_adapter import NyaaRssAdapter
from omnime.adapters.qbittorrent_adapter import QBittorrentAdapter
from omnime.adapters.tradutor_cli_adapter import TradutorLegendasCliAdapter
from omnime.bootstrap import AdapterFactory
from omnime.detector_ferramentas import DetectorFerramentas
from omnime.domain.enums import RecapPolicy
from omnime.domain.formatadores import (
    atingiu_limiar_assistido,
    calcular_playback_ratio,
)
from omnime.domain.models import SearchProfile, SeasonCatalogEntry, TrackedEpisode
from omnime.infra.aplicador_atualizacao import ServicoAtualizacao
from omnime.infra.config_store import EnvJsonConfigStore
from omnime.infra.instalador_dependencias import InstaladorDependencias
from omnime.infra.qbittorrent_process_manager import QBittorrentProcessManager
from omnime.infra.season_cache_store import SeasonCacheStore
from omnime.infra.synopsis_cache_store import SynopsisCacheStore
from omnime.infra.system_launcher import SystemLauncher
from omnime.ports import (
    AdapterFactoryPort,
    ConfigStorePort,
    CoverCachePort,
    DownloaderDiagnosticsPort,
    DownloaderPort,
    IndexerPort,
    ManagedQBittorrentPort,
    MetadataPort,
    PlayerPort,
    PostProcessorPort,
    RepositoryPort,
    SeasonCachePort,
    SynopsisCachePort,
    SynopsisTranslatorPort,
    SystemLauncherPort,
    ToolInstallerPort,
    UpdaterPort,
)
from omnime.presentation.contracts import InterfaceGraficaPort, SearchProfileDTO
from omnime.presentation.mappers import converter_perfil_dominio_para_dto, converter_perfil_dto_para_dominio
from omnime.repositories.sqlite_repository import RepositorioSqlite
from omnime.services.caminhos_pipeline import pode_modificar_arquivo_biblioteca
from omnime.services.catalogo_watchlist import CatalogoWatchlistService
from omnime.services.diagnostico_sistema import DiagnosticoSistemaService
from omnime.services.pipeline_episodios import PipelineEpisodiosService
from omnime.services.tradutor_sinopses_service import TradutorSinopsesService
from tests.fakes import (
    FakeDownloader,
    FakeIndexer,
    FakeMetadata,
    FakePlayer,
    FakePostProcessor,
    FakeRepository,
    FakeView,
)


class TestConformidadePortasHexagonais:
    """Valida se os adaptadores, repositorios, infra e fakes satisfazem todas as portas."""

    def test_todas_as_portas_concretas_implementam_seus_protocolos(self, tmp_path: Path) -> None:
        raiz_ports = Path(__file__).resolve().parents[2] / "omnime" / "ports"
        protocolos_descobertos: set[str] = set()
        for arq in sorted(raiz_ports.glob("*.py")):
            if arq.name == "__init__.py":
                continue
            arvore = ast.parse(arq.read_text(encoding="utf-8"), filename=str(arq))
            modulo = importlib.import_module(f"omnime.ports.{arq.stem}")
            for no in arvore.body:
                if isinstance(no, ast.ClassDef):
                    bases = {ast.unparse(b) for b in no.bases}
                    if any(b == "Protocol" or b.endswith(".Protocol") for b in bases):
                        protocolos_descobertos.add(no.name)
                        proto_cls = getattr(modulo, no.name)
                        assert getattr(proto_cls, "_is_runtime_protocol", False), (
                            f"Porta {no.name} em {arq.name} deve ser decorada com @runtime_checkable"
                        )

        capas_dir = str(tmp_path / "capas")
        cover_cache = CoverCacheAdapter(capas_dir)
        detector = DetectorFerramentas(str(tmp_path))
        repo = RepositorioSqlite(str(tmp_path / "teste_port.db"))
        qb = QBittorrentAdapter(
            url="http://127.0.0.1:8080",
            username="admin",
            password="pwd",
            client_factory=MagicMock(),
        )
        pares: list[tuple[type[Any], Any]] = [
            (AdapterFactoryPort, AdapterFactory()),
            (ConfigStorePort, EnvJsonConfigStore(str(tmp_path), str(tmp_path))),
            (CoverCachePort, cover_cache),
            (DownloaderPort, qb),
            (DownloaderDiagnosticsPort, qb),
            (IndexerPort, NyaaRssAdapter()),
            (ManagedQBittorrentPort, QBittorrentProcessManager(detector)),
            (MetadataPort, AniListAdapter(cover_cache=cover_cache)),
            (PlayerPort, MpcHcAdapter("")),
            (PostProcessorPort, TradutorLegendasCliAdapter("")),
            (RepositoryPort, repo),
            (SeasonCachePort, SeasonCacheStore(capas_dir=capas_dir)),
            (SynopsisCachePort, SynopsisCacheStore(capas_dir=capas_dir)),
            (SynopsisTranslatorPort, GoogleTranslateAdapter()),
            (SystemLauncherPort, SystemLauncher()),
            (ToolInstallerPort, InstaladorDependencias(detector)),
            (UpdaterPort, ServicoAtualizacao(detector, diretorio_app=str(tmp_path))),
        ]
        try:
            nomes_verificados = {porta.__name__ for porta, _ in pares}
            assert nomes_verificados == protocolos_descobertos, (
                "Portas em omnime/ports/ divergentes das verificadas: "
                f"faltando={protocolos_descobertos - nomes_verificados}, "
                f"extras={nomes_verificados - protocolos_descobertos}"
            )
            for porta, instancia in pares:
                assert isinstance(instancia, porta), (
                    f"{type(instancia).__name__} nao satisfaz a porta {porta.__name__}"
                )
        finally:
            repo.encerrar()

    def test_fakes_implementam_suas_portas_formais(self) -> None:
        raiz_fakes = Path(__file__).resolve().parents[1] / "fakes"
        fakes_descobertos: set[str] = set()
        for arq in sorted(raiz_fakes.glob("*.py")):
            if arq.name == "__init__.py":
                continue
            arvore = ast.parse(arq.read_text(encoding="utf-8"), filename=str(arq))
            for no in arvore.body:
                if isinstance(no, ast.ClassDef) and no.name.startswith("Fake"):
                    fakes_descobertos.add(no.name)

        dl = FakeDownloader()
        pares_fakes: list[tuple[type[Any], Any]] = [
            (RepositoryPort, FakeRepository()),
            (MetadataPort, FakeMetadata()),
            (IndexerPort, FakeIndexer()),
            (DownloaderPort, dl),
            (DownloaderDiagnosticsPort, dl),
            (PostProcessorPort, FakePostProcessor()),
            (PlayerPort, FakePlayer()),
            (InterfaceGraficaPort, FakeView()),
        ]
        fakes_verificados = {type(instancia).__name__ for _, instancia in pares_fakes}
        assert fakes_verificados == fakes_descobertos, (
            "Dubles em tests/fakes/ divergentes dos verificados: "
            f"faltando={fakes_descobertos - fakes_verificados}, "
            f"extras={fakes_verificados - fakes_descobertos}"
        )
        for porta, instancia in pares_fakes:
            assert isinstance(instancia, porta), (
                f"Fake {type(instancia).__name__} nao satisfaz a porta {porta.__name__}"
            )

    def test_servicos_puros_funcionam_sem_infra_injetada(self, tmp_path: Path) -> None:
        repo = FakeRepository()
        catalogo = CatalogoWatchlistService(repo=repo, metadata=FakeMetadata())
        assert isinstance(catalogo._season_cache, SeasonCachePort)

        # registrar_itens_cache (ex.: busca global) nao deve poluir carregar_temporada_cache()
        item_avulso = SeasonCatalogEntry(anilist_id=999, canonical_title="Busca Global")
        catalogo.registrar_itens_cache([item_avulso])
        assert catalogo._season_cache.obter(999) == item_avulso
        assert catalogo.carregar_temporada_cache() == []

        itens = catalogo.sincronizar_temporada(season="WINTER", year=2026)
        assert len(itens) == 1
        assert [i.anilist_id for i in catalogo.carregar_temporada_cache()] == [itens[0].anilist_id]
        assert catalogo.sincronizar_temporada(
            season="WINTER", year=2026, usar_cache_se_disponivel=True
        )
        # Nova temporada salva nao mistura itens de temporadas anteriores nem busca global
        outro_item = SeasonCatalogEntry(anilist_id=888, canonical_title="Spring Anime")
        catalogo._season_cache.salvar([outro_item], season="SPRING", year=2025)
        assert [i.anilist_id for i in catalogo.carregar_temporada_cache()] == [888]
        catalogo.definir_capas_dir("ignorada_em_memoria")
        assert catalogo.limpar_cache_disco() == {
            "capas_removidas": 0,
            "cache_temporada_removido": 0,
        }
        assert catalogo.carregar_temporada_cache() == []

        chamadas_tradutor: list[str] = []

        class _FakeSynopsisTranslator:
            def traduzir_texto(self, texto: str, idioma_destino: str = "pt") -> str:
                chamadas_tradutor.append(f"{idioma_destino}:{texto}")
                return f"PT:{texto}"

            def fechar(self) -> None:
                pass

        tradutor_svc = TradutorSinopsesService(translator=_FakeSynopsisTranslator())
        assert isinstance(tradutor_svc._cache, SynopsisCachePort)
        assert tradutor_svc.traduzir_sinopse(10, "Hello world") == "PT:Hello world"
        assert tradutor_svc.traduzir_sinopse(10, "Hello world") == "PT:Hello world"
        assert len(chamadas_tradutor) == 1
        tradutor_svc.definir_capas_dir("ignorada_em_memoria")
        assert tradutor_svc.limpar_cache_disco() == 1
        assert tradutor_svc.obter_traducao_cache(10, "Hello world") is None

        with pytest.raises(ValueError, match="config_store"):
            DiagnosticoSistemaService.coletar(repo=repo, status_sistema={})

        for invalido in (None, "", "   "):
            with pytest.raises(ValueError, match="library_dir"):
                PipelineEpisodiosService(
                    repo=repo,
                    indexer=FakeIndexer(),
                    downloader=FakeDownloader(),
                    post_processor=FakePostProcessor(),
                    library_dir=invalido,
                )
        pipeline_ok = PipelineEpisodiosService(
            repo=repo,
            indexer=FakeIndexer(),
            downloader=FakeDownloader(),
            post_processor=FakePostProcessor(),
            library_dir=str(tmp_path / "Bib"),
        )
        with pytest.raises(ValueError, match="library_dir"):
            pipeline_ok.definir_library_dir("   ")

    def test_controladores_delegam_registro_mpchc_e_exigem_portas_injetadas(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from omnime.controlador_configuracao import ControladorConfiguracao
        from omnime.controlador_ferramentas import ControladorFerramentas
        from omnime.detector_ferramentas import ORIGEM_SISTEMA, ResultadoDeteccao
        from omnime.domain.downloader_diagnostics import DiagnosticoConexaoDownloader
        from omnime.domain.enums import StatusConexaoDownloader
        from omnime.orquestrador import OrquestradorOmnime

        class _DetectorSistemaStub:
            def detectar_mpchc(self) -> ResultadoDeteccao:
                return ResultadoDeteccao(str(tmp_path / "mpc-hc64.exe"), ORIGEM_SISTEMA)

            def detectar_tradutor(self) -> ResultadoDeteccao:
                return ResultadoDeteccao("", "ausente")

            def detectar_qbittorrent(self) -> ResultadoDeteccao:
                return ResultadoDeteccao("", "ausente")

            def detectar_mkvtoolnix(self) -> ResultadoDeteccao:
                return ResultadoDeteccao("", "ausente")

        chamadas: list[str] = []

        class _InstaladorStub:
            WINGET_ID_MPCHC = "clsid2.mpc-hc"
            WINGET_ID_QBITTORRENT = "qBittorrent.qBittorrent"
            WINGET_ID_MKVTOOLNIX = "MoritzBunkus.MKVToolNix"

            def baixar_tradutor(self, ao_progredir=None, cancelado=None) -> str:
                return ""

            def baixar_mpchc_portatil(self, ao_progredir=None, cancelado=None) -> str:
                return ""

            def instalar_via_winget(self, pacote_id: str) -> bool:
                return False

            def configurar_webserver_mpchc_sistema(self) -> bool:
                chamadas.append("mpchc_registro")
                return True

        class _LauncherStub:
            def abrir_pasta(self, caminho: str) -> bool:
                return True

            def abrir_url(self, url: str) -> bool:
                return True

        assert isinstance(_InstaladorStub(), ToolInstallerPort)
        assert isinstance(_LauncherStub(), SystemLauncherPort)

        with pytest.raises(ValueError, match="instalador"):
            ControladorFerramentas(
                executar_tarefa=lambda fn, _ctx: fn(),
                detector=_DetectorSistemaStub(),  # type: ignore[arg-type]
                instalador=None,
            )

        ctrl = ControladorFerramentas(
            executar_tarefa=lambda fn, _ctx: fn(),
            detector=_DetectorSistemaStub(),  # type: ignore[arg-type]
            instalador=_InstaladorStub(),
        )
        resultados = []
        ctrl.detectar(ControladorFerramentas.TIPO_MPCHC, resultados.append)
        assert resultados and resultados[0].sucesso is True
        assert chamadas == ["mpchc_registro"]

        store = EnvJsonConfigStore(str(tmp_path), str(tmp_path))
        player_off = FakePlayer()
        player_off.esta_disponivel = lambda: False  # type: ignore[method-assign]
        orq = OrquestradorOmnime(
            repo=FakeRepository(),
            metadata=FakeMetadata(),
            indexer=FakeIndexer(),
            downloader=FakeDownloader(),
            post_processor=FakePostProcessor(),
            player=player_off,
            library_dir=str(tmp_path / "Bib"),
            capas_dir=str(tmp_path / "capas"),
            config_store=store,
        )
        orq.garantir_qbittorrent_pronto = lambda **kw: DiagnosticoConexaoDownloader(  # type: ignore[method-assign]
            ok=True, codigo=StatusConexaoDownloader.CONECTADO, mensagem="OK"
        )
        orq.obter_status_sistema = lambda: {  # type: ignore[method-assign]
            "qbittorrent_online": True,
            "tradutor_disponivel": True,
            "mpchc_disponivel": True,
            "scheduler_ativo": False,
        }
        try:
            with pytest.raises(ValueError, match="system_launcher"):
                ControladorConfiguracao(
                    caminho_env=str(tmp_path / ".env"),
                    orquestrador=orq,
                    view=FakeView(),
                    executar_tarefa=lambda fn, _ctx: fn(),
                    log_ui=lambda _m: None,
                    config_store=store,
                    system_launcher=None,
                    instalador=_InstaladorStub(),
                )
            with pytest.raises(ValueError, match="instalador"):
                ControladorConfiguracao(
                    caminho_env=str(tmp_path / ".env"),
                    orquestrador=orq,
                    view=FakeView(),
                    executar_tarefa=lambda fn, _ctx: fn(),
                    log_ui=lambda _m: None,
                    config_store=store,
                    system_launcher=_LauncherStub(),
                    instalador=None,
                )

            chamadas.clear()
            ctrl_cfg = ControladorConfiguracao(
                caminho_env=str(tmp_path / ".env"),
                orquestrador=orq,
                view=FakeView(),
                executar_tarefa=lambda fn, _ctx: fn(),
                log_ui=lambda _m: None,
                config_store=store,
                system_launcher=_LauncherStub(),
                detector=_DetectorSistemaStub(),  # type: ignore[arg-type]
                instalador=_InstaladorStub(),
            )
            ctrl_cfg.preparar_todos_servicos()
            assert chamadas == ["mpchc_registro"]
        finally:
            orq.encerrar()

        # InstaladorDependencias.configurar_webserver_mpchc_sistema delega para mpchc_registro sem tocar HKCU real
        registro_chamado: list[bool] = []
        monkeypatch.setattr(
            "omnime.infra.instalador_dependencias.garantir_webserver_registro_mpchc",
            lambda: (registro_chamado.append(True) or True),
        )
        inst_real = InstaladorDependencias(DetectorFerramentas(str(tmp_path)))
        assert inst_real.configurar_webserver_mpchc_sistema() is True
        assert registro_chamado == [True]

    def test_repositorio_sqlite_implementa_repository_port(self, tmp_path) -> None:
        db_file = str(tmp_path / "teste_port.db")
        repo = RepositorioSqlite(db_file)
        try:
            assert isinstance(repo, RepositoryPort)
        finally:
            repo.encerrar()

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

    def test_isolamento_estrito_toolkits_gui(self) -> None:
        raiz = self._raiz_omnime()
        pasta_qt = raiz / "ui" / "pyside6"
        tk_proibidos = {"tkinter", "_tkinter", "customtkinter"}
        qt_libs = {"PySide6"}
        for arq in raiz.rglob("*.py"):
            na_qt = pasta_qt in arq.parents
            _, imports = self._coletar_imports(arq)
            for mod in imports:
                topo = mod.split(":")[0].lstrip(".").split(".")[0]
                assert topo not in tk_proibidos, f"Import legado proibido ({topo}) em {arq} -> {mod}"
                if not na_qt:
                    assert topo not in qt_libs, f"Violacao toolkit Qt fora de ui/pyside6: {arq} -> {mod}"

    def test_controladores_nao_importam_adapters_diretamente(self) -> None:
        raiz = self._raiz_omnime()
        for arq in sorted(raiz.glob("controlador*.py")):
            arvore = ast.parse(arq.read_text(encoding="utf-8"), filename=str(arq))
            for no in ast.walk(arvore):
                if isinstance(no, ast.Import):
                    for alias in no.names:
                        if alias.name == "omnime.adapters" or alias.name.startswith("omnime.adapters."):
                            pytest.fail(f"Violacao de fronteira: {arq.name} importa {alias.name}")
                elif isinstance(no, ast.ImportFrom):
                    modulo = no.module or ""
                    if no.level == 1 and (modulo == "adapters" or modulo.startswith("adapters.")):
                        pytest.fail(f"Violacao de fronteira: {arq.name} importa de .{modulo}")
                    if modulo == "omnime.adapters" or modulo.startswith("omnime.adapters."):
                        pytest.fail(f"Violacao de fronteira: {arq.name} importa de {modulo}")
                    if any(alias.name == "adapters" for alias in no.names) and (
                        no.level > 0 or modulo == "omnime"
                    ):
                        pytest.fail(f"Violacao de fronteira: {arq.name} importa subpacote adapters")

    def test_subcontroladores_nao_importam_bootstrap(self) -> None:
        raiz = self._raiz_omnime()
        for arq in sorted(raiz.glob("controlador_*.py")):
            arvore = ast.parse(arq.read_text(encoding="utf-8"), filename=str(arq))
            for no in ast.walk(arvore):
                if isinstance(no, ast.Import):
                    for alias in no.names:
                        if alias.name == "omnime.bootstrap" or alias.name.startswith("omnime.bootstrap."):
                            pytest.fail(f"Violacao DIP: {arq.name} importa {alias.name}")
                elif isinstance(no, ast.ImportFrom):
                    modulo = no.module or ""
                    if "bootstrap" in [p for p in modulo.split(".") if p] or (
                        any(alias.name == "bootstrap" for alias in no.names)
                        and (no.level > 0 or modulo == "omnime")
                    ):
                        pytest.fail(f"Violacao DIP: {arq.name} importa de {'.' * no.level}{modulo}")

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

    @staticmethod
    def _validar_sem_acesso_env(arvore: ast.AST, rel_path: str) -> None:
        alvos_os = {"environ", "environb", "getenv", "getenvb", "putenv", "unsetenv"}
        nomes_os = {"os"}
        for no in ast.walk(arvore):
            if isinstance(no, ast.Import):
                for alias in no.names:
                    if alias.name == "os" and alias.asname:
                        nomes_os.add(alias.asname)
        for no in ast.walk(arvore):
            if isinstance(no, ast.Attribute) and no.attr in alvos_os:
                if isinstance(no.value, ast.Name) and no.value.id in nomes_os:
                    pytest.fail(f"Violacao: {rel_path} referencia {no.value.id}.{no.attr}")
            elif isinstance(no, ast.ImportFrom) and no.level == 0 and no.module == "os":
                for alias in no.names:
                    if alias.name == "*" or alias.name in alvos_os:
                        pytest.fail(f"Violacao: {rel_path} importa {alias.name} diretamente de os")
            elif (
                isinstance(no, ast.Call)
                and isinstance(no.func, ast.Name)
                and no.func.id == "getattr"
                and len(no.args) >= 2
                and isinstance(no.args[0], ast.Name)
                and no.args[0].id in nomes_os
                and isinstance(no.args[1], ast.Constant)
                and no.args[1].value in alvos_os
            ):
                pytest.fail(f"Violacao: {rel_path} acessa {no.args[0].id}.{no.args[1].value} via getattr")

    @pytest.mark.parametrize(
        "codigo_proibido",
        [
            "import os\nx = os.environ.get('A')\n",
            "import os\nx = os.getenv('A')\n",
            "import os\nx = os.environb\n",
            "import os\nx = os.getenvb(b'A')\n",
            "import os\nos.putenv('A', '1')\n",
            "import os\nos.unsetenv('A')\n",
            "from os import environ\n",
            "from os import getenv as g\n",
            "from os import *\n",
            "import os as sistema\nx = sistema.getenv('A')\n",
            "import os\nx = getattr(os, 'environ')\n",
        ],
    )
    def test_guarda_env_detecta_todas_as_variantes_proibidas(self, codigo_proibido: str) -> None:
        arvore = ast.parse(codigo_proibido, filename="<amostra>")
        with pytest.raises(pytest.fail.Exception):
            self._validar_sem_acesso_env(arvore, "<amostra>")

    def test_presentation_e_ui_nao_mutam_os_environ(self) -> None:
        raiz = self._raiz_omnime()
        for sub in ("presentation", "ui"):
            for arq in (raiz / sub).rglob("*.py"):
                arvore = ast.parse(arq.read_text(encoding="utf-8"), filename=str(arq))
                self._validar_sem_acesso_env(arvore, str(arq.relative_to(raiz)))

    def test_nucleo_e_controladores_nao_referenciam_os_environ(self) -> None:
        raiz = self._raiz_omnime()
        alvos = [
            *(raiz / "domain").rglob("*.py"),
            *(raiz / "ports").rglob("*.py"),
            *(raiz / "services").rglob("*.py"),
            raiz / "orquestrador.py",
            *sorted(raiz.glob("controlador*.py")),
        ]
        for arq in alvos:
            arvore = ast.parse(arq.read_text(encoding="utf-8"), filename=str(arq))
            self._validar_sem_acesso_env(arvore, str(arq.relative_to(raiz)))

    @staticmethod
    def _validar_sem_import_infra(arvore: ast.AST, rel_path: str) -> None:
        for no in ast.walk(arvore):
            if isinstance(no, ast.Import):
                for alias in no.names:
                    partes = alias.name.split(".")
                    if alias.name == "omnime.infra" or alias.name.startswith("omnime.infra.") or (
                        len(partes) >= 2 and partes[0] == "omnime" and partes[1] == "infra"
                    ):
                        pytest.fail(f"Violacao hexagonal: {rel_path} importa {alias.name}")
            elif isinstance(no, ast.ImportFrom):
                modulo = no.module or ""
                partes = [p for p in modulo.split(".") if p]
                if "infra" in partes:
                    pytest.fail(
                        f"Violacao hexagonal: {rel_path} importa de {'.' * no.level}{modulo}"
                    )
                if any(alias.name == "infra" for alias in no.names) and (
                    no.level > 0 or modulo == "omnime"
                ):
                    pytest.fail(f"Violacao hexagonal: {rel_path} importa subpacote infra")

    @pytest.mark.parametrize(
        "codigo_proibido",
        [
            "import omnime.infra\n",
            "import omnime.infra.paths as p\n",
            "from omnime.infra.paths import obter_library_dir_padrao\n",
            "from ..infra.season_cache_store import SeasonCacheStore\n",
            "from omnime import infra\n",
            "from . import infra\n",
        ],
    )
    def test_guarda_infra_detecta_todas_as_variantes_proibidas(self, codigo_proibido: str) -> None:
        arvore = ast.parse(codigo_proibido, filename="<amostra>")
        with pytest.raises(pytest.fail.Exception):
            self._validar_sem_import_infra(arvore, "<amostra>")

    def test_servicos_e_controladores_nao_importam_infra(self) -> None:
        raiz = self._raiz_omnime()
        alvos = [
            *(raiz / "ports").rglob("*.py"),
            *(raiz / "services").rglob("*.py"),
            raiz / "orquestrador.py",
            *sorted(raiz.glob("controlador*.py")),
            *(raiz / "presentation").rglob("*.py"),
            *(raiz / "ui").rglob("*.py"),
        ]
        for arq in alvos:
            arvore = ast.parse(arq.read_text(encoding="utf-8"), filename=str(arq))
            self._validar_sem_import_infra(arvore, str(arq.relative_to(raiz)))

    @staticmethod
    def _validar_domain_isolado(arvore: ast.AST, rel_path: str) -> None:
        bibliotecas_proibidas = {
            "os",
            "pathlib",
            "shutil",
            "sqlite3",
            "requests",
            "qbittorrentapi",
            "subprocess",
            "webbrowser",
            "winreg",
            "urllib",
            "http",
            "socket",
            "ssl",
            "ctypes",
            "tempfile",
            "glob",
            "asyncio",
            "multiprocessing",
            "PySide6",
            "PIL",
            "tkinter",
            "_tkinter",
            "customtkinter",
        }

        def _eh_interno_domain(nome_mod: str) -> bool:
            return nome_mod == "omnime.domain" or nome_mod.startswith("omnime.domain.")

        for no in ast.walk(arvore):
            if isinstance(no, ast.Import):
                for alias in no.names:
                    topo = alias.name.split(".")[0]
                    if topo in bibliotecas_proibidas:
                        pytest.fail(f"Violacao pureza domain em {rel_path}: {alias.name}")
                    if topo == "omnime" and not _eh_interno_domain(alias.name):
                        pytest.fail(f"Violacao fronteira domain em {rel_path}: {alias.name}")
            elif isinstance(no, ast.ImportFrom):
                modulo = no.module or ""
                if no.level >= 2:
                    pytest.fail(
                        f"Violacao fronteira domain em {rel_path}: import relativo externo "
                        f"{'.' * no.level}{modulo}"
                    )
                if no.level == 0:
                    topo = modulo.split(".")[0]
                    if topo in bibliotecas_proibidas:
                        pytest.fail(f"Violacao pureza domain em {rel_path}: {modulo}")
                    if topo == "omnime" and not _eh_interno_domain(modulo):
                        pytest.fail(f"Violacao fronteira domain em {rel_path}: {modulo}")

    @pytest.mark.parametrize(
        "codigo_proibido",
        [
            "import os\n",
            "import urllib.request\n",
            "from socket import create_connection\n",
            "from ..services.catalogo_watchlist import CatalogoWatchlistService\n",
            "import omnime.infra.paths\n",
            "from omnime.domain_extra import vazamento\n",
            "import omnime.domain_vazamento\n",
            "from omnime import bootstrap\n",
        ],
    )
    def test_guarda_domain_detecta_todas_as_variantes_proibidas(self, codigo_proibido: str) -> None:
        arvore = ast.parse(codigo_proibido, filename="<amostra>")
        with pytest.raises(pytest.fail.Exception):
            self._validar_domain_isolado(arvore, "<amostra>")

    def test_domain_isolado_de_camadas_externas_e_io(self) -> None:
        raiz = self._raiz_omnime()
        for arq in (raiz / "domain").rglob("*.py"):
            arvore = ast.parse(arq.read_text(encoding="utf-8"), filename=str(arq))
            self._validar_domain_isolado(arvore, str(arq.relative_to(raiz)))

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
        modulos_internos = {"adapters", "repositories", "infra", "config", "preferencias_portateis"}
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


class TestConsistenciaDocumentalVersao:
    """Garante alinhamento automatico entre InfoVersao.NUMERO e a documentacao viva."""

    @staticmethod
    def _raiz_repo() -> Path:
        return Path(__file__).resolve().parents[2]

    def test_docs_readme_e_contexto_alinhados_com_info_versao(self) -> None:
        raiz = self._raiz_repo()
        tag_esperada = InfoVersao.tag()

        docs_readme = (raiz / "docs" / "README.md").read_text(encoding="utf-8")
        linhas_contexto = [
            linha for linha in docs_readme.splitlines() if "arquitetura/CONTEXTO.md" in linha
        ]
        assert linhas_contexto, "Referencia a arquitetura/CONTEXTO.md ausente em docs/README.md"
        assert tag_esperada in linhas_contexto[0], (
            f"Drift de versao em docs/README.md: esperado {tag_esperada} na linha {linhas_contexto[0]!r}"
        )

        contexto = (raiz / "docs" / "arquitetura" / "CONTEXTO.md").read_text(encoding="utf-8")
        linhas_status = [
            linha for linha in contexto.splitlines() if linha.strip().startswith("Status:")
        ]
        assert linhas_status, "Linha 'Status:' ausente em docs/arquitetura/CONTEXTO.md"
        assert tag_esperada in linhas_status[0], (
            f"Drift de versao no Status de CONTEXTO.md: esperado {tag_esperada} em {linhas_status[0]!r}"
        )

        match_secao = re.search(r"^##\s+\d+\.\s+Estado Atual.*$", contexto, flags=re.MULTILINE)
        assert match_secao is not None, "Secao 'Estado Atual' ausente em docs/arquitetura/CONTEXTO.md"
        assert tag_esperada in match_secao.group(0), (
            f"Drift de versao na secao Estado Atual de CONTEXTO.md: "
            f"esperado {tag_esperada} em {match_secao.group(0)!r}"
        )


class TestMetricasCoesaoAst:
    """Formaliza limites objetivos de coesao: metodos publicos em fachadas, CC <= 12 e pytest-cov."""

    LIMITE_METODOS_PUBLICOS_PADRAO = 20
    TETOS_FACHADAS_CONGELADAS: dict[tuple[str, str], int] = {
        ("controlador.py", "ControladorApp"): 56,
        ("orquestrador.py", "OrquestradorOmnime"): 55,
        ("ui/pyside6/app.py", "InterfaceGraficaQt"): 29,
    }

    @staticmethod
    def _raiz_repo() -> Path:
        return Path(__file__).resolve().parents[2]

    @classmethod
    def _contar_metodos_publicos(cls, classe: ast.ClassDef) -> list[str]:
        return [
            no.name
            for no in classe.body
            if isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef)) and not no.name.startswith("_")
        ]

    @classmethod
    def _validar_limite_metodos_publicos(
        cls,
        arvore: ast.AST,
        rel_path: str,
        *,
        limite_padrao: int = LIMITE_METODOS_PUBLICOS_PADRAO,
        tetos_fachadas: dict[tuple[str, str], int] | None = None,
    ) -> None:
        tetos = cls.TETOS_FACHADAS_CONGELADAS if tetos_fachadas is None else tetos_fachadas
        rel_norm = rel_path.replace("\\", "/")
        for no in ast.walk(arvore):
            if not isinstance(no, ast.ClassDef):
                continue
            publicos = cls._contar_metodos_publicos(no)
            limite = tetos.get((rel_norm, no.name), limite_padrao)
            if len(publicos) > limite:
                pytest.fail(
                    f"Violacao de coesao em {rel_norm}::{no.name}: "
                    f"{len(publicos)} metodos publicos excedem o teto explicito de {limite}."
                )

    def test_guarda_limite_metodos_publicos_rejeita_excesso(self) -> None:
        metodos_21 = "\n".join(f"    def acao_{i}(self) -> None:\n        pass" for i in range(21))
        codigo = f"class ServicoInchado:\n{metodos_21}\n"
        arvore = ast.parse(codigo, filename="<amostra>")
        with pytest.raises(pytest.fail.Exception, match="excedem o teto explicito de 20"):
            self._validar_limite_metodos_publicos(arvore, "services/servico_inchado.py")

        metodos_3 = "\n".join(f"    def f_{i}(self) -> None:\n        pass" for i in range(3))
        arvore_fachada = ast.parse(f"class FachadaCongelada:\n{metodos_3}\n", filename="<fachada>")
        with pytest.raises(pytest.fail.Exception, match="excedem o teto explicito de 2"):
            self._validar_limite_metodos_publicos(
                arvore_fachada,
                "fachada.py",
                tetos_fachadas={("fachada.py", "FachadaCongelada"): 2},
            )

    def test_classes_omnime_respeitam_limites_metodos_publicos(self) -> None:
        raiz_omnime = self._raiz_repo() / "omnime"
        fachadas_encontradas: set[tuple[str, str]] = set()
        for arq in sorted(raiz_omnime.rglob("*.py")):
            rel = str(arq.relative_to(raiz_omnime)).replace("\\", "/")
            arvore = ast.parse(arq.read_text(encoding="utf-8"), filename=str(arq))
            for no in ast.walk(arvore):
                if isinstance(no, ast.ClassDef) and (rel, no.name) in self.TETOS_FACHADAS_CONGELADAS:
                    fachadas_encontradas.add((rel, no.name))
            self._validar_limite_metodos_publicos(arvore, rel)
        obsoletas = set(self.TETOS_FACHADAS_CONGELADAS) - fachadas_encontradas
        assert not obsoletas, f"Entradas obsoletas em TETOS_FACHADAS_CONGELADAS: {sorted(obsoletas)}"

    def test_pyproject_formaliza_mccabe_e_pytest_cov(self) -> None:
        import tomllib

        raiz = self._raiz_repo()
        pyproject = tomllib.loads((raiz / "pyproject.toml").read_text(encoding="utf-8"))
        lint_cfg = pyproject.get("tool", {}).get("ruff", {}).get("lint", {})
        selecionadas = {str(regra) for regra in lint_cfg.get("select", [])}
        assert "C901" in selecionadas or "C90" in selecionadas, (
            f"Regra McCabe (C901) deve estar habilitada em [tool.ruff.lint].select: {sorted(selecionadas)}"
        )
        mccabe = lint_cfg.get("mccabe", {})
        assert int(mccabe.get("max-complexity", 999)) <= 12, (
            f"Complexidade ciclomática maxima deve ser <= 12, obtido: {mccabe}"
        )
        dev_deps = pyproject.get("project", {}).get("optional-dependencies", {}).get("dev", [])
        assert any(str(dep).lower().startswith("pytest-cov") for dep in dev_deps), (
            "pytest-cov deve constar em [project.optional-dependencies].dev"
        )
        cov_run = pyproject.get("tool", {}).get("coverage", {}).get("run", {})
        assert cov_run.get("branch") is True, "[tool.coverage.run] deve habilitar branch = true"
        assert "omnime" in cov_run.get("source", []), "[tool.coverage.run].source deve incluir 'omnime'"

        workflow_ci = (raiz / ".github" / "workflows" / "tests.yml").read_text(encoding="utf-8")
        assert "--cov-branch" in workflow_ci, "Workflow tests.yml deve medir cobertura de branches (--cov-branch)"
        assert "--cov-report=json:coverage.json" in workflow_ci, (
            "Workflow tests.yml deve gerar coverage.json para o gate do nucleo nao-GUI"
        )
        assert "pytest tests/e2e" in workflow_ci, "Workflow tests.yml deve executar a suite E2E (tests/e2e)"
