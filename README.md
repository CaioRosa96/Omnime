# ACE (Acervo Central de Entretenimento)

**ACE** (*Acervo Central de Entretenimento*) é um gerenciador automático de animes de temporada (Media PVR) para desktop Windows desenvolvido em **C# / .NET 10** com interface nativa **Avalonia 12**. Ele automatiza o ciclo completo entre descoberta da temporada no AniList, busca de releases via Nyaa RSS, download no qBittorrent, tradução de legendas sob demanda com o `TradutorLegendas26` e reprodução com retomada no `MPC-HC`.

---

## Recursos Principais

- **Grade Semanal (AniList GraphQL):** listagem por dia da semana (`Seg` a `Dom` e `Todos`), seletores de temporada em português por trimestre (`Jan–Mar`, `Abr–Jun`, `Jul–Set`, `Out–Dez`) e ano (`1970` até o próximo ano), busca instantânea local, ordenação (`Popularidade`, `Horário`, `Título`), tradução automática e expansível de sinopses em PT-BR e Busca Global de qualquer anime no AniList.
- **Watchlist Inteligente:** acompanhamento por perfil com modos `Padrão` (todos os episódios), `Sob Demanda` (janela deslizante configurável) e `Faixa` (intervalo específico), além de chips compactos de configuração, menu contextual `Mais`, estados vazios orientativos, resumo de espaço deduplicado em disco, recolhimento persistido por obra e limpeza inline de episódios assistidos.
- **Suporte Nativo a Batches e Busca Segura:** priorização automática de pacotes de temporada conforme o perfil (`PreferirBatch`), resolução determinística por episódio ignorando extras/recaps `.5`, prioridade seletiva de arquivos no qBittorrent (`OnDemand` e `Faixa`), cache intra-ciclo no Nyaa, substituição automática para releases `PT-BR` nativos e ação **Vincular Pacote (Batch)** na Watchlist.
- **Download e Proteção de Seeding:** integração via WebUI API do **qBittorrent** com **Modo Automático Gerenciado (Zero-Config)** via perfil isolado (`--profile`), geração segura de credenciais `PBKDF2-HMAC-SHA512`, auto-start transparente, diagnóstico granular de conexão e modo avançado opcional; pastas temporárias isoladas por padrão (`<biblioteca>_temp_downloads`) e vinculação para a Biblioteca via **hardlink NTFS atômico** (com fallback para cópia entre volumes distintos) protegendo arquivos em seeding.
- **Legendas e Reprodução Integradas:** acionamento automático do **TradutorLegendas26** em CLI Headless quando o episódio não contém legenda PT-BR nativa (com injeção automática do `MKVToolNix` no `PATH`), abertura direta no **MPC-HC** com configuração automática de retomada/WebUI (inclusive via Registro HKCU em instalações de sistema) e check-in automático como assistido ao atingir 85% ou mais de reprodução.
- **Assistente Inicial 4/4 e Armazenamento:** wizard bloqueante de configuração inicial para preparar Downloads, Player, Tradutor e MKVToolNix em 1 clique, além da aba **Armazenamento** para deduplicar hardlinks, limpar órfãos/sobras com proteção de seeding e migrar a Biblioteca com segurança.
- **Auto-Atualizador Seguro e System Tray:** consulta opcional no boot (ou manual em **Configurações -> Sobre**) com validação criptográfica **SHA-256**, atualização segura em `--onedir` preservando `.env`, banco e biblioteca, atualização portátil do `TradutorDeLegendas` em `bin/` e ícone na bandeja do sistema (`Abrir ACE`, `Executar Ciclo Agora`, `Sair`).
- **Personalização e Modo Desenvolvedor:** 4 temas visuais (`Escuro (Ardósia)`, `Clean (Claro)`, `Alto Contraste` e `MS-DOS Retrô`), atalhos de teclado personalizáveis e **Modo Desenvolvedor** (`ACE_DEV_MODE`) oculto por padrão para liberar console `INFO`/`DEBUG`, diagnóstico sem segredos, IDs técnicos e ações manuais avançadas.

---

## Arquitetura

O projeto combina **MVVM/Presentation Zero-GUI** na camada de apresentação com **Arquitetura Hexagonal (Portas e Adaptadores)** no núcleo:

- **`src/Ace.Domain/`:** Value Objects e entidades imutáveis, enums, `InfoVersao`, `Formatadores`, `ReleaseParser` e `BatchFileResolver`.
- **`src/Ace.Ports/`:** interfaces hexagonais (`IMetadataPort`, `IIndexerPort`, `IDownloaderPort`, `IPostProcessorPort`, `IPlayerPort`, `IRepositoryPort`, `IConfigStorePort`, `IManagedQBittorrentPort`, `IFileSystemPort`, `IUpdaterPort`, entre outras).
- **`src/Ace.Services/`:** orquestração de pipeline, lotes, player, tradução, substituições PT-BR, armazenamento, limpeza de órfãos e migração.
- **`src/Ace.Presentation/` (Zero-GUI):** ViewModels, presenters puros, máquinas de estado, tokens de tema e contratos sem dependência de Avalonia ou I/O.
- **`src/Ace.Adapters.Persistence/`, `Integrations/`, `System/`:** SQLite WAL (`SqliteRepository`), `EnvJsonConfigStore` (`.env` + `preferencias.json` com compatibilidade retroativa `omnime.db` / `OMNIME_*`), caches em disco, AniList GraphQL, Nyaa RSS, qBittorrent WebUI, MPC-HC, Google Translate, Winget e sidecar `TdlCliSidecarAdapter`.
- **`src/Ace.Desktop/` (Avalonia 12):** Views `.axaml`, modais, `CoverBitmapCache`, `RealAppController`, `Program.cs` (`--check`, `--mock-check`, `--mock`) e System Tray.
- **Conformidade Sidecar (Mera Agregação):** utilitários externos (`qBittorrent`, `MPC-HC`, `TradutorLegendas26`, `MKVToolNix`) operam como processos independentes fora do núcleo e do executável principal.

---

## Requisitos e Instalação

- **Sistema Operacional:** Windows 10/11 (x64).
- **Para Usuário Final (Release Pronta):** pacote self-contained; não exige instalação prévia do runtime `.NET`.
- **Para Desenvolvimento (Código-Fonte):** [.NET 10 SDK](https://dotnet.microsoft.com/) e, opcionalmente, [Inno Setup 6](https://jrsoftware.org/isinfo.php) (`ISCC.exe`) para compilar o instalador Windows.
- **Ferramentas externas opcionais/auxiliares:**
  - [qBittorrent](https://www.qbittorrent.org/) (instalado via sistema, Winget em 1 clique ou `bin/qbittorrent/`, gerenciado automaticamente em perfil isolado na porta `18080` ou conectado em modo avançado).
  - [MPC-HC (clsid2/mpc-hc)](https://github.com/clsid2/mpc-hc/releases) (instalado ou baixado em `bin/mpc-hc/` pelo Assistente Inicial ou Configurações).
  - [TradutorDeLegendas](https://github.com/CaioRosa96/TradutorDeLegendas) (configurado ou baixado/atualizado em `bin/TradutorLegendas/` pelo Assistente Inicial ou Configurações).
  - [MKVToolNix](https://mkvtoolnix.download/) (`mkvmerge.exe` para mesclagem de legendas traduzidas, instalado em 1 clique via Winget ou portátil em `bin/mkvtoolnix/`).

### Uso via Release Pronta (Windows `.exe`)

**Opção 1 — Instalador Windows 1-Clique (Recomendado):**
1. Baixe `ACE-v2.0.0-rc.1-Setup.exe` (e opcionalmente `SHA256SUMS.txt`).
2. Execute o instalador (instala por usuário em `%LocalAppData%\Programs\ACE`, sem exigir administrador e compatível com auto-atualizações futuras).
3. Na primeira abertura, siga o **Assistente Inicial** para escolher sua pasta da Biblioteca e configurar as 4 ferramentas necessárias em 1 clique (**Instalar e Preparar Tudo**) ou individualmente.

**Opção 2 — Versão Portátil (`.zip`):**
1. Baixe `ACE-v2.0.0-rc.1-win64.zip` e `SHA256SUMS.txt` e extraia em uma pasta com permissão de escrita do usuário (ex.: `C:\Programas\ACE`).
2. (Opcional recomendado) Confira a integridade em PowerShell antes de extrair: `Get-FileHash .\ACE-v2.0.0-rc.1-win64.zip -Algorithm SHA256`.
3. Execute `ACE.exe` e conclua o **Assistente Inicial** (`4/4` ferramentas prontas).

### Configuração do Ambiente Local (Código-Fonte)

```powershell
dotnet restore ACE.sln
Copy-Item .env.example .env
```

Você também pode usar [iniciar.bat](iniciar.bat) na raiz para iniciar rapidamente o `ACE.exe` publicado ou executar via `dotnet run --project src\Ace.Desktop\Ace.Desktop.csproj --configuration Release`.

Consulte [.env.example](.env.example) para a lista de variáveis locais suportadas (`ACE_LIBRARY_DIR`, `ACE_DB_PATH`, `ACE_LOG_DIR`, `QBITTORRENT_URL`, `QBITTORRENT_USERNAME`, `QBITTORRENT_PASSWORD`, `MPCHC_EXE_PATH`, `TRADUTOR_EXE_PATH`, `ACE_DEV_MODE`, entre outras). Nunca versione `.env`, bancos `.db` ou credenciais.

---

## Uso e Comandos Principais

```powershell
# Compilar solução completa (Release, Warnings as Errors)
dotnet build ACE.sln --configuration Release

# Executar suíte xUnit completa (Domínio, Serviços, Adaptadores, Presentation, Desktop, E2E e Arquitetura)
dotnet test ACE.sln --configuration Release --no-build --verbosity minimal

# Executar aplicativo desktop Avalonia
dotnet run --project src/Ace.Desktop --configuration Release --no-build

# Abrir com tema visual específico ou dados simulados offline
dotnet run --project src/Ace.Desktop --configuration Release --no-build -- --tema claro
dotnet run --project src/Ace.Desktop --configuration Release --no-build -- --mock

# Diagnóstico headless e validação offline via CLI
dotnet run --project src/Ace.Desktop --configuration Release --no-build -- --check
dotnet run --project src/Ace.Desktop --configuration Release --no-build -- --mock-check

# Publicar distribuição win-x64 self-contained (--onedir), instalador Inno Setup 6 e SHA256SUMS.txt
pwsh -NoProfile -ExecutionPolicy Bypass -File packaging\publish_dotnet.ps1 -OutputRoot dist\dotnet -ComInstalador
```

---

## Estrutura de Diretórios e Documentação

```text
ACE/
├── ACE.sln                          # Solução oficial .NET 10
├── Directory.Build.props            # TargetFramework net10.0, Version e TreatWarningsAsErrors
├── iniciar.bat                      # Inicializador rápido para Windows
├── AGENTS.md                        # Instruções e regras operacionais para agentes de IA
├── CHANGELOG.md                     # Histórico versionado de mudanças
├── README.md                        # Guia principal do projeto
├── docs/                            # Documentação técnica organizada
│   ├── README.md                    # Índice central de documentos
│   ├── arquitetura/                 # CONTEXTO.md e CUTOVER_RC_ACE_V2.md
│   └── especificacoes/              # Contratos de integração CLI
├── src/
│   ├── Ace.Domain/                  # Enums, Value Objects imutáveis e parsing de releases
│   ├── Ace.Ports/                   # Interfaces hexagonais de núcleo e infraestrutura
│   ├── Ace.Services/                # Pipeline, batches, player, tradução e armazenamento
│   ├── Ace.Presentation/            # ViewModels, presenters, tokens e contratos Zero-GUI
│   ├── Ace.Adapters.Persistence/    # SQLite WAL, ConfigStore (.env + JSON) e caches locais
│   ├── Ace.Adapters.Integrations/   # AniList, Nyaa RSS, qBittorrent WebUI, GitHub e Google Translate
│   ├── Ace.Adapters.System/         # MPC-HC, TDL CLI, NTFS, Winget, logs e perfil qBittorrent
│   └── Ace.Desktop/                 # Views/Modals Avalonia 12, controllers e Program.cs
├── packaging/                       # publish_dotnet.ps1 e ace_setup.iss (Inno Setup 6)
├── LICENSES/                        # THIRD_PARTY_NOTICES.txt
└── tests/                           # Suítes xUnit (Domain, Services, Adapters, Presentation, Desktop, E2E, Architecture)
```

### Mapa Rápido da Documentação

- [Histórico de Versões (CHANGELOG.md)](CHANGELOG.md)
- [Índice Central da Documentação](docs/README.md)
- [Contexto Técnico e Arquitetural](docs/arquitetura/CONTEXTO.md)
- [Guia Operacional de RC e Cutover](docs/arquitetura/CUTOVER_RC_ACE_V2.md)
- [Contrato CLI Headless com TradutorLegendas26](docs/especificacoes/contrato_cli_tradutorlegendas26.md)
- [Instruções para Agentes de IA](AGENTS.md)

---

## Licenciamento

O **ACE** utiliza bibliotecas MIT/Apache-2.0 na stack **.NET 10 + Avalonia 12** e arquitetura sidecar em conformidade com licenças **GPL / LGPLv3**:

- Executáveis externos (`qBittorrent`, `MPC-HC`, `TradutorLegendas26`, `MKVToolNix`) não são incorporados ao `ACE.exe` gerado e comunicam-se exclusivamente por linha de comando ou API local.
- A pasta `LICENSES/` ([THIRD_PARTY_NOTICES.txt](LICENSES/THIRD_PARTY_NOTICES.txt)) acompanha todas as distribuições geradas por [packaging/publish_dotnet.ps1](packaging/publish_dotnet.ps1).
