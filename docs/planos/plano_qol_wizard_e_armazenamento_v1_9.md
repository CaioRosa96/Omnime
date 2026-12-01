# Plano v1.9.0 — Assistente Inicial Bloqueante, MKVToolNix, Linguagem Humana e Gestão de Armazenamento

Este plano consolida as melhorias de experiência de primeiro uso (UX), confiabilidade na detecção de dependências e clareza na gestão de disco para a versão **v1.9.0** do **Omnime**, preservando integralmente a arquitetura hexagonal, a camada `omnime/presentation/` 100% Zero-GUI, a conformidade sidecar GPL/LGPLv3 e as métricas objetivas de coesão (`CC <= 12` e limites AST de fachadas).

---

## 1. Contexto e Problemas Empíricos Observados

A partir do uso real do aplicativo e da auditoria da biblioteca e do ambiente de execução, foram identificados quatro atritos objetivos (além da proteção `MAX_PATH`, já entregue como patch na `v1.8.1`):

1. **Entrada liberada antes da preparação das dependências:** atualmente o aplicativo abre direto na Grade Semanal / Watchlist com uma faixa dispensável (*"Ocultar"*), permitindo que o usuário pesquise animes e dispare downloads antes de **qBittorrent**, **MPC-HC**, **Tradutor de Legendas** e **MKVToolNix** estarem instalados e prontos.
2. **Falso positivo de prontidão para legendas (MKVToolNix ausente):** o painel lateral exibe `Legendas: Pronto` assim que o executável do Tradutor é detectado, mesmo quando o **MKVToolNix (`mkvmerge.exe`)** está ausente no sistema, levando a falhas fatais imediatas na etapa de remuxing (`[TRADUTOR] Erro fatal: MKVToolNix nao encontrado ou dependencias ausentes`).
3. **Warning de fonte no console no boot:** a inicialização PySide6 emite `QFont::setPointSize: Point size <= 0 (-1), must be greater than 0` no terminal quando algum estilo/widget tenta calcular tamanho relativo a partir de uma fonte padrão sem `pointSize` positivo definido.
4. **Linguagem técnica e falta de visibilidade/limpeza na aba Armazenamento:**
   - Botões e rótulos expõem termos internos ao usuário comum (*"Deduplicar Arquivos em Disco"*, *"hardlinks NTFS"*, *"Migrar Pasta Temporária Antiga"* visível mesmo quando não há pasta legada, *"Vincular Pacote (Batch)"*, *"URL WebUI"*, *"seeding"*).
   - O espaço livre fica estático até reabrir o modal, sem resumo vivo do que está ocupado na Biblioteca e nos downloads temporários.
   - Não há ação segura na interface para inspecionar e limpar sobras antigas de downloads de episódios já assistidos nem arquivos órfãos acumulados em disco (caso real medido: ~28,5 GB de sobras acumuladas).

---

## 2. Decisões Aprovadas

- **Bloqueio total do Assistente Inicial (`First-Run Setup Wizard`):** quando qualquer uma das 4 dependências essenciais (`qBittorrent`, `MPC-HC`, `Tradutor de Legendas`, `MKVToolNix`) estiver ausente ou inoperante no boot, o aplicativo exibe exclusivamente o Assistente Inicial (ocultando Grade/Watchlist e mantendo o scheduler pausado) até que todas as 4/4 estejam prontas, oferecendo o fluxo *"Já tenho instalado — indicar pastas manualmente"*.
- **Perfis iniciais no Passo 1 do Wizard:** **Recomendado (Automático)**, **Compacto (Economia de Espaço)** e **Personalizado (Avançado)**.
- **Checkboxes independentes na confirmação inline de limpeza:** `[x]` *Sobras de downloads e episódios já assistidos* (marcado por padrão) e `[ ]` *Vídeos na Biblioteca fora da Watchlist* (desmarcado por padrão).
- **Rótulos humanos aprovados** conforme a tabela do Pilar 3 abaixo, mantidos todos em um único plano para a **v1.9.0**.

---

## 3. Arquitetura e Mudanças Propostas

### Fluxo Geral (Assistente Inicial + Armazenamento)

```mermaid
flowchart LR
    BOOT["Boot Omnime"] --> CHECK{"4/4 dependencias\nprontas?"}
    CHECK -->|"Nao"| WIZ["Wizard Inicial Bloqueante\n(Passo 1: Pasta + Perfil)\n(Passo 2: Instalar / Indicar 4/4)\n(Passo 3: Tudo Pronto)"]
    WIZ -->|"Concluido 4/4"| APP["Interface Principal\n(Grade + Watchlist + Scheduler)"]
    CHECK -->|"Sim"| APP
    APP --> CFG["Config -> Geral -> Armazenamento"]
    CFG -->|"ao abrir / pos-acao"| CTRL["ControladorConfiguracao\n(ThreadPool background)"]
    CTRL --> COORD["CoordenadorBibliotecaService"]
    COORD --> ORPH["LimpezaOrfaosService\n(inspecao / limpeza protegida por inode)"]
    ORPH -->|"DiskStorageSummaryDTO /\nOrphanCleanupResultDTO"| CFG
```

> [!NOTE]
> **Preservação dos tetos AST (`TestMetricasCoesaoAst`):**
> `ControladorApp` (`56/56` métodos públicos) e `OrquestradorOmnime` (`55/55` métodos públicos) permanecem exatamente nos seus tetos atuais. Os novos métodos de armazenamento serão adicionados em `LimpezaOrfaosService` (novo serviço), `CoordenadorBibliotecaService` (`7 -> 9/20` métodos) e `ControladorConfiguracao` / `ConfiguracaoControllerPort` (`18 -> 20/20` métodos). O novo Wizard ficará isolado em `omnime/ui/pyside6/wizard_inicial_qt.py` mantendo `InterfaceGraficaQt` dentro do teto `<= 29` métodos públicos.

---

### Pilar 1 — Assistente de Configuração Inicial Bloqueante (`First-Run Setup Wizard`)

1. **`omnime/presentation/wizard_inicial_presenter.py` (Novo — Zero-GUI):**
   - Máquina de estados pura para o assistente (`PASSO_BOAS_VINDAS`, `PASSO_DEPENDENCIAS`, `PASSO_CONCLUIDO`).
   - Cálculo determinístico de prontidão 4/4 (`qBittorrent`, `MPC-HC`, `Tradutor de Legendas`, `MKVToolNix`) a partir de `SystemStatusDTO`.
   - Definição dos 3 perfis iniciais de configuração do Passo 1:
     - **Recomendado (Automático):** pasta padrão da Biblioteca, exclusão automática após concluir (`auto_delete=True`), tradução automática de sinopses (`auto_translate=True`), qBittorrent gerenciado automático e checagem de atualizações ativa.
     - **Compacto (Economia de Espaço):** além dos padrões recomendados, ativa preferências orientadas a menor consumo em disco (exclusão automática ativa e modo de acompanhamento compacto/sob demanda como sugestão inicial).
     - **Personalizado (Avançado):** abre opções manuais para escolher pastas personalizadas (Biblioteca e downloads em andamento) e apontar ferramentas já instaladas antes de concluir.
   - Regra de exibição: se 4/4 estiverem prontos no boot, entra direto na interface principal; se faltar qualquer dependência, bloqueia o acesso à Grade/Watchlist exibindo somente o assistente.

2. **`omnime/ui/pyside6/wizard_inicial_qt.py` (Novo — Humble View, <= 220 linhas):**
   - **Passo 1 (Boas-vindas e Preferências Iniciais):** escolha da pasta da Biblioteca com espaço livre ao vivo + seleção visual dos 3 perfis (**Recomendado**, **Compacto**, **Personalizado**).
   - **Passo 2 (Instalação e Verificação das 4 Dependências):** checklist visual claro (`Downloads — qBittorrent`, `Player — MPC-HC`, `Tradutor de Legendas`, `Empacotador de Legendas — MKVToolNix`), barra de progresso detalhada, botão principal **`Instalar e Preparar Tudo`** e link secundário **`Já tenho instalado — indicar pastas manualmente`**.
   - **Passo 3 (Tudo Pronto):** confirmação final e botão **`Começar a Usar o Omnime`**, liberando a janela principal e disparando sincronização e automação.

3. **`omnime/ui/pyside6/app.py`, `omnime/controlador.py` e `omnime/controlador_catalogo.py`:**
   - `InterfaceGraficaQt` usa um `QStackedWidget` raiz alternando entre `WizardConfiguracaoInicialQt` e o layout principal (`Header + Sidebar + Conteúdo + Footer`), sem adicionar métodos públicos extras além do teto (`<= 29`).
   - Enquanto o assistente inicial estiver ativo (dependências incompletas), a inicialização automática do scheduler permanece pausada e só é iniciada após a conclusão 4/4 do assistente.

---

### Pilar 2 — Detecção, Status e Instalação Assistida do MKVToolNix + Correção `QFont(-1)`

1. **`omnime/detector_ferramentas.py`:**
   - Adicionar `PASTA_MKVTOOLNIX = "mkvtoolnix"`, `EXES_MKVTOOLNIX = ("mkvmerge.exe",)` e método `detectar_mkvtoolnix()`, verificando `bin/mkvtoolnix/mkvmerge.exe`, `App Paths` no Registro, `Program Files\MKVToolNix` e `PATH`.
2. **`omnime/infra/instalador_dependencias.py` e `omnime/ports/tool_installer_port.py`:**
   - Adicionar `WINGET_ID_MKVTOOLNIX = "MoritzBunkus.MKVToolNix"` e suporte à instalação assistida do MKVToolNix quando ausente no fluxo `preparar_todos_servicos()`.
3. **`omnime/adapters/tradutor_cli_adapter.py` e `omnime/controlador_configuracao.py`:**
   - Quando o `mkvmerge.exe` for localizado em `bin/mkvtoolnix/` ou pasta conhecida fora do `PATH` padrão do processo, injetar sua pasta no `PATH` do ambiente filho do `TradutorLegendasCliAdapter` para eliminar falhas mesmo sem reiniciar o Windows.
   - Expor `mkvtoolnix_disponivel` em `SystemStatusDTO` (`omnime/presentation/dtos.py`), refletindo o estado real em `SidebarQt`, `onboarding_presenter.py`, `wizard_inicial_presenter.py` e `Omnime.py --check` (`Legendas` só aparece como **Pronto** quando **Tradutor e MKVToolNix** estão disponíveis).
4. **Correção do warning `QFont::setPointSize: Point size <= 0 (-1)`:**
   - Auditar a criação da `QApplication` e `tema_qss.py` / widgets PySide6 em `omnime/ui/pyside6/` para garantir fonte base válida com `pointSize() > 0` e eliminar qualquer estilo/cálculo que passe `-1` ao `setPointSize`.

---

### Pilar 3 — Revisão de Linguagem Humana na Interface

| Arquivo | Rótulo Atual (Técnico) | Novo Rótulo (Claro para Usuário) |
| :--- | :--- | :--- |
| `omnime/ui/pyside6/modal_config_armazenamento.py` | `Deduplicar Arquivos em Disco` | **`Economizar Espaço (Evitar Cópias)`** |
| `omnime/ui/pyside6/modal_config_armazenamento.py` | Tooltip: *"Cria hardlinks NTFS entre arquivos idênticos..."* | *"Elimina espaço duplicado entre a Biblioteca e os downloads sem apagar nenhum episódio."* |
| `omnime/ui/pyside6/modal_config_armazenamento.py` | `Migrar Pasta Temporária Antiga` (sempre visível) | **`Mover Downloads Antigos da Biblioteca`** — **exibido somente se `_temp_downloads` legado existir** (ocultado após migrar) |
| `omnime/ui/pyside6/modal_config_armazenamento.py` | `Pasta temporária de downloads (deixe vazio...)` | **`Pasta de downloads em andamento (deixe vazio para gerenciar automaticamente):`** |
| `omnime/ui/pyside6/modal_config_armazenamento.py` | *(novo)* | **`Verificar e Limpar Sobras...`** |
| `omnime/services/otimizador_biblioteca.py` | *"X hardlink(s) criado(s)"* / *"ja deduplicado(s)"* | ***"X arquivo(s) otimizado(s) — Y GB liberados em disco sem apagar nenhum vídeo."*** / ***"X arquivo(s) já otimizado(s)"*** |
| `omnime/ui/pyside6/bloco_anime_watchlist.py` | `Vincular Pacote (Batch)` / *"Reconciliando arquivos de pacote (Batch)..."* | **`Reconhecer Pacote Baixado`** / *"Verificando arquivos de pacote baixado..."* |
| `omnime/ui/pyside6/modal_perfil_anime.py` & `modal_selecao_download.py` | `Priorizar pacotes Batch...` / `Batch priorizado` | **`Preferir pacotes de temporada completa`** / **`Pacote completo`** |
| `omnime/ui/pyside6/modal_config_qbittorrent.py` | `Manter qBittorrent em segundo plano (seeding) ao fechar o Omnime` / `URL WebUI:` | **`Manter downloads compartilhando em segundo plano ao fechar`** / **`Endereço local do qBittorrent:`** |
| `omnime/presentation/episode_card_presenter.py` | `Baixando pacote (Batch) 50%` | **`Baixando pacote completo 50%`** |
| Diversos modais/cards | `"Limpando videos..."`, `"combinacao"`, `"remocao"` | `"Limpando vídeos..."`, `"combinação"`, `"remoção"` |

*(Todos os nomes de atributos/sinais usados por controladores e testes — como `btn_deduplicar_hardlinks`, `_acao_reconciliar_batch`, `chk_preferir_batch`, `chk_qb_manter_seeding` — serão preservados para não quebrar contratos nem testes existentes.)*

---

### Pilar 4 — Resumo Vivo de Armazenamento e Limpeza Segura de Sobras

1. **Domínio e Apresentação (`omnime/domain/models.py`, `omnime/presentation/dtos.py`, `mappers.py`, `protocols.py` e novo `omnime/presentation/storage_presenter.py`):**
   - Value Objects imutáveis `DiagnosticoArmazenamentoDisco` e `ResultadoLimpezaSobrasDisco` e seus DTOs `DiskStorageSummaryDTO` e `OrphanCleanupResultDTO`.
   - `storage_presenter.py` (Zero-GUI): formata `Biblioteca: X GB • Downloads: Y GB • Livre no disco: Z GB`, textos dinâmicos dos 2 checkboxes da prévia inline e feedback claro de resultado.
   - `ConfiguracaoControllerPort`: inclusão de `inspecionar_armazenamento_disco` e `limpar_sobras_armazenamento`.

2. **Serviço Dedicado `omnime/services/limpeza_orfaos.py` (Novo, `<= 180` linhas, `CC <= 12`):**
   - `inspecionar_armazenamento()`: calcula espaço físico deduplicado por inode e classifica com segurança:
     1. Arquivos temporários de episódios já marcados como `ASSISTIDO`.
     2. Sobras e duplicatas temporárias sem referência ativa no banco.
     3. Arquivos de vídeo/legenda órfãos dentro da Biblioteca fora da Watchlist ativa.
   - `limpar_sobras(incluir_sobras_temp=True, incluir_orfaos_biblioteca=False)`:
     - **Invariante 1:** jamais remove arquivo cujo caminho ou **inode** pertença a qualquer episódio ativo não-assistido (protege 100% hardlinks e Batches).
     - **Invariante 2:** remove torrents no qBittorrent somente quando nenhum episódio ativo não-assistido compartilha o mesmo `torrent_hash` (via `remover_torrent_e_temp_se_exclusivo`).
     - **Invariante 3:** na Biblioteca, restringe exclusões exclusivamente a extensões de vídeo/legenda (`.mkv`, `.mp4`, `.avi`, `.mov`, `.webm`, `.srt`, `.ass`), jamais tocando em bancos, `.env` ou outros arquivos.
     - **Invariante 4:** tolera `PermissionError` (arquivos em uso/travados no Windows), limpa pastas vazias resultantes (preservando raízes) e zera `raw_file_path`/`torrent_hash` no SQLite para os assistidos limpos.

3. **Integração e UI (`CoordenadorBibliotecaService`, `ControladorConfiguracao`, `modal_config_armazenamento.py` / `painel_limpeza_sobras_qt.py`):**
   - `ModalConfiguracoesQt` dispara `inspecionar_armazenamento_disco()` em background ao abrir e automaticamente ao concluir *Economizar Espaço*, *Mover Downloads Antigos* ou *Limpar Sobras*, mantendo o resumo de espaço sempre atualizado na hora.
   - O botão **`Limpar Sobras e Órfãos`** abre o painel inline com a prévia de quantidade e GB por categoria, os 2 checkboxes e os botões **`Confirmar Limpeza`** e **`Cancelar`**.

---

### Pilar 5 — Instalador Windows 1-Clique (`Omnime-v{versao}-Setup.exe`) via Inno Setup

1. **Conformidade LGPLv3/GPL (`--onedir` sem `--add-binary`) e Staging Limpo:**
   - Script `packaging/omnime_setup.iss` recebe versão dinamicamente via `/DAppVersion={InfoVersao.NUMERO}` e empacota um diretório de *staging* gerado por `packaging/inno_installer.py` usando o mesmo filtro `_deve_incluir_na_release` de `packaging/build.py`.
   - Garante presença exclusiva de `Omnime.exe`, `_internal/`, `LICENSES/`, `bin/LEIA-ME.txt` e `.env.example`, sem nunca incluir `.env`, `preferencias.json`, `omnime.db*` ou utilitários terceiros em `bin/`.

2. **Instalação por Usuário (`PrivilegesRequired=lowest`) e Compatibilidade com Auto-Atualizador:**
   - Instala em `{localappdata}\Programs\Omnime` sem exigir elevação UAC, garantindo escrita livre para o `AplicadorAtualizacaoOmnime`.
   - Interface 100% em Português do Brasil (`BrazilianPortuguese.isl`), atalho no Menu Iniciar, opção de atalho na Área de Trabalho e desinstalador padrão sem `[UninstallDelete]` sobre dados do usuário.
   - `[InstallDelete]` limpa apenas `{app}\_internal` em reinstalações por cima, preservando integralmente `.env`, `preferencias.json`, `omnime.db*`, `Biblioteca/`, `cache_capas/`, `logs/`, `bin/` e `qbittorrent_profile/`.

3. **Release Dual e Integridade (`Setup.exe` + `win64.zip` + `SHA256SUMS.txt`):**
   - `packaging/build.py --pacote-release --com-instalador` e `.github/workflows/release.yml` publicam `Omnime-v{versao}-Setup.exe`, `Omnime-v{versao}-win64.zip` e `SHA256SUMS.txt` com ambos os hashes.
   - `VerificadorAtualizacaoGithub` continua selecionando exclusivamente o `.zip` para auto-atualização e validando seu SHA-256 contra o manifesto multi-artefato.

---

## 4. Ordem de Execução em 4 Ondas Incrementais

Seguindo a regra `regression-test-enforcer` (testes automatizados antes ou junto de cada mudança estrutural, mantendo `CC <= 12` e limites AST verdes após cada onda):

- **Onda 1 — MKVToolNix + Correção `QFont(-1)`:**
  - Detecção (`DetectorFerramentas.detectar_mkvtoolnix`), instalação Winget, injeção de `PATH` no `TradutorLegendasCliAdapter`, status real em `SystemStatusDTO`/`SidebarQt`/`Omnime.py --check` e eliminação do warning `QFont(-1)`.
- **Onda 2 — Assistente de Configuração Inicial Bloqueante (`Wizard`):**
  - `wizard_inicial_presenter.py`, `wizard_inicial_qt.py`, integração no `QStackedWidget` raiz de `InterfaceGraficaQt` e bloqueio de scheduler até 4/4 dependências prontas.
- **Onda 3 — Linguagem Humana + Resumo Vivo de Disco + `LimpezaOrfaosService`:**
  - Revisão dos rótulos na UI e presenters, Value Objects/DTOs/presenter de armazenamento, `LimpezaOrfaosService`, ocultação condicional do botão de migração legada e painel inline de limpeza de sobras.
- **Onda 4 — Instalador Windows (Inno Setup) e Pipeline de Release Dual:**
  - Criação de `packaging/omnime_setup.iss` e `packaging/inno_installer.py`, integração `--com-instalador` em `packaging/build.py`, atualização do `.github/workflows/release.yml` e testes unitários do contrato de release dual.

---

## 5. Plano de Verificação

### Testes Automatizados
- Suítes unitárias dedicadas novas/ampliadas:
  - `tests/unit/test_mkvtoolnix_e_wizard_inicial.py`: detecção do `mkvmerge.exe`, fallback de `PATH` no `TradutorLegendasCliAdapter`, status de prontidão 4/4 no `onboarding_presenter` e máquina de estados do `wizard_inicial_presenter` + widget Qt `WizardConfiguracaoInicialQt` (incluindo trava do scheduler e ausência do warning `QFont::setPointSize`).
  - `tests/unit/test_limpeza_orfaos_e_qol_armazenamento.py`: inspeção com hardlinks sem dupla contagem, proteção absoluta de episódios ativos/batches por inode e hash, limpeza seletiva dos 2 checkboxes, tolerância a `PermissionError`, testes Zero-GUI de `storage_presenter.py` e testes PySide6 da ocultação do botão legado + prévia inline + atualização do resumo de disco.
  - `tests/unit/test_instalador_inno_e_release.py`: validação do script `.iss` (PT-BR, `{localappdata}\Programs\Omnime`, `PrivilegesRequired=lowest`, proteção de dados), staging limpo sem vazamento, `SHA256SUMS.txt` multi-artefato, seleção exclusiva do `.zip` no `VerificadorAtualizacaoGithub` e validação do workflow `release.yml`.
- Gate obrigatório ao final de cada onda:
  ```powershell
  .\venv\Scripts\pytest.exe tests\unit -v --durations=10
  .\venv\Scripts\pytest.exe tests\e2e -v
  .\venv\Scripts\ruff.exe check omnime tests packaging Omnime.py
  .\venv\Scripts\mypy.exe omnime
  .\venv\Scripts\python.exe Omnime.py --check
  ```

### Verificação Manual
1. Executar `.\venv\Scripts\python.exe Omnime.py` em ambiente com uma dependência ausente (ex.: renomeando/ocultando temporariamente a pasta de uma ferramenta ou em diretório limpo) e confirmar:
   - Ausência de warning `QFont::setPointSize` no console.
   - Bloqueio total da Grade/Watchlist exibindo apenas o **Assistente Inicial** (Passo 1: pasta + perfil -> Passo 2: 4/4 dependências -> Passo 3: liberação da interface principal).
2. No uso normal (4/4 prontas), abrir **Config -> Geral**:
   - Confirmar exibição do resumo vivo `Biblioteca • Downloads • Livre no disco`.
   - Confirmar ausência do botão de migração legada quando `_temp_downloads` antigo não existir e o rótulo claro **`Economizar Espaço (Evitar Cópias)`**.
   - Clicar em **`Verificar e Limpar Sobras...`**, validar os números na prévia inline (compatíveis com a auditoria de disco) e testar o fluxo de confirmação/cancelamento com atualização imediata do espaço livre.
