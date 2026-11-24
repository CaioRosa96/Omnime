# Plano de Implementação: Compilação Limpa (.exe), Arquitetura Sidecar e Dependências Externas

## [Goal Description]
O objetivo deste documento é consolidar o plano de arquitetura e empacotamento do **Omnime** em executável (`Omnime.exe`), assegurando:
1. **Conformidade Estrita com Licenças (GPLv2/v3 e MIT):** O executável `Omnime.exe` conterá unicamente o código-fonte do Omnime e dependências diretas do runtime Python. Nenhum binário utilitário externo (MKVToolNix, FFmpeg, MPC-HC) será embutido via `--add-binary`, garantindo o enquadramento em *Mera Agregação* (Mere Aggregation) segundo a Cláusula 2 da GPLv2.
2. **Download Sob Demanda Desacoplado (Padrão Sidecar):**
   - **TradutorLegendas26 (MIT):** Apontado para a release mais recente no GitHub (`latest/download`), com extração para a pasta externa `bin/TradutorLegendas/` (o próprio TDL já gerencia suas atualizações automáticas ao iniciar).
   - **MPC-HC (GPLv3):** O usuário escolhe entre a versão **Portátil** (download rápido e leve do `.zip` para `bin/mpc-hc/`) ou o **Instalador Completo** (via `winget` ou download do instalador oficial).
3. **Persistência Híbrida de Configurações:** Mantém total retrocompatibilidade com o `.env` existente e adiciona suporte a `preferencias.json` local ao lado do executável, facilitando distribuições portáteis no modo congelado (`sys.frozen`).
4. **Resolução Híbrida de Caminhos (Heurística + Manual):** Busca determinística e instantânea (Registro do Windows, PATH, Program Files e `./bin/`) com controle manual completo na interface (Procurar, Auto-Detectar e Baixar).
5. **qBittorrent como Serviço Externo:** Verificação em tempo real de conectividade via HTTP WebUI (`127.0.0.1:8080`), com suporte para iniciar o processo local caso instalado ou instalar via `winget`.

```mermaid
flowchart TD
    subgraph Distribuicao ["Pacote Portatil (dist/Omnime/)"]
        EXE["Omnime.exe (PyInstaller Limpo - MIT)"]
        CONF["preferencias.json / .env (Hibrido)"]
        BIN["Pasta Externa bin/ (Sidecar)"]
        
        subgraph SubpastasBin ["Diretorio bin/"]
            TDL["TradutorLegendas/ (latest GitHub Release)"]
            MPC_P["mpc-hc/ (Portatil - Rapido e Leve)"]
        end
        BIN --> SubpastasBin
    end

    subgraph Sistema ["Ambiente do Windows"]
        REG["Registro / Program Files (Instalador Oficial)"]
        QB["qBittorrent (Servico WebUI 127.0.0.1:8080)"]
    end

    EXE -->|"1. Leitura de Preferencias"| CONF
    EXE -->|"2. Checa Local bin/"| BIN
    EXE -->|"3. Heuristica Rapida"| REG
    EXE -->|"4. Chamada REST"| QB
    EXE -.->|"Download sob Demanda (Opcao Usuario)"| SubpastasBin
```

---

## User Review Required

> [!NOTE]
> **Decisões do Usuário Incorporadas ao Plano:**
> 1. **TDL:** Download sob demanda configurado para o release mais recente (`latest/download/TradutorLegendas.zip`).
> 2. **MPC-HC:** Diálogo com duas opções quando o player estiver ausente:
>    - *Opção A (Portátil):* Baixa e descompacta o `.zip` diretamente em `bin/mpc-hc/` (sem necessidade de privilégios de administrador).
>    - *Opção B (Instalador Completo):* Aciona o instalador oficial via `winget install clsid2.mpc-hc` ou abre a página de download oficial.
> 3. **Configurações:** O leitor de preferências prioriza `preferencias.json` (ao lado de `Omnime.exe`), mantendo sincronização bidirecional com o arquivo `.env` para preservar compatibilidade com o fluxo atual.

---

## Open Questions

*Nenhuma questão em aberto no momento. Todas as diretrizes foram alinhadas e incorporadas.*

---

## Proposed Changes

---

### Camada 1: Configuração e Persistência Híbrida

#### [MODIFY] [config.py](file:///f:/Omnime/omnime/config.py)
- Introduzir carregamento unificado:
  - Verificar se existe `preferencias.json` no diretório de execução (`DIRETORIO_EXECUCAO`). Se existir, carregar dele.
  - Caso contrário (ou para chaves não encontradas), recorrer ao `.env` existente via `_carregar_env()`.
- Refatorar `get_tradutor_paths()` e `get_mpchc_path()`:
  - Eliminar caminhos fixos de ambiente de desenvolvimento (`D:\programas\...`).
  - Ordem de resolução:
    1. Preferência salva (`preferencias.json` ou `.env`);
    2. Subpasta local `bin/` ao lado do executável (`sys.executable`);
    3. Detecção rápida no sistema (Registro do Windows e `PATH`).

#### [MODIFY] [mapeadores_ui.py](file:///f:/Omnime/omnime/mapeadores_ui.py)
- Atualizar a função `salvar_config_em_env`:
  - Gravar os campos atualizados no arquivo `.env` (preservando retrocompatibilidade);
  - Gravar simultaneamente no arquivo `preferencias.json` no diretório de execução.

---

### Camada 2: Serviço de Dependências e Download Sob Demanda

#### [NEW] `omnime/services/instalador_dependencias.py`
Criar a classe de serviço coesa `InstaladorDependencias`:
- **Constantes de Download:**
  - `URL_TDL_LATEST`: URL de download do pacote portátil do TradutorLegendas no GitHub (`releases/latest/download/...`).
  - `URL_MPCHC_PORTABLE_LATEST`: URL do release portátil `.zip` do MPC-HC (`clsid2/mpc-hc`).
  - `WINGET_ID_MPCHC`: `"clsid2.mpc-hc"`.
  - `WINGET_ID_QBITTORRENT`: `"qBittorrent.qBittorrent"`.
- **Métodos de Auto-Detecção Heurística:**
  - `auto_detectar_mpchc() -> Optional[str]`: Busca em `bin/mpc-hc/`, registro do Windows (`Software\Microsoft\Windows\CurrentVersion\App Paths\mpc-hc64.exe`), `PATH` e diretórios `Program Files`.
  - `auto_detectar_tradutor() -> Optional[str]`: Busca em `bin/TradutorLegendas/TradutorLegendas.exe`, pasta do projeto e `PATH`.
  - `auto_detectar_qbittorrent_local() -> Optional[str]`: Localiza o binário local do qBittorrent para inicialização facilitada.
- **Métodos de Instalação e Download Sob Demanda:**
  - `baixar_tradutor_portatil(progresso_cb, cancelado_cb) -> str`: Baixa o pacote zip mais recente com extração atômica em `bin/TradutorLegendas/`.
  - `baixar_mpchc_portatil(progresso_cb, cancelado_cb) -> str`: Baixa o zip portátil e extrai em `bin/mpc-hc/`.
  - `instalar_mpchc_completo() -> bool`: Executa `winget install clsid2.mpc-hc` em processo isolado (`CREATE_NO_WINDOW`).
  - `iniciar_qbittorrent_local() -> bool`: Dispara o executável do qBittorrent em background (`subprocess.Popen`) caso esteja fechado.

---

### Camada 3: Interface Gráfica e Interação com Usuário

#### [MODIFY] [contratos_ui.py](file:///f:/Omnime/omnime/contratos_ui.py)
- Expandir os DTOs com o estado detalhado das ferramentas:
  ```python
  @dataclass(frozen=True, slots=True)
  class StatusFerramentasDTO:
      mpchc_path: str
      mpchc_origem: str  # "sistema", "portatil", "personalizado", "ausente"
      tradutor_path: str
      tradutor_origem: str  # "portatil", "personalizado", "ausente"
      qbittorrent_conectado: bool
      qbittorrent_instalado_local: bool
  ```

#### [MODIFY] [modal_config.py](file:///f:/Omnime/omnime/ui/modal_config.py)
- Reformular o layout das integrações externas:
  1. **Campo MPC-HC:**
     - Exibe caminho atual e tag de status (`[Detectado no Sistema]`, `[Portátil bin/]`, `[Personalizado]`).
     - Botão `[Procurar...]`: seleção manual via `filedialog.askopenfilename`.
     - Botão `[Auto-Detectar]`: restaura a melhor detecção do sistema.
     - Botão `[Obter...]`: abre um submenu inline com as duas opções:
       - *"Baixar Portátil (Rápido e Leve)"*
       - *"Instalador Oficial (Completo via winget/site)"*
  2. **Campo TradutorLegendas26:**
     - Exibe caminho atual e status.
     - Botão `[Procurar...]`: para desenvolvedores ou usuários com pasta externa (ex: `D:\programas\...`).
     - Botão `[Auto-Detectar]`: localiza em `bin/` ou projeto.
     - Botão `[Baixar Mais Recente]`: baixa o release mais recente para `bin/TradutorLegendas/` com barra de progresso inline.
  3. **Seção qBittorrent:**
     - Indicador visual de conexão WebUI (Verde = Conectado / Vermelho = Desconectado).
     - Botão `[Testar Conexão]`.
     - Botão `[Iniciar qBittorrent]` (se detectado no sistema) ou `[Instalar via winget]`.

```mermaid
sequenceDiagram
    autonumber
    actor Usuario
    participant UI as ModalConfiguracoes
    participant Ctrl as ControladorApp
    participant Serv as InstaladorDependencias

    Note over Usuario,UI: Fluxo de Escolha do MPC-HC
    Usuario->>UI: Clica em [Obter MPC-HC]
    UI->>Usuario: Exibe popup/dialogo: Portatil ou Instalador Oficial?
    alt Escolhe Portatil (Rapido e Leve)
        Usuario->>UI: Seleciona "Portatil"
        UI->>Ctrl: baixar_mpchc_portatil()
        Ctrl->>Serv: baixa .zip e extrai em bin/mpc-hc/
        Serv-->>UI: Barra de progresso inline
        Serv-->>Ctrl: Caminho "bin/mpc-hc/mpc-hc64.exe"
        Ctrl-->>UI: Preenche campo e marca [Portatil bin/]
    else Escolhe Instalador Oficial
        Usuario->>UI: Seleciona "Instalador Oficial"
        UI->>Ctrl: acionar_instalador_mpchc()
        Ctrl->>Serv: winget install clsid2.mpc-hc
        Serv-->>Ctrl: Concluido
        Ctrl-->>UI: Redetecta e preenche "C:\Program Files\MPC-HC\..."
    end
```

---

### Camada 4: Controlador da Aplicação

#### [MODIFY] [controlador.py](file:///f:/Omnime/omnime/controlador.py)
- Adicionar métodos não-bloqueantes delegados ao `ThreadPoolExecutor` (`_pool_io`):
  - `obter_status_ferramentas() -> StatusFerramentasDTO`;
  - `auto_detectar_ferramenta(tipo: str)`;
  - `baixar_dependencia_sob_demanda(tipo: str, modo: str, progresso_cb, concluido_cb)`;
  - `iniciar_ou_testar_qbittorrent(resultado_cb)`.
- Toda sincronização de retorno com a UI respeitará `self._view.after(0, ...)`.

---

### Camada 5: Script de Build e Empacotamento

#### [MODIFY] [packaging/build.py](file:///f:/Omnime/packaging/build.py)
- **Compilação Limpa no PyInstaller:**
  - Argumentos focados estritamente no Omnime:
    ```python
    cmd = [
        pyinstaller,
        "--noconfirm",
        "--onedir",          # padrao recomendado para Desktop
        "--windowed",
        "--name", "Omnime",
        "--collect-data", "customtkinter",
        "--add-data", f"{env_example};.",
        "--distpath", os.path.join(DIRETORIO_RAIZ, "dist"),
        "--workpath", os.path.join(DIRETORIO_RAIZ, "build"),
        "--specpath", os.path.join(DIRETORIO_RAIZ, "packaging"),
        script_alvo,
    ]
    ```
  - **Zero `--add-binary`** de executáveis ou bibliotecas de terceiros (GPL).
- **Estruturação do Pacote de Distribuição (`dist/Omnime/`):**
  - Criação da pasta `dist/Omnime/bin/`;
  - Inclusão do arquivo `dist/Omnime/bin/LEIA-ME.txt` documentando a política de dependências e os links dos projetos originais (GPLv2/v3 e MIT);
  - Cópia de `.env.example`, `LICENSE` e `README.md`;
  - Geração opcional de arquivo compactado `Omnime-vX.Y.Z-Windows-x64.zip` pronto para distribuição.

---

## Verification Plan

### Automated Tests
Execução da suíte de testes com cobertura para as novas funções de diagnóstico e detecção:
```powershell
.\venv\Scripts\pytest tests\unit -v
```
Testes unitários a serem criados em `tests/unit/test_instalador_dependencias.py`:
1. `test_preferencias_hibridas_prioriza_json_com_fallback_env()`: Valida leitura e escrita sincronizada em `preferencias.json` e `.env`.
2. `test_auto_deteccao_mpchc_prioriza_pasta_bin_local()`: Garante prioridade para `bin/mpc-hc/` sobre o sistema.
3. `test_auto_deteccao_mpchc_fallback_sistema()`: Valida detecção do MPC-HC em `Program Files` ou registro quando `bin/` não existe.
4. `test_download_sob_demanda_tdl_extrai_corretamente()`: Mock de download HTTP do ZIP do TDL validando extração atômica na pasta `bin/TradutorLegendas/`.
5. `test_build_script_nao_contem_add_binary_gpl()`: Inspeção estática do script `packaging/build.py` assegurando ausência de `--add-binary` para ferramentas externas.

### Manual Verification
1. **Configurações e Detecção:**
   - Iniciar o app via `.\venv\Scripts\python.exe Omnime.py`;
   - Abrir o modal de configurações e verificar os botões "Auto-Detectar", "Procurar..." e "Obter";
   - Selecionar uma pasta personalizada, salvar e reabrir o app para validar a persistência em `preferencias.json`.
2. **Fluxo de Escolha do MPC-HC:**
   - Testar o diálogo de download escolhendo a versão portátil e conferir a criação em `bin/mpc-hc/`.
3. **Build do Executável:**
   - Executar `.\venv\Scripts\python.exe packaging\build.py`;
   - Iniciar `dist\Omnime\Omnime.exe` e confirmar que abre de forma independente, consumindo as dependências da pasta externa `bin/` ou do sistema.
