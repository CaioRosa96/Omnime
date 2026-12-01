"""Apresentadores Zero-GUI para resumo de disco, otimizacao e limpeza de sobras."""
from __future__ import annotations

from dataclasses import dataclass

from ..domain.formatadores import formatar_tamanho_bytes
from .dtos import (
    DiskStorageSummaryDTO,
    LibraryOptimizationResultDTO,
    OrphanCleanupResultDTO,
)


@dataclass(frozen=True, slots=True)
class PreviaLimpezaSobrasVM:
    """Modelo de apresentacao para os dois checkboxes de limpeza inline."""

    rotulo_sobras_temp: str
    rotulo_orfaos_biblioteca: str
    resumo_geral: str
    tem_sobras_temp: bool
    tem_orfaos_biblioteca: bool
    tem_algo_para_limpar: bool


def formatar_resumo_armazenamento(resumo: DiskStorageSummaryDTO) -> str:
    """Formata resumo de espaco real em disco com linguagem simples ao usuario."""
    bib = formatar_tamanho_bytes(resumo.bytes_biblioteca)
    dl = formatar_tamanho_bytes(resumo.bytes_downloads)
    livre = formatar_tamanho_bytes(resumo.bytes_livres_volume)
    partes = [
        f"Biblioteca: {bib}",
        f"Downloads em andamento: {dl}",
        f"Livre no disco: {livre}",
    ]
    total_sobras_bytes = resumo.bytes_sobras_temp + resumo.bytes_biblioteca_orfaos
    total_sobras_arqs = resumo.arquivos_sobras_temp + resumo.arquivos_biblioteca_orfaos
    if total_sobras_arqs > 0:
        partes.append(
            f"Sobras limpaveis: {total_sobras_arqs} arq. ({formatar_tamanho_bytes(total_sobras_bytes)})"
        )
    return " | ".join(partes)


def formatar_previa_limpeza_sobras(resumo: DiskStorageSummaryDTO) -> PreviaLimpezaSobrasVM:
    """Monta previa explicativa para as duas opcoes de limpeza em Config -> Geral."""
    arqs_temp = resumo.arquivos_sobras_temp
    bytes_temp = formatar_tamanho_bytes(resumo.bytes_sobras_temp)
    arqs_bib = resumo.arquivos_biblioteca_orfaos
    bytes_bib = formatar_tamanho_bytes(resumo.bytes_biblioteca_orfaos)

    rotulo_temp = (
        f"Limpar sobras de downloads e episodios ja assistidos "
        f"({arqs_temp} arquivo(s), {bytes_temp})"
    )
    rotulo_bib = (
        f"Remover videos na Biblioteca fora da sua Watchlist atual "
        f"({arqs_bib} arquivo(s), {bytes_bib})"
    )

    tem_temp = arqs_temp > 0
    tem_bib = arqs_bib > 0
    if not tem_temp and not tem_bib:
        resumo_geral = "Nenhuma sobra ou video fora da Watchlist foi encontrado no momento."
    else:
        detalhes: list[str] = []
        if resumo.arquivos_temp_assistidos > 0:
            detalhes.append(
                f"{resumo.arquivos_temp_assistidos} temporario(s) ja assistido(s)"
            )
        if resumo.arquivos_temp_orfaos > 0:
            detalhes.append(
                f"{resumo.arquivos_temp_orfaos} sobra(s) temporaria(s) sem episodio ativo"
            )
        if tem_bib:
            detalhes.append(
                f"{arqs_bib} video(s) na Biblioteca sem correspondencia na Watchlist"
            )
        resumo_geral = (
            "Encontrado(s): " + ", ".join(detalhes) + ". "
            "Downloads ativos, torrents em compartilhamento e episodios pendentes continuam protegidos."
        )

    return PreviaLimpezaSobrasVM(
        rotulo_sobras_temp=rotulo_temp,
        rotulo_orfaos_biblioteca=rotulo_bib,
        resumo_geral=resumo_geral,
        tem_sobras_temp=tem_temp,
        tem_orfaos_biblioteca=tem_bib,
        tem_algo_para_limpar=tem_temp or tem_bib,
    )


def formatar_resultado_otimizacao(resultado: LibraryOptimizationResultDTO) -> str:
    """Formata o retorno da otimizacao de arquivos sem jargoes de filesystem."""
    if resultado.hardlinks_criados > 0:
        economizado = formatar_tamanho_bytes(resultado.bytes_economizados)
        return (
            f"Otimizacao concluida: {resultado.hardlinks_criados} arquivo(s) compartilhado(s) "
            f"com a Biblioteca ({economizado} economizados em disco)."
        )
    return (
        f"Biblioteca verificada ({resultado.arquivos_verificados} arquivo(s)): "
        "nenhum espaco duplicado encontrado."
    )


def formatar_resultado_limpeza_sobras(resultado: OrphanCleanupResultDTO) -> str:
    """Formata o resultado final da limpeza seletiva de sobras para feedback inline."""
    if resultado.mensagem:
        return resultado.mensagem
    total_arqs = resultado.arquivos_temp_removidos + resultado.arquivos_biblioteca_removidos
    total_bytes = formatar_tamanho_bytes(
        resultado.bytes_temp_liberados + resultado.bytes_biblioteca_liberados
    )
    if total_arqs == 0 and not resultado.bloqueados:
        return "Nenhum arquivo precisou ser removido."
    texto = f"Limpeza concluida: {total_arqs} arquivo(s) removido(s) ({total_bytes} liberados)."
    if resultado.bloqueados:
        texto += f" {len(resultado.bloqueados)} arquivo(s) em uso foram ignorados."
    return texto
