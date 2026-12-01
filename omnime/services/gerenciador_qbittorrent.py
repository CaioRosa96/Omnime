"""Servico de diagnostico, provisionamento gerenciado e encerramento do qBittorrent."""
from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import replace
from typing import Any

from ..domain.downloader_diagnostics import DiagnosticoConexaoDownloader
from ..domain.enums import StatusConexaoDownloader
from ..ports.adapter_factory_port import AdapterFactoryPort
from ..ports.config_store_port import ConfigStorePort
from ..ports.downloader_port import DownloaderPort
from ..ports.managed_qbittorrent_port import ManagedQBittorrentPort


class GerenciadorQBittorrentService:
    """Coordena diagnostico de conexao e ciclo de vida do qBittorrent em modo gerenciado."""

    def __init__(
        self,
        config_store: ConfigStorePort,
        adapter_factory_provider: Callable[[], AdapterFactoryPort],
        downloader_provider: Callable[[], DownloaderPort],
        recarregar_adaptadores: Callable[[], Any],
        managed_qbittorrent: ManagedQBittorrentPort | None = None,
        managed_qbittorrent_provider: Callable[[], ManagedQBittorrentPort | None] | None = None,
    ) -> None:
        self._config_store = config_store
        self._adapter_factory_provider = adapter_factory_provider
        self._downloader_provider = downloader_provider
        self._recarregar_adaptadores = recarregar_adaptadores
        self._managed_qbittorrent_provider: Callable[[], ManagedQBittorrentPort | None] = (
            managed_qbittorrent_provider
            if managed_qbittorrent_provider is not None
            else (lambda: managed_qbittorrent)
        )

    def _obter_managed_qb(self) -> ManagedQBittorrentPort | None:
        return self._managed_qbittorrent_provider()

    @staticmethod
    def diagnosticar_downloader_alvo(
        downloader: DownloaderPort, url_padrao: str = ""
    ) -> DiagnosticoConexaoDownloader:
        """Executa diagnostico estruturado quando suportado ou fallback via esta_online()."""
        diag_fn = getattr(downloader, "diagnosticar_conexao", None)
        if callable(diag_fn):
            res = diag_fn()
            if type(res) is DiagnosticoConexaoDownloader:
                return res
        online = bool(downloader.esta_online())
        return DiagnosticoConexaoDownloader(
            ok=online,
            codigo=StatusConexaoDownloader.CONECTADO if online else StatusConexaoDownloader.OFFLINE_RECUSADO,
            mensagem="Conexão estabelecida com sucesso!" if online else "qBittorrent offline ou inacessível.",
            url_testada=url_padrao,
        )

    def assegurar_downloader_para_pipeline(
        self,
        garantir_pronto: Callable[..., DiagnosticoConexaoDownloader] | None = None,
    ) -> bool:
        """Garante que o downloader esteja online antes do pipeline, iniciando se gerenciado."""
        if self._downloader_provider().esta_online():
            return True
        if self._obter_managed_qb() is None:
            return False
        cfg = self._config_store.carregar()
        if cfg.qb_modo != "gerenciado":
            return False
        fn = garantir_pronto or self.garantir_qbittorrent_pronto
        return fn(forcar_inicio=False).ok

    def diagnosticar_qbittorrent(
        self,
        url: str | None = None,
        usuario: str | None = None,
        senha: str | None = None,
        modo: str | None = None,
        exe_path: str | None = None,
    ) -> DiagnosticoConexaoDownloader:
        """Executa diagnostico passivo do qBittorrent sem disparar novos processos."""
        cfg = self._config_store.carregar()
        modo_efetivo = str(modo or cfg.qb_modo or "gerenciado").strip().lower()
        exe_efetivo = str(exe_path if exe_path is not None else cfg.qb_exe_path or "").strip()
        managed = self._obter_managed_qb()
        if not exe_efetivo and managed is not None:
            exe_efetivo = managed.detectar_executavel("")

        if modo_efetivo == "gerenciado" and not exe_efetivo:
            return DiagnosticoConexaoDownloader(
                ok=False,
                codigo=StatusConexaoDownloader.NAO_INSTALADO,
                mensagem="qBittorrent não encontrado. Instale com 1 clique ou selecione o executável.",
                url_testada=str(url or cfg.qb_url),
            )

        if url is None and usuario is None and senha is None:
            return self.diagnosticar_downloader_alvo(self._downloader_provider(), cfg.qb_url)

        cfg_teste = replace(
            cfg,
            qb_url=str(url or cfg.qb_url).strip(),
            qb_username=str(usuario if usuario is not None else cfg.qb_username).strip(),
            qb_password=str(senha if senha is not None else cfg.qb_password),
        )
        dl_teste = self._adapter_factory_provider().criar_downloader(cfg_teste)
        return self.diagnosticar_downloader_alvo(dl_teste, cfg_teste.qb_url)

    def garantir_qbittorrent_pronto(
        self,
        forcar_inicio: bool = False,
        caminho_env: str | None = None,
    ) -> DiagnosticoConexaoDownloader:
        """Provisiona perfil isolado no modo gerenciado e inicia o qBittorrent se necessario."""
        cfg = self._config_store.carregar()
        managed = self._obter_managed_qb()
        if cfg.qb_modo != "gerenciado" or managed is None:
            return self.diagnosticar_qbittorrent()

        exe = managed.detectar_executavel(cfg.qb_exe_path)
        if not exe:
            return DiagnosticoConexaoDownloader(
                ok=False,
                codigo=StatusConexaoDownloader.NAO_INSTALADO,
                mensagem="qBittorrent não encontrado. Instale com 1 clique ou informe o executável.",
                url_testada=cfg.qb_url,
            )

        diag_atual = self.diagnosticar_downloader_alvo(self._downloader_provider(), cfg.qb_url)
        if diag_atual.ok:
            return diag_atual

        prep = managed.garantir_perfil_e_credenciais(
            profile_dir=cfg.qb_profile_dir,
            url_atual=cfg.qb_url,
            usuario_atual=cfg.qb_username,
            senha_atual=cfg.qb_password,
        )
        precisou_salvar = (
            prep.alterou_credenciais
            or prep.url != cfg.qb_url
            or prep.usuario != cfg.qb_username
            or prep.senha != cfg.qb_password
            or exe != cfg.qb_exe_path
        )
        if precisou_salvar:
            nova_cfg = replace(
                cfg,
                qb_url=prep.url,
                qb_username=prep.usuario,
                qb_password=prep.senha,
                qb_exe_path=exe,
            )
            env_alvo = caminho_env or os.path.join(self._config_store.obter_diretorio_projeto(), ".env")
            self._config_store.salvar(env_alvo, nova_cfg)
            self._recarregar_adaptadores()

        iniciou, msg_inicio = managed.garantir_em_execucao(
            exe_path=exe,
            profile_dir=cfg.qb_profile_dir,
            url=prep.url,
            testar_online=lambda: self._downloader_provider().esta_online(),
            forcar=forcar_inicio,
        )
        diag_final = self.diagnosticar_downloader_alvo(self._downloader_provider(), prep.url)
        if not diag_final.ok and not iniciou and msg_inicio:
            return DiagnosticoConexaoDownloader(
                ok=False,
                codigo=diag_final.codigo,
                mensagem=msg_inicio,
                versao_app=diag_final.versao_app,
                url_testada=prep.url,
            )
        return diag_final

    def testar_conexao_qbittorrent(
        self, url: str, usuario: str, senha: str
    ) -> tuple[bool, str]:
        """Testa conectividade WebUI do qBittorrent em memoria sem persistir ou logar senha."""
        url_limpa = str(url or "").strip()
        if not url_limpa:
            return False, "Informe a URL do qBittorrent WebUI."
        try:
            diag = self.diagnosticar_qbittorrent(
                url=url_limpa,
                usuario=str(usuario or "").strip(),
                senha=str(senha or ""),
                modo="avancado",
            )
            return diag.ok, diag.mensagem
        except Exception:
            return (
                False,
                "Não foi possível conectar. Verifique URL, usuário, senha e se a WebUI está ativa.",
            )

    def encerrar_se_gerenciado(self) -> None:
        """Encerra graciosamente a instancia gerenciada do qBittorrent quando configurado."""
        managed = self._obter_managed_qb()
        if managed is None:
            return
        try:
            cfg = self._config_store.carregar()
            if cfg.qb_modo == "gerenciado" and cfg.qb_encerrar_ao_sair:
                encerrar_fn = getattr(self._downloader_provider(), "encerrar_aplicacao", None)
                if callable(encerrar_fn):
                    managed.encerrar_se_gerenciado(lambda: bool(encerrar_fn()))
        except Exception:
            pass
