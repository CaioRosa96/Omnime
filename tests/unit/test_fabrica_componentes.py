"""Testes unitarios da fabrica de componentes visuais e utilitarios de UI."""
from __future__ import annotations

import threading
import time
from unittest.mock import MagicMock
import customtkinter as ctk
import pytest

from omnime.ui.ctk.fabrica_componentes import (
    SincronizadorUIThread,
    criar_botao,
    criar_campo_caminho,
    criar_campo_texto,
    criar_combobox,
    criar_dropdown,
    criar_frame_card,
    criar_label_secao,
    criar_switch,
)
from omnime.ui.ctk.tema import CORES, definir_tema


@pytest.fixture(scope="module")
def app_root(shared_tk_root):
    """Fornece uma instancia CTk para ser reutilizada na suite de testes visuais."""
    if shared_tk_root is None:
        pytest.skip("Ambiente sem servidor grafico disponivel para CustomTkinter")
    yield shared_tk_root
    for child in list(shared_tk_root.winfo_children()):
        try:
            child.destroy()
        except Exception:
            pass


def test_criar_frame_card_com_padroes_e_customizacao(app_root) -> None:
    definir_tema("escuro")
    card_padrao = criar_frame_card(app_root)
    assert card_padrao.cget("fg_color") == str(CORES["bg_card"])
    assert card_padrao.cget("border_color") == str(CORES["borda_card"])
    assert card_padrao.cget("border_width") == int(CORES["borda_largura"])
    assert card_padrao.cget("corner_radius") == int(CORES["raio_card"])
    card_padrao.destroy()

    card_custom = criar_frame_card(
        app_root,
        cor_borda="#ff0000",
        fg_color="#00ff00",
        raio=12,
        largura_borda=3,
    )
    assert card_custom.cget("fg_color") == "#00ff00"
    assert card_custom.cget("border_color") == "#ff0000"
    assert card_custom.cget("border_width") == 3
    assert card_custom.cget("corner_radius") == 12
    card_custom.destroy()


def test_criar_label_secao(app_root) -> None:
    label = criar_label_secao(app_root, "Secao de Teste", tamanho=15, peso="bold", anchor="w")
    assert label.cget("text") == "Secao de Teste"
    assert label.cget("anchor") == "w"
    assert label.cget("text_color") == str(CORES["texto_principal"])
    label.destroy()


def test_criar_dropdown_valores_e_comando(app_root) -> None:
    executado: list[str] = []

    def _ao_selecionar(valor: str) -> None:
        executado.append(valor)

    var = ctk.StringVar(value="Opcao B")
    dropdown = criar_dropdown(
        app_root,
        valores=["Opcao A", "Opcao B", "Opcao C"],
        variavel=var,
        comando=_ao_selecionar,
        valor_padrao="Opcao B",
    )
    assert dropdown.get() == "Opcao B"
    dropdown.set("Opcao C")
    assert dropdown.get() == "Opcao C"
    dropdown.destroy()


def test_criar_combobox_valores_e_comando(app_root) -> None:
    executado: list[str] = []

    def _ao_selecionar(valor: str) -> None:
        executado.append(valor)

    var = ctk.StringVar(value="Item 1")
    combo = criar_combobox(
        app_root,
        valores=["Item 1", "Item 2", "Item 3"],
        variavel=var,
        comando=_ao_selecionar,
        valor_padrao="Item 1",
    )
    assert combo.get() == "Item 1"
    combo.set("Item 3")
    assert combo.get() == "Item 3"
    combo.destroy()


def test_criar_switch_interacoes(app_root) -> None:
    acionado = False

    def _ao_alternar() -> None:
        nonlocal acionado
        acionado = True

    var = ctk.BooleanVar(value=False)
    switch = criar_switch(app_root, "Ativar recurso", variavel=var, comando=_ao_alternar)
    assert switch.get() == 0

    switch.select()
    assert switch.get() == 1
    assert var.get() is True

    switch.deselect()
    assert switch.get() == 0
    assert var.get() is False
    switch.destroy()


@pytest.mark.parametrize(
    ("estilo", "cor_fg_esperada", "cor_hover_esperada", "cor_txt_esperada"),
    [
        ("primario", "destaque_azul", "destaque_azul_hover", "btn_destaque_txt"),
        ("primary", "destaque_azul", "destaque_azul_hover", "btn_destaque_txt"),
        ("secundario", "bg_card", "bg_card_hover", "texto_principal"),
        ("secondary", "bg_card", "bg_card_hover", "texto_principal"),
        ("perigo", "destaque_vermelho", "destaque_vermelho_hover", "btn_destaque_txt"),
        ("danger", "destaque_vermelho", "destaque_vermelho_hover", "btn_destaque_txt"),
        ("sucesso", "destaque_verde", "destaque_verde_hover", "btn_destaque_txt"),
        ("success", "destaque_verde", "destaque_verde_hover", "btn_destaque_txt"),
    ],
)
def test_criar_botao_estilos_semanticos(
    app_root, estilo: str, cor_fg_esperada: str, cor_hover_esperada: str, cor_txt_esperada: str
) -> None:
    cliques = 0

    def _clique() -> None:
        nonlocal cliques
        cliques += 1

    btn = criar_botao(app_root, f"Botao {estilo}", comando=_clique, estilo=estilo)
    assert btn.cget("fg_color") == str(CORES[cor_fg_esperada])
    assert btn.cget("hover_color") == str(CORES[cor_hover_esperada])
    assert btn.cget("text_color") == str(CORES[cor_txt_esperada])

    btn.invoke()
    assert cliques == 1
    btn.destroy()


def test_criar_campo_texto_e_senha(app_root) -> None:
    entry_normal = criar_campo_texto(app_root, "Nome de Usuario:", valor_inicial="OmnimeUser")
    assert entry_normal.get() == "OmnimeUser"
    assert entry_normal.cget("show") == ""
    entry_normal.destroy()

    entry_senha = criar_campo_texto(app_root, "Senha:", valor_inicial="secret", oculto=True)
    assert entry_senha.get() == "secret"
    assert entry_senha.cget("show") == "*"
    entry_senha.destroy()


def test_criar_campo_caminho_e_procurar(app_root, monkeypatch) -> None:
    monkeypatch.setattr(
        "tkinter.filedialog.askopenfilename",
        lambda **kwargs: "C:/Arquivos/teste.exe",
    )
    entry_caminho = criar_campo_caminho(
        app_root, "Executavel:", valor_inicial="C:/Antigo/app.exe", pasta=False
    )
    assert entry_caminho.get() == "C:/Antigo/app.exe"
    entry_caminho.destroy()


def test_sincronizador_ui_thread_agendar_na_ui_com_e_sem_after() -> None:
    # 1. Sem after (invocacao sincrona imediata)
    resultado: list[int] = []
    SincronizadorUIThread.agendar_na_ui(None, lambda: resultado.append(1))
    assert resultado == [1]

    # 2. Com objeto simulando after
    fake_widget = MagicMock()
    fake_widget.after = MagicMock(side_effect=lambda delay, fn: fn())
    SincronizadorUIThread.agendar_na_ui(fake_widget, lambda val: resultado.append(val), 42)
    fake_widget.after.assert_called_once()
    assert resultado == [1, 42]


def test_sincronizador_ui_thread_execucao_assincrona_sucesso(app_root) -> None:
    sinc = SincronizadorUIThread(app_root)
    evento = threading.Event()
    resultado_recebido: list[str] = []

    def _tarefa_worker(prefixo: str) -> str:
        time.sleep(0.05)
        return f"{prefixo}-processado"

    def _ao_concluir(res: str) -> None:
        resultado_recebido.append(res)
        evento.set()

    thread = sinc.executar(_tarefa_worker, "item", ao_concluir=_ao_concluir)
    assert thread.is_alive() or thread.daemon
    thread.join(timeout=2.0)

    # Processa eventos do CustomTkinter para disparar o after(0)
    inicio = time.time()
    while not evento.is_set() and time.time() - inicio < 2.0:
        app_root.update()
        time.sleep(0.01)

    assert resultado_recebido == ["item-processado"]


def test_sincronizador_ui_thread_execucao_assincrona_falha(app_root) -> None:
    sinc = SincronizadorUIThread(app_root)
    evento = threading.Event()
    erro_recebido: list[Exception] = []

    def _tarefa_com_falha() -> None:
        raise ValueError("Falha simulada para teste")

    def _ao_falhar(exc: Exception) -> None:
        erro_recebido.append(exc)
        evento.set()

    thread = sinc.executar(_tarefa_com_falha, ao_falhar=_ao_falhar)
    thread.join(timeout=2.0)

    inicio = time.time()
    while not evento.is_set() and time.time() - inicio < 2.0:
        app_root.update()
        time.sleep(0.01)

    assert len(erro_recebido) == 1
    assert isinstance(erro_recebido[0], ValueError)
    assert str(erro_recebido[0]) == "Falha simulada para teste"


def test_sincronizador_ui_thread_envelopar_callback() -> None:
    chamadas: list[tuple[float, str]] = []

    def _progresso(f: float, msg: str) -> None:
        chamadas.append((f, msg))

    fake_widget = MagicMock()
    fake_widget.after = MagicMock(side_effect=lambda delay, fn: fn())

    cb_seguro = SincronizadorUIThread.envelopar_callback(fake_widget, _progresso)
    assert callable(cb_seguro)

    cb_seguro(0.5, "Baixando dependencias...")
    assert chamadas == [(0.5, "Baixando dependencias...")]
    assert SincronizadorUIThread.envelopar_callback(fake_widget, None) is None


def test_sincronizador_widget_destruido_descarta_callback() -> None:
    chamadas: list[int] = []

    # 1. winfo_exists retorna 0/False
    fake_destruido = MagicMock()
    fake_destruido.winfo_exists.return_value = 0
    fake_destruido.after = MagicMock(side_effect=lambda delay, fn: fn())

    SincronizadorUIThread.agendar_na_ui(fake_destruido, lambda: chamadas.append(1))
    assert chamadas == []

    # 2. _tclCommands is None (widget Tkinter destruido)
    fake_tk_morto = MagicMock()
    fake_tk_morto._tclCommands = None
    SincronizadorUIThread.agendar_na_ui(fake_tk_morto, lambda: chamadas.append(2))
    assert chamadas == []

    # 3. Chamada a partir de background thread com widget destruido
    import threading
    def _trabalho_bg():
        SincronizadorUIThread.agendar_na_ui(fake_destruido, lambda: chamadas.append(3))
        # Se after falhar em background thread, nunca executar fallback na background thread
        fake_com_erro = MagicMock()
        fake_com_erro.winfo_exists.return_value = 0
        fake_com_erro.after.side_effect = RuntimeError("application has been destroyed")
        SincronizadorUIThread.agendar_na_ui(fake_com_erro, lambda: chamadas.append(4))

        # Mesmo que winfo_exists retorne True e o erro de after seja generico, nao rodar na worker thread
        fake_vivo_erro_after = MagicMock()
        fake_vivo_erro_after.winfo_exists.return_value = 1
        fake_vivo_erro_after.after.side_effect = RuntimeError("main thread is not in main loop")
        SincronizadorUIThread.agendar_na_ui(fake_vivo_erro_after, lambda: chamadas.append(5))

    t = threading.Thread(target=_trabalho_bg)
    t.start()
    t.join()
    assert 3 not in chamadas
    assert 4 not in chamadas
    assert 5 not in chamadas


