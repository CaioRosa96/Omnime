# Plano 2 — Remoção Completa do CustomTkinter (CTk / Tkinter)

## Objetivo e Pré-Requisitos

Eliminar 100% da compatibilidade com **CustomTkinter** e **Tkinter** do repositório **Omnime**, consolidando **PySide6 (Qt 6)** como interface gráfica exclusiva, removendo código duplicado, dependências de build/venv e fixtures Tcl/Tk instáveis nos testes.

**Pré-condição obrigatória:** o **Plano 1 (v1.2.0 — Hierarquia Visual e Polimento UX em PySide6)** já deve estar implementado, verificado e com toda a suíte verde antes da execução deste plano, garantindo que os dois trabalhos nunca interfiram entre si.

```mermaid
flowchart TD
    S0["Pre-condicao: v1.2.0 (Plano 1) concluida e verificada"] --> S1["1. Excluir omnime/ui/ctk/ e omnime/interface.py"]
    S1 --> S2["2. Limpar shims e residuos CTk em presentation/, factory.py e carregador_capas.py"]
    S2 --> S3["3. Atualizar Omnime.py, prototipo_interface_omnime.py, packaging/build.py, requirements.txt e pyproject.toml"]
    S3 --> S4["4. Migrar 15 testes para PySide6/Zero-GUI e endurecer AST contra tkinter/customtkinter"]
    S4 --> S5["5. Atualizar AGENTS.md e CONTEXTO.md"]
    S5 --> S6["Validacao Final: pytest, ruff, mypy, --check e grep zero-CTk"]
```

---

## User Review Required

> [!WARNING]
> **Mudança incompatível na CLI e empacotamento:** após a execução deste plano, a opção `--ui ctk` deixa de existir em [Omnime.py](file:///f:/Omnime/Omnime.py) e [build.py](file:///f:/Omnime/packaging/build.py), e `criar_interface("ctk")` em [factory.py](file:///f:/Omnime/omnime/ui/factory.py) passa a lançar `ValueError`. A dependência `customtkinter` também é removida de [requirements.txt](file:///f:/Omnime/requirements.txt) e [pyproject.toml](file:///f:/Omnime/pyproject.toml).

Antes de iniciar este Plano 2, vale confirmar apenas dois pontos:

> [!IMPORTANT]
> 1. **Versão de lançamento pós-remoção:** definir se o marco de remoção do backend `--ui ctk` será etiquetado como **`2.0.0`** (recomendado pela remoção da flag/backend) ou **`1.3.0`** em [versao.py](file:///f:/Omnime/omnime/versao.py).
> 2. **Cobertura sem perdas:** nenhum cenário de negócio validado hoje via widgets CTk será descartado; todos os 15 arquivos de teste afetados serão convertidos para os equivalentes **PySide6 (`*Qt`)** ou **Zero-GUI** já respeitando as APIs e rótulos da **v1.2.0** (menu `Mais ▾`, temporadas `Jan–Mar`..`Out–Dez`, `CardEpisodioQt` sem repetição e `ModalConfiguracoesQt`).

---

## Proposed Changes

### Componente 1 — Exclusão do Pacote Legado e Shims

Remover integralmente a árvore CTk e ajustar a fábrica de interface para Qt exclusivo.

#### [DELETE] omnime/ui/ctk/
- Excluir todos os 29 módulos legados: `__init__.py`, `acoes_dev_episodio.py`, `app.py`, `base_modal.py`, `bloco_anime_watchlist.py`, `campos_formulario.py`, `card_anime.py`, `card_episodio.py`, `container_modo_watchlist.py`, `fabrica_componentes.py`, `footer.py`, `gerenciador_modais.py`, `gestor_substituicao_pt.py`, `grade_semanal.py`, `header.py`, `modal_aviso_migracao.py`, `modal_busca_global.py`, `modal_config.py`, `modal_config_armazenamento.py`, `modal_config_sidecar.py`, `modal_config_sobre.py`, `modal_confirmacao_conclusao.py`, `modal_ferramentas_dev.py`, `modal_perfil_anime.py`, `modal_selecao_download.py`, `modal_temas.py`, `sidebar.py`, `sincronizador_thread.py`, `tema.py`, `watchlist.py`, `widgets_leves.py`.

#### [DELETE] interface.py
- Excluir [interface.py](file:///f:/Omnime/omnime/interface.py) (shim exclusivo da antiga `InterfaceGrafica` CTk).

#### [MODIFY] factory.py
- Em [factory.py](file:///f:/Omnime/omnime/ui/factory.py): alterar `BACKENDS_UI_SUPORTADOS = ("pyside6",)` e remover o import condicional de `.ctk.app`, mantendo `criar_interface` exclusivo para `InterfaceGraficaQt` (e `ValueError` para outros valores).

#### [MODIFY] __init__.py
- Em [__init__.py](file:///f:/Omnime/omnime/ui/__init__.py): remover `_EXPORTS_CTK` e o fallback de import dinâmico `.ctk`, preservando apenas os exports compartilhados (`CarregadorCapas`, formatadores e fábrica `criar_interface`).

---

### Componente 2 — Limpeza dos Resíduos de Compatibilidade Deixados pela v1.2.0

Remover chaves, caches e propriedades que existiam exclusivamente para manter o CTk funcionando durante o Plano 1.

#### [MODIFY] theme_tokens.py
- Em [theme_tokens.py](file:///f:/Omnime/omnime/presentation/theme_tokens.py): remover a chave `"ctk_mode"` de todos os 4 temas (`escuro`, `claro`, `alto_contraste`, `ms_dos`).

#### [MODIFY] anime_card_presenter.py e profile_options.py
- Em [anime_card_presenter.py](file:///f:/Omnime/omnime/presentation/anime_card_presenter.py): avaliar remoção de `meta_texto` legado caso não haja mais consumidores em `presentation/` ou testes.
- Em [profile_options.py](file:///f:/Omnime/omnime/presentation/profile_options.py): simplificar helpers obsoletos exclusivos do antigo cabeçalho CTk mantendo `ESTACOES_TRIMESTRE_PT`, `rotulo_estacao_pt`, `parsear_temporada_selecionada` e `obter_temporada_atual`.

#### [MODIFY] carregador_capas.py, carregador_capas_qt.py e diagnostic_formatter.py
- Em [carregador_capas.py](file:///f:/Omnime/omnime/ui/carregador_capas.py): manter a classe como decodificador Pillow assíncrono usado pelo Qt, removendo `_cache_ctk`, `obter_ctk_cache`, `armazenar_ctk_cache` e a chave `"ctk_entradas"`.
- Em [carregador_capas_qt.py](file:///f:/Omnime/omnime/ui/pyside6/carregador_capas_qt.py): remover `stats["ctk_entradas"]`, mantendo apenas `qt_entradas` e `pil_entradas`.
- Em [diagnostic_formatter.py](file:///f:/Omnime/omnime/presentation/diagnostic_formatter.py): trocar `"CTk {stats_cache.get('ctk_entradas', 0)}/{limite}"` por `"Qt {stats_cache.get('qt_entradas', 0)}/{limite}"`.

---

### Componente 3 — CLI, Protótipo, Build e Dependências

Simplificar entrada do sistema, script de empacotamento e metadados de pacote para Qt único.

#### [MODIFY] Omnime.py
- Em [Omnime.py](file:///f:/Omnime/Omnime.py): remover opção `ctk` em `--ui` (ou manter flag compatível aceitando apenas `"pyside6"`), simplificando `criar_interface(tema_inicial=tema_inicial)` e mantendo `--check`, `--tema` e `--mock`.

#### [MODIFY] prototipo_interface_omnime.py
- Em [prototipo_interface_omnime.py](file:///f:/Omnime/prototipo_interface_omnime.py): trocar `criar_interface(backend="ctk")` por `criar_interface()` e atualizar docstring removendo menção ao CustomTkinter.

#### [MODIFY] build.py
- Em [build.py](file:///f:/Omnime/packaging/build.py): remover `BACKENDS_BUILD`, argumento `--ui` e bloco `--collect-data customtkinter`, preservando o build `--onedir` obrigatório (LGPLv3 PySide6), exclusão de `MODULOS_QT_OCIOSOS`, bloqueio contra `--onefile` e proibição absoluta de `--add-binary`.

#### [MODIFY] requirements.txt e pyproject.toml
- Remover `customtkinter>=5.2.0` de [requirements.txt](file:///f:/Omnime/requirements.txt).
- Remover grupo opcional `ctk` e promover `PySide6>=6.7.0` para `dependencies` padrão em [pyproject.toml](file:///f:/Omnime/pyproject.toml).

#### [MODIFY] versao.py
- Atualizar `InfoVersao.NUMERO` em [versao.py](file:///f:/Omnime/omnime/versao.py) para a versão acordada (`"2.0.0"` ou `"1.3.0"`).

---

### Componente 4 — Migração de Testes e Endurecimento das Fitness Functions AST

Garantir que todas as regras de negócio passem a ser verificadas exclusivamente sobre PySide6 ou Zero-GUI e blindar o código contra reintrodução de `tkinter`/`customtkinter`.

#### [DELETE] test_fabrica_componentes.py
- Excluir [test_fabrica_componentes.py](file:///f:/Omnime/tests/unit/test_fabrica_componentes.py), que testava exclusivamente wrappers CTk (`criar_botao`, `criar_switch`, `SincronizadorUIThread`).

#### [MODIFY] conftest.py
- Em [conftest.py](file:///f:/Omnime/tests/conftest.py): remover resolução de `TCL_LIBRARY` / `TK_LIBRARY` e as fixtures `shared_app_gui`, `shared_tk_root` e `resetar_estado_app_gui` (evitando inicialização de janela Tk/Tcl na sessão pytest).

#### [MODIFY] test_arquitetura_hexagonal_dry.py
- Em [test_arquitetura_hexagonal_dry.py](file:///f:/Omnime/tests/unit/test_arquitetura_hexagonal_dry.py): atualizar `test_nenhum_modulo_fora_de_ui_ctk_importa_toolkit_gui` para proibir `tkinter` e `customtkinter` em **todo** o diretório `omnime/` (sem exceções), mantendo `PySide6` estritamente isolado em `omnime/ui/pyside6/`.

#### [MODIFY] Migração dos 15 arquivos de teste híbridos (alinhados à v1.2.0)
1. [test_armazenamento_exclusao_e_pasta.py](file:///f:/Omnime/tests/unit/test_armazenamento_exclusao_e_pasta.py): migrar teste de modal de configurações de `ModalConfiguracoes` para `ModalConfiguracoesQt`.
2. [test_batches_presentation_e_ui.py](file:///f:/Omnime/tests/unit/test_batches_presentation_e_ui.py): migrar `ModalSelecaoDownload`, `ModalPerfilAnime` e `BlocoAnimeWatchlist` para `*Qt`, validando o acionamento de `Vincular Pacote (Batch)` via menu `Mais ▾` introduzido na v1.2.0.
3. [test_bloqueio_episodios_futuros.py](file:///f:/Omnime/tests/unit/test_bloqueio_episodios_futuros.py): migrar `ModalPerfilAnime` e `CardEpisodio` para `*Qt`.
4. [test_bootstrap_events_infra.py](file:///f:/Omnime/tests/unit/test_bootstrap_events_infra.py): migrar verificação de `schedule()` off-main-thread para `InterfaceGraficaQt`.
5. [test_busca_substituicao_pt.py](file:///f:/Omnime/tests/unit/test_busca_substituicao_pt.py): migrar `GestorSubstituicaoPt` para `GestorSubstituicaoPtQt`.
6. [test_conclusao_episodio.py](file:///f:/Omnime/tests/unit/test_conclusao_episodio.py): migrar `CardEpisodio` e `ModalConfirmacaoConclusao` para `*Qt` validando `"Reassistir"`, `"Concluir e Limpar Vídeo"` e `"Marcar como Assistido"`.
7. [test_controlador_app.py](file:///f:/Omnime/tests/unit/test_controlador_app.py): garantir em `--check` que `PySide6`, `tkinter` e `customtkinter` não são importados.
8. [test_dependencias_sidecar.py](file:///f:/Omnime/tests/unit/test_dependencias_sidecar.py): adaptar testes de `packaging/build.py` para build exclusivo PySide6 `--onedir`.
9. [test_detector_tdl_robusto.py](file:///f:/Omnime/tests/unit/test_detector_tdl_robusto.py): migrar teste de exibição no modal para `ModalConfiguracoesQt`.
10. [test_modo_desenvolvedor_e_layout.py](file:///f:/Omnime/tests/unit/test_modo_desenvolvedor_e_layout.py): migrar widgets de `OMNIME_DEV_MODE` (`FooterQt`, `CardAnimeQt`, `BlocoAnimeWatchlistQt`, `CardEpisodioQt`, `ModalConfiguracoesQt`, `ModalFerramentasDevQt`).
11. [test_performance_ui_capas.py](file:///f:/Omnime/tests/unit/test_performance_ui_capas.py): remover testes de `widgets_leves` / `InterfaceGrafica` CTk preservando validação de `CarregadorCapas` + cache/paginação/debounce equivalentes no PySide6.
12. [test_presentation_enum_regressions.py](file:///f:/Omnime/tests/unit/test_presentation_enum_regressions.py): migrar `CardEpisodio` para `CardEpisodioQt`.
13. [test_ui_front.py](file:///f:/Omnime/tests/unit/test_ui_front.py): limpar validações de `"ctk_mode"`, `omnime.ui.ctk` e `SincronizadorUIThread`, mantendo testes de temas e `profile_options` alinhados à Opção A.
14. [test_view_contract.py](file:///f:/Omnime/tests/unit/test_view_contract.py): atualizar `BACKENDS_UI_SUPORTADOS == ("pyside6",)` e remover teste exclusivo do backend CTk.
15. [test_versao.py](file:///f:/Omnime/tests/unit/test_versao.py): remover import de `omnime.ui.ctk.modal_config_sobre`.

---

### Componente 5 — Atualização da Documentação do Projeto

- Atualizar [AGENTS.md](file:///f:/Omnime/AGENTS.md) e [CONTEXTO.md](file:///f:/Omnime/CONTEXTO.md) removendo referências a `--ui ctk`, `omnime/ui/ctk/` e `omnime/interface.py`, consolidando PySide6 como única interface gráfica do Omnime.
- Avaliar arquivamento ou atualização de [especificacao_interface_mvc_customtkinter_omnime.md](file:///f:/Omnime/especificacao_interface_mvc_customtkinter_omnime.md) caso desejado como registro histórico.

---

## Verification Plan

### Automated Tests
```powershell
.\venv\Scripts\pytest.exe tests\unit -v
.\venv\Scripts\ruff.exe check omnime tests packaging Omnime.py
.\venv\Scripts\mypy.exe omnime
.\venv\Scripts\python.exe Omnime.py --check
```

Verificação de eliminação completa de referências CTk/Tkinter no código de produção e empacotamento (deve retornar vazio):
```powershell
git grep -i -E "customtkinter|tkinter|\bctk\b" -- omnime/ packaging/ requirements.txt pyproject.toml Omnime.py
```

### Manual Verification
1. Executar `.\venv\Scripts\python.exe Omnime.py` e `.\venv\Scripts\python.exe Omnime.py --mock` verificando inicialização direta no PySide6.
2. Confirmar que `.\venv\Scripts\python.exe Omnime.py --help` não lista mais o backend `ctk`.
