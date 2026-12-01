"""Controlador mediador de deteccao e instalacao em background de ferramentas externas."""
from __future__ import annotations

import os
from collections.abc import Callable

from .detector_ferramentas import ORIGEM_SISTEMA, DetectorFerramentas, ResultadoDeteccao
from .ports.tool_installer_port import ToolInstallerPort
from .presentation.contracts import (
    TOOL_MKVTOOLNIX,
    TOOL_MODE_PORTATIL,
    TOOL_MODE_WINGET,
    TOOL_MPCHC,
    TOOL_QBITTORRENT,
    TOOL_TRADUTOR,
    ResultadoAcaoFerramenta,
)


class ControladorFerramentas:
    """Media a interacao entre a interface e os servicos de instalacao em background."""

    TIPO_MPCHC = TOOL_MPCHC
    TIPO_TRADUTOR = TOOL_TRADUTOR
    TIPO_QBITTORRENT = TOOL_QBITTORRENT
    TIPO_MKVTOOLNIX = TOOL_MKVTOOLNIX
    MODO_PORTATIL = TOOL_MODE_PORTATIL
    MODO_WINGET = TOOL_MODE_WINGET

    def __init__(
        self,
        executar_tarefa: Callable[[Callable[[], None], str], None],
        detector: DetectorFerramentas,
        instalador: ToolInstallerPort | None = None,
        log: Callable[[str], None] | None = None,
        dispatch: Callable[[Callable[[], None]], None] | None = None,
    ) -> None:
        if instalador is None:
            raise ValueError("instalador e obrigatorio para ControladorFerramentas.")
        self._executar_tarefa = executar_tarefa
        self._detector = detector
        self._instalador: ToolInstallerPort = instalador
        self._log = log or (lambda msg: None)
        self._dispatch = dispatch or (lambda fn: fn())

    def detectar_ferramenta(
        self, tipo: str, ao_concluir: Callable[[ResultadoAcaoFerramenta], None] | None = None
    ) -> None:
        """Executa auto-deteccao de ferramenta externa despachando o retorno na thread da UI."""
        def _cb(res: ResultadoAcaoFerramenta) -> None:
            if callable(ao_concluir):
                cb = ao_concluir
                self._dispatch(lambda: cb(res))

        self.detectar(tipo, _cb)

    def obter_ferramenta(
        self,
        tipo: str,
        modo: str,
        ao_progredir: Callable[[float, str], None],
        ao_concluir: Callable[[ResultadoAcaoFerramenta], None],
    ) -> None:
        """Executa download ou instalacao de ferramenta despachando callbacks na thread da UI."""
        def _prog(fracao: float, msg: str) -> None:
            if callable(ao_progredir):
                self._dispatch(lambda: ao_progredir(fracao, msg))

        def _fim(res: ResultadoAcaoFerramenta) -> None:
            if callable(ao_concluir):
                self._dispatch(lambda: ao_concluir(res))

        self.obter(tipo, modo, _prog, _fim)

    def _resolver_detector_por_tipo(self, tipo: str) -> Callable[[], ResultadoDeteccao] | None:
        nomes = {
            self.TIPO_MPCHC: "detectar_mpchc",
            self.TIPO_TRADUTOR: "detectar_tradutor",
            self.TIPO_QBITTORRENT: "detectar_qbittorrent",
            self.TIPO_MKVTOOLNIX: "detectar_mkvtoolnix",
        }
        attr = nomes.get(tipo)
        if not attr:
            return None
        fn = getattr(self._detector, attr, None)
        return fn if callable(fn) else None

    def detectar(
        self, tipo: str, ao_concluir: Callable[[ResultadoAcaoFerramenta], None]
    ) -> None:
        """Executa a auto-deteccao rapida da ferramenta em segundo plano."""
        def _tarefa() -> None:
            fn_det = self._resolver_detector_por_tipo(tipo)
            if fn_det is None:
                ao_concluir(ResultadoAcaoFerramenta(sucesso=False, mensagem=f"Tipo desconhecido: {tipo}"))
                return

            det = fn_det()
            if det.encontrado:
                if tipo == self.TIPO_MPCHC and det.origem == ORIGEM_SISTEMA:
                    self._instalador.configurar_webserver_mpchc_sistema()
                self._log(f"[INFO] {tipo} detectado ({det.origem}): {det.caminho}")
                ao_concluir(
                    ResultadoAcaoFerramenta(
                        sucesso=True,
                        caminho=det.caminho,
                        mensagem=f"Detectado ({det.origem})",
                        python_path=det.python_path,
                    )
                )
            else:
                self._log(f"[AVISO] {tipo} nao localizado no sistema ou bin/.")
                ao_concluir(
                    ResultadoAcaoFerramenta(
                        sucesso=False, mensagem="Ferramenta nao localizada nos caminhos padrao."
                    )
                )

        self._executar_tarefa(_tarefa, f"detectar {tipo}")

    def _instalar_winget_ferramenta(
        self,
        pacote_id: str,
        detectar_fn: Callable[[], ResultadoDeteccao],
        ao_progredir: Callable[[float, str], None],
        rotulo: str,
    ) -> tuple[str, str]:
        self._log(f"[INFO] Solicitando instalacao do {rotulo} via winget...")
        ao_progredir(0.3, f"Instalando {rotulo} via winget...")
        if not self._instalador.instalar_via_winget(pacote_id):
            raise RuntimeError(f"A instalacao do {rotulo} via winget falhou ou foi cancelada.")
        det = detectar_fn()
        return det.caminho, f"{rotulo} instalado com sucesso via winget."

    def _executar_obtencao(
        self,
        tipo: str,
        modo: str,
        ao_progredir: Callable[[float, str], None],
    ) -> tuple[str, str]:
        if tipo == self.TIPO_TRADUTOR:
            self._log("[INFO] Iniciando download do Tradutor de Legendas...")
            return self._instalador.baixar_tradutor(ao_progredir=ao_progredir), "Tradutor baixado com sucesso."
        if tipo == self.TIPO_MPCHC and modo == self.MODO_PORTATIL:
            self._log("[INFO] Iniciando download do MPC-HC portatil...")
            return (
                self._instalador.baixar_mpchc_portatil(ao_progredir=ao_progredir),
                "MPC-HC portatil configurado com sucesso.",
            )
        if tipo == self.TIPO_MPCHC and modo == self.MODO_WINGET:
            return self._instalar_winget_ferramenta(
                self._instalador.WINGET_ID_MPCHC, self._detector.detectar_mpchc, ao_progredir, "MPC-HC"
            )
        if tipo == self.TIPO_QBITTORRENT and modo == self.MODO_WINGET:
            return self._instalar_winget_ferramenta(
                self._instalador.WINGET_ID_QBITTORRENT,
                self._detector.detectar_qbittorrent,
                ao_progredir,
                "qBittorrent",
            )
        if tipo == self.TIPO_MKVTOOLNIX and modo == self.MODO_WINGET:
            pacote = getattr(self._instalador, "WINGET_ID_MKVTOOLNIX", "MoritzBunkus.MKVToolNix")
            return self._instalar_winget_ferramenta(
                pacote, self._detector.detectar_mkvtoolnix, ao_progredir, "MKVToolNix"
            )
        raise ValueError(f"Parametros invalidos de instalacao: {tipo} ({modo})")

    def obter(
        self,
        tipo: str,
        modo: str,
        ao_progredir: Callable[[float, str], None],
        ao_concluir: Callable[[ResultadoAcaoFerramenta], None],
    ) -> None:
        """Executa download ou instalacao da ferramenta delegada a thread pool."""
        def _tarefa() -> None:
            try:
                caminho, msg = self._executar_obtencao(tipo, modo, ao_progredir)
                if not (caminho and os.path.isfile(caminho)):
                    msg_ausente = f"Executavel de {tipo} nao foi localizado apos a instalacao."
                    self._log(f"[ERRO] {msg_ausente}")
                    ao_concluir(ResultadoAcaoFerramenta(sucesso=False, caminho="", mensagem=msg_ausente))
                    return
                self._log(f"[INFO] {msg} -> {caminho}")
                ao_concluir(ResultadoAcaoFerramenta(sucesso=True, caminho=caminho, mensagem=msg))
            except Exception as exc:
                self._log(f"[ERRO] Falha ao obter {tipo}: {exc}")
                ao_concluir(ResultadoAcaoFerramenta(sucesso=False, mensagem=str(exc)))

        self._executar_tarefa(_tarefa, f"obter {tipo} ({modo})")
