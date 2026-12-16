# ACE - Contexto Tecnico e Arquitetural (CONTEXTO.md)

Documento de memoria tecnica do projeto **ACE (Acervo Central de Entretenimento)**. Consolida o escopo, as decisoes arquiteturais fechadas, os contratos de integracao e os riscos mapeados. Este arquivo e a fonte de verdade para desenvolvedores e agentes de IA.

Status: **v2.0.0-rc.1 — Arquitetura C# / .NET 10 + Avalonia 12 (Cutover Limpo Concluido)**.

---

## 1. Visao Geral

Aplicativo desktop Windows central de gerenciamento de multimidia (Media PVR) que automatiza o ciclo ponta a ponta: descobrir lancamentos da temporada, acompanhar episodios, buscar torrents, gerenciar downloads, validar metadados de transmissao, acionar o pos-processamento de traducao de legendas e acompanhar a reproducao no player.

- **Escopo inicial (MVP):** animes de temporada.
- **Escopo futuro (arquitetura preparada):** filmes, series e outras midias.
- **Diferencial:** fluxo visual baseado em grade semanal de lancamentos com automacao completa apos a selecao do usuario, integrando traducao automatica resiliente com protecao de contexto (glossarios via AniList) quando o release nao possui legenda no idioma de destino e retomada automatica de reproducao via MPC-HC.

---

## 2. Requisitos Funcionais

1. **Listagem da temporada** com capas, sinopse traduzida em PT-BR e horario de lancamento.
2. **Selecao pelo usuario** dos animes a acompanhar (Watchlist), permitindo configurar modo de acompanhamento, perfil de qualidade, grupo preferido e idioma de legenda desejado.
3. **Agendamento e busca automatica no Nyaa** disparados conforme a janela de transmissao/simulcast do episodio.
4. **Download via torrent** integrado ao qBittorrent via WebUI API (modo Zero-Config gerenciado ou avancado manual).
5. **Check-in de informacoes de transmissao:** total de episodios previstos, deteccao de atrasos (delays) e filtragem de episodios de recapitulacao (recaps `.5`).
6. **Pos-processamento de legenda sob demanda:** inspecao do arquivo baixado e acionamento automatico do **TradutorLegendas26** (processo independente via CLI Headless com `MKVToolNix`) caso o episodio nao contenha legenda no idioma preferido do usuario.
7. **Reproducao integrada e controle de episodios assistidos:** abertura do episodio pronto diretamente pela interface do ACE utilizando o player **MPC-HC (`clsid2/mpc-hc`)**, retomada automatica do exato segundo onde o usuario parou e marcacao automatica de episodio assistido (`>= 85%`).

---

## 3. Especificacao Tecnica por Requisito

### 3.1 Listagem da temporada, capas e horarios

| Fonte | Papel na Arquitetura | Pontos Fortes | Limitacoes |
|---|---|---|---|
| **AniList (GraphQL)** | Catalogo Primario | Gratuita, estavel, leitura sem chave; fornece capas em alta resolucao, `airingSchedule` (timestamp UTC), sinopse, estudio, titulos oficiais, `synonyms` e personagens. | Nao detalha atrasos de simulcast de ultima hora com tanta granularidade quanto o AnimeSchedule. |
| **AnimeSchedule.net** | Preparado para Enriquecimento | Horarios de streaming/simulcast precisos e flags explicitas de `is_delayed` e `is_recap`. | Rotas completas da API v3 exigem autenticacao/chave. |

### 3.2 Selecao e estrategia de agendamento (Polling com Backoff)

- **Conversao de fuso:** todos os horarios sao armazenados internamente em UTC e convertidos na camada de apresentacao para o fuso local do usuario.
- **Janela de varredura inteligente e bloqueio de episodios futuros:**
  1. **Carencia pos-exibicao (30 min):** todo episodio so e liberado para busca apos `AiringAtUtc + 30 minutos` (`Formatadores.EpisodioLiberadoParaBusca` em `Ace.Domain`), reduzindo tentativas vazias antes dos releases de *simulcast* e respeitando o calendario nos modos `Padrao`, `Faixa` e `OnDemand`.
  2. **Guarda e auto-cura:** `PipelineEpisodiosService` e `GerenciadorPlayerService` bloqueiam ou rebaixam episodios ainda nao liberados para `AGUARDANDO_EXIBICAO`, enquanto `CatalogoWatchlistService` reconcilia datas futuras na sincronizacao e os cards mantem o botao desabilitado como **"Aguardando Exibição"**.
  3. **Backoff progressivo de busca:** primeiros 30 minutos a cada 5 min; de 30 min a 2 horas a cada 15 min; apos 2 horas a cada 60 min ate o timeout de 48 horas.
- **Otimizacao de rede (Batch RSS):** uma unica consulta ao feed RSS geral da categoria de animes no Nyaa retorna os ultimos 75 lancamentos para verificacao simultanea.
- **Estados do episodio:** `AguardandoExibicao`, `NaJanelaDeBusca`, `Baixando`, `TraduzindoLegenda`, `ProntoParaAssistir`, `EmAndamento`, `Assistido`, `Erro`.

### 3.3 Busca no Nyaa e filtragem

- **Canal primario:** Nyaa RSS (`https://nyaa.si/?page=rss&q=...&c=1_2&f=0`).
- **Regras de selecao (`SearchProfile` + `SeletorReleasesService` + `ReleaseParser`):**
  - Grupos preferidos (ex.: `SubsPlease`, `Erai-raws`, `Judas`), resolucao (`1080p`, `720p`) e codec (`x264`, `x265`/`HEVC`).
  - Preferencia opcional por pacotes de temporada (`PreferirBatch`), priorizacao de releases `PT-BR`/`Multi-Sub` sobre `English-Sub`/`English Dub`, validacao estrita de temporada e queries direcionadas por episodio.
  - Verificacao de episodio ja baixado e reuso de pacotes Batch ativos/concluidos com cache intra-ciclo no Nyaa.

### 3.4 Download, Batches Seletivos e protecao de arquivos em Seed

- **WebUI API (`IDownloaderPort` / `QBittorrentWebUiAdapter`):** nenhuma biblioteca torrent embutida no processo; controle completo via HTTP WebUI.
- **Suporte a Pacotes de Temporada (Batches) e Prioridade Seletiva:**
  - `BatchFileResolver` mapeia cada episodio ao seu arquivo exato ignorando extras (`NCOP`, `NCED`, `OP`, `ED`, `PV`, `CM`, `OVA`, `Extras/`, `Specials/`) e recaps `.5` conforme `RecapPolicy`.
  - Nos modos `OnDemand` e `Faixa`, apenas os arquivos da janela/faixa ativa recebem prioridade `1` (`0` nos demais), avancando junto com `GerenciadorOnDemandService`.
  - Torrents com `TorrentHash` compartilhado entre multiplos episodios sao protegidos contra exclusao acidental, e `ReconciliadorBatchLocalService` reconcilia pastas locais sem tocar arquivos em seeding.
- **Protecao de Seeding e Hardlink NTFS (`WindowsNtfsFileSystemAdapter`):**
  - Pos-processamento dispara somente quando o torrent atinge `progress == 1.0` e estado em seed (`uploading`, `stalledUP`, `queuedUP`, `pausedUP`).
  - Para releases com legenda PT-BR nativa (`ORIGINAL_PT`), o ACE cria um **hardlink NTFS atomico** na Biblioteca (com fallback para copia entre volumes distintos). Para releases traduzidos (`TDL`), o arquivo final (`<nome>_PT-BR.mkv`) e gravado diretamente na pasta da Biblioteca.
  - Pastas temporarias ficam isoladas em `<nome_biblioteca>_temp_downloads` (ou `ACE_TEMP_DOWNLOADS_DIR`), enquanto `OtimizadorBibliotecaService`, `LimpezaOrfaosService` e `MigradorBibliotecaService` cuidam de deduplicacao, limpeza segura e migracao da Biblioteca.

### 3.5 Reproducao de Video e Controle de Progresso via MPC-HC

- **Descoberta (`DetectorFerramentas`):** pasta customizada, pasta portatil `bin/mpc-hc/`, instalacao padrao do sistema ou `PATH`.
- **Disparo e monitoramento (`MpcHcWindowsAdapter` + `MpchcRegistryConfigurator`):**
  - Inicia `mpc-hc64.exe` com `/play /start <playback_position_ms>` sem janela intermediaria.
  - Monitora Web Interface local (`http://127.0.0.1:13579/variables.html`, loopback) e utiliza fallback no Registro HKCU / INI ao encerrar o player.
  - Se `position / duration >= 0.85`, marca automaticamente `IsWatched = true`; abaixo disso, salva posicao e exibe `Continuar (MM:SS)`.

---

## 4. Mitigacao da Variacao de Titulos ("Anime Title Hell")

1. **Mapeamento rico na origem:** `anilist_id`, `title_romaji`, `title_english`, `title_native` e `synonyms` salvos no SQLite.
2. **Tabela local de Aliases:** aliases customizados por obra via **Perfil do Anime**.
3. **Parsing deterministico (`ReleaseParser` + `ReleaseSanitizacao`):** isolando grupo, titulo, episodio, temporada/cour, resolucao e flags de audio/legenda, removendo tokens tecnicos antes do matching.
4. **Propagacao de identidade para o Tradutor:** envio de `--anime-title` e `--anilist-id` diretamente ao `TradutorLegendas26`.

---

## 5. Arquitetura (.NET 10 + Avalonia 12)

O aplicativo combina apresentacao **Zero-GUI** (`Ace.Presentation`) + Views Avalonia 12 (`Ace.Desktop`) com **Arquitetura Hexagonal** e Records/Value Objects imutaveis (`Ace.Domain`):

```text
+-------------------------------------------------------------------+
|  View (Avalonia 12): src/Ace.Desktop/                             |
|  Views/Modals .axaml + CoverBitmapCache + TrayNotificationAdapter |
+---------------------------------+---------------------------------+
                                  | DTOs + IAppControllerPort / ViewModels
                                  v
+-------------------------------------------------------------------+
|  Presentation Zero-GUI: src/Ace.Presentation/                     |
|  MainWindowViewModel, Presenters, Reducers, ThemeTokens, Mocks    |
+---------------------------------+---------------------------------+
                                  |
                                  v
+-------------------------------------------------------------------+
|  Core / Services: src/Ace.Services/ + src/Ace.Ports/ + Ace.Domain |
|  AgendadorCiclos, Pipeline, Batches, Player, Storage, AppEvents   |
+----+--------------+---------------+-----------------+-------------+
     |              |               |                 |
     v              v               v                 v             v
+----------+  +-----------+  +-------------+  +---------------+  +------------+
| Metadata |  |  Indexer  |  | Downloader  |  | PostProcessor |  |   Player   |
|   Port   |  |   Port    |  |    Port     |  |     Port      |  |    Port    |
+----+-----+  +-----+-----+  +------+------+  +-------+-------+  +-----+------+
     |              |               |                 |                |
     v              v               v                 v                v
  AniList         Nyaa         qBittorrent       TdlCliSidecar      MPC-HC
  GraphQL      RSS Adapter       WebUI             Adapter         Windows
  Adapter                       Adapter         (Subprocess CLI)   Adapter
```

Portas de infraestrutura complementares (`IRepositoryPort`, `IConfigStorePort`, `ICoverCachePort`, `ISeasonCachePort`, `ISynopsisCachePort`, `ISynopsisTranslatorPort`, `IFileSystemPort`, `ISystemLauncherPort`, `IToolInstallerPort`, `IManagedQBittorrentPort`, `IUpdaterPort`, `INotificationPort`, `IAdapterFactoryPort`) desacoplam persistencia SQLite WAL, configuracoes `.env` + `preferencias.json`, instaladores Winget/GitHub e utilitarios do Windows, com conformidade verificada por `tests/Ace.Architecture.Tests/`.

---

## 6. Integracao Independente com o TradutorLegendas26

- O **ACE** e o **TradutorLegendas26** permanecem em **repositorios e executaveis totalmente independentes**, comunicando-se via contrato formal de linha de comando (`IPostProcessorPort` -> `TdlCliSidecarAdapter`), detalhado em [docs/especificacoes/contrato_cli_tradutorlegendas26.md](../especificacoes/contrato_cli_tradutorlegendas26.md).
- O `TdlCliSidecarAdapter` injeta automaticamente o diretorio do `MKVToolNix` (`mkvmerge.exe`) no `PATH` do processo filho, aplica `PYTHONUTF8=1` e `PYTHONIOENCODING=utf-8` com `CreateNoWindow = true`, e mantem suporte opcional a `TradutorPythonPath` caso o usuario aponte manualmente para um script `TradutorLegendas26.py` externo.

---

## 7. Decisoes Fechadas e Estado Atual (`v2.0.0-rc.1`)

1. **Stack e Empacotamento:**
   - **C# / .NET 10 (`net10.0`)** com `TreatWarningsAsErrors=true` e **Avalonia 12.2.1** (`Ace.Desktop`).
   - Distribuicao exclusivamente `--onedir` self-contained `win-x64` (`PublishSingleFile=false`) via [packaging/publish_dotnet.ps1](../../packaging/publish_dotnet.ps1) e [packaging/ace_setup.iss](../../packaging/ace_setup.iss) (Inno Setup 6 com `PrivilegesRequired=lowest`), preservando `LICENSES/THIRD_PARTY_NOTICES.txt` e dados do usuario (`.env`, `preferencias.json`, `ace.db*`, `Biblioteca/`, `cache_capas/`, `logs/`, `bin/`, `qbittorrent_profile/`).
2. **Retrocompatibilidade de Dados:**
   - `AcePaths` e `EnvJsonConfigStore` preservam abertura direta de `omnime.db` quando `ace.db` ainda nao existe e leem variaveis legadas `OMNIME_*` como fallback de `ACE_*`.
   - O esquema SQLite (`PRAGMA user_version = 1`) e validado continuamente contra `tests/Fixtures/ace_v1_9_fixture.db` em `Ace.Adapters.Tests`.
3. **Diagnostico e Modo Offline:**
   - `ACE.exe --check` e `ACE.exe --mock-check` executam diagnostico completo sem abrir janela grafica; `ACE.exe --mock` abre a interface Avalonia com `MockAppController` e dados deterministicos offline.
4. **Qualidade e Governanca:**
   - Esteira GitHub Actions em [.github/workflows/tests.yml](../../.github/workflows/tests.yml) (build Release, suíte xUnit completa e smoke `--check` / `--mock-check`) e [.github/workflows/release-dotnet.yml](../../.github/workflows/release-dotnet.yml) para publicacao de releases `v2.*`.
   - Cutover limpo concluido na branch `feat/ace` com remocao completa do codigo, testes e scripts Python/PySide6 legados, protegido pelo teste de arquitetura `RepositorioNaoContemCodigoPythonLegado`.
