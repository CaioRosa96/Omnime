# Omnime

**Omnime** é um gerenciador automático de animes de temporada (Media PVR) para desktop Windows desenvolvido em **Python 3.11+** com interface nativa **PySide6 (Qt 6)**. Ele automatiza o ciclo completo entre descoberta da temporada no AniList, busca de releases via Nyaa RSS, download no qBittorrent, tradução de legendas sob demanda com o `TradutorLegendas26` e reprodução com retomada no `MPC-HC`.

---

## Recursos Principais

- **Grade Semanal (AniList GraphQL):** listagem por dia da semana (`Seg` a `Dom` e `Todos`), seletores de temporada em português por trimestre (`Jan–Mar`, `Abr–Jun`, `Jul–Set`, `Out–Dez`) e ano (`1970` até o próximo ano), busca instantânea local, ordenação (`Popularidade`, `Horário`, `Título`), tradução automática e expansível de sinopses em PT-BR e Busca Global de qualquer anime no AniList.
- **Watchlist Inteligente:** acompanhamento por perfil com modos `Padrão` (todos os episódios), `Sob Demanda` (janela deslizante configurável) e `Faixa` (intervalo específico), além de chips compactos de configuração, menu contextual `Mais`, estados vazios orientativos, resumo de espaço deduplicado em disco, recolhimento persistido por obra e limpeza inline de episódios assistidos.
- **Suporte Nativo a Batches e Busca Segura:** priorização automática de pacotes de temporada conforme o perfil (`preferir_batch`), resolução determinística por episódio ignorando extras/recaps `.5`, prioridade seletiva de arquivos no qBittorrent (`ON_DEMAND` e `FAIXA`), cache intra-ciclo no Nyaa e ação **Vincular Pacote (Batch)** na Watchlist.
- **Download e Proteção de Seeding:** integração via WebUI API do **qBittorrent** com **Modo Automático Gerenciado (Zero-Config)** via perfil isolado (`--profile`), geração segura de credenciais `PBKDF2-HMAC-SHA512`, auto-start transparente, diagnóstico inteligente de conexão e modo avançado opcional; pastas temporárias isoladas por padrão (`<biblioteca>_temp_downloads`) e vinculação para a Biblioteca via **hardlink NTFS atômico** (com fallback para cópia entre volumes distintos) protegendo arquivos em seeding.
- **Legendas e Reprodução Integradas:** acionamento automático do **TradutorLegendas26** em CLI Headless quando o episódio não contém legenda PT-BR nativa, abertura direta no **MPC-HC** com configuração automática de retomada/WebUI (inclusive via Registro HKCU em instalações de sistema) e check-in automático como assistido ao atingir 85% ou mais de reprodução.
- **Onboarding 1-Clique e Progressive Disclosure:** faixa inicial opcional para preparar Downloads, Player e Legendas em um clique, modais de configuração simplificados com opções avançadas recolhidas e recuperação rápida em erros ou player ausente.
- **Verificador e Auto-Atualizador Seguro (v1.7.0):** consulta automática opcional (ou manual em **Config -> Sobre**) com validação criptográfica **SHA-256** obrigatória, atualização segura em `--onedir` preservando `.env`, banco e biblioteca, além de atualização portátil do `TradutorDeLegendas` em `bin/`.
- **Personalização e Modo Desenvolvedor:** 4 temas visuais (`Escuro (Ardósia)`, `Clean (Claro)`, `Alto Contraste` e `MS-DOS Retrô`), atalhos de teclado personalizáveis e **Modo Desenvolvedor** (`OMNIME_DEV_MODE`) oculto por padrão para liberar console `INFO`/`DEBUG`, diagnóstico sem segredos, IDs técnicos e ações manuais avançadas.

---

## Arquitetura

O projeto combina **MVC desacoplado de toolkit** na camada visual com **Arquitetura Hexagonal (Portas e Adaptadores)** no núcleo:

- **`omnime/presentation/` (Zero-GUI):** contratos (`InterfaceGraficaPort`, DTOs e sub-protocolos), presenters puros, redutores de estado e tokens de tema sem dependência de Qt ou I/O.
- **`omnime/ui/pyside6/` (View Qt 6):** implementação nativa em PySide6 com folha de estilos QSS dinâmica, ponte cross-thread via Qt Signal e cache LRU de capas em `QPixmap` decodificadas via Pillow.
- **`omnime/domain/`, `ports/`, `services/`, `adapters/`, `repositories/`, `infra/` e `bootstrap.py`:** entidades e Value Objects imutáveis, adaptadores externos (`AniListAdapter`, `NyaaRssAdapter`, `QBittorrentAdapter`, `TradutorLegendasCliAdapter`, `MpcHcAdapter`, `GoogleTranslateAdapter`), persistência SQLite 3 em modo WAL com migrações versionadas e infraestrutura isolada.
- **Conformidade Sidecar (Mera Agregação):** utilitários externos (`MPC-HC`, `TradutorLegendas26`, `MKVToolNix`) operam como processos independentes fora do núcleo e do executável principal.

---

## Requisitos e Instalação

- **Sistema Operacional:** Windows 10/11 (x64).
- **Python:** 3.11 ou superior.
- **Ferramentas externas opcionais/auxiliares:**
  - [qBittorrent](https://www.qbittorrent.org/) (instalado via sistema, Winget em 1 clique ou `bin/qbittorrent/`, gerenciado automaticamente em perfil isolado na porta `18080` ou conectado em modo avançado).
  - [MPC-HC (clsid2/mpc-hc)](https://github.com/clsid2/mpc-hc/releases) (instalado ou baixado em `bin/mpc-hc/` pelo Assistente Inicial ou Configurações).
  - [TradutorDeLegendas](https://github.com/CaioRosa96/TradutorDeLegendas) (configurado ou baixado/atualizado em `bin/TradutorLegendas/` pelo Assistente Inicial ou Configurações).
  - [MKVToolNix](https://mkvtoolnix.download/) (`mkvmerge.exe` para mesclagem de legendas traduzidas, instalado em 1 clique via Winget ou portátil em `bin/mkvtoolnix/`).

### Uso via Release Pronta (Windows `.exe`)

**Opção 1 — Instalador Windows 1-Clique (Recomendado):**
1. Baixe `Omnime-v1.9.0-Setup.exe` (e opcionalmente `SHA256SUMS.txt`).
2. Execute o instalador (instala por usuário em `%LocalAppData%\Programs\Omnime`, sem exigir administrador e compatível com auto-atualizações futuras).
3. Na primeira abertura, siga o **Assistente Inicial** para escolher sua pasta da Biblioteca e configurar as 4 ferramentas necessárias em 1 clique (**Instalar e Preparar Tudo**) ou individualmente.

**Opção 2 — Versão Portátil (`.zip`):**
1. Baixe `Omnime-v1.9.0-win64.zip` e `SHA256SUMS.txt` e extraia em uma pasta com permissão de escrita do usuário (ex.: `C:\Programas\Omnime`).
2. (Opcional recomendado) Confira a integridade em PowerShell antes de extrair: `Get-FileHash .\Omnime-v1.9.0-win64.zip -Algorithm SHA256`.
3. Execute `Omnime.exe` e conclua o **Assistente Inicial** (`4/4` ferramentas prontas).

### Configuração do Ambiente Local (Código-Fonte)

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Você também pode usar [iniciar.bat](iniciar.bat) na raiz para criar/ativar o `venv`, sincronizar dependências de [requirements.txt](requirements.txt) e abrir o aplicativo.

Consulte [.env.example](.env.example) para a lista de variáveis locais suportadas (`OMNIME_LIBRARY_DIR`, `OMNIME_DB_PATH`, `OMNIME_LOG_DIR`, `QBITTORRENT_URL`, `QBITTORRENT_USERNAME`, `QBITTORRENT_PASSWORD`, `MPCHC_EXE_PATH`, `TRADUTOR_EXE_PATH`, `OMNIME_DEV_MODE`, entre outras). Nunca versione `.env`, bancos `.db` ou credenciais.

---

## Uso e Comandos Principais

### Execução da Aplicação

```powershell
# Abrir interface desktop PySide6
.\venv\Scripts\python.exe Omnime.py

# Abrir com tema visual específico
.\venv\Scripts\python.exe Omnime.py --tema claro

# Abrir com dados simulados offline (sem chamar APIs externas)
.\venv\Scripts\python.exe Omnime.py --mock

# Executar diagnóstico rápido via CLI (sem carregar PySide6)
.\venv\Scripts\python.exe Omnime.py --check
```

### Qualidade, Testes e Empacotamento

```powershell
# Suíte de testes unitários e fitness functions AST
.\venv\Scripts\pytest.exe tests\unit -v

# Verificação estática de lint e tipos
.\venv\Scripts\ruff.exe check omnime tests packaging Omnime.py
.\venv\Scripts\mypy.exe omnime

# Gerar distribuição Windows em modo onedir + pasta sidecar bin/ e LICENSES/
.\venv\Scripts\python.exe packaging\build.py

# Compilar + empacotar release limpa (.zip + SHA256SUMS.txt em dist/)
.\venv\Scripts\python.exe packaging\build.py --pacote-release
```

> A distribuição via `packaging/build.py` exige `--onedir` para preservar a vinculação dinâmica LGPLv3 das DLLs Qt do PySide6 e nunca utiliza `--add-binary` nem copia `.env`.

---

## Estrutura de Diretórios e Documentação

```text
Omnime/
├── Omnime.py                        # Ponto de entrada principal (desktop e --check)
├── iniciar.bat                      # Inicializador rápido para Windows
├── pyproject.toml / requirements.txt
├── AGENTS.md                        # Instruções e regras operacionais para agentes de IA
├── CHANGELOG.md                     # Histórico versionado de mudanças
├── README.md                        # Guia principal do projeto
├── docs/                            # Documentação técnica organizada
│   ├── README.md                    # Índice central de documentos
│   ├── arquitetura/                 # Visão arquitetural (CONTEXTO.md)
│   └── especificacoes/              # Contratos de integração CLI
├── omnime/
│   ├── domain/                      # Enums, Value Objects imutáveis e parsing de releases
│   ├── ports/                       # Protocolos hexagonais de núcleo e infraestrutura
│   ├── services/                    # Pipeline, batches, player, tradução e armazenamento
│   ├── adapters/                    # AniList, Nyaa RSS, qBittorrent, Tradutor, MPC-HC, Google Translate
│   ├── repositories/                # Persistência SQLite WAL com migrações
│   ├── infra/                       # ConfigStore (.env + preferencias.json), paths e sidecar
│   ├── presentation/                # ViewModels, presenters e contratos Zero-GUI
│   ├── ui/                          # Fachada UI e interface nativa em omnime/ui/pyside6/
│   ├── bootstrap.py                 # Composition Root
│   ├── controlador*.py              # Controladores MVC assíncronos
│   ├── orquestrador.py              # Núcleo de coordenação do PVR
│   └── versao.py                    # InfoVersao (Fonte Única da Verdade)
├── packaging/                       # Automação de build Windows (--onedir / sidecar)
└── tests/                           # Testes unitários, fakes em memória e fitness AST
```

### Mapa Rápido da Documentação

- [Histórico de Versões (CHANGELOG.md)](CHANGELOG.md)
- [Índice Central da Documentação](docs/README.md)
- [Contexto Técnico e Arquitetural](docs/arquitetura/CONTEXTO.md)
- [Contrato CLI Headless com TradutorLegendas26](docs/especificacoes/contrato_cli_tradutorlegendas26.md)
- [Instruções para Agentes de IA](AGENTS.md)

---

## Licenciamento

O código-fonte do **Omnime** utiliza arquitetura sidecar em conformidade com licenças **GPL / LGPLv3**:

- Executáveis externos (`qBittorrent`, `MPC-HC`, `TradutorLegendas26`, `MKVToolNix`) não são incorporados ao executável gerado e comunicam-se exclusivamente por linha de comando ou API local.
- A pasta `LICENSES/` acompanha a distribuição gerada por [packaging/build.py](packaging/build.py) para conformidade com as bibliotecas dinâmicas do PySide6.
