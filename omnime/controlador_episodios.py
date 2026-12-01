"""Subcontrolador de acoes sobre episodios: reproducao no MPC-HC, busca, traducao e conclusao."""
from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import replace

from .domain.models import ReleaseCandidate, TrackedEpisode
from .orquestrador import OrquestradorOmnime
from .ports.config_store_port import ConfigStorePort
from .presentation.contracts import AppConfigDTO, EpisodeViewDTO, InterfaceGraficaPort, ReleaseCandidateDTO
from .presentation.mappers import (
    converter_episodio_para_dto,
    converter_release_dominio_para_dto,
    converter_release_dto_para_dominio,
)


class ControladorEpisodios:
    """Gerencia comandos de reproducao, busca manual, traducao e conclusao de episodios."""

    def __init__(
        self,
        orquestrador: OrquestradorOmnime,
        view: InterfaceGraficaPort,
        executar_tarefa: Callable[[Callable[[], None], str], None],
        log_ui: Callable[[str], None],
        get_settings: Callable[[], AppConfigDTO],
        caminho_env: str,
        assincrono: bool = True,
        esta_encerrando: Callable[[], bool] | None = None,
        config_store: ConfigStorePort | None = None,
        open_episode_folder_cb: Callable[[str], None] | None = None,
        dispatch_ui: Callable[[Callable[[], None]], None] | None = None,
    ) -> None:
        self._orquestrador = orquestrador
        self._view = view
        self._executar_tarefa = executar_tarefa
        self._log_ui = log_ui
        self._get_settings = get_settings
        self._caminho_env = caminho_env
        self._assincrono = assincrono
        self._esta_encerrando = esta_encerrando or (lambda: False)
        self._config_store: ConfigStorePort = config_store or orquestrador.config_store
        self._open_episode_folder_cb = open_episode_folder_cb
        self._dispatch_ui = dispatch_ui or self._view.dispatch
        self._parar_monitor_evento = threading.Event()

    def open_episode_folder(self, episode_id: str) -> None:
        """Abre a pasta do episodio na Biblioteca delegando ao handler configurado."""
        if callable(self._open_episode_folder_cb):
            self._open_episode_folder_cb(episode_id)

    def encerrar(self) -> None:
        """Sinaliza imediatamente o encerramento do monitoramento do player em background."""
        self._parar_monitor_evento.set()

    def _para_dto(self, ep: TrackedEpisode, download_progress: float = 0.0) -> EpisodeViewDTO:
        return converter_episodio_para_dto(
            ep,
            download_progress=download_progress,
            em_batch=self._orquestrador.episodio_esta_em_batch(ep),
        )

    def trigger_episode_search(self, episode_id: str, forcar_futuro: bool = False) -> None:
        """Dispara busca manual imediata para um episodio especifico."""
        def _tarefa() -> None:
            ep = self._orquestrador.buscar_episodio_manual(episode_id, forcar_futuro=forcar_futuro)
            if ep is None:
                self._log_ui(f"[AVISO] Episodio {episode_id} nao encontrado.")
                return
            prog = self._orquestrador.obter_progresso_download(ep)
            self._view.update_episode_card(self._para_dto(ep, download_progress=prog))
            prefixo = "[DEV] Busca forcada" if forcar_futuro else "[INFO] Busca manual"
            self._log_ui(f"{prefixo} de {episode_id} -> {ep.status.value}.")

        self._executar_tarefa(_tarefa, "busca manual de episodio")

    def resetar_erro_episodio(self, episode_id: str) -> None:
        """Reseta tentativas/erro de um episodio para permitir nova busca."""
        def _tarefa() -> None:
            ep = self._orquestrador.resetar_erro_episodio(episode_id)
            if ep is None:
                self._log_ui(f"[AVISO] Episodio {episode_id} nao encontrado.")
                return
            prog = self._orquestrador.obter_progresso_download(ep)
            self._view.update_episode_card(self._para_dto(ep, download_progress=prog))
            self._log_ui(f"[DEV] Erro resetado para {episode_id} -> {ep.status.value}.")

        self._executar_tarefa(_tarefa, "resetar erro de episodio")

    def force_episode_translation(self, episode_id: str) -> None:
        """Forca nova traducao de legenda para um episodio especifico."""
        def _tarefa() -> None:
            self._log_ui(f"[INFO] Forcando retraducao de legenda para {episode_id}...")
            ep = self._orquestrador.forcar_traducao_episodio(episode_id)
            if ep is None:
                self._log_ui(f"[AVISO] Episodio {episode_id} nao encontrado.")
                return
            self._view.update_episode_card(self._para_dto(ep))
            if ep.error_message:
                self._log_ui(f"[ERRO] Falha ao retraduzir {episode_id}: {ep.error_message}")
            else:
                self._log_ui(f"[INFO] Retraducao de {episode_id} concluida -> {ep.status.value}.")

        self._executar_tarefa(_tarefa, "forcar traducao de episodio")

    def play_episode(self, episode_id: str, from_beginning: bool = False) -> None:
        """Abre o episodio no MPC-HC e monitora o progresso ate encerramento do player."""
        def _monitorar() -> None:
            while (
                not self._esta_encerrando()
                and not self._parar_monitor_evento.is_set()
                and self._orquestrador.esta_reproduzindo_episodio(episode_id)
            ):
                if self._parar_monitor_evento.wait(2.0) or self._esta_encerrando():
                    break
                ep_atual = self._orquestrador.monitorar_sessao_player_ativa()
                if ep_atual is not None:
                    self._view.update_episode_card(self._para_dto(ep_atual))

        def _tarefa() -> None:
            if not self._orquestrador.player.esta_disponivel():
                self._log_ui("[AVISO] MPC-HC não configurado. Instale pelas Configurações ou pelo aviso no topo.")
                prompt_fn = getattr(self._view, "show_player_missing_prompt", None)
                if callable(prompt_fn):
                    prompt_fn()
                return
            if not self._orquestrador.reproduzir_episodio(episode_id, from_beginning=from_beginning):
                self._log_ui(f"[ERRO] Falha ao iniciar {episode_id} no MPC-HC.")
                return
            ep = self._orquestrador.obter_episodio(episode_id)
            if ep is not None:
                self._view.update_episode_card(self._para_dto(ep))
            self._log_ui(f"[INFO] Reproduzindo {episode_id} no MPC-HC...")
            if not self._assincrono:
                ep_pos = self._orquestrador.monitorar_sessao_player_ativa()
                if ep_pos is not None:
                    self._view.update_episode_card(self._para_dto(ep_pos))
            else:
                threading.Thread(target=_monitorar, name=f"OmnimePlayer-{episode_id}", daemon=True).start()

        self._executar_tarefa(_tarefa, "reproduzir episodio")

    def toggle_episode_watched(self, episode_id: str, watched: bool) -> None:
        """Alterna manualmente o status de assistido de um episodio."""
        def _tarefa() -> None:
            ep = self._orquestrador.alternar_episodio_assistido(episode_id, watched)
            if ep is not None:
                self._view.update_episode_card(self._para_dto(ep))
                self._log_ui(f"[INFO] {episode_id} marcado como {'assistido' if watched else 'nao assistido'}.")

        self._executar_tarefa(_tarefa, "alternar episodio assistido")

    def concluir_episodio(
        self, episode_id: str, excluir_video: bool = False, sempre_excluir: bool = False
    ) -> None:
        """Marca o episodio como concluido/assistido e opcionalmente exclui o video em disco."""
        def _tarefa() -> None:
            if sempre_excluir:
                cfg_atual = self._get_settings()
                if not cfg_atual.auto_delete_watched_video:
                    self._config_store.salvar(
                        self._caminho_env,
                        replace(cfg_atual, auto_delete_watched_video=True),
                    )
            ep_concluido = self._orquestrador.concluir_episodio(episode_id, excluir_video=excluir_video)
            if ep_concluido is not None:
                self._view.update_episode_card(self._para_dto(ep_concluido))
                self._log_ui(f"[INFO] Episodio {episode_id} concluido com sucesso.")

        self._executar_tarefa(_tarefa, "concluir episodio")

    def buscar_versao_pt(
        self,
        episode_id: str,
        ao_concluir: Callable[[ReleaseCandidateDTO | None, str | None], None] | None = None,
    ) -> None:
        """Dispara busca de versao com legendas em portugues para substituir versao TDL."""
        def _tarefa() -> None:
            self._log_ui(f"[INFO] Buscando versao PT para {episode_id}...")
            candidato, erro = self._orquestrador.buscar_release_pt(episode_id)
            ep = self._orquestrador.obter_episodio(episode_id)
            if ep is not None:
                self._view.update_episode_card(self._para_dto(ep))
            if callable(ao_concluir):
                candidato_dto = (
                    converter_release_dominio_para_dto(candidato)
                    if candidato is not None
                    else None
                )
                cb = ao_concluir
                self._dispatch_ui(lambda: cb(candidato_dto, erro))

        self._executar_tarefa(_tarefa, f"buscar versao PT {episode_id}")

    def confirmar_substituicao_pt(
        self, episode_id: str, candidato: ReleaseCandidateDTO | ReleaseCandidate
    ) -> None:
        """Inicia download da versao PT aprovada pelo usuario no balao."""
        candidato_dom = converter_release_dto_para_dominio(candidato)

        def _tarefa() -> None:
            self._log_ui(f"[INFO] Iniciando substituicao PT de {episode_id}: {candidato_dom.raw_title}")
            ep = self._orquestrador.iniciar_substituicao_pt(episode_id, candidato_dom)
            if ep is not None:
                self._view.update_episode_card(self._para_dto(ep))

        self._executar_tarefa(_tarefa, f"iniciar substituicao {episode_id}")

    def cancelar_substituicao_pt(self, episode_id: str) -> None:
        """Cancela o processo de busca/download PT e restaura o episodio anterior."""
        def _tarefa() -> None:
            self._log_ui(f"[INFO] Cancelando substituicao PT de {episode_id}...")
            ep = self._orquestrador.cancelar_substituicao_pt(episode_id)
            if ep is not None:
                self._view.update_episode_card(self._para_dto(ep))

        self._executar_tarefa(_tarefa, f"cancelar substituicao {episode_id}")
