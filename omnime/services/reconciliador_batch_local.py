"""Servico utilitario de reconciliacao segura de pacotes Batch locais ja baixados."""
from __future__ import annotations

import os
from dataclasses import replace

from ..domain.enums import EpisodeStatus
from ..domain.formatadores import episodio_liberado_para_busca
from ..domain.models import ResultadoReconciliacaoBatch, SearchProfile, TorrentFileEntry, TrackedEpisode
from ..domain.release_sanitizacao import extrair_flags_idioma
from ..logger import app_logger
from ..ports.downloader_port import DownloaderPort
from ..ports.post_processor_port import PostProcessorPort
from ..ports.repository_port import RepositoryPort
from .caminhos_pipeline import (
    arquivos_compartilham_inode,
    esta_em_pasta_temp_downloads,
    listar_raizes_temp_downloads,
    pode_modificar_arquivo_biblioteca,
    sanitizar_nome_pasta,
    substituir_por_hardlink_se_identico,
)
from .coordenador_batches import CoordenadorBatchesService
from .processador_legendas import ProcessadorLegendasService
from .resolvedor_arquivos_batch import ResolvedorArquivosBatchService


class ReconciliadorBatchLocalService:
    """Inspeciona pacotes Batch em _temp_downloads ou qBittorrent sem tocar arquivos em seed."""

    def __init__(
        self,
        repo: RepositoryPort,
        downloader: DownloaderPort,
        post_processor: PostProcessorPort,
        library_dir: str,
        temp_downloads_dir: str | None = None,
    ) -> None:
        self._repo = repo
        self._downloader = downloader
        self._post_processor = post_processor
        self._library_dir = library_dir
        self._temp_downloads_dir = temp_downloads_dir
        self._processador = ProcessadorLegendasService(
            repo=self._repo, post_processor=self._post_processor, library_dir=self._library_dir
        )

    def definir_library_dir(self, novo_dir: str) -> None:
        """Propaga o novo diretorio da biblioteca."""
        self._library_dir = novo_dir
        self._processador.definir_library_dir(novo_dir)

    def definir_temp_downloads_dir(self, novo_dir: str | None) -> None:
        """Atualiza o diretorio customizado de downloads temporarios."""
        self._temp_downloads_dir = novo_dir

    def definir_downloader(self, downloader: DownloaderPort) -> None:
        """Atualiza o adaptador de downloads."""
        self._downloader = downloader

    def definir_post_processor(self, post_processor: PostProcessorPort) -> None:
        """Atualiza o adaptador de pos-processamento."""
        self._post_processor = post_processor
        self._processador.definir_post_processor(post_processor)

    @staticmethod
    def _pontuar_pacote(rotulo: str, qtd_episodios: int, profile: SearchProfile) -> int:
        tem_pt, tem_multi, tem_dual, eng_sub_only, eng_dub_only = extrair_flags_idioma(rotulo)
        alvo_pt = str(profile.target_subtitle_lang or "").strip().lower().startswith("pt")
        score = qtd_episodios * 5
        if tem_pt and alvo_pt:
            score += 40
        elif tem_multi:
            score += 30
        elif tem_dual and not eng_dub_only:
            score += 5
        if eng_sub_only and alvo_pt:
            score -= 15
        if eng_dub_only:
            score -= 40
        return score

    def _coletar_mapa_batch_local(
        self,
        anilist_id: int,
        canonical_title: str,
        season_num: int | None,
        profile: SearchProfile,
    ) -> dict[float, tuple[TorrentFileEntry, str | None]]:
        candidatos_pacote = self._coletar_candidatos_torrents(anilist_id, season_num, profile)
        candidatos_pacote.extend(self._coletar_candidatos_disco(canonical_title, season_num, profile))
        candidatos_pacote.sort(key=lambda item: item[0], reverse=True)
        consolidado: dict[float, tuple[TorrentFileEntry, str | None]] = {}
        for _, th_opt, mapa in candidatos_pacote:
            for num_ep, entry in mapa.items():
                if num_ep not in consolidado:
                    consolidado[num_ep] = (entry, th_opt)
        return consolidado

    def _coletar_candidatos_torrents(
        self,
        anilist_id: int,
        season_num: int | None,
        profile: SearchProfile,
    ) -> list[tuple[int, str | None, dict[float, TorrentFileEntry]]]:
        listar_fn = getattr(self._downloader, "listar_arquivos_torrent", None)
        if not callable(listar_fn):
            return []
        candidatos: list[tuple[int, str | None, dict[float, TorrentFileEntry]]] = []
        hashes_vistos: set[str] = set()
        for ep in self._repo.listar_episodios(anilist_id=anilist_id):
            th = (ep.torrent_hash or "").strip().lower()
            if not th or th in hashes_vistos:
                continue
            hashes_vistos.add(th)
            arquivos = listar_fn(th)
            if not isinstance(arquivos, list) or len(arquivos) < 2:
                continue
            prontos = [
                f
                for f in arquivos
                if f.progress >= 1.0 and os.path.isfile(f.full_path) and os.path.getsize(f.full_path) > 0
            ]
            mapa = ResolvedorArquivosBatchService.mapear_episodios_do_batch(
                prontos, season_number=season_num, recap_policy=profile.recap_policy
            )
            if len(mapa) >= 2:
                rotulo = os.path.dirname(next(iter(mapa.values())).relative_path) or th
                candidatos.append((self._pontuar_pacote(rotulo, len(mapa), profile), th, mapa))
        return candidatos

    def _coletar_candidatos_disco(
        self,
        canonical_title: str,
        season_num: int | None,
        profile: SearchProfile,
    ) -> list[tuple[int, str | None, dict[float, TorrentFileEntry]]]:
        por_pasta = self._listar_videos_temp_por_pasta(sanitizar_nome_pasta(canonical_title))
        candidatos: list[tuple[int, str | None, dict[float, TorrentFileEntry]]] = []
        for pasta_pai, entradas in por_pasta.items():
            if len(entradas) < 2:
                continue
            mapa = ResolvedorArquivosBatchService.mapear_episodios_do_batch(
                entradas, season_number=season_num, recap_policy=profile.recap_policy
            )
            if len(mapa) >= 2:
                rotulo_pasta = os.path.basename(pasta_pai)
                candidatos.append((self._pontuar_pacote(rotulo_pasta, len(mapa), profile), None, mapa))
        return candidatos

    def _listar_videos_temp_por_pasta(self, pasta_anime_sanitizada: str) -> dict[str, list[TorrentFileEntry]]:
        por_pasta: dict[str, list[TorrentFileEntry]] = {}
        idx_local = 0
        vistos_arquivos: set[str] = set()
        for raiz_temp in listar_raizes_temp_downloads(self._library_dir, self._temp_downloads_dir):
            pasta_temp = os.path.join(raiz_temp, pasta_anime_sanitizada)
            if not os.path.isdir(pasta_temp):
                continue
            idx_local = self._escanear_pasta_temp(pasta_temp, vistos_arquivos, por_pasta, idx_local)
        return por_pasta

    @staticmethod
    def _escanear_pasta_temp(
        pasta_temp: str,
        vistos_arquivos: set[str],
        por_pasta: dict[str, list[TorrentFileEntry]],
        idx_local: int,
    ) -> int:
        for raiz_atual, _, nomes in os.walk(pasta_temp):
            for nome in sorted(nomes):
                if not ResolvedorArquivosBatchService.eh_arquivo_video(nome):
                    continue
                full = os.path.normpath(os.path.join(raiz_atual, nome))
                chave_arq = os.path.normcase(os.path.abspath(full))
                if chave_arq in vistos_arquivos:
                    continue
                try:
                    tam = os.path.getsize(full)
                except OSError:
                    continue
                if tam <= 0:
                    continue
                vistos_arquivos.add(chave_arq)
                rel = os.path.relpath(full, pasta_temp)
                por_pasta.setdefault(raiz_atual, []).append(
                    TorrentFileEntry(idx_local, rel, full, tam, progress=1.0, priority=1)
                )
                idx_local += 1
        return idx_local

    @staticmethod
    def _aponta_para_episodio_errado(ep: TrackedEpisode) -> bool:
        for caminho in (ep.raw_file_path, ep.processed_file_path):
            if not caminho:
                continue
            extraido = ResolvedorArquivosBatchService.extrair_episodio_de_arquivo(caminho)
            if extraido is not None and abs(extraido - float(ep.episode_number)) >= 0.001:
                return True
        return False

    def _remover_antigo_biblioteca_seguro(
        self, antigo_proc: str | None, antigo_raw: str | None, novo_proc: str
    ) -> None:
        if not antigo_proc or not os.path.isfile(antigo_proc):
            return
        if os.path.normcase(os.path.abspath(antigo_proc)) == os.path.normcase(os.path.abspath(novo_proc)):
            return
        if esta_em_pasta_temp_downloads(antigo_proc, self._library_dir, self._temp_downloads_dir):
            return
        pode, _ = pode_modificar_arquivo_biblioteca(
            antigo_proc, antigo_raw, self._library_dir, self._temp_downloads_dir
        )
        if not pode:
            return
        try:
            os.remove(antigo_proc)
            app_logger.info("[RECONCILIACAO] Arquivo antigo substituido removido da Biblioteca: %s", antigo_proc)
        except OSError as exc:
            app_logger.warning("[RECONCILIACAO] Nao foi possivel remover %s: %s", antigo_proc, exc)

    def _tentar_deduplicar_existente(self, ep: TrackedEpisode, novo_raw: str) -> None:
        proc = ep.processed_file_path
        if not proc:
            return
        pode, _ = pode_modificar_arquivo_biblioteca(
            proc, ep.raw_file_path or novo_raw, self._library_dir, self._temp_downloads_dir
        )
        if not pode:
            return
        criado, _, _ = substituir_por_hardlink_se_identico(ep.raw_file_path or novo_raw, proc)
        if criado:
            app_logger.info("[RECONCILIACAO] Copia deduplicada para hardlink em %s: %s", ep.episode_id, proc)

    def reconciliar_obra(self, anilist_id: int) -> ResultadoReconciliacaoBatch:
        """Reconcilia episodios com arquivos de Batch locais sem modificar arquivos em seed."""
        obra = self._repo.obter_obra(anilist_id)
        if obra is None:
            return ResultadoReconciliacaoBatch(anilist_id=anilist_id, mensagem="Obra nao encontrada na Watchlist.")

        season_num = CoordenadorBatchesService.obter_temporada_obra(self._repo, obra)
        mapa_batch = self._coletar_mapa_batch_local(anilist_id, obra.canonical_title, season_num, obra.profile)
        if not mapa_batch:
            return ResultadoReconciliacaoBatch(
                anilist_id=anilist_id,
                mensagem="Nenhum pacote Batch local concluido encontrado em _temp_downloads ou qBittorrent.",
            )

        contadores = {"corrigido": 0, "atualizado_pt": 0, "vinculado": 0}
        for ep in sorted(self._repo.listar_episodios(anilist_id=anilist_id), key=lambda e: e.episode_number):
            par = mapa_batch.get(float(ep.episode_number))
            if par is None or not episodio_liberado_para_busca(ep.airing_at_utc):
                continue
            acao = self._reconciliar_episodio_com_batch(ep, par[0], par[1])
            if acao is not None:
                contadores[acao] += 1

        corrigidos = contadores["corrigido"]
        atualizados_pt = contadores["atualizado_pt"]
        vinculados = contadores["vinculado"]
        total_acoes = corrigidos + atualizados_pt + vinculados
        if total_acoes == 0:
            msg = f"Batch verificado ({len(mapa_batch)} arquivo(s)): nenhuma inconsistencia pendente."
        else:
            msg = (
                f"Batch reconciliado ({len(mapa_batch)} arq.): "
                f"{corrigidos} corrigido(s), {atualizados_pt} TDL->PT, {vinculados} vinculado(s)."
            )
        app_logger.info("[RECONCILIACAO] %s (%d): %s", obra.canonical_title, anilist_id, msg)
        return ResultadoReconciliacaoBatch(
            anilist_id=anilist_id,
            arquivos_mapeados=len(mapa_batch),
            episodios_corrigidos=corrigidos,
            episodios_atualizados_pt=atualizados_pt,
            episodios_vinculados=vinculados,
            mensagem=msg,
        )

    def _reconciliar_episodio_com_batch(
        self, ep: TrackedEpisode, entry_batch: TorrentFileEntry, th_batch: str | None
    ) -> str | None:
        novo_raw = entry_batch.full_path
        eh_errado = self._aponta_para_episodio_errado(ep)
        tem_proc_valido = bool(ep.processed_file_path and os.path.isfile(ep.processed_file_path))
        mesmo_raw = bool(
            ep.raw_file_path
            and os.path.normcase(os.path.abspath(ep.raw_file_path)) == os.path.normcase(os.path.abspath(novo_raw))
        )
        eh_tdl_substituivel = (
            not eh_errado
            and tem_proc_valido
            and str(ep.fonte_legenda).upper() == "TDL"
            and not mesmo_raw
        )
        eh_pendente = not eh_errado and not tem_proc_valido and not ep.is_watched

        if not (eh_errado or eh_tdl_substituivel or eh_pendente):
            if (
                tem_proc_valido
                and mesmo_raw
                and ep.processed_file_path
                and not arquivos_compartilham_inode(ep.raw_file_path, ep.processed_file_path)
            ):
                self._tentar_deduplicar_existente(ep, novo_raw)
            return None

        ep_prep = replace(
            ep,
            status=EpisodeStatus.TRADUZINDO_LEGENDA,
            torrent_hash=th_batch or ep.torrent_hash,
            raw_file_path=novo_raw,
            error_message=None,
        )
        self._repo.salvar_episodio(ep_prep)
        ep_res = self._processador.executar(ep_prep, novo_raw, skip_if_target_exists=True)
        if ep_res.status != EpisodeStatus.PRONTO_PARA_ASSISTIR or not ep_res.processed_file_path:
            return None

        self._remover_antigo_biblioteca_seguro(
            ep.processed_file_path, ep.raw_file_path, ep_res.processed_file_path
        )
        if ep.is_watched:
            ep_res = replace(
                ep_res,
                status=EpisodeStatus.ASSISTIDO,
                is_watched=True,
                playback_position_ms=0 if eh_errado else ep.playback_position_ms,
            )
            self._repo.salvar_episodio(ep_res)
        if eh_errado:
            return "corrigido"
        return "atualizado_pt" if eh_tdl_substituivel else "vinculado"
