"""Testes unitarios dedicados para o subcontrolador ControladorAtualizacao."""
from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

from omnime.controlador_atualizacao import ControladorAtualizacao
from omnime.ports.config_store_port import ConfigStorePort
from omnime.ports.updater_port import (
    PlanoAplicacaoAtualizacao,
    ResultadoVerificacaoAtualizacao,
    UpdaterPort,
)
from omnime.presentation.contracts import (
    TOOL_TRADUTOR,
    AppConfigDTO,
    ToolActionResultDTO,
    UpdateInfoDTO,
)
from tests.fakes.fake_view import FakeView


class FakeConfigStoreAtualizacao:
    """Duble em memoria de ConfigStorePort para validar persistencia de versao ignorada."""

    def __init__(self, base_dir: str) -> None:
        self._base_dir = base_dir
        self.salvos: list[tuple[str, Any]] = []

    def carregar(self) -> Any:
        return None

    def salvar(self, caminho_env: str, config: Any) -> None:
        self.salvos.append((caminho_env, config))

    def resetar(self) -> None:
        pass

    def obter_diretorio_projeto(self) -> str:
        return self._base_dir

    def obter_diretorio_execucao(self) -> str:
        return self._base_dir

    def obter_db_path(self) -> str:
        return f"{self._base_dir}/omnime.db"

    def obter_capas_dir(self) -> str:
        return f"{self._base_dir}/capas"

    def obter_log_dir(self) -> str:
        return f"{self._base_dir}/logs"

    def obter_animes_recolhidos(self) -> set[int]:
        return set()

    def salvar_animes_recolhidos(self, ids: Sequence[int]) -> None:
        _ = ids

    def salvar_tema(self, tema: str) -> None:
        _ = tema


@dataclass
class FakeUpdater:
    """Duble deterministico de UpdaterPort para cenarios de boot, manual, staging e sidecar."""

    compilado: bool = True
    res_omnime: ResultadoVerificacaoAtualizacao = field(
        default_factory=lambda: ResultadoVerificacaoAtualizacao(
            alvo="omnime",
            versao_atual="1.7.0",
            versao_disponivel="1.8.0",
            disponivel=True,
            pode_auto_atualizar=True,
            url_release="https://github.com/CaioRosa96/Omnime/releases/tag/v1.8.0",
            url_download="https://github.com/CaioRosa96/Omnime/releases/download/v1.8.0/Omnime-v1.8.0-win64.zip",
            nome_asset="Omnime-v1.8.0-win64.zip",
            sha256_esperado="a" * 64,
            notas_resumo="Notas da v1.8.0",
            modo_execucao="frozen",
        )
    )
    res_tradutor: ResultadoVerificacaoAtualizacao = field(
        default_factory=lambda: ResultadoVerificacaoAtualizacao(
            alvo="tradutor",
            versao_atual="2.9.0",
            versao_disponivel="2.9.3",
            disponivel=True,
            pode_auto_atualizar=True,
            url_release="https://github.com/CaioRosa96/TradutorDeLegendas/releases/tag/v2.9.3",
            sha256_esperado="b" * 64,
            modo_execucao="portatil",
        )
    )
    plano_gerado: PlanoAplicacaoAtualizacao | None = None
    erro_preparar: Exception | None = None
    erro_aplicar: Exception | None = None
    erro_tradutor: Exception | None = None
    caminho_tradutor: str = "bin/tradutor_legendas/TradutorLegendas.exe"
    chamadas_verificar_omnime: list[str] = field(default_factory=list)
    chamadas_verificar_tradutor: int = 0
    chamadas_preparar: list[ResultadoVerificacaoAtualizacao] = field(default_factory=list)
    chamadas_aplicar: list[PlanoAplicacaoAtualizacao] = field(default_factory=list)
    chamadas_atualizar_tradutor: int = 0

    def executando_compilado(self) -> bool:
        return self.compilado

    def verificar_atualizacao_omnime(
        self, versao_atual: str
    ) -> ResultadoVerificacaoAtualizacao:
        self.chamadas_verificar_omnime.append(versao_atual)
        return self.res_omnime

    def verificar_atualizacao_tradutor(self) -> ResultadoVerificacaoAtualizacao:
        self.chamadas_verificar_tradutor += 1
        return self.res_tradutor

    def preparar_atualizacao_omnime(
        self,
        resultado: ResultadoVerificacaoAtualizacao,
        ao_progredir: Callable[[float, str], None] | None = None,
        cancelado: Callable[[], bool] | None = None,
    ) -> PlanoAplicacaoAtualizacao:
        _ = cancelado
        self.chamadas_preparar.append(resultado)
        if ao_progredir is not None:
            ao_progredir(0.5, "Baixando pacote...")
            ao_progredir(1.0, "SHA-256 verificado.")
        if self.erro_preparar is not None:
            raise self.erro_preparar
        return self.plano_gerado or PlanoAplicacaoAtualizacao(
            versao_destino=resultado.versao_disponivel or "1.8.0",
            diretorio_app="C:/Omnime",
            diretorio_staging="C:/Temp/staging",
            diretorio_extraido="C:/Temp/staging/extraido",
            caminho_zip="C:/Temp/staging/Omnime.zip",
            sha256_validado=resultado.sha256_esperado or ("a" * 64),
        )

    def aplicar_atualizacao_omnime(self, plano: PlanoAplicacaoAtualizacao) -> bool:
        self.chamadas_aplicar.append(plano)
        if self.erro_aplicar is not None:
            raise self.erro_aplicar
        return True

    def atualizar_tradutor(
        self,
        ao_progredir: Callable[[float, str], None] | None = None,
        cancelado: Callable[[], bool] | None = None,
    ) -> str:
        _ = cancelado
        self.chamadas_atualizar_tradutor += 1
        if ao_progredir is not None:
            ao_progredir(0.4, "Baixando tradutor...")
            ao_progredir(1.0, "Tradutor pronto.")
        if self.erro_tradutor is not None:
            raise self.erro_tradutor
        return self.caminho_tradutor


def _criar_harness(
    tmp_path,
    updater: FakeUpdater | None = None,
    config: AppConfigDTO | None = None,
    get_settings: Callable[[], AppConfigDTO] | None = None,
    versao_atual: str = "1.7.0",
):
    upd = updater or FakeUpdater()
    store = FakeConfigStoreAtualizacao(str(tmp_path))
    view = FakeView()
    logs: list[str] = []
    encerramentos: list[bool] = []
    registros: list[tuple[str, str]] = []
    refreshes: list[bool] = []
    cfg_atual = config or AppConfigDTO(
        library_dir=str(tmp_path / "Bib"),
        tradutor_exe_path="",
        mpchc_exe_path="",
        qb_url="http://127.0.0.1:18080",
        qb_username="omnime",
        qb_password="",
        verificar_atualizacoes_auto=True,
        versao_atualizacao_ignorada="",
    )

    def _executar_sincrono(fn: Callable[[], None], _nome: str) -> None:
        fn()

    ctrl = ControladorAtualizacao(
        updater=upd,
        config_store=store,
        view=view,
        executar_tarefa=_executar_sincrono,
        log_ui=logs.append,
        ao_encerrar_app=lambda: encerramentos.append(True),
        registrar_caminho_ferramenta=lambda tipo, caminho: registros.append((tipo, caminho)),
        refresh_system_status=lambda: refreshes.append(True),
        get_settings=get_settings or (lambda: cfg_atual),
        caminho_env=str(tmp_path / ".env"),
        versao_atual=versao_atual,
    )
    return ctrl, upd, store, view, logs, encerramentos, registros, refreshes


def test_dubles_satisfazem_portas_updater_e_config_store(tmp_path) -> None:
    assert isinstance(FakeUpdater(), UpdaterPort)
    assert isinstance(FakeConfigStoreAtualizacao(str(tmp_path)), ConfigStorePort)


def test_verificar_automaticamente_boot_unico_exibe_banner_e_respeita_flag(tmp_path) -> None:
    ctrl, upd, _, view, _, _, _, _ = _criar_harness(tmp_path)
    ctrl.verificar_automaticamente()
    ctrl.verificar_automaticamente()

    assert upd.chamadas_verificar_omnime == ["1.7.0"]
    assert upd.chamadas_verificar_tradutor == 0
    assert len(view.update_notices) == 1
    assert view.update_notices[0].versao_disponivel == "1.8.0"
    assert view.update_notices[0].sha256_disponivel is True


def test_verificar_automaticamente_desabilitado_ou_erro_em_settings_nao_consulta_github(tmp_path) -> None:
    cfg_off = AppConfigDTO(
        "Bib", "", "", "http://127.0.0.1:18080", "omnime", "", verificar_atualizacoes_auto=False
    )
    ctrl_off, upd_off, _, view_off, _, _, _, _ = _criar_harness(tmp_path, config=cfg_off)
    ctrl_off.verificar_automaticamente()
    assert upd_off.chamadas_verificar_omnime == []
    assert view_off.update_notices == []

    def _falhar_settings() -> AppConfigDTO:
        raise RuntimeError("falha leitura config")

    ctrl_err, upd_err, _, view_err, _, _, _, _ = _criar_harness(tmp_path, get_settings=_falhar_settings)
    ctrl_err.verificar_automaticamente()
    assert upd_err.chamadas_verificar_omnime == []
    assert view_err.update_notices == []


def test_verificar_silenciosa_respeita_versao_ignorada_e_sem_novidade(tmp_path) -> None:
    cfg_ign = AppConfigDTO(
        "Bib", "", "", "http://127.0.0.1:18080", "omnime", "", versao_atualizacao_ignorada="v1.8.0"
    )
    ctrl_ign, _, _, view_ign, _, _, _, _ = _criar_harness(tmp_path, config=cfg_ign)
    ctrl_ign.verificar_atualizacoes(manual=False)
    assert view_ign.update_notices == []

    upd_sem_novidade = FakeUpdater(
        res_omnime=ResultadoVerificacaoAtualizacao(
            alvo="omnime", versao_atual="1.7.0", versao_disponivel="1.7.0", disponivel=False
        )
    )
    ctrl_sem, _, _, view_sem, _, _, _, _ = _criar_harness(tmp_path, updater=upd_sem_novidade)
    ctrl_sem.verificar_atualizacoes(manual=False)
    assert view_sem.update_notices == []

    upd_versao_vazia = FakeUpdater(
        res_omnime=ResultadoVerificacaoAtualizacao(
            alvo="omnime", versao_atual="1.7.0", versao_disponivel="", disponivel=True
        )
    )
    ctrl_vazia, _, _, view_vazia, _, _, _, _ = _criar_harness(tmp_path, updater=upd_versao_vazia)
    ctrl_vazia.verificar_atualizacoes(manual=False)
    assert view_vazia.update_notices == []


def test_verificar_manual_cobre_disponivel_erro_rede_e_ja_atualizado(tmp_path) -> None:
    # 1) Nova versao disponivel com callback
    ctrl_ok, upd_ok, _, _, logs_ok, _, _, _ = _criar_harness(tmp_path)
    entregues: list[tuple[UpdateInfoDTO, UpdateInfoDTO | None]] = []
    ctrl_ok.verificar_atualizacoes(manual=True, ao_concluir=lambda a, t: entregues.append((a, t)))
    assert upd_ok.chamadas_verificar_tradutor == 1
    assert len(entregues) == 1
    assert entregues[0][0].disponivel is True
    assert entregues[0][1] is not None and entregues[0][1].alvo == "tradutor"
    assert any("v1.8.0" in linha for linha in logs_ok)

    # 2) Falha de rede
    upd_erro = FakeUpdater(
        res_omnime=ResultadoVerificacaoAtualizacao(
            alvo="omnime",
            versao_atual="1.7.0",
            disponivel=False,
            erro="Sem conexao com GitHub",
            codigo_erro="erro_rede",
        )
    )
    ctrl_err, _, _, _, logs_err, _, _, _ = _criar_harness(tmp_path, updater=upd_erro)
    ctrl_err.verificar_atualizacoes(manual=True)
    assert any("Sem conexao com GitHub" in linha for linha in logs_err)

    # 3) Ja atualizado
    upd_atual = FakeUpdater(
        res_omnime=ResultadoVerificacaoAtualizacao(
            alvo="omnime", versao_atual="1.7.0", versao_disponivel="1.7.0", disponivel=False
        )
    )
    ctrl_atual, _, _, _, logs_atual, _, _, _ = _criar_harness(tmp_path, updater=upd_atual)
    ctrl_atual.verificar_atualizacoes(manual=True)
    assert any("ja esta atualizado" in linha for linha in logs_atual)


def test_aplicar_atualizacao_omnime_source_vs_frozen_cache_e_reconsulta(tmp_path) -> None:
    # 1) Modo codigo-fonte bloqueia auto-atualizacao
    ctrl_src, upd_src, _, _, _, enc_src, _, _ = _criar_harness(
        tmp_path, updater=FakeUpdater(compilado=False)
    )
    res_src: list[tuple[bool, str]] = []
    ctrl_src.aplicar_atualizacao_omnime(ao_concluir=lambda ok, msg: res_src.append((ok, msg)))
    assert len(res_src) == 1 and res_src[0][0] is False
    assert "compilada" in res_src[0][1].lower()
    assert upd_src.chamadas_preparar == []
    assert enc_src == []

    # 2) Modo frozen sem cache previo reconsulta, emite progresso, aplica e encerra app
    ctrl_frz, upd_frz, _, _, logs_frz, enc_frz, _, _ = _criar_harness(tmp_path)
    progs: list[tuple[float, str]] = []
    fins: list[tuple[bool, str]] = []
    ctrl_frz.aplicar_atualizacao_omnime(
        ao_progredir=lambda f, m: progs.append((f, m)),
        ao_concluir=lambda ok, m: fins.append((ok, m)),
    )
    assert upd_frz.chamadas_verificar_omnime == ["1.7.0"]
    assert len(upd_frz.chamadas_preparar) == 1
    assert len(upd_frz.chamadas_aplicar) == 1
    assert any(f == 0.05 for f, _ in progs)
    assert fins == [(True, "Atualizacao pronta. Reiniciando Omnime...")]
    assert enc_frz == [True]
    assert any("SHA-256" in linha for linha in logs_frz)

    # 3) Modo frozen com cache previo reutiliza resultado sem reconsultar GitHub e sem callbacks
    ctrl_cache, upd_cache, _, _, _, enc_cache, _, _ = _criar_harness(tmp_path)
    ctrl_cache.verificar_atualizacoes(manual=False)
    assert len(upd_cache.chamadas_verificar_omnime) == 1
    ctrl_cache.aplicar_atualizacao_omnime()
    assert len(upd_cache.chamadas_verificar_omnime) == 1
    assert len(upd_cache.chamadas_aplicar) == 1
    assert enc_cache == [True]


def test_aplicar_atualizacao_omnime_nao_elegivel_e_excecao(tmp_path) -> None:
    # 1) Nao elegivel sem erro explicito usa fallback
    upd_inelegivel = FakeUpdater(
        res_omnime=ResultadoVerificacaoAtualizacao(
            alvo="omnime",
            versao_atual="1.7.0",
            versao_disponivel="1.8.0",
            disponivel=True,
            pode_auto_atualizar=False,
        )
    )
    ctrl_in, _, _, _, _, enc_in, _, _ = _criar_harness(tmp_path, updater=upd_inelegivel)
    fins_in: list[tuple[bool, str]] = []
    ctrl_in.aplicar_atualizacao_omnime(ao_concluir=lambda ok, m: fins_in.append((ok, m)))
    assert fins_in == [(False, "Nenhuma atualizacao automatica elegivel disponivel.")]
    assert enc_in == []

    # 2) Nao elegivel COM erro explicito propaga a mensagem de erro original
    upd_erro_msg = FakeUpdater(
        res_omnime=ResultadoVerificacaoAtualizacao(
            alvo="omnime",
            versao_atual="1.7.0",
            versao_disponivel="1.8.0",
            disponivel=True,
            pode_auto_atualizar=False,
            erro="Pasta de instalacao sem permissao de escrita.",
        )
    )
    ctrl_em, _, _, _, _, enc_em, _, _ = _criar_harness(tmp_path, updater=upd_erro_msg)
    fins_em: list[tuple[bool, str]] = []
    ctrl_em.aplicar_atualizacao_omnime(ao_concluir=lambda ok, m: fins_em.append((ok, m)))
    assert fins_em == [(False, "Pasta de instalacao sem permissao de escrita.")]
    assert enc_em == []

    # 3) Cache previo negativo (disponivel=False) dispara nova consulta ao aplicar
    upd_recheck = FakeUpdater(
        res_omnime=ResultadoVerificacaoAtualizacao(
            alvo="omnime", versao_atual="1.7.0", versao_disponivel="1.7.0", disponivel=False
        )
    )
    ctrl_rc, _, _, _, _, enc_rc, _, _ = _criar_harness(tmp_path, updater=upd_recheck)
    ctrl_rc.verificar_atualizacoes(manual=False)
    assert len(upd_recheck.chamadas_verificar_omnime) == 1
    fins_rc: list[tuple[bool, str]] = []
    ctrl_rc.aplicar_atualizacao_omnime(ao_concluir=lambda ok, m: fins_rc.append((ok, m)))
    assert len(upd_recheck.chamadas_verificar_omnime) == 2
    assert fins_rc == [(False, "Nenhuma atualizacao automatica elegivel disponivel.")]
    assert enc_rc == []

    # 4) Excecao durante preparacao registra log de erro e notifica falha
    upd_exc = FakeUpdater(erro_preparar=RuntimeError("SHA-256 divergente"))
    ctrl_exc, _, _, _, logs_exc, enc_exc, _, _ = _criar_harness(tmp_path, updater=upd_exc)
    fins_exc: list[tuple[bool, str]] = []
    ctrl_exc.aplicar_atualizacao_omnime(ao_concluir=lambda ok, m: fins_exc.append((ok, m)))
    assert fins_exc == [(False, "SHA-256 divergente")]
    assert enc_exc == []
    assert any("SHA-256 divergente" in linha for linha in logs_exc)

    # 5) Excecao durante aplicacao do script (.cmd) nao encerra app e reporta erro
    upd_err_ap = FakeUpdater(erro_aplicar=OSError("Falha ao disparar cmd.exe"))
    ctrl_ap, _, _, _, logs_ap, enc_ap, _, _ = _criar_harness(tmp_path, updater=upd_err_ap)
    fins_ap: list[tuple[bool, str]] = []
    ctrl_ap.aplicar_atualizacao_omnime(ao_concluir=lambda ok, m: fins_ap.append((ok, m)))
    assert fins_ap == [(False, "Falha ao disparar cmd.exe")]
    assert enc_ap == []
    assert any("Falha ao disparar cmd.exe" in linha for linha in logs_ap)


def test_atualizar_tradutor_bin_sucesso_falha_e_sem_callbacks(tmp_path) -> None:
    ctrl_ok, upd_ok, _, _, logs_ok, _, regs_ok, refs_ok = _criar_harness(tmp_path)
    progs: list[tuple[float, str]] = []
    resultados: list[ToolActionResultDTO] = []
    ctrl_ok.atualizar_tradutor_bin(
        ao_progredir=lambda f, m: progs.append((f, m)),
        ao_concluir=resultados.append,
    )
    assert upd_ok.chamadas_atualizar_tradutor == 1
    assert regs_ok == [(TOOL_TRADUTOR, upd_ok.caminho_tradutor)]
    assert refs_ok == [True]
    assert len(progs) == 2
    assert len(resultados) == 1 and resultados[0].sucesso is True
    assert resultados[0].caminho == upd_ok.caminho_tradutor
    assert any("Tradutor" in linha for linha in logs_ok)

    # Sem callbacks (exercita ramos False de callable)
    ctrl_sem, upd_sem, _, _, _, _, regs_sem, refs_sem = _criar_harness(tmp_path)
    ctrl_sem.atualizar_tradutor_bin()
    assert upd_sem.chamadas_atualizar_tradutor == 1
    assert len(regs_sem) == 1 and refs_sem == [True]

    # Falha na atualizacao do tradutor
    upd_falha = FakeUpdater(erro_tradutor=RuntimeError("Erro HTTP 503"))
    ctrl_err, _, _, _, logs_err, _, regs_err, refs_err = _criar_harness(tmp_path, updater=upd_falha)
    res_err: list[ToolActionResultDTO] = []
    ctrl_err.atualizar_tradutor_bin(ao_concluir=res_err.append)
    assert regs_err == [] and refs_err == []
    assert len(res_err) == 1 and res_err[0].sucesso is False
    assert "503" in res_err[0].mensagem
    assert any("503" in linha for linha in logs_err)


def test_ignorar_versao_normaliza_persiste_e_evita_escrita_duplicada(tmp_path) -> None:
    ctrl, _, store, _, logs, _, _, _ = _criar_harness(tmp_path)

    # Entrada vazia ou apenas 'v' nao faz nada
    ctrl.ignorar_versao("")
    ctrl.ignorar_versao("   v  ")
    assert store.salvos == []
    assert logs == []

    # Persiste nova versao limpa
    ctrl.ignorar_versao("v1.8.0")
    assert len(store.salvos) == 1
    assert store.salvos[0][1].versao_atualizacao_ignorada == "1.8.0"
    assert any("v1.8.0" in linha for linha in logs)

    # Se ja ignorada, nao regrava no config_store
    cfg_ja = AppConfigDTO(
        "Bib", "", "", "http://127.0.0.1:18080", "omnime", "", versao_atualizacao_ignorada="1.8.0"
    )
    ctrl_ja, _, store_ja, _, logs_ja, _, _, _ = _criar_harness(tmp_path, config=cfg_ja)
    ctrl_ja.ignorar_versao("V1.8.0")
    assert store_ja.salvos == []
    assert any("v1.8.0" in linha for linha in logs_ja)
