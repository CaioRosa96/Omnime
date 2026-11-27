"""Presenter puro (Zero-GUI) de cards de episodio na Watchlist."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Optional

from ..domain.formatadores import LIMIAR_ASSISTIDO_RATIO
from .contracts import EpisodeViewDTO
from .theme_tokens import TEMAS, obter_cores_badge

ESTADOS_UI_EM_ANDAMENTO = frozenset({"PRONTO", "PRONTO_PARA_ASSISTIR", "EM_ANDAMENTO"})
ESTADOS_UI_PIPELINE_ATIVO = frozenset({"BUSCANDO", "NA_JANELA_DE_BUSCA", "BAIXANDO", "TRADUZINDO", "TRADUZINDO_LEGENDA"})
ESTADOS_UI_PROCESSAMENTO = frozenset({"BAIXANDO", "TRADUZINDO", "TRADUZINDO_LEGENDA"})
ESTADOS_UI_AGUARDANDO = frozenset({"AGUARDANDO", "AGUARDANDO_EXIBICAO"})
ESTADOS_UI_ASSISTIDO = frozenset({"ASSISTIDO"})
ESTADOS_UI_REPRODUCAO = frozenset({"PRONTO", "PRONTO_PARA_ASSISTIR", "EM_ANDAMENTO", "ASSISTIDO"})


@dataclass(frozen=True, slots=True)
class EpisodeCardVM:
    """ViewModel imutavel com todos os dados prontos para renderizacao de CardEpisodio."""

    episode_id: str
    titulo_formatado: str
    airing_label: str
    status_texto: str
    badge_bg: str
    badge_txt: str
    progresso_valor: float
    progresso_texto: str
    progresso_cor: str
    erro_texto: Optional[str]
    controles_habilitados: bool
    primario_texto: str
    primario_habilitado: bool
    primario_estilo: str
    primario_acao: str
    mostrar_recomecar: bool
    recomecar_texto: str
    recomecar_acao: str
    watched_texto: str
    mostrar_retraduzir: bool
    dev_meta_texto: Optional[str]
    mostrar_reset_erro: bool
    reset_erro_habilitado: bool
    mostrar_badge_pt: bool
    badge_pt_texto: str
    badge_pt_bg: str
    badge_pt_txt: str
    mostrar_btn_pt: bool
    btn_pt_texto: str
    btn_pt_habilitado: bool
    btn_pt_estilo: str
    btn_pt_acao: str


def formatar_tempo_ms(ms: int) -> str:
    """Converte milissegundos em representacao MM:SS para exibicao na UI."""
    minutos, segundos = divmod(max(0, int(ms) // 1000), 60)
    return f"{minutos:02d}:{segundos:02d}"


def formatar_numero_episodio(numero: float) -> str:
    """Formata o numero do episodio suportando inteiros e recaps (.5)."""
    return f"Ep. {int(numero):02d}" if float(numero).is_integer() else f"Ep. {numero:g}"


def obter_rotulo_botao_reproducao(dto: EpisodeViewDTO) -> str:
    """Define o rotulo do botao primario de reproducao conforme progresso salvo."""
    if dto.is_watched or str(dto.status).upper() == "ASSISTIDO":
        return "Reassistir"
    if dto.playback_position_ms > 0 and dto.playback_ratio < LIMIAR_ASSISTIDO_RATIO:
        return f"Continuar ({formatar_tempo_ms(dto.playback_position_ms)})"
    return "Assistir"


def formatar_mensagem_erro_ui(mensagem: Optional[str], limite: int = 220) -> Optional[str]:
    """Resume mensagens multi-linha ou tracebacks longos para exibicao segura no card."""
    bruto = str(mensagem or "").strip()
    if not bruto:
        return None
    linhas = [
        linha.strip()
        for linha in bruto.splitlines()
        if linha.strip() and not set(linha.strip()).issubset({"^", "~", "-"})
    ]
    if len(linhas) > 1 or "Traceback (most recent call last):" in bruto:
        texto = linhas[-1] if linhas else bruto
    else:
        texto = " ".join(bruto.split())
    if len(texto) > limite:
        return texto[: max(1, limite - 3)].rstrip() + "..."
    return texto


def formatar_metadados_dev_episodio(dto: EpisodeViewDTO) -> str:
    """Formata metadados tecnicos do episodio para exibicao exclusiva no Modo Desenvolvedor."""
    utc_str = dto.airing_at_utc.strip() if dto.airing_at_utc else "--"
    hash_curto = dto.torrent_hash.strip()[:8] if dto.torrent_hash else "--"
    return f"ID: {dto.episode_id} | Retries: {dto.retry_count} | UTC: {utc_str} | Hash: {hash_curto}"


def _calcular_progresso_visual(
    dto: EpisodeViewDTO, status_up: str, paleta: Mapping[str, str | int]
) -> tuple[float, str, str]:
    cor_azul = str(paleta["destaque_azul"])
    cor_verde = str(paleta["destaque_verde"])
    if status_up == "BAIXANDO":
        pct = int(round(dto.download_progress * 100))
        rotulo = f"Baixando pacote (Batch) {pct}%" if dto.em_batch else f"Baixando {pct}%"
        return min(1.0, max(0.0, dto.download_progress)), rotulo, cor_azul
    if status_up in ESTADOS_UI_PROCESSAMENTO:
        return 0.0, status_up.replace("_", " ").title(), cor_azul
    if status_up in ESTADOS_UI_REPRODUCAO or dto.duration_ms > 0 or dto.playback_position_ms > 0:
        if dto.duration_ms > 0 and (dto.playback_position_ms > 0 or dto.is_watched):
            pct = int(round(dto.playback_ratio * 100))
            pos_str = formatar_tempo_ms(dto.playback_position_ms)
            dur_str = formatar_tempo_ms(dto.duration_ms)
            val = 1.0 if dto.is_watched and dto.playback_ratio >= LIMIAR_ASSISTIDO_RATIO else dto.playback_ratio
            return val, f"Parou em {pos_str} / {dur_str} ({pct}%)", cor_verde
        if dto.playback_position_ms > 0 and not dto.is_watched:
            return 0.0, f"Parou em {formatar_tempo_ms(dto.playback_position_ms)}", cor_verde
        if dto.is_watched:
            return 1.0, "Concluido", cor_verde
        return 0.0, "Pronto para reproducao", cor_verde
    return 0.0, status_up.replace("_", " ").title(), cor_azul


def _calcular_estado_pt(
    dto: EpisodeViewDTO,
    paleta: Mapping[str, str | int],
    estado_busca_pt: str,
    texto_vermelho_pt: str,
) -> tuple[bool, str, str, str, bool, str, bool, str, str]:
    txt_btn_cor = str(paleta["btn_destaque_txt"])
    fonte = str(dto.fonte_legenda or "").upper()
    if fonte == "TDL":
        badge = (True, "[TDL PT]", str(paleta["destaque_roxo"]), txt_btn_cor)
    elif fonte == "ORIGINAL_PT":
        badge = (True, "[Original PT]", str(paleta["destaque_verde"]), txt_btn_cor)
    else:
        badge = (False, "", "", txt_btn_cor)

    pode_exibir = bool(dto.pode_buscar_pt or dto.em_substituicao or estado_busca_pt != "NEUTRO")
    if not pode_exibir:
        return (*badge, False, "", False, "primario", "nenhuma")
    if dto.em_substituicao:
        return (*badge, True, "Baixando PT (Cancelar)", True, "ambar", "cancelar_substituicao")
    if estado_busca_pt == "BUSCANDO":
        return (*badge, True, "Buscando PT...", False, "ambar", "nenhuma")
    if estado_busca_pt == "VERMELHO":
        return (*badge, True, texto_vermelho_pt, True, "danger", "restaurar_neutro")
    return (*badge, True, "Buscar PT", True, "primario", "buscar_pt")


def apresentar_card_episodio(
    dto: EpisodeViewDTO,
    paleta: Optional[Mapping[str, str | int]] = None,
    modo_dev: bool = False,
    estado_busca_pt: str = "NEUTRO",
    texto_vermelho_pt: str = "Nao Encontrado",
) -> EpisodeCardVM:
    """Projeta EpisodeViewDTO e tema ativo em EpisodeCardVM deterministico."""
    cores = paleta if paleta is not None else TEMAS["escuro"]
    status_up = str(dto.status).upper()
    badge_bg, badge_txt = obter_cores_badge(status_up, cores)
    prog_val, prog_txt, prog_cor = _calcular_progresso_visual(dto, status_up, cores)

    em_pipeline = status_up in ESTADOS_UI_PROCESSAMENTO
    tem_video_ou_pronto = not em_pipeline and (
        bool(dto.processed_file_path) or status_up in ESTADOS_UI_EM_ANDAMENTO
    )

    if dto.em_substituicao:
        controles_hab = False
        prim_txt, prim_hab, prim_est, prim_acao = "Substituindo versao...", False, "desabilitado", "nenhuma"
        mostrar_rec, rec_txt, rec_acao = False, "", "nenhuma"
        mostrar_retrad = False
    else:
        controles_hab = True
        if em_pipeline:
            prim_txt, prim_hab, prim_est, prim_acao = "Em Processamento...", False, "desabilitado", "nenhuma"
        elif tem_video_ou_pronto:
            prim_txt, prim_hab, prim_est, prim_acao = obter_rotulo_botao_reproducao(dto), True, "primario", "play"
        elif dto.is_watched or status_up == "ASSISTIDO":
            prim_txt, prim_hab, prim_est, prim_acao = "Video Excluido", False, "desabilitado", "nenhuma"
        elif status_up in ESTADOS_UI_AGUARDANDO:
            if modo_dev:
                prim_txt, prim_hab, prim_est, prim_acao = "Forçar Busca (Dev)", True, "ambar", "busca_forcada"
            else:
                prim_txt, prim_hab, prim_est, prim_acao = "Aguardando Exibição", False, "desabilitado", "nenhuma"
        else:
            prim_txt, prim_hab, prim_est, prim_acao = "Buscar Agora", True, "sucesso", "buscar_agora"

        precisa_recomecar = dto.playback_position_ms > 0 and not dto.is_watched and tem_video_ou_pronto
        precisa_concluir = dto.is_watched and bool(dto.processed_file_path)
        mostrar_rec, rec_txt, rec_acao = (
            (True, "Recomecar do 00:00", "recomecar")
            if precisa_recomecar
            else ((True, "Confirmar Conclusao", "concluir") if precisa_concluir else (False, "", "nenhuma"))
        )
        esta_assistido = bool(dto.is_watched or status_up in ESTADOS_UI_ASSISTIDO)
        mostrar_retrad = not em_pipeline and (
            tem_video_ou_pronto or (bool(dto.raw_file_path) and not esta_assistido)
        )

    esta_assistido_final = bool(dto.is_watched or status_up in ESTADOS_UI_ASSISTIDO)
    erro_limpo = None if esta_assistido_final else formatar_mensagem_erro_ui(dto.error_message)
    watched_txt = (
        "Desmarcar"
        if dto.is_watched
        else ("Confirmar Conclusao" if tem_video_ou_pronto else "Marcar Assistido")
    )
    tem_erro = status_up in ("ERRO", "ATRASADO_OU_ERRO") or dto.retry_count > 0 or bool(dto.error_message)
    dev_meta = formatar_metadados_dev_episodio(dto) if modo_dev else None
    pt_info = _calcular_estado_pt(dto, cores, estado_busca_pt, texto_vermelho_pt)

    return EpisodeCardVM(
        episode_id=dto.episode_id,
        titulo_formatado=f"{formatar_numero_episodio(dto.episode_number)} - {dto.title}",
        airing_label=dto.airing_at_local_str,
        status_texto=status_up,
        badge_bg=badge_bg,
        badge_txt=badge_txt,
        progresso_valor=prog_val,
        progresso_texto=prog_txt,
        progresso_cor=prog_cor,
        erro_texto=f"Erro: {erro_limpo}" if erro_limpo else None,
        controles_habilitados=controles_hab,
        primario_texto=prim_txt,
        primario_habilitado=prim_hab,
        primario_estilo=prim_est,
        primario_acao=prim_acao,
        mostrar_recomecar=mostrar_rec,
        recomecar_texto=rec_txt,
        recomecar_acao=rec_acao,
        watched_texto=watched_txt,
        mostrar_retraduzir=mostrar_retrad,
        dev_meta_texto=dev_meta,
        mostrar_reset_erro=bool(modo_dev and tem_erro),
        reset_erro_habilitado=not dto.em_substituicao,
        mostrar_badge_pt=pt_info[0],
        badge_pt_texto=pt_info[1],
        badge_pt_bg=pt_info[2],
        badge_pt_txt=pt_info[3],
        mostrar_btn_pt=pt_info[4],
        btn_pt_texto=pt_info[5],
        btn_pt_habilitado=pt_info[6],
        btn_pt_estilo=pt_info[7],
        btn_pt_acao=pt_info[8],
    )
