"""Subcontrolador mediando verificacao e aplicacao segura de atualizacoes."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

from .ports.config_store_port import ConfigStorePort
from .ports.updater_port import ResultadoVerificacaoAtualizacao, UpdaterPort
from .presentation.contracts import (
    TOOL_TRADUTOR,
    AppConfigDTO,
    InterfaceGraficaPort,
    ToolActionResultDTO,
    UpdateInfoDTO,
)
from .versao import InfoVersao


def _para_dto(res: ResultadoVerificacaoAtualizacao) -> UpdateInfoDTO:
    return UpdateInfoDTO(
        alvo=res.alvo,
        versao_atual=res.versao_atual,
        versao_disponivel=res.versao_disponivel,
        disponivel=res.disponivel,
        pode_auto_atualizar=res.pode_auto_atualizar,
        url_release=res.url_release,
        notas_resumo=res.notas_resumo,
        erro=res.erro,
        codigo_erro=res.codigo_erro,
        sha256_disponivel=bool(res.sha256_esperado),
        modo_execucao=res.modo_execucao,
    )


class ControladorAtualizacao:
    """Coordena checagem automatica/manual, staging SHA-256 e atualizacao do Tradutor."""

    def __init__(
        self,
        updater: UpdaterPort,
        config_store: ConfigStorePort,
        view: InterfaceGraficaPort,
        executar_tarefa: Callable[[Callable[[], None], str], None],
        log_ui: Callable[[str], None],
        ao_encerrar_app: Callable[[], None],
        registrar_caminho_ferramenta: Callable[..., None],
        refresh_system_status: Callable[[], None],
        get_settings: Callable[[], AppConfigDTO],
        caminho_env: str,
        versao_atual: str = InfoVersao.NUMERO,
    ) -> None:
        self._updater = updater
        self._config_store = config_store
        self._view = view
        self._executar_tarefa = executar_tarefa
        self._log_ui = log_ui
        self._ao_encerrar_app = ao_encerrar_app
        self._registrar_caminho_ferramenta = registrar_caminho_ferramenta
        self._refresh_system_status = refresh_system_status
        self._get_settings = get_settings
        self._caminho_env = caminho_env
        self._versao_atual = versao_atual
        self._ultimo_resultado_app: ResultadoVerificacaoAtualizacao | None = None
        self._checagem_boot_executada = False

    def verificar_automaticamente(self) -> None:
        """Executa checagem silenciosa uma unica vez no boot quando habilitada."""
        if self._checagem_boot_executada:
            return
        self._checagem_boot_executada = True
        try:
            cfg = self._get_settings()
        except Exception:
            return
        if not cfg.verificar_atualizacoes_auto:
            return
        self.verificar_atualizacoes(manual=False)

    def verificar_atualizacoes(
        self,
        manual: bool = False,
        ao_concluir: Callable[[UpdateInfoDTO, UpdateInfoDTO | None], None] | None = None,
    ) -> None:
        """Consulta GitHub Releases em background para Omnime e (se manual) Tradutor."""
        def _tarefa() -> None:
            res_app = self._updater.verificar_atualizacao_omnime(self._versao_atual)
            self._ultimo_resultado_app = res_app
            dto_app = _para_dto(res_app)
            dto_tdl: UpdateInfoDTO | None = None

            if manual:
                res_tdl = self._updater.verificar_atualizacao_tradutor()
                dto_tdl = _para_dto(res_tdl)
                if res_app.disponivel:
                    self._log_ui(
                        f"[INFO] Nova versao do Omnime disponivel: v{res_app.versao_disponivel}."
                    )
                elif res_app.erro:
                    self._log_ui(f"[INFO] Verificacao de atualizacao Omnime: {res_app.erro}")
                else:
                    self._log_ui(f"[INFO] Omnime v{self._versao_atual} ja esta atualizado.")
            else:
                if res_app.disponivel:
                    cfg = self._get_settings()
                    ignorada = str(cfg.versao_atualizacao_ignorada or "").strip().lstrip("vV")
                    nova = str(res_app.versao_disponivel or "").strip().lstrip("vV")
                    if nova and nova != ignorada:
                        self._view.show_update_available(dto_app)

            if callable(ao_concluir):
                cb = ao_concluir

                def _entregar() -> None:
                    cb(dto_app, dto_tdl)

                self._view.dispatch(_entregar)

        self._executar_tarefa(_tarefa, "verificar atualizacoes")

    def aplicar_atualizacao_omnime(
        self,
        ao_progredir: Callable[[float, str], None] | None = None,
        ao_concluir: Callable[[bool, str], None] | None = None,
    ) -> None:
        """Baixa, valida SHA-256, agenda substituicao atomica e encerra o app para reiniciar."""
        def _prog(frac: float, msg: str) -> None:
            if callable(ao_progredir):
                cb = ao_progredir

                def _emitir() -> None:
                    cb(frac, msg)

                self._view.dispatch(_emitir)

        def _fim(ok: bool, msg: str) -> None:
            if callable(ao_concluir):
                cb = ao_concluir

                def _emitir() -> None:
                    cb(ok, msg)

                self._view.dispatch(_emitir)

        def _tarefa() -> None:
            try:
                if not self._updater.executando_compilado():
                    _fim(
                        False,
                        "Auto-atualizacao disponivel apenas na versao compilada (.exe). Use o GitHub Releases.",
                    )
                    return

                res = self._ultimo_resultado_app
                if res is None or not res.disponivel:
                    _prog(0.05, "Consultando release oficial no GitHub...")
                    res = self._updater.verificar_atualizacao_omnime(self._versao_atual)
                    self._ultimo_resultado_app = res

                if not res.disponivel or not res.pode_auto_atualizar:
                    msg_err = res.erro or "Nenhuma atualizacao automatica elegivel disponivel."
                    _fim(False, msg_err)
                    return

                plano = self._updater.preparar_atualizacao_omnime(res, ao_progredir=_prog)
                self._log_ui(
                    f"[INFO] Pacote v{plano.versao_destino} verificado via SHA-256. Reiniciando para atualizar..."
                )
                self._updater.aplicar_atualizacao_omnime(plano)
                _fim(True, "Atualizacao pronta. Reiniciando Omnime...")
                self._view.dispatch(self._ao_encerrar_app)
            except Exception as exc:
                self._log_ui(f"[ERRO] Falha ao preparar atualizacao do Omnime: {exc}")
                _fim(False, str(exc))

        self._executar_tarefa(_tarefa, "aplicar atualizacao omnime")

    def atualizar_tradutor_bin(
        self,
        ao_progredir: Callable[[float, str], None] | None = None,
        ao_concluir: Callable[[ToolActionResultDTO], None] | None = None,
    ) -> None:
        """Baixa a release mais recente do TradutorDeLegendas para bin/ com verificacao SHA-256."""
        def _prog(frac: float, msg: str) -> None:
            if callable(ao_progredir):
                cb = ao_progredir

                def _emitir() -> None:
                    cb(frac, msg)

                self._view.dispatch(_emitir)

        def _tarefa() -> None:
            try:
                self._log_ui("[INFO] Verificando e atualizando Tradutor de Legendas em bin/...")
                caminho = self._updater.atualizar_tradutor(ao_progredir=_prog)
                self._registrar_caminho_ferramenta(TOOL_TRADUTOR, caminho)
                self._refresh_system_status()
                res = ToolActionResultDTO(
                    sucesso=True,
                    caminho=caminho,
                    mensagem="Tradutor de Legendas atualizado com sucesso (SHA-256 verificado).",
                )
            except Exception as exc:
                self._log_ui(f"[ERRO] Falha ao atualizar Tradutor de Legendas: {exc}")
                res = ToolActionResultDTO(sucesso=False, mensagem=str(exc))

            if callable(ao_concluir):
                cb = ao_concluir

                def _emitir() -> None:
                    cb(res)

                self._view.dispatch(_emitir)

        self._executar_tarefa(_tarefa, "atualizar tradutor bin")

    def ignorar_versao_atualizacao(self, versao: str) -> None:
        """Cumpre AtualizacaoControllerPort silenciando avisos de uma versao."""
        self.ignorar_versao(versao)

    def ignorar_versao(self, versao: str) -> None:
        """Persiste que o usuario optou por ignorar notificacoes automaticas de uma versao."""
        limpa = str(versao or "").strip().lstrip("vV")
        if not limpa:
            return

        def _tarefa() -> None:
            atual = self._get_settings()
            if atual.versao_atualizacao_ignorada != limpa:
                self._config_store.salvar(
                    self._caminho_env,
                    replace(atual, versao_atualizacao_ignorada=limpa),
                )
            self._log_ui(f"[INFO] Avisos automaticos para v{limpa} silenciados.")

        self._executar_tarefa(_tarefa, "ignorar versao atualizacao")
