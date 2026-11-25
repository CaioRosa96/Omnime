"""Servico de busca e substituicao segura de episodios por versoes com legenda oficial em PT."""
from __future__ import annotations

from dataclasses import replace
import os
import re
from typing import Any, Optional

from ..domain.enums import EpisodeStatus, FonteLegenda
from ..domain.models import ReleaseCandidate, SearchProfile, TrackedEpisode
from ..logger import app_logger
from ..ports import DownloaderPort, IndexerPort, RepositoryPort
from .caminhos_pipeline import (
    obter_pasta_temp_downloads,
    sanitizar_nome_pasta,
    vincular_ou_copiar_video_para_biblioteca,
)
from .coordenador_batches import CoordenadorBatchesService
from .resolvedor_arquivos_batch import consultar_arquivo_episodio, consultar_conclusao_episodio
from .seletor_releases import SeletorReleasesService

_PADRAO_PT = re.compile(r"(?i)\b(pt[-_]?br|portugu[eê]s|legendado|multi[-_]?sub)\b|\[pt[-_]?br\]|\[legendado\]")


class SubstituicaoPtService:
    """Gerencia a maquina de estados de busca, download e substituicao atomica de releases PT."""

    def __init__(
        self,
        repo: RepositoryPort,
        indexer: IndexerPort,
        downloader: DownloaderPort,
        library_dir: str,
        temp_downloads_dir: Optional[str] = None,
    ) -> None:
        self._repo = repo
        self._indexer = indexer
        self._downloader = downloader
        self._library_dir = library_dir
        self._temp_downloads_dir = temp_downloads_dir
        self._substituicoes_ativas: dict[str, dict[str, Any]] = {}

    def definir_library_dir(self, novo_dir: str) -> None:
        self._library_dir = os.path.abspath(novo_dir)

    def definir_temp_downloads_dir(self, novo_dir: Optional[str]) -> None:
        self._temp_downloads_dir = novo_dir

    def definir_downloader(self, downloader: DownloaderPort) -> None:
        self._downloader = downloader

    def definir_indexer(self, indexer: IndexerPort) -> None:
        self._indexer = indexer

    def buscar_release_pt(self, episode_id: str) -> tuple[Optional[ReleaseCandidate], Optional[str]]:
        """Busca releases com legendas em portugues compativeis com o episodio."""
        ep = self._repo.obter_episodio(episode_id)
        if ep is None:
            return None, "Episodio nao encontrado no banco de dados."

        obra = self._repo.obter_obra(ep.anilist_id)
        canonical = obra.canonical_title if obra else f"Anime {ep.anilist_id}"
        aliases = tuple(self._repo.obter_aliases(ep.anilist_id))
        profile: SearchProfile = obra.profile if obra else SearchProfile()

        ep_bloqueado = replace(ep, em_substituicao=True)
        self._repo.salvar_episodio(ep_bloqueado)
        app_logger.info("[SUBSTITUICAO_PT] Bloqueando reproducao de %s para busca PT.", episode_id)

        candidatos: list[ReleaseCandidate] = []
        termos = [f"{canonical} pt-br", f"{canonical} legendado", f"{canonical} portugues", canonical]

        for termo in termos:
            resultados = self._indexer.buscar_por_termo(termo, limit=50)
            candidatos = SeletorReleasesService.acumular_candidatos_unicos(
                candidatos, resultados, filtro_opcional=lambda r: bool(_PADRAO_PT.search(r.raw_title))
            )

        melhor, score = SeletorReleasesService.ranquear_melhor_release(
            candidatos, canonical, aliases, ep.episode_number, profile
        )
        if melhor is not None and melhor.magnet_url:
            app_logger.info(
                "[SUBSTITUICAO_PT] Release PT localizado para %s: %s (score=%d)",
                episode_id, melhor.raw_title, score
            )
            return melhor, None

        ep_restaurado = replace(ep, em_substituicao=False)
        self._repo.salvar_episodio(ep_restaurado)
        app_logger.info("[SUBSTITUICAO_PT] Nenhum release PT localizado para %s. Restaurando.", episode_id)
        return None, "Nenhum release com legenda em portugues foi encontrado para este episodio."

    def iniciar_substituicao(self, episode_id: str, release: ReleaseCandidate) -> Optional[TrackedEpisode]:
        """Enfileira o download do novo release mantendo o arquivo antigo intacto em disco."""
        ep = self._repo.obter_episodio(episode_id)
        if ep is None:
            return None

        obra = self._repo.obter_obra(ep.anilist_id)
        canonical = obra.canonical_title if obra else f"Anime {ep.anilist_id}"
        pasta_temp = obter_pasta_temp_downloads(
            self._library_dir, canonical, temp_downloads_dir=self._temp_downloads_dir
        )
        os.makedirs(pasta_temp, exist_ok=True)

        info_hash = self._downloader.adicionar_torrent(release.magnet_url, save_path=pasta_temp)
        if not info_hash:
            ep_restaurado = replace(ep, em_substituicao=False, error_message="Falha ao adicionar torrent PT.")
            self._repo.salvar_episodio(ep_restaurado)
            return ep_restaurado

        self._substituicoes_ativas[episode_id] = {
            "info_hash": info_hash,
            "hash_anterior": ep.torrent_hash,
            "release": release,
            "arquivo_antigo": ep.processed_file_path,
        }
        ep_atualizado = replace(ep, em_substituicao=True, torrent_hash=info_hash, error_message=None)
        self._repo.salvar_episodio(ep_atualizado)
        app_logger.info("[SUBSTITUICAO_PT] Download PT enfileirado para %s (hash=%s).", episode_id, info_hash)
        return ep_atualizado

    def _hash_compartilhado_por_outro_episodio(self, episode_id: str, torrent_hash: str) -> bool:
        hash_norm = (torrent_hash or "").strip().lower()
        if not hash_norm:
            return False
        todos = self._repo.listar_episodios()
        if not isinstance(todos, (list, tuple)):
            return False
        return any(
            outro.episode_id != episode_id
            and outro.torrent_hash
            and outro.torrent_hash.strip().lower() == hash_norm
            for outro in todos
        )

    def cancelar_substituicao(self, episode_id: str) -> Optional[TrackedEpisode]:
        """Cancela o download da versao PT protegendo torrents compartilhados em Batch."""
        info = self._substituicoes_ativas.pop(episode_id, None)
        if info and info.get("info_hash"):
            alvo_hash = str(info["info_hash"])
            if not self._hash_compartilhado_por_outro_episodio(episode_id, alvo_hash):
                try:
                    self._downloader.remover_torrent(alvo_hash, apagar_dados=True)
                except Exception as exc:
                    app_logger.warning("[SUBSTITUICAO_PT] Falha ao remover torrent temporario: %s", exc)
            else:
                app_logger.info(
                    "[SUBSTITUICAO_PT] Preservando torrent compartilhado %s ao cancelar %s.",
                    alvo_hash, episode_id,
                )

        ep = self._repo.obter_episodio(episode_id)
        if ep is None:
            return None

        hash_restaurado = info["hash_anterior"] if (info and "hash_anterior" in info) else ep.torrent_hash
        ep_restaurado = replace(ep, em_substituicao=False, torrent_hash=hash_restaurado)
        self._repo.salvar_episodio(ep_restaurado)
        app_logger.info("[SUBSTITUICAO_PT] Substituicao cancelada. Episodio %s disponivel novamente.", episode_id)
        return ep_restaurado

    def finalizar_substituicao(self, episode_id: str, novo_video_path: str) -> Optional[TrackedEpisode]:
        """Valida o novo arquivo, move para a biblioteca e somente entao deleta o arquivo antigo."""
        if not novo_video_path or not os.path.isfile(novo_video_path) or os.path.getsize(novo_video_path) <= 0:
            app_logger.error("[SUBSTITUICAO_PT] Arquivo novo invalido para %s: %s", episode_id, novo_video_path)
            return self.cancelar_substituicao(episode_id)

        ep = self._repo.obter_episodio(episode_id)
        if ep is None:
            return None

        obra = self._repo.obter_obra(ep.anilist_id)
        canonical = obra.canonical_title if obra else f"Anime {ep.anilist_id}"
        pasta_destino = os.path.join(self._library_dir, sanitizar_nome_pasta(canonical))

        try:
            destino_final, usou_hardlink = vincular_ou_copiar_video_para_biblioteca(
                novo_video_path, pasta_destino
            )
        except OSError as exc:
            app_logger.error("[SUBSTITUICAO_PT] Erro ao vincular/copiar arquivo final: %s", exc)
            return self.cancelar_substituicao(episode_id)

        estrategia = "hardlink" if usou_hardlink else "copia"
        app_logger.info(
            "[SUBSTITUICAO_PT] Arquivo disponibilizado na biblioteca via %s: %s",
            estrategia,
            destino_final,
        )

        arquivo_antigo = ep.processed_file_path
        if (
            arquivo_antigo
            and os.path.isfile(arquivo_antigo)
            and os.path.normcase(os.path.abspath(arquivo_antigo))
            != os.path.normcase(os.path.abspath(destino_final))
        ):
            try:
                os.remove(arquivo_antigo)
                app_logger.info("[SUBSTITUICAO_PT] Arquivo antigo removido com seguranca: %s", arquivo_antigo)
            except OSError as exc:
                app_logger.warning("[SUBSTITUICAO_PT] Nao foi possivel remover arquivo antigo %s: %s", arquivo_antigo, exc)

        self._substituicoes_ativas.pop(episode_id, None)
        novo_status = EpisodeStatus.ASSISTIDO if ep.is_watched else EpisodeStatus.PRONTO_PARA_ASSISTIR
        ep_final = replace(
            ep,
            processed_file_path=destino_final,
            fonte_legenda=FonteLegenda.ORIGINAL_PT.value,
            em_substituicao=False,
            status=novo_status,
            error_message=None,
        )
        self._repo.salvar_episodio(ep_final)
        app_logger.info("[SUBSTITUICAO_PT] %s atualizado com sucesso para versao PT: %s", episode_id, destino_final)
        return ep_final

    def esta_em_substituicao(self, episode_id: str) -> bool:
        return episode_id in self._substituicoes_ativas

    def processar_substituicoes_ativas(self) -> list[TrackedEpisode]:
        """Verifica torrents em download para substituicoes ativas e finaliza quando concluidos."""
        eps_em_sub = [e for e in self._repo.listar_episodios() if e.em_substituicao]
        concluidos: list[TrackedEpisode] = []

        for ep in eps_em_sub:
            ep_id = ep.episode_id
            dados = self._substituicoes_ativas.get(ep_id)
            info_hash = dados["info_hash"] if dados else ep.torrent_hash
            obra = self._repo.obter_obra(ep.anilist_id)
            season_num = CoordenadorBatchesService.obter_temporada_obra(self._repo, obra)
            if not info_hash or not consultar_conclusao_episodio(
                self._downloader, info_hash, ep.episode_number, season_number=season_num
            ):
                continue
            arquivo_novo = consultar_arquivo_episodio(
                self._downloader, info_hash, ep.episode_number, season_number=season_num
            )
            if not arquivo_novo or not os.path.isfile(arquivo_novo):
                continue
            finalizado = self.finalizar_substituicao(ep_id, arquivo_novo)
            if finalizado is not None:
                concluidos.append(finalizado)

        return concluidos
