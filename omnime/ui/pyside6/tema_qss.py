"""Geracao de folhas de estilo QSS a partir dos tokens visuais puros do Omnime."""
from __future__ import annotations

from typing import Any

from PySide6.QtWidgets import QWidget

from ...presentation.theme_tokens import obter_paleta_tema, resolver_chave_tema


def aplicar_propriedade(widget: QWidget, nome: str, valor: Any) -> None:
    """Atualiza uma propriedade dinamica Qt e força reaplicacao imediata do estilo QSS."""
    if widget.property(nome) == valor:
        return
    widget.setProperty(nome, valor)
    estilo = widget.style()
    if estilo is not None:
        estilo.unpolish(widget)
        estilo.polish(widget)
    widget.update()


def gerar_qss_tema(nome_tema: str) -> tuple[str, dict[str, str | int]]:
    """Constroi a stylesheet QSS completa e retorna a paleta ativa para o tema informado."""
    chave = resolver_chave_tema(nome_tema)
    c = obter_paleta_tema(chave)
    fonte = str(c["fonte_ui"])
    fonte_mono = f'"{fonte}"' if chave == "ms_dos" else '"Consolas", monospace'
    raio = int(c["raio_card"])
    borda = int(c["borda_largura"])
    bg_jan = str(c["bg_janela"])
    bg_side = str(c["bg_sidebar"])
    bg_card = str(c["bg_card"])
    bg_hov = str(c["bg_card_hover"])
    borda_cor = str(c["borda_card"])
    txt_pri = str(c["texto_principal"])
    txt_sec = str(c["texto_secundario"])
    txt_esc = str(c["texto_escuro"])
    azul = str(c["destaque_azul"])
    azul_hov = str(c["destaque_azul_hover"])
    verde = str(c["destaque_verde"])
    verde_hov = str(c["destaque_verde_hover"])
    verm = str(c["destaque_vermelho"])
    verm_hov = str(c["destaque_vermelho_hover"])
    ambar = str(c["destaque_ambar"])
    btn_txt = str(c["btn_destaque_txt"])
    bg_cons = str(c["bg_console"])
    combo_bg = str(c["combo_bg"])
    prog_bg = str(c["progressbar_bg"])

    qss = f"""
    QMainWindow, QDialog, QMessageBox {{
        background-color: {bg_jan};
        color: {txt_pri};
        font-family: "{fonte}";
    }}
    QWidget#CentralRoot, QWidget#ScrollContent {{
        background-color: {bg_jan};
        color: {txt_pri};
    }}
    QScrollArea {{
        background-color: transparent;
        border: none;
    }}
    QFrame[variant="sidebar"] {{
        background-color: {bg_side};
        border: {borda}px solid {borda_cor};
        border-radius: 0px;
    }}
    QFrame[variant="card"] {{
        background-color: {bg_card};
        border: {borda}px solid {borda_cor};
        border-radius: {raio}px;
    }}
    QFrame[variant="card_hover"] {{
        background-color: {bg_hov};
        border: {borda}px solid {azul};
        border-radius: {raio}px;
    }}
    QFrame[variant="card_sub"] {{
        background-color: {bg_side};
        border: {borda}px solid {borda_cor};
        border-radius: {raio}px;
    }}
    QFrame[variant="console"] {{
        background-color: {bg_jan};
        border: {borda}px solid {borda_cor};
        border-radius: {raio}px;
    }}
    QLabel {{
        color: {txt_pri};
        background-color: transparent;
        font-family: "{fonte}";
        font-size: 12px;
    }}
    QLabel[role="secundario"] {{
        color: {txt_sec};
    }}
    QLabel[role="escuro"] {{
        color: {txt_esc};
    }}
    QLabel[role="erro"] {{
        color: {verm};
    }}
    QLabel[role="capa"] {{
        background-color: {bg_side};
        color: {txt_esc};
        border: {borda}px solid {borda_cor};
        border-radius: {raio}px;
    }}
    QLabel[typo="logo"] {{
        font-size: 20px;
        font-weight: bold;
    }}
    QLabel[typo="titulo_painel"] {{
        font-size: 16px;
        font-weight: bold;
    }}
    QLabel[typo="titulo_modal"] {{
        font-size: 15px;
        font-weight: bold;
    }}
    QLabel[typo="titulo_bloco"] {{
        font-size: 14px;
        font-weight: bold;
    }}
    QLabel[typo="titulo_card"] {{
        font-size: 13px;
        font-weight: bold;
    }}
    QLabel[typo="titulo_episodio"] {{
        font-size: 12px;
        font-weight: bold;
    }}
    QLabel[typo="meta"] {{
        font-size: 12px;
    }}
    QLabel[typo="dica"] {{
        font-size: 11px;
        font-weight: bold;
    }}
    QLabel[typo="mono"] {{
        font-family: {fonte_mono};
        font-size: 12px;
    }}
    QLabel[typo="mono_sm"] {{
        font-family: {fonte_mono};
        font-size: 11px;
    }}
    QLabel[typo="mono_bold"] {{
        font-family: {fonte_mono};
        font-size: 12px;
        font-weight: bold;
    }}
    QPushButton {{
        background-color: {bg_card};
        color: {txt_pri};
        border: {borda}px solid {borda_cor};
        border-radius: {raio}px;
        padding: 4px 10px;
        font-family: "{fonte}";
        font-size: 11px;
    }}
    QPushButton:hover {{
        background-color: {bg_hov};
    }}
    QPushButton:disabled {{
        background-color: {bg_card};
        color: {txt_esc};
        border-color: {borda_cor};
    }}
    QPushButton[variant="primario"] {{
        background-color: {azul};
        color: {btn_txt};
        border-color: {azul};
        font-weight: bold;
    }}
    QPushButton[variant="primario"]:hover {{
        background-color: {azul_hov};
        border-color: {azul_hov};
    }}
    QPushButton[variant="sucesso"] {{
        background-color: {verde};
        color: {btn_txt};
        border-color: {verde};
        font-weight: bold;
    }}
    QPushButton[variant="sucesso"]:hover {{
        background-color: {verde_hov};
        border-color: {verde_hov};
    }}
    QPushButton[variant="perigo"] {{
        background-color: {verm};
        color: {btn_txt};
        border-color: {verm};
        font-weight: bold;
    }}
    QPushButton[variant="perigo"]:hover {{
        background-color: {verm_hov};
        border-color: {verm_hov};
    }}
    QPushButton[variant="ambar"] {{
        background-color: {ambar};
        color: {btn_txt};
        border-color: {ambar};
        font-weight: bold;
    }}
    QPushButton[variant="nav"] {{
        background-color: {bg_card};
        color: {txt_pri};
        border: none;
        text-align: left;
        padding: 7px 12px;
        font-size: 12px;
    }}
    QPushButton[variant="nav"]:hover {{
        background-color: {bg_hov};
    }}
    QPushButton[variant="nav_ativo"] {{
        background-color: {azul};
        color: {btn_txt};
        border: none;
        text-align: left;
        padding: 7px 12px;
        font-size: 12px;
        font-weight: bold;
    }}
    QPushButton[variant="nav_ativo"]:hover {{
        background-color: {azul_hov};
    }}
    QPushButton[variant="dia"] {{
        background-color: {bg_card};
        color: {txt_pri};
        border: {borda}px solid {borda_cor};
        padding: 4px 10px;
        font-weight: bold;
    }}
    QPushButton[variant="dia"]:hover {{
        background-color: {bg_hov};
    }}
    QPushButton[variant="dia_ativo"] {{
        background-color: {azul};
        color: {btn_txt};
        border: {borda}px solid {azul};
        padding: 4px 10px;
        font-weight: bold;
    }}
    QLineEdit {{
        background-color: {combo_bg};
        color: {txt_pri};
        border: {borda}px solid {borda_cor};
        border-radius: {raio}px;
        padding: 4px 8px;
        font-family: "{fonte}";
        font-size: 11px;
    }}
    QComboBox {{
        background-color: {combo_bg};
        color: {txt_pri};
        border: {borda}px solid {borda_cor};
        border-radius: {raio}px;
        padding: 4px 8px;
        font-family: "{fonte}";
    }}
    QComboBox QAbstractItemView {{
        background-color: {bg_side};
        color: {txt_pri};
        selection-background-color: {azul};
        selection-color: {btn_txt};
        border: {borda}px solid {borda_cor};
    }}
    QPlainTextEdit {{
        background-color: {bg_cons};
        color: {txt_pri};
        border: {borda}px solid {borda_cor};
        border-radius: {raio}px;
        font-family: {fonte_mono};
        font-size: 12px;
    }}
    QProgressBar {{
        background-color: {prog_bg};
        border: none;
        border-radius: 0px;
    }}
    QProgressBar::chunk {{
        background-color: {azul};
    }}
    QCheckBox, QRadioButton {{
        color: {txt_pri};
        spacing: 6px;
        font-family: "{fonte}";
        font-size: 11px;
    }}
    QTabWidget::pane {{
        background-color: {bg_side};
        border: {borda}px solid {borda_cor};
        border-radius: {raio}px;
    }}
    QTabBar::tab {{
        background-color: {bg_card};
        color: {txt_pri};
        border: {borda}px solid {borda_cor};
        padding: 6px 14px;
        margin-right: 2px;
    }}
    QTabBar::tab:selected {{
        background-color: {azul};
        color: {btn_txt};
        font-weight: bold;
    }}
    QScrollBar:vertical {{
        background-color: {bg_jan};
        width: 10px;
        margin: 0px;
    }}
    QScrollBar::handle:vertical {{
        background-color: {borda_cor};
        min-height: 24px;
        border-radius: 3px;
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0px;
    }}
    QFrame[variant="card_acompanhado"] {{
        background-color: {bg_card};
        border: {borda}px solid {azul};
        border-radius: {raio}px;
    }}
    QFrame[variant="vazio_card"] {{
        background-color: {bg_card};
        border: {borda}px solid {borda_cor};
        border-radius: {raio}px;
    }}
    QLabel[variant="chip"] {{
        background-color: {bg_side};
        color: {txt_sec};
        border: 1px solid {borda_cor};
        border-radius: 3px;
        padding: 1px 6px;
        font-size: 11px;
    }}
    QLabel[variant="chip_destaque"] {{
        background-color: {bg_hov};
        color: {txt_pri};
        border: 1px solid {azul};
        border-radius: 3px;
        padding: 1px 6px;
        font-size: 11px;
        font-weight: bold;
    }}
    QLabel[variant="chip_sucesso"] {{
        background-color: {c['badge_assistido_bg']};
        color: {c['badge_assistido_txt']};
        border-radius: 3px;
        padding: 1px 6px;
        font-size: 11px;
        font-weight: bold;
    }}
    QLabel[variant="chip_hoje"] {{
        background-color: {c['badge_em_andamento_bg']};
        color: {c['badge_em_andamento_txt']};
        border-radius: 3px;
        padding: 1px 6px;
        font-size: 11px;
        font-weight: bold;
    }}
    QMenu {{
        background-color: {bg_card};
        color: {txt_pri};
        border: {borda}px solid {borda_cor};
        padding: 4px;
    }}
    QMenu::item {{
        padding: 6px 18px;
        border-radius: {raio}px;
    }}
    QMenu::item:selected {{
        background-color: {azul};
        color: {btn_txt};
    }}
    QMenu::item:disabled {{
        color: {txt_esc};
    }}
    QMenu::separator {{
        height: 1px;
        background-color: {borda_cor};
        margin: 4px 6px;
    }}
    """
    return qss, c
