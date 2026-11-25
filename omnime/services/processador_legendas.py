"""Servico responsavel pelo disparo do tradutor de legendas e gravacao na biblioteca."""
from __future__ import annotations

from dataclasses import replace
import os
from typing import Optional

from ..domain.enums import EpisodeStatus
from ..domain.models import PostProcessRequest, SearchProfile, TrackedEpisode
from ..logger import app_logger
from ..ports.post_processor_port import PostProcessorPort
from ..ports.repository_port import RepositoryPort
from .caminhos_pipeline import sanitizar_nome_pasta, vincular_ou_copiar_video_para_biblioteca


class ProcessadorLegendasService:
    """Encapsula a execucao do TradutorLegendas26 e persistencia do resultado."""

    def __init__(
        self,
        repo: RepositoryPort,
        post_processor: PostProcessorPort,
        library_dir: str,
        max_retries: int = 10,
    ) -> None:
        self._repo = repo
        self._post_processor = post_processor
        self._library_dir = library_dir
        self._max_retries = max(1, max_retries)

    def definir_library_dir(self, novo_dir: str) -> None:
        """Atualiza a pasta da biblioteca associada ao servico."""
        self._library_dir = novo_dir

    def definir_post_processor(self, post_processor: PostProcessorPort) -> None:
        """Atualiza a referencia do adaptador de pos-processamento de legendas."""
        self._post_processor = post_processor

    def executar(
        self,
        ep: TrackedEpisode,
        raw_path: str,
        skip_if_target_exists: bool = True,
        preservar_raw_existente: bool = False,
    ) -> TrackedEpisode:
        """Executa pos-processamento de legenda e move/copia o arquivo final."""
        obra = self._repo.obter_obra(ep.anilist_id)
        canonical = obra.canonical_title if obra else f"Anime {ep.anilist_id}"
        profile: SearchProfile = obra.profile if obra else SearchProfile()
        pasta_destino = os.path.join(self._library_dir, sanitizar_nome_pasta(canonical))
        os.makedirs(pasta_destino, exist_ok=True)
        app_logger.info("[TRADUTOR] Processando %s (%s) -> %s", ep.episode_id, canonical, pasta_destino)
        raw_para_banco = ep.raw_file_path if preservar_raw_existente else raw_path

        res = self._post_processor.processar_episodio(
            PostProcessRequest(
                input_mkv_path=raw_path,
                output_dir=pasta_destino,
                canonical_anime_title=canonical,
                anilist_id=ep.anilist_id,
                target_lang=profile.target_subtitle_lang,
                enable_whisper=profile.enable_whisper,
                skip_if_target_exists=skip_if_target_exists,
                overwrite=True,
            )
        )
        if res.skipped_already_exists:
            try:
                destino_copia, usou_hardlink = vincular_ou_copiar_video_para_biblioteca(
                    raw_path, pasta_destino
                )
                acao_log = "hardlink criado em" if usou_hardlink else "copiado para"
                app_logger.info("[BIBLIOTECA] Legenda ja existente; %s %s", acao_log, destino_copia)
                return self.salvar_pronto(ep, raw_para_banco, destino_copia, fonte_legenda="ORIGINAL_PT")
            except OSError as exc:
                app_logger.error("[BIBLIOTECA] Falha ao vincular/copiar %s: %s", ep.episode_id, exc)
                return self.marcar_erro_fatal(ep, f"Falha ao copiar arquivo para a biblioteca: {exc}")

        if res.success:
            final_path = res.output_video_path or os.path.join(pasta_destino, os.path.basename(raw_path))
            if not final_path or not os.path.isfile(final_path) or os.path.getsize(final_path) <= 0:
                app_logger.error(
                    "[BIBLIOTECA] Pos-processamento reportou sucesso para %s, mas arquivo ausente: %s",
                    ep.episode_id,
                    final_path,
                )
                return self.registrar_tentativa_ou_erro(
                    ep,
                    EpisodeStatus.TRADUZINDO_LEGENDA,
                    f"Arquivo final nao encontrado na biblioteca: {final_path}",
                )
            app_logger.info("[BIBLIOTECA] %s pronto em %s", ep.episode_id, final_path)
            return self.salvar_pronto(ep, raw_para_banco, final_path, fonte_legenda="TDL")

        if res.should_retry:
            app_logger.warning("[TRADUTOR] Falha temporaria em %s: %s", ep.episode_id, res.error_message)
            return self.registrar_tentativa_ou_erro(
                ep,
                EpisodeStatus.TRADUZINDO_LEGENDA,
                res.error_message or "Falha temporaria na traducao.",
            )
        app_logger.error("[TRADUTOR] Erro fatal em %s: %s", ep.episode_id, res.error_message)
        return self.marcar_erro_fatal(ep, res.error_message or "Falha no pos-processamento da legenda.")

    def salvar_pronto(
        self,
        ep: TrackedEpisode,
        raw_path: Optional[str],
        processed_path: str,
        fonte_legenda: Optional[str] = None,
    ) -> TrackedEpisode:
        """Atualiza episodio para PRONTO_PARA_ASSISTIR com caminho do arquivo processado."""
        fonte = fonte_legenda or ep.fonte_legenda or "PENDENTE"
        final = replace(
            ep,
            status=EpisodeStatus.PRONTO_PARA_ASSISTIR,
            raw_file_path=raw_path,
            processed_file_path=processed_path,
            fonte_legenda=fonte,
            em_substituicao=False,
            error_message=None,
        )
        self._repo.salvar_episodio(final)
        return final

    def registrar_tentativa_ou_erro(
        self, ep: TrackedEpisode, status_continuacao: EpisodeStatus, mensagem: str
    ) -> TrackedEpisode:
        """Incrementa retry_count e transiciona para ATRASADO_OU_ERRO se exceder o teto."""
        novo_retry = ep.retry_count + 1
        novo_status = EpisodeStatus.ATRASADO_OU_ERRO if novo_retry >= self._max_retries else status_continuacao
        atualizado = replace(ep, status=novo_status, retry_count=novo_retry, error_message=mensagem)
        self._repo.salvar_episodio(atualizado)
        return atualizado

    def marcar_erro_fatal(self, ep: TrackedEpisode, mensagem: str) -> TrackedEpisode:
        """Marca o episodio diretamente como ATRASADO_OU_ERRO."""
        atualizado = replace(ep, status=EpisodeStatus.ATRASADO_OU_ERRO, error_message=mensagem)
        self._repo.salvar_episodio(atualizado)
        return atualizado
