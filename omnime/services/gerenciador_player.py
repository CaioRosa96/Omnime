"""Servico de sessao de reproducao no MPC-HC, check-in e exclusao segura de video."""
from __future__ import annotations

from dataclasses import replace
import os
from typing import Any, Callable, Optional

from ..domain.enums import EpisodeStatus
from ..domain.formatadores import (
    LIMIAR_ASSISTIDO_RATIO,
    atingiu_limiar_assistido,
    episodio_liberado_para_busca,
)
from ..domain.models import TrackedEpisode
from ..ports.downloader_port import DownloaderPort
from ..ports.player_port import PlayerPort
from ..ports.repository_port import RepositoryPort
from .caminhos_pipeline import pode_modificar_arquivo_biblioteca
from .gerenciador_on_demand import GerenciadorOnDemand
from .limpeza_downloads import remover_torrent_e_temp_se_exclusivo


class GerenciadorPlayerService:
    """Controla ciclo de vida do player externo, check-in >= 85% e regras de exclusao."""

    def __init__(
        self,
        repo: RepositoryPort,
        player: PlayerPort,
        library_dir: str,
        emitir_evento: Callable[[str, Any], None],
        auto_delete_provider: Optional[Callable[[], bool]] = None,
        downloader: Optional[DownloaderPort] = None,
        temp_downloads_dir: Optional[str] = None,
    ) -> None:
        self._repo = repo
        self._player = player
        self._library_dir = library_dir
        self._emitir = emitir_evento
        self._auto_delete_provider = auto_delete_provider or (lambda: False)
        self._downloader = downloader
        self._temp_downloads_dir = temp_downloads_dir
        self.active_player_episode_id: Optional[str] = None

    def definir_library_dir(self, novo_dir: str) -> None:
        """Atualiza o diretorio base da biblioteca."""
        self._library_dir = novo_dir

    def definir_temp_downloads_dir(self, novo_dir: Optional[str]) -> None:
        """Atualiza o diretorio customizado de downloads temporarios."""
        self._temp_downloads_dir = novo_dir

    def definir_player(self, player: PlayerPort) -> None:
        """Atualiza a referencia do adaptador do player externo."""
        self._player = player

    def definir_downloader(self, downloader: DownloaderPort) -> None:
        """Atualiza a referencia do adaptador de downloads para janela On Demand."""
        self._downloader = downloader

    @staticmethod
    def _arquivo_corresponde_ao_episodio(filepath_player: Optional[str], ep: Optional[TrackedEpisode]) -> bool:
        if not filepath_player or ep is None:
            return True
        caminhos = [c for c in (ep.processed_file_path, ep.raw_file_path) if c]
        if not caminhos:
            return True
        fp_abs = os.path.normcase(os.path.abspath(filepath_player))
        fp_base = os.path.normcase(os.path.basename(filepath_player))
        for cam in caminhos:
            if fp_abs == os.path.normcase(os.path.abspath(cam)):
                return True
            if fp_base and fp_base == os.path.normcase(os.path.basename(cam)):
                return True
        return False

    def reproduzir_episodio(self, episode_id: str, from_beginning: bool = False) -> bool:
        """Abre o episodio processado no MPC-HC retomando ou reiniciando o timestamp."""
        ep = self._repo.obter_episodio(episode_id)
        if ep is None or not ep.processed_file_path:
            return False
        reiniciar = (
            from_beginning
            or ep.is_watched
            or ep.status == EpisodeStatus.ASSISTIDO
            or ep.playback_ratio >= LIMIAR_ASSISTIDO_RATIO
        )
        start_ms = 0 if reiniciar else ep.playback_position_ms
        if not self._player.reproduzir(ep.processed_file_path, start_ms=start_ms):
            return False
        self.active_player_episode_id = episode_id
        if ep.status == EpisodeStatus.PRONTO_PARA_ASSISTIR:
            self._repo.salvar_episodio(ep.com_status(EpisodeStatus.EM_ANDAMENTO))
        novos = GerenciadorOnDemand.verificar_e_avancar_janela(
            ep.anilist_id, self._repo, downloader=self._downloader
        )
        for n in novos:
            self._emitir("episodio_atualizado", n)
        return True

    def monitorar_sessao_player_ativa(self) -> Optional[TrackedEpisode]:
        """Consulta a sessao ativa do MPC-HC e grava progresso / check-in >= 85%."""
        ep_id = self.active_player_episode_id
        if not ep_id:
            return None
        ep_atual = self._repo.obter_episodio(ep_id)
        if ep_atual is None:
            self.active_player_episode_id = None
            return None
        status = self._player.obter_status_reproducao()
        mesmo_arquivo = self._arquivo_corresponde_ao_episodio(status.filepath, ep_atual)
        atualizado: Optional[TrackedEpisode] = None
        if status.position_ms > 0 and mesmo_arquivo:
            dur = status.duration_ms if status.duration_ms > 0 else ep_atual.duration_ms
            assistido = True if atingiu_limiar_assistido(status.position_ms, dur) else None
            self._repo.atualizar_reproducao(ep_id, status.position_ms, dur, is_watched=assistido)
            atualizado = self._repo.obter_episodio(ep_id)
        if not status.is_running or (status.filepath and not mesmo_arquivo):
            self.active_player_episode_id = None
            ep_final = atualizado or ep_atual
            if (
                mesmo_arquivo
                and ep_final is not None
                and ep_final.is_watched
                and ep_final.processed_file_path
                and self._auto_delete_provider()
            ):
                atualizado = self.concluir_episodio(ep_id, excluir_video=True)
        return atualizado

    def encerrar_player_ativo_se_episodio(self, episode_id: str) -> None:
        """Finaliza o player se o episodio em reproducao for o alvo especificado."""
        if self.active_player_episode_id == episode_id:
            try:
                self._player.parar()
            except Exception:
                pass
            self.active_player_episode_id = None

    def excluir_video_biblioteca(self, ep: TrackedEpisode) -> bool:
        """Remove arquivo na Biblioteca e limpa torrent/_temp_downloads se nao compartilhado."""
        if ep.processed_file_path:
            pode, motivo = pode_modificar_arquivo_biblioteca(
                ep.processed_file_path, ep.raw_file_path, self._library_dir, self._temp_downloads_dir
            )
            if not pode:
                self._emitir("log", f"[SEGURANCA] Exclusao bloqueada: {motivo}")
                return False

            self.encerrar_player_ativo_se_episodio(ep.episode_id)

            try:
                if os.path.isfile(ep.processed_file_path):
                    os.remove(ep.processed_file_path)
                    self._emitir("log", f"Arquivo de video excluido: {ep.processed_file_path}")
            except OSError as exc:
                self._emitir("log", f"Aviso: Nao foi possivel excluir o video {ep.processed_file_path}: {exc}")
                return False

        limpar_raw = False
        if ep.torrent_hash or ep.raw_file_path:
            removido_temp, _ = remover_torrent_e_temp_se_exclusivo(
                self._repo,
                self._downloader,
                ep.torrent_hash,
                ep.raw_file_path,
                self._library_dir,
                self._temp_downloads_dir,
                ignorar_episode_ids=(ep.episode_id,),
            )
            limpar_raw = bool(removido_temp)

        if ep.processed_file_path or limpar_raw:
            self._repo.limpar_arquivo_processado(ep.episode_id, limpar_raw=limpar_raw)
        return True

    def concluir_episodio(self, episode_id: str, excluir_video: bool = False) -> Optional[TrackedEpisode]:
        """Marca o episodio como assistido e exclui com seguranca o video da biblioteca se solicitado."""
        ep = self._repo.obter_episodio(episode_id)
        if ep is None:
            return None
        if excluir_video and (ep.processed_file_path or ep.raw_file_path or ep.torrent_hash):
            self.excluir_video_biblioteca(ep)
        ep_atualizado = self._repo.obter_episodio(episode_id) or ep
        novo = replace(
            ep_atualizado,
            is_watched=True,
            status=EpisodeStatus.ASSISTIDO,
            error_message=None,
        )
        self._repo.salvar_episodio(novo)
        self._emitir("episodio_atualizado", novo)
        novos = GerenciadorOnDemand.verificar_e_avancar_janela(
            ep.anilist_id, self._repo, downloader=self._downloader
        )
        for n in novos:
            self._emitir("episodio_atualizado", n)
        return novo

    def alternar_episodio_assistido(self, episode_id: str, watched: bool) -> Optional[TrackedEpisode]:
        """Marca ou desmarca manualmente um episodio como assistido."""
        ep = self._repo.obter_episodio(episode_id)
        if ep is None:
            return None
        if ep.processed_file_path:
            status_desmarcado = EpisodeStatus.PRONTO_PARA_ASSISTIR
        elif episodio_liberado_para_busca(ep.airing_at_utc):
            status_desmarcado = EpisodeStatus.NA_JANELA_DE_BUSCA
        else:
            status_desmarcado = EpisodeStatus.AGUARDANDO_EXIBICAO
        novo = replace(
            ep,
            is_watched=watched,
            status=EpisodeStatus.ASSISTIDO if watched else status_desmarcado,
            playback_position_ms=ep.playback_position_ms if watched else 0,
            error_message=None,
        )
        self._repo.salvar_episodio(novo)
        self._emitir("episodio_atualizado", novo)
        if watched:
            novos = GerenciadorOnDemand.verificar_e_avancar_janela(
            ep.anilist_id, self._repo, downloader=self._downloader
        )
            for n in novos:
                self._emitir("episodio_atualizado", n)
        return novo
