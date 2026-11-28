"""Enumeracoes de dominio do Omnime."""
from __future__ import annotations

from enum import IntEnum, StrEnum


class MediaType(StrEnum):
    """Tipo de midia gerenciada pelo Omnime."""

    ANIME_TV = "ANIME_TV"
    ANIME_MOVIE = "ANIME_MOVIE"
    SERIES = "SERIES"
    MOVIE = "MOVIE"


class EpisodeStatus(StrEnum):
    """Estados possiveis no ciclo de vida de um episodio."""

    AGUARDANDO_EXIBICAO = "AGUARDANDO_EXIBICAO"
    NA_JANELA_DE_BUSCA = "NA_JANELA_DE_BUSCA"
    BAIXANDO = "BAIXANDO"
    TRADUZINDO_LEGENDA = "TRADUZINDO_LEGENDA"
    PRONTO_PARA_ASSISTIR = "PRONTO_PARA_ASSISTIR"
    EM_ANDAMENTO = "EM_ANDAMENTO"
    ASSISTIDO = "ASSISTIDO"
    ATRASADO_OU_ERRO = "ATRASADO_OU_ERRO"


class RecapPolicy(StrEnum):
    """Politica de tratamento de episodios de recapitulacao (.5)."""

    IGNORAR = "ignorar"
    BAIXAR_SEPARADO = "baixar_separado"


class FonteLegenda(StrEnum):
    """Origem da legenda do episodio."""

    PENDENTE = "PENDENTE"
    TDL = "TDL"
    ORIGINAL_PT = "ORIGINAL_PT"
    SEM_LEGENDA_PT = "SEM_LEGENDA_PT"


class ModoDownload(StrEnum):
    """Modo de ingestao de episodios de uma serie."""

    PADRAO = "PADRAO"
    ON_DEMAND = "ON_DEMAND"
    FAIXA = "FAIXA"


class CodigoSaidaCli(IntEnum):
    """Codigos de saida padronizados da CLI do TradutorLegendas26."""

    SUCESSO = 0
    ERRO_FATAL_ARQUIVO = 1
    IGNORADO_IDIOMA_EXISTENTE = 2
    ERRO_REDE_OU_DISJUNTOR = 3
    SEM_LEGENDA_DISPONIVEL = 4
    DEPENDENCIA_AUSENTE = 5


class ModoQBittorrent(StrEnum):
    """Modo de operacao da integracao com o cliente qBittorrent."""

    GERENCIADO = "gerenciado"
    AVANCADO = "avancado"


class StatusConexaoDownloader(StrEnum):
    """Classificacao granular do estado de conexao com o cliente de download."""

    CONECTADO = "conectado"
    NAO_INSTALADO = "nao_instalado"
    OFFLINE_RECUSADO = "offline_recusado"
    AUTH_INVALIDA = "auth_invalida"
    IP_BANIDO = "ip_banido"
    TIMEOUT = "timeout"
    PORTA_OUTRO_SERVICO = "porta_outro_servico"
    ERRO_DESCONHECIDO = "erro_desconhecido"
