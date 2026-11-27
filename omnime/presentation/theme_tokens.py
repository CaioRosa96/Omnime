"""Tokens visuais, catalogo e mapeamento puro de cores de tema (Zero-GUI e sem I/O)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Optional


@dataclass(frozen=True, slots=True)
class TemaInfo:
    """Metadados descritivos de um tema visual suportado pelo Omnime."""

    chave: str
    nome: str
    descricao: str


TEMAS_SUPORTADOS: tuple[TemaInfo, ...] = (
    TemaInfo("escuro", "Escuro (Ardosia)", "Fundo grafite escuro para uso prolongado"),
    TemaInfo("claro", "Clean (Claro)", "Interface clara de alto brilho diurno"),
    TemaInfo("alto_contraste", "Alto Contraste", "Contraste maximo preto, ciano e amarelo"),
    TemaInfo("ms_dos", "MS-DOS Retro", "Terminal classico fosforo verde monoespacado"),
)


def _badges(
    aguardando: tuple[str, str],
    buscando: tuple[str, str],
    baixando: tuple[str, str],
    traduzindo: tuple[str, str],
    pronto: tuple[str, str],
    em_andamento: tuple[str, str],
    assistido: tuple[str, str],
    erro: tuple[str, str],
) -> dict[str, str]:
    """Expande os pares (fundo, texto) nos tokens oficiais de badges de episodio."""
    return {
        "badge_aguardando_bg": aguardando[0], "badge_aguardando_txt": aguardando[1],
        "badge_buscando_bg": buscando[0], "badge_buscando_txt": buscando[1],
        "badge_baixando_bg": baixando[0], "badge_baixando_txt": baixando[1],
        "badge_traduzindo_bg": traduzindo[0], "badge_traduzindo_txt": traduzindo[1],
        "badge_pronto_bg": pronto[0], "badge_pronto_txt": pronto[1],
        "badge_em_andamento_bg": em_andamento[0], "badge_em_andamento_txt": em_andamento[1],
        "badge_assistido_bg": assistido[0], "badge_assistido_txt": assistido[1],
        "badge_erro_bg": erro[0], "badge_erro_txt": erro[1],
    }


TEMAS: dict[str, dict[str, str | int]] = {
    "escuro": {
        "nome": "Escuro (Ardosia)", "ctk_mode": "Dark",
        "bg_janela": "#111218", "bg_sidebar": "#1a1b26", "bg_card": "#242636",
        "bg_card_hover": "#2e3146", "borda_card": "#383a52", "borda_largura": 1,
        "raio_card": 2, "fonte_ui": "Segoe UI",
        "destaque_azul": "#2d6cdf", "destaque_azul_hover": "#2458b8",
        "destaque_verde": "#287d4e", "destaque_verde_hover": "#1f633d",
        "destaque_vermelho": "#c93b3b", "destaque_vermelho_hover": "#a62e2e",
        "destaque_ambar": "#d97706", "destaque_roxo": "#8b5cf6",
        "btn_destaque_txt": "#ffffff", "texto_principal": "#f8fafc",
        "texto_secundario": "#94a3b8", "texto_escuro": "#64748b",
        "bg_console": "#0c0d12", "combo_bg": "#161722",
        "combo_btn": "#2a2c3d", "progressbar_bg": "#161722",
        **_badges(
            ("#1e293b", "#94a3b8"), ("#312e81", "#a5b4fc"),
            ("#1e3a8a", "#93c5fd"), ("#4c1d95", "#c4b5fd"),
            ("#064e3b", "#34d399"), ("#78350f", "#fbbf24"),
            ("#14532d", "#86efac"), ("#7f1d1d", "#fca5a5"),
        ),
    },
    "claro": {
        "nome": "Claro (Clean)", "ctk_mode": "Light",
        "bg_janela": "#f1f5f9", "bg_sidebar": "#ffffff", "bg_card": "#f8fafc",
        "bg_card_hover": "#e2e8f0", "borda_card": "#cbd5e1", "borda_largura": 1,
        "raio_card": 2, "fonte_ui": "Segoe UI",
        "destaque_azul": "#1f5cc7", "destaque_azul_hover": "#174699",
        "destaque_verde": "#1f6f43", "destaque_verde_hover": "#175432",
        "destaque_vermelho": "#b82e2e", "destaque_vermelho_hover": "#942222",
        "destaque_ambar": "#d97706", "destaque_roxo": "#7c3aed",
        "btn_destaque_txt": "#ffffff", "texto_principal": "#0f172a",
        "texto_secundario": "#475569", "texto_escuro": "#64748b",
        "bg_console": "#f8fafc", "combo_bg": "#ffffff",
        "combo_btn": "#e2e8f0", "progressbar_bg": "#cbd5e1",
        **_badges(
            ("#e2e8f0", "#475569"), ("#e0e7ff", "#3730a3"),
            ("#dbeafe", "#1e40af"), ("#ede9fe", "#5b21b6"),
            ("#d1fae5", "#065f46"), ("#fef3c7", "#92400e"),
            ("#dcfce7", "#166534"), ("#fee2e2", "#991b1b"),
        ),
    },
    "alto_contraste": {
        "nome": "Alto Contraste", "ctk_mode": "Dark",
        "bg_janela": "#000000", "bg_sidebar": "#000000", "bg_card": "#080808",
        "bg_card_hover": "#1f1f1f", "borda_card": "#ffffff", "borda_largura": 2,
        "raio_card": 2, "fonte_ui": "Segoe UI",
        "destaque_azul": "#00e5ff", "destaque_azul_hover": "#00b4d8",
        "destaque_verde": "#00ff66", "destaque_verde_hover": "#00cc55",
        "destaque_vermelho": "#ff4d4d", "destaque_vermelho_hover": "#cc0000",
        "destaque_ambar": "#ffff00", "destaque_roxo": "#ff00ff",
        "btn_destaque_txt": "#000000", "texto_principal": "#ffffff",
        "texto_secundario": "#ffff00", "texto_escuro": "#ffffff",
        "bg_console": "#000000", "combo_bg": "#080808",
        "combo_btn": "#1f1f1f", "progressbar_bg": "#1f1f1f",
        **_badges(
            ("#1f1f1f", "#ffffff"), ("#00e5ff", "#000000"),
            ("#00b4d8", "#000000"), ("#ff66ff", "#000000"),
            ("#00ff66", "#000000"), ("#ffff00", "#000000"),
            ("#ffffff", "#000000"), ("#ff6666", "#000000"),
        ),
    },
    "ms_dos": {
        "nome": "MS-DOS Retro", "ctk_mode": "Dark",
        "bg_janela": "#000000", "bg_sidebar": "#020a02", "bg_card": "#041204",
        "bg_card_hover": "#0a2a0a", "borda_card": "#1c7a1c", "borda_largura": 2,
        "raio_card": 0, "fonte_ui": "Consolas",
        "destaque_azul": "#26c426", "destaque_azul_hover": "#1c9a1c",
        "destaque_verde": "#33ff33", "destaque_verde_hover": "#26c426",
        "destaque_vermelho": "#ff5555", "destaque_vermelho_hover": "#cc0000",
        "destaque_ambar": "#22b822", "destaque_roxo": "#26c426",
        "btn_destaque_txt": "#000000", "texto_principal": "#33ff33",
        "texto_secundario": "#22b822", "texto_escuro": "#168a16",
        "bg_console": "#000300", "combo_bg": "#010d01",
        "combo_btn": "#0a2a0a", "progressbar_bg": "#0a2a0a",
        **_badges(
            ("#041204", "#26c426"), ("#0a2a0a", "#33ff33"),
            ("#020a02", "#26c426"), ("#26c426", "#000000"),
            ("#33ff33", "#000000"), ("#0a2a0a", "#33ff33"),
            ("#26c426", "#000000"), ("#ff6666", "#000000"),
        ),
    },
}

CHAVES_TEMAS_VALIDOS: frozenset[str] = frozenset(TEMAS.keys())

_STATUS_BADGE_MAP: dict[str, tuple[str, str]] = {
    "AGUARDANDO": ("badge_aguardando_bg", "badge_aguardando_txt"),
    "AGUARDANDO_EXIBICAO": ("badge_aguardando_bg", "badge_aguardando_txt"),
    "BUSCANDO": ("badge_buscando_bg", "badge_buscando_txt"),
    "NA_JANELA_DE_BUSCA": ("badge_buscando_bg", "badge_buscando_txt"),
    "BAIXANDO": ("badge_baixando_bg", "badge_baixando_txt"),
    "TRADUZINDO": ("badge_traduzindo_bg", "badge_traduzindo_txt"),
    "TRADUZINDO_LEGENDA": ("badge_traduzindo_bg", "badge_traduzindo_txt"),
    "PRONTO": ("badge_pronto_bg", "badge_pronto_txt"),
    "PRONTO_PARA_ASSISTIR": ("badge_pronto_bg", "badge_pronto_txt"),
    "EM_ANDAMENTO": ("badge_em_andamento_bg", "badge_em_andamento_txt"),
    "ASSISTIDO": ("badge_assistido_bg", "badge_assistido_txt"),
    "ERRO": ("badge_erro_bg", "badge_erro_txt"),
}


def resolver_chave_tema(nome_tema: Optional[str]) -> str:
    """Resolve uma chave de tema valida aplicando fallback deterministico para 'escuro'."""
    if nome_tema and nome_tema in TEMAS:
        return nome_tema
    return "escuro"


def obter_paleta_tema(nome_tema: Optional[str]) -> dict[str, str | int]:
    """Retorna uma copia da paleta correspondente ao tema informado."""
    return dict(TEMAS[resolver_chave_tema(nome_tema)])


def obter_cores_badge(
    status: str, cores: Optional[Mapping[str, str | int]] = None
) -> tuple[str, str]:
    """Retorna o par (cor_fundo, cor_texto) correspondente ao status do episodio."""
    paleta = cores if cores is not None else TEMAS["escuro"]
    chave_bg, chave_txt = _STATUS_BADGE_MAP.get(
        status.upper(),
        ("badge_aguardando_bg", "badge_aguardando_txt"),
    )
    return str(paleta[chave_bg]), str(paleta[chave_txt])
