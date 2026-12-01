"""Coordenador de manutencao da Biblioteca, migracao, hardlinks, batches locais e espaco."""
from __future__ import annotations

import threading
from collections.abc import Callable, Mapping, Sequence

from ..domain.models import (
    DiagnosticoArmazenamentoDisco,
    ResultadoLimpezaSobrasDisco,
    ResultadoMigracaoBiblioteca,
    ResultadoOtimizacaoBiblioteca,
    ResultadoReconciliacaoBatch,
    TrackedEpisode,
)
from ..events import AppEvent, LogEmitido, WatchlistAlterada
from ..ports.repository_port import RepositoryPort
from .gerenciador_player import GerenciadorPlayerService
from .limpeza_orfaos import LimpezaOrfaosService
from .migracao_biblioteca import MigradorBibliotecaService
from .otimizador_biblioteca import OtimizadorBibliotecaService
from .reconciliador_batch_local import ReconciliadorBatchLocalService
from .storage_stats_service import (
    ResultadoLimpezaAssistidos,
    SnapshotEspacoWatchlist,
    StorageStatsService,
)


class CoordenadorBibliotecaService:
    """Agrupa operacoes sincronizadas de armazenamento, migracao e reconciliacao local."""

    def __init__(
        self,
        repo: RepositoryPort,
        migrador: MigradorBibliotecaService,
        otimizador: OtimizadorBibliotecaService,
        reconciliador_batch: ReconciliadorBatchLocalService,
        storage_stats: StorageStatsService,
        player_mgr: GerenciadorPlayerService,
        ciclo_lock: threading.Lock,
        emitir_evento: Callable[[AppEvent], None],
        library_dir_provider: Callable[[], str],
        temp_downloads_dir_provider: Callable[[], str],
        definir_library_dir_cb: Callable[[str], None],
        definir_temp_downloads_dir_cb: Callable[[str | None], None],
        limpeza_orfaos: LimpezaOrfaosService | None = None,
    ) -> None:
        self._repo = repo
        self._migrador = migrador
        self._otimizador = otimizador
        self._reconciliador_batch = reconciliador_batch
        self._storage_stats = storage_stats
        self._player_mgr = player_mgr
        self._limpeza_orfaos = limpeza_orfaos
        self._ciclo_lock = ciclo_lock
        self._emitir_evento = emitir_evento
        self._library_dir_provider = library_dir_provider
        self._temp_downloads_dir_provider = temp_downloads_dir_provider
        self._definir_library_dir_cb = definir_library_dir_cb
        self._definir_temp_downloads_dir_cb = definir_temp_downloads_dir_cb

    def possui_arquivos_para_migrar(
        self,
        antigo_dir: str,
        novo_dir: str,
        antigo_temp_dir: str | None = None,
        novo_temp_dir: str | None = None,
    ) -> bool:
        """Indica se ha arquivos na biblioteca antiga ou temporaria pendentes de migracao."""
        temp_atual = self._temp_downloads_dir_provider()
        return self._migrador.possui_arquivos_para_migrar(
            antigo_dir,
            novo_dir,
            antigo_temp_dir=temp_atual if antigo_temp_dir is None else antigo_temp_dir,
            novo_temp_dir=temp_atual if novo_temp_dir is None else novo_temp_dir,
        )

    def migrar_biblioteca(
        self,
        novo_library_dir: str,
        novo_temp_downloads_dir: str | None = None,
    ) -> ResultadoMigracaoBiblioteca:
        """Verifica espaco livre no destino, migra arquivos por pasta de anime e atualiza biblioteca."""
        with self._ciclo_lock:
            temp_atual = self._temp_downloads_dir_provider()
            temp_destino = temp_atual if novo_temp_downloads_dir is None else novo_temp_downloads_dir
            resultado = self._migrador.migrar_biblioteca(
                self._library_dir_provider(),
                novo_library_dir,
                antigo_temp_dir=temp_atual,
                novo_temp_dir=temp_destino,
            )
            if resultado.has_enough_space and resultado.success:
                if novo_temp_downloads_dir is not None:
                    self._definir_temp_downloads_dir_cb(novo_temp_downloads_dir)
                self._definir_library_dir_cb(novo_library_dir)
                self._emitir_evento(WatchlistAlterada(None))
                self._emitir_evento(LogEmitido(resultado.message))
            return resultado

    def migrar_temp_downloads_legado(self) -> ResultadoMigracaoBiblioteca:
        """Move a pasta _temp_downloads legada de dentro da Biblioteca para a pasta irma ou configurada."""
        with self._ciclo_lock:
            resultado = self._migrador.migrar_temp_downloads_legado(
                self._library_dir_provider(),
                temp_downloads_dir=self._temp_downloads_dir_provider(),
            )
            self._emitir_evento(LogEmitido(resultado.message))
            if resultado.moved_files_count > 0:
                self._emitir_evento(WatchlistAlterada(None))
            return resultado

    def otimizar_hardlinks_biblioteca(self) -> ResultadoOtimizacaoBiblioteca:
        """Deduplica copias identicas ORIGINAL_PT para hardlinks NTFS sem alterar arquivos em seeding."""
        with self._ciclo_lock:
            resultado = self._otimizador.deduplicar_hardlinks()
            self._emitir_evento(LogEmitido(resultado.mensagem))
            return resultado

    def reconciliar_batch_local(self, anilist_id: int) -> ResultadoReconciliacaoBatch:
        """Reconcilia arquivos de Batch locais para uma obra da Watchlist com seguranca."""
        with self._ciclo_lock:
            for ep in self._repo.listar_episodios(anilist_id=anilist_id):
                self._player_mgr.encerrar_player_ativo_se_episodio(ep.episode_id)
            resultado = self._reconciliador_batch.reconciliar_obra(anilist_id)
            self._emitir_evento(WatchlistAlterada(anilist_id))
            self._emitir_evento(LogEmitido(resultado.mensagem))
            return resultado

    def calcular_espaco_watchlist(
        self, episodios_por_obra: Mapping[int, Sequence[TrackedEpisode]]
    ) -> SnapshotEspacoWatchlist:
        """Calcula espaco ocupado na Biblioteca por obra e episodio deduplicando hardlinks."""
        return self._storage_stats.calcular_espaco_obras(episodios_por_obra)

    def limpar_assistidos_obra(self, anilist_id: int) -> ResultadoLimpezaAssistidos:
        """Remove videos na Biblioteca de episodios assistidos da obra com protecao a seeding."""
        with self._ciclo_lock:
            resultado = self._storage_stats.limpar_assistidos_obra(
                anilist_id,
                encerrar_player_cb=self._player_mgr.encerrar_player_ativo_se_episodio,
            )
            self._emitir_evento(WatchlistAlterada(anilist_id))
            self._emitir_evento(LogEmitido(resultado.mensagem))
            return resultado

    def _obter_limpeza_orfaos(self) -> LimpezaOrfaosService:
        if self._limpeza_orfaos is None:
            self._limpeza_orfaos = LimpezaOrfaosService(
                self._repo,
                getattr(self._storage_stats, "_downloader", None),
                self._library_dir_provider(),
                temp_downloads_dir=self._temp_downloads_dir_provider(),
            )
        return self._limpeza_orfaos

    def inspecionar_armazenamento_disco(self) -> DiagnosticoArmazenamentoDisco:
        """Retorna snapshot deduplicado do espaco usado e sobras limpaveis em disco."""
        return self._obter_limpeza_orfaos().inspecionar_armazenamento()

    def limpar_sobras_disco(
        self,
        incluir_sobras_temp: bool = True,
        incluir_orfaos_biblioteca: bool = False,
    ) -> ResultadoLimpezaSobrasDisco:
        """Executa limpeza seletiva de sobras e orfaos sob lock de pipeline."""
        with self._ciclo_lock:
            resultado = self._obter_limpeza_orfaos().limpar_sobras(
                incluir_sobras_temp=incluir_sobras_temp,
                incluir_orfaos_biblioteca=incluir_orfaos_biblioteca,
            )
            if resultado.episodios_atualizados > 0:
                self._emitir_evento(WatchlistAlterada())
            self._emitir_evento(LogEmitido(resultado.mensagem))
            return resultado
