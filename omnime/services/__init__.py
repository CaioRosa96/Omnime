"""Subpacote de servicos de aplicacao do nucleo do Omnime."""
from __future__ import annotations

from .agendador_ciclos import AgendadorCiclos
from .catalogo_watchlist import CatalogoWatchlistService
from .coordenador_biblioteca import CoordenadorBibliotecaService
from .coordenador_ciclo_pipeline import CoordenadorCicloPipelineService
from .diagnostico_sistema import DiagnosticoSistemaService, coletar_diagnostico_sistema
from .gerenciador_on_demand import GerenciadorOnDemand
from .gerenciador_player import GerenciadorPlayerService
from .gerenciador_qbittorrent import GerenciadorQBittorrentService
from .limpeza_orfaos import LimpezaOrfaosService
from .migracao_biblioteca import (
    MigradorBibliotecaService,
    formatar_tamanho_bytes,
    obter_espaco_livre_destino,
)
from .otimizador_biblioteca import OtimizadorBibliotecaService
from .pipeline_episodios import (
    NOME_PASTA_TEMP_DOWNLOADS,
    PipelineEpisodiosService,
    obter_pasta_temp_downloads,
    sanitizar_nome_pasta,
)
from .processador_legendas import ProcessadorLegendasService
from .reconciliador_batch_local import ReconciliadorBatchLocalService
from .resolvedor_arquivos_batch import ResolvedorArquivosBatchService
from .retradutor_legendas import RetradutorLegendasService
from .seletor_releases import SeletorReleasesService
from .storage_stats_service import (
    ResultadoLimpezaAssistidos,
    SnapshotEspacoWatchlist,
    StorageStatsService,
)
from .substituicao_pt_service import SubstituicaoPtService
from .tradutor_sinopses_service import TradutorSinopsesService

__all__ = [
    "AgendadorCiclos",
    "CatalogoWatchlistService",
    "CoordenadorBibliotecaService",
    "CoordenadorCicloPipelineService",
    "DiagnosticoSistemaService",
    "GerenciadorOnDemand",
    "GerenciadorPlayerService",
    "GerenciadorQBittorrentService",
    "LimpezaOrfaosService",
    "MigradorBibliotecaService",
    "NOME_PASTA_TEMP_DOWNLOADS",
    "OtimizadorBibliotecaService",
    "PipelineEpisodiosService",
    "ProcessadorLegendasService",
    "ReconciliadorBatchLocalService",
    "ResolvedorArquivosBatchService",
    "ResultadoLimpezaAssistidos",
    "RetradutorLegendasService",
    "SeletorReleasesService",
    "SnapshotEspacoWatchlist",
    "StorageStatsService",
    "SubstituicaoPtService",
    "TradutorSinopsesService",
    "coletar_diagnostico_sistema",
    "formatar_tamanho_bytes",
    "obter_espaco_livre_destino",
    "obter_pasta_temp_downloads",
    "sanitizar_nome_pasta",
]
