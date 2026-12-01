"""Testes unitarios para deteccao/instalacao do MKVToolNix, status 4/4 e Wizard inicial."""
from __future__ import annotations

import os
import socket
import time
from pathlib import Path
from unittest.mock import MagicMock

from PySide6.QtCore import qInstallMessageHandler
from PySide6.QtWidgets import QApplication

from omnime.adapters.qbittorrent_adapter import QBittorrentAdapter
from omnime.adapters.tradutor_cli_adapter import TradutorLegendasCliAdapter
from omnime.controlador_configuracao import ControladorConfiguracao
from omnime.controlador_ferramentas import ControladorFerramentas
from omnime.detector_ferramentas import ORIGEM_AUSENTE, ORIGEM_PORTATIL, DetectorFerramentas
from omnime.domain.enums import StatusConexaoDownloader
from omnime.infra.config_store import EnvJsonConfigStore
from omnime.infra.instalador_dependencias import InstaladorDependencias
from omnime.orquestrador import OrquestradorOmnime
from omnime.ports.managed_qbittorrent_port import ResultadoPreparacaoQB
from omnime.presentation.contracts import TOOL_MKVTOOLNIX, TOOL_MODE_WINGET, SystemStatusDTO
from omnime.presentation.onboarding_presenter import (
    apresentar_banner_onboarding,
    formatar_status_rodape_completo,
)
from omnime.presentation.sidebar_counters import apresentar_status_sidebar
from omnime.repositories.sqlite_repository import RepositorioSqlite
from omnime.ui.factory import criar_interface
from tests.fakes import FakeIndexer, FakeMetadata, FakePlayer, FakePostProcessor, FakeView


class _DownloaderFakeMkv:
    def esta_online(self) -> bool:
        return True

    def adicionar_torrent(self, magnet_url: str, save_path: str | None = None, category: str | None = None) -> str | None:
        return None

    def obter_status_torrents(self) -> dict:
        return {}

    def obter_status_torrents_em_lote(self, hashes: object) -> dict:
        return {}

    def listar_arquivos_torrent(self, torrent_hash: str) -> list:
        return []

    def definir_prioridade_arquivos(self, torrent_hash: str, file_ids: list[int], priority: int) -> bool:
        return True

    def obter_arquivo_episodio(self, torrent_hash: str, episode_number: float, season_number: int | None = None) -> str | None:
        return None

    def esta_concluido_para_processamento(self, torrent_hash: str, episode_number: float | None = None) -> bool:
        return False

    def mover_torrent(self, torrent_hash: str, novo_save_path: str) -> bool:
        return True

    def remover_torrent(self, torrent_hash: str, apagar_dados: bool = False) -> bool:
        return True


class _ManagedQbFakeMkv:
    def __init__(self, exe_path: str) -> None:
        self._exe = exe_path

    def detectar_executavel(self, caminho_customizado: str = "") -> str:
        return caminho_customizado or self._exe

    def garantir_perfil_e_credenciais(
        self, profile_dir: str, url_atual: str, usuario_atual: str, senha_atual: str
    ) -> ResultadoPreparacaoQB:
        _ = profile_dir
        return ResultadoPreparacaoQB(url_atual, usuario_atual, senha_atual, 18080, "", False)

    def garantir_em_execucao(
        self, exe_path: str, profile_dir: str, url: str, testar_online: object, forcar: bool = False
    ) -> tuple[bool, str]:
        _ = (exe_path, profile_dir, url, testar_online, forcar)
        return True, "ok"

    def encerrar_se_gerenciado(self, encerrar_api_cb: object) -> bool:
        _ = encerrar_api_cb
        return False


def test_detector_e_adaptador_tradutor_resolvem_mkvtoolnix_portatil_e_injetam_path(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("PATH", "")
    monkeypatch.setattr("omnime.detector_ferramentas._consultar_app_paths", lambda _nome: "")
    monkeypatch.setattr("omnime.detector_ferramentas._raizes_programas", lambda: [])

    det = DetectorFerramentas(str(tmp_path))
    assert det.detectar_mkvtoolnix().origem == ORIGEM_AUSENTE

    tdl_exe = tmp_path / "bin" / "TradutorLegendas" / "TradutorLegendas.exe"
    tdl_exe.parent.mkdir(parents=True, exist_ok=True)
    tdl_exe.write_bytes(b"MZ")

    adaptador_sem = TradutorLegendasCliAdapter(str(tdl_exe), diretorio_base=str(tmp_path))
    assert adaptador_sem.esta_disponivel() is True
    assert adaptador_sem.mkvtoolnix_disponivel() is False

    mkv_exe = tmp_path / "bin" / "mkvtoolnix" / "mkvmerge.exe"
    mkv_exe.parent.mkdir(parents=True, exist_ok=True)
    mkv_exe.write_bytes(b"MZ")

    res = det.detectar_mkvtoolnix()
    assert res.encontrado is True
    assert res.origem == ORIGEM_PORTATIL
    assert os.path.normcase(res.caminho) == os.path.normcase(str(mkv_exe))

    adaptador_com = TradutorLegendasCliAdapter(str(tdl_exe), diretorio_base=str(tmp_path))
    assert adaptador_com.mkvtoolnix_disponivel() is True
    env_filho = adaptador_com._construir_env_utf8()
    assert str(mkv_exe.parent) in env_filho.get("PATH", "")


def test_status_4_de_4_na_sidebar_banner_e_rodape() -> None:
    st_sem_mkv = SystemStatusDTO(
        qbittorrent_online=True,
        tradutor_disponivel=True,
        mpchc_disponivel=True,
        scheduler_ativo=True,
        mkvtoolnix_disponivel=False,
    )
    sb = apresentar_status_sidebar(st_sem_mkv)
    assert "mkv" in sb.badges
    assert sb.badges["mkv"][0] == "● Ausente"
    assert sb.algum_servico_indisponivel is True

    vm = apresentar_banner_onboarding(st_sem_mkv, dispensado=False)
    assert vm.visivel is True
    assert vm.prontos_count == 3
    assert vm.total_count == 4

    alerta = formatar_status_rodape_completo(st_sem_mkv)
    assert alerta is not None and "MKVToolNix" in alerta

    st_completo = SystemStatusDTO(
        qbittorrent_online=True,
        tradutor_disponivel=True,
        mpchc_disponivel=True,
        scheduler_ativo=True,
        mkvtoolnix_disponivel=True,
    )
    assert apresentar_status_sidebar(st_completo).algum_servico_indisponivel is False
    assert apresentar_banner_onboarding(st_completo).visivel is False
    assert formatar_status_rodape_completo(st_completo) is None


def test_preparar_todos_servicos_instala_mkvtoolnix_via_winget(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("PATH", "")
    monkeypatch.setattr("omnime.detector_ferramentas._consultar_app_paths", lambda _nome: "")
    monkeypatch.setattr("omnime.detector_ferramentas._raizes_programas", lambda: [])

    tdl_exe = tmp_path / "bin" / "TradutorLegendas" / "TradutorLegendas.exe"
    tdl_exe.parent.mkdir(parents=True, exist_ok=True)
    tdl_exe.write_bytes(b"MZ")
    mpc_exe = tmp_path / "bin" / "mpc-hc" / "mpc-hc64.exe"
    mpc_exe.parent.mkdir(parents=True, exist_ok=True)
    mpc_exe.write_bytes(b"MZ")
    qb_exe = tmp_path / "bin" / "qbittorrent" / "qbittorrent.exe"
    qb_exe.parent.mkdir(parents=True, exist_ok=True)
    qb_exe.write_bytes(b"MZ")

    class _InstaladorWingetMkv:
        WINGET_ID_MPCHC = InstaladorDependencias.WINGET_ID_MPCHC
        WINGET_ID_QBITTORRENT = InstaladorDependencias.WINGET_ID_QBITTORRENT
        WINGET_ID_MKVTOOLNIX = InstaladorDependencias.WINGET_ID_MKVTOOLNIX

        def __init__(self) -> None:
            self.pacotes: list[str] = []

        def baixar_tradutor(self, ao_progredir=None, cancelado=None) -> str:
            return str(tdl_exe)

        def baixar_mpchc_portatil(self, ao_progredir=None, cancelado=None) -> str:
            return str(mpc_exe)

        def instalar_via_winget(self, pacote_id: str) -> bool:
            self.pacotes.append(pacote_id)
            if pacote_id == self.WINGET_ID_MKVTOOLNIX:
                mkv = tmp_path / "bin" / "mkvtoolnix" / "mkvmerge.exe"
                mkv.parent.mkdir(parents=True, exist_ok=True)
                mkv.write_bytes(b"MZ")
                return True
            return False

        def configurar_webserver_mpchc_sistema(self) -> bool:
            return True

    store = EnvJsonConfigStore(diretorio_execucao=str(tmp_path), diretorio_projeto=str(tmp_path))
    orq = OrquestradorOmnime(
        repo=RepositorioSqlite(str(tmp_path / "mkv.db")),
        metadata=FakeMetadata(""),
        indexer=FakeIndexer(),
        downloader=_DownloaderFakeMkv(),
        post_processor=FakePostProcessor(),
        player=FakePlayer(),
        library_dir=str(tmp_path / "Bib"),
        config_store=store,
        managed_qbittorrent=_ManagedQbFakeMkv(str(qb_exe)),
    )
    view = FakeView()
    instalador = _InstaladorWingetMkv()
    ctrl = ControladorConfiguracao(
        caminho_env=str(tmp_path / ".env"),
        orquestrador=orq,
        view=view,
        executar_tarefa=lambda fn, _nome: fn(),
        log_ui=lambda _m: None,
        config_store=store,
        system_launcher=MagicMock(),
        detector=DetectorFerramentas(str(tmp_path)),
        instalador=instalador,
    )
    try:
        resultados: list[tuple[bool, str]] = []
        ctrl.preparar_todos_servicos(
            ao_concluir=lambda ok, msg: resultados.append((ok, msg))
        )
        assert instalador.WINGET_ID_MKVTOOLNIX in instalador.pacotes
        assert resultados and resultados[0][0] is True
    finally:
        orq.encerrar()


def test_boot_interface_qt_nao_emite_warning_qfont_setpointsize() -> None:
    mensagens: list[str] = []
    anterior = qInstallMessageHandler(lambda _t, _ctx, msg: mensagens.append(str(msg)))
    try:
        view = criar_interface("pyside6", tema_inicial="escuro")
        try:
            view.show()
            QApplication.processEvents()
        finally:
            view.close()
            QApplication.processEvents()
    finally:
        qInstallMessageHandler(anterior)
    assert not any("QFont::setPointSize" in m for m in mensagens), mensagens


def test_wizard_inicial_presenter_perfis_e_bloqueio_4_de_4() -> None:
    from omnime.presentation.contracts import AppConfigDTO
    from omnime.presentation.wizard_inicial_presenter import (
        PERFIL_COMPACTO,
        PERFIL_PERSONALIZADO,
        PERFIL_RECOMENDADO,
        aplicar_perfil_inicial_em_config,
        avaliar_wizard_inicial,
        listar_perfis_iniciais,
    )

    perfis = listar_perfis_iniciais()
    assert [p.chave for p in perfis] == [PERFIL_RECOMENDADO, PERFIL_COMPACTO, PERFIL_PERSONALIZADO]

    base = AppConfigDTO(
        library_dir="C:/Bib",
        tradutor_exe_path="",
        mpchc_exe_path="",
        qb_url="http://127.0.0.1:18080",
        qb_username="omnime",
        qb_password="",
        temp_downloads_dir="C:/TempAntigo",
    )
    rec = aplicar_perfil_inicial_em_config(base, PERFIL_RECOMENDADO, "D:/Animes")
    assert rec.library_dir == "D:/Animes" and rec.auto_delete_watched_video is True and rec.temp_downloads_dir == ""
    comp = aplicar_perfil_inicial_em_config(base, PERFIL_COMPACTO, "D:/Animes")
    assert comp.qb_encerrar_ao_sair is True and comp.qb_modo == "gerenciado"
    pers = aplicar_perfil_inicial_em_config(base, PERFIL_PERSONALIZADO, "D:/Animes", "E:/TempDL")
    assert pers.temp_downloads_dir == "E:/TempDL"

    assert avaliar_wizard_inicial(None).bloqueado is False
    for faltando in (
        SystemStatusDTO(False, True, True, True, mkvtoolnix_disponivel=True),
        SystemStatusDTO(True, False, True, True, mkvtoolnix_disponivel=True),
        SystemStatusDTO(True, True, False, True, mkvtoolnix_disponivel=True),
        SystemStatusDTO(True, True, True, True, mkvtoolnix_disponivel=False),
    ):
        vm = avaliar_wizard_inicial(faltando)
        assert vm.bloqueado is True
        assert vm.prontos_count == 3 and vm.total_count == 4

    vm_ok = avaliar_wizard_inicial(SystemStatusDTO(True, True, True, True, mkvtoolnix_disponivel=True))
    assert vm_ok.bloqueado is False and vm_ok.prontos_count == 4


def test_interface_qt_bloqueia_no_wizard_ate_4_de_4_e_trava_scheduler(tmp_path: Path) -> None:
    from PySide6.QtWidgets import QPushButton

    from omnime.controlador_catalogo import ControladorCatalogo
    from omnime.presentation.wizard_inicial_presenter import (
        PASSO_CONCLUIDO,
        PASSO_DEPENDENCIAS,
        PERFIL_PERSONALIZADO,
    )

    view = criar_interface("pyside6", tema_inicial="escuro")
    try:
        # 1) Quando falta MKVToolNix, interface alterna para o Wizard bloqueante sem botao Ocultar
        st_faltando = SystemStatusDTO(True, True, True, False, mkvtoolnix_disponivel=False)
        view.update_system_status(st_faltando)
        QApplication.processEvents()
        assert view._stack_janela.currentWidget() is view.wizard_inicial
        textos_botoes = [b.text() for b in view.wizard_inicial.findChildren(QPushButton)]
        assert not any("Ocultar" in t or "Pular" in t for t in textos_botoes)

        # 2) Selecionar perfil Personalizado exibe campo temp e avanca para dependencias
        view.wizard_inicial._radios_perfil[PERFIL_PERSONALIZADO].setChecked(True)
        assert view.wizard_inicial.box_personalizado.isHidden() is False
        view.wizard_inicial.btn_continuar_passo1.click()
        assert view.wizard_inicial._stack.currentIndex() == PASSO_DEPENDENCIAS

        # 3) Ao completar 4/4, vai para passo Concluido; ao clicar Comecar, libera janela principal
        st_pronto = SystemStatusDTO(True, True, True, False, mkvtoolnix_disponivel=True)
        view.update_system_status(st_pronto)
        QApplication.processEvents()
        assert view.wizard_inicial._stack.currentIndex() == PASSO_CONCLUIDO
        assert view._stack_janela.currentWidget() is view.wizard_inicial
        view.wizard_inicial.btn_concluir.click()
        assert view._stack_janela.currentWidget() is view._pagina_principal
    finally:
        view.close()
        QApplication.processEvents()

    # 4) ControladorCatalogo nao inicia scheduler quando faltar MKVToolNix no boot
    post_sem_mkv = FakePostProcessor()
    post_sem_mkv.mkvtoolnix_disponivel = lambda: False  # type: ignore[attr-defined]
    orq = OrquestradorOmnime(
        repo=RepositorioSqlite(str(tmp_path / "wiz.db")),
        metadata=FakeMetadata(""),
        indexer=FakeIndexer(),
        downloader=_DownloaderFakeMkv(),
        post_processor=post_sem_mkv,
        player=FakePlayer(),
        library_dir=str(tmp_path / "Bib"),
        managed_qbittorrent=_ManagedQbFakeMkv(str(tmp_path / "qb.exe")),
    )
    try:
        view_fake = FakeView()
        cat = ControladorCatalogo(
            orquestrador=orq,
            view=view_fake,
            pool_capas=MagicMock(),
            executar_tarefa=lambda fn, _n: fn(),
            renderizar_watchlist_ui=lambda: None,
            log_ui=lambda _m: None,
            refresh_system_status=lambda: None,
            assincrono=False,
        )
        orq.sincronizar_temporada = lambda **kw: []  # type: ignore[method-assign]
        cat.load_initial_data()
        assert orq._scheduler.ativo is False
    finally:
        orq.encerrar()


def test_janela_inicia_bloqueada_sem_pular_passo1_e_expoe_opcoes_individuais_passo2() -> None:
    """Interface abre bloqueada antes do primeiro status, nao pula Passo 1 e exibe opcoes individuais."""
    from PySide6.QtWidgets import QPushButton

    from omnime.presentation.wizard_inicial_presenter import PASSO_BOAS_VINDAS, PASSO_DEPENDENCIAS

    view = criar_interface("pyside6", tema_inicial="escuro")
    try:
        # Logo apos instanciar (antes de qualquer update_system_status), ja deve abrir no Wizard
        assert view._stack_janela.currentWidget() is view.wizard_inicial
        assert view.wizard_inicial._stack.currentIndex() == PASSO_BOAS_VINDAS

        # Recebe status faltando -> permanece no Passo 1 sem pular
        view.update_system_status(SystemStatusDTO(False, False, False, False, mkvtoolnix_disponivel=False))
        QApplication.processEvents()
        assert view.wizard_inicial._stack.currentIndex() == PASSO_BOAS_VINDAS

        # Mesmo que 4/4 fique pronto enquanto usuario ainda esta no Passo 1, nao pula para Passo 3
        view.update_system_status(SystemStatusDTO(True, True, True, False, mkvtoolnix_disponivel=True))
        QApplication.processEvents()
        assert view.wizard_inicial._stack.currentIndex() == PASSO_BOAS_VINDAS

        # Avanca para Passo 2 e confirma presencia de botoes individuais para todas as ferramentas
        view.wizard_inicial.btn_continuar_passo1.click()
        assert view.wizard_inicial._stack.currentIndex() == PASSO_DEPENDENCIAS
        textos = [b.text() for b in view.wizard_inicial.findChildren(QPushButton)]
        assert "Preparar / Conectar" in textos
        assert textos.count("Instalar (Winget)") == 3  # qBittorrent, MPC-HC, MKVToolNix
        assert textos.count("Baixar Portátil") == 2  # MPC-HC, Tradutor
        assert textos.count("Detectar") == 4  # Todas as 4 dependencias
        assert "Instalar e Preparar Tudo" in textos
    finally:
        view.close()
        QApplication.processEvents()


def test_controlador_ferramentas_detecta_e_instala_mkvtoolnix(tmp_path: Path, monkeypatch) -> None:
    """ControladorFerramentas deve suportar detectar e obter TOOL_MKVTOOLNIX via Winget."""
    monkeypatch.setenv("PATH", "")
    monkeypatch.setattr("omnime.detector_ferramentas._consultar_app_paths", lambda _n: "")
    monkeypatch.setattr("omnime.detector_ferramentas._raizes_programas", lambda: [])

    mkv_exe = tmp_path / "bin" / "mkvtoolnix" / "mkvmerge.exe"

    class _InstFakeMkv:
        WINGET_ID_MPCHC = InstaladorDependencias.WINGET_ID_MPCHC
        WINGET_ID_QBITTORRENT = InstaladorDependencias.WINGET_ID_QBITTORRENT
        WINGET_ID_MKVTOOLNIX = InstaladorDependencias.WINGET_ID_MKVTOOLNIX

        def baixar_tradutor(self, ao_progredir=None, cancelado=None) -> str:
            return ""

        def baixar_mpchc_portatil(self, ao_progredir=None, cancelado=None) -> str:
            return ""

        def instalar_via_winget(self, pacote_id: str) -> bool:
            if pacote_id == self.WINGET_ID_MKVTOOLNIX:
                mkv_exe.parent.mkdir(parents=True, exist_ok=True)
                mkv_exe.write_bytes(b"MZ")
                return True
            return False

        def configurar_webserver_mpchc_sistema(self) -> bool:
            return True

    ferr = ControladorFerramentas(
        executar_tarefa=lambda fn, _n: fn(),
        detector=DetectorFerramentas(str(tmp_path)),
        instalador=_InstFakeMkv(),
    )
    res_det: list = []
    ferr.detectar_ferramenta(TOOL_MKVTOOLNIX, res_det.append)
    assert res_det and res_det[0].sucesso is False

    res_obt: list = []
    ferr.obter_ferramenta(TOOL_MKVTOOLNIX, TOOL_MODE_WINGET, lambda _f, _m: None, res_obt.append)
    assert res_obt and res_obt[0].sucesso is True
    assert res_obt[0].caminho == str(mkv_exe)

    res_det2: list = []
    ferr.detectar_ferramenta(TOOL_MKVTOOLNIX, res_det2.append)
    assert res_det2 and res_det2[0].sucesso is True


def test_catalogo_boot_bloqueia_sync_quando_faltam_deps_e_qbittorrent_falha_rapido_loopback(
    tmp_path: Path,
) -> None:
    """Boot sem 4/4 nao chama sync_season, configuracao virgem nao abre qBittorrent e TCP loopback falha <2s."""
    from omnime.controlador_catalogo import ControladorCatalogo

    post_sem_mkv = FakePostProcessor()
    post_sem_mkv.mkvtoolnix_disponivel = lambda: False  # type: ignore[attr-defined]
    orq = OrquestradorOmnime(
        repo=RepositorioSqlite(str(tmp_path / "boot_blk.db")),
        metadata=FakeMetadata(""),
        indexer=FakeIndexer(),
        downloader=_DownloaderFakeMkv(),
        post_processor=post_sem_mkv,
        player=FakePlayer(),
        library_dir=str(tmp_path / "Bib"),
        managed_qbittorrent=_ManagedQbFakeMkv(str(tmp_path / "qb.exe")),
    )
    try:
        chamou_sync = False

        def _sync_espia(**_kw):
            nonlocal chamou_sync
            chamou_sync = True
            return []

        orq.sincronizar_temporada = _sync_espia  # type: ignore[method-assign]
        boot_qb = MagicMock()
        cat = ControladorCatalogo(
            orquestrador=orq,
            view=FakeView(),
            pool_capas=MagicMock(),
            executar_tarefa=lambda fn, _n: fn(),
            renderizar_watchlist_ui=lambda: None,
            log_ui=lambda _m: None,
            refresh_system_status=lambda: None,
            assincrono=False,
            garantir_qbittorrent_boot=boot_qb,
        )
        cat.load_initial_data()
        assert boot_qb.called
        assert chamou_sync is False
        assert orq._scheduler.ativo is False
    finally:
        orq.encerrar()

    # Garante porta loopback fechada livre para sondagem TCP rapida
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        porta_livre = s.getsockname()[1]

    adaptador = QBittorrentAdapter(url=f"http://127.0.0.1:{porta_livre}", username="u", password="p")
    inicio = time.monotonic()
    diag = adaptador.diagnosticar_conexao()
    decorrido = time.monotonic() - inicio
    assert diag.ok is False
    assert diag.codigo == StatusConexaoDownloader.OFFLINE_RECUSADO
    assert decorrido < 2.0

