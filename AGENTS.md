# Contexto e Instrucoes para Agentes de IA (AGENTS.md)

Este documento centraliza a memoria tecnica, decisoes arquiteturais, regras de dominio e convencoes operacionais para desenvolvedores e agentes atuando no repositorio **ACE (Acervo Central de Entretenimento)**.

---

## 1. Decisoes Arquiteturais (ADRs Resumidas)

- **Padrao Arquitetural:** Arquitetura Hexagonal (Portas e Adaptadores) combinada a camada de apresentacao Zero-GUI (`Ace.Presentation`), implementada em **C# / .NET 10** com **Avalonia 12.2.1** (`Ace.Desktop`).
- **Stack Tecnologica:** `.NET 10` (`net10.0`, `LangVersion=latest`, `Nullable=enable`, `TreatWarningsAsErrors=true` em [Directory.Build.props](Directory.Build.props)), `Avalonia 12.2.1` + `SkiaSharp`, `Microsoft.Data.Sqlite` em modo WAL com migracoes versionadas (`PRAGMA user_version`), `xUnit` e `Inno Setup 6`.
- **Organizacao em Projetos (`ACE.sln`):**
  - `src/Ace.Domain/`: Value Objects imutaveis, enums, `InfoVersao`, `Formatadores`, `ReleaseParser`, `ReleaseSanitizacao` e `BatchFileResolver`. Zero dependencias de infraestrutura ou UI.
  - `src/Ace.Ports/`: Interfaces hexagonais (`IMetadataPort`, `IIndexerPort`, `IDownloaderPort`, `IPostProcessorPort`, `IPlayerPort`, `IRepositoryPort`, `IConfigStorePort`, `IManagedQBittorrentPort`, `IFileSystemPort`, `INotificationPort`, `IUpdaterPort`, `IToolInstallerPort`, etc.). Referencia apenas `Ace.Domain`.
  - `src/Ace.Services/`: Servicos de dominio e aplicacao (`PipelineEpisodiosService`, `CoordenadorCicloPipelineService`, `CoordenadorBatchesService`, `CoordenadorBibliotecaService`, `GerenciadorPlayerService`, `GerenciadorQBittorrentService`, `GerenciadorOnDemandService`, `LimpezaOrfaosService`, `MigradorBibliotecaService`, `OtimizadorBibliotecaService`, `ReconciliadorBatchLocalService`, `SubstituicaoPtService`, `TradutorSinopsesService`, `StorageStatsService`). Referencia apenas `Ace.Domain` e `Ace.Ports`.
  - `src/Ace.Presentation/`: 100% Zero-GUI e sem I/O (`MainWindowViewModel`, `ViewModels/`, presenters, contratos de UI, `MockAppController`, `ThemeTokens`, `ShortcutsCatalog`). Referencia apenas `Ace.Domain` e `Ace.Ports`.
  - `src/Ace.Adapters.Persistence/`: `SqliteRepository`, `SqliteSchema`, `AcePaths`, `EnvJsonConfigStore` (`.env` + `preferencias.json` sem mutar variaveis globais e mantendo fallback retrocompativel para `omnime.db` e chaves `OMNIME_*`), `LocalCoverCacheAdapter`, `SeasonCacheStore`, `SynopsisCacheStore`.
  - `src/Ace.Adapters.Integrations/`: `AniListGraphQlAdapter`, `NyaaRssAdapter`, `QBittorrentWebUiAdapter`, `GoogleTranslateAdapter`, `GithubReleaseAdapter`.
  - `src/Ace.Adapters.System/`: `TdlCliSidecarAdapter` (subprocesso CLI headless com suporte opcional a `TradutorPythonPath` para `TradutorLegendas26.py` externo), `MpcHcWindowsAdapter`, `MpchcRegistryConfigurator`, `QBittorrentProcessManager`, `QBittorrentIniManager`, `QBittorrentPbkdf2`, `DetectorFerramentas`, `WindowsNtfsFileSystemAdapter`, `WindowsSystemLauncher`, `WingetCliAdapter`, `OnedirUpdateHelper`, `AceFileLogger`.
  - `src/Ace.Desktop/`: Composition Root em `Program.cs` (`--check`, `--mock-check`, `--mock`, `--tema`) + `RealAppController` + Views/Modals Avalonia `.axaml`, `CoverBitmapCache` (LRU 250 bitmaps, `Bitmap.DecodeToWidth`) e `TrayNotificationAdapter`.
- **Arquitetura Sidecar (Mera Agregacao GPL / LGPLv3):**
  - Utilitarios externos (`qBittorrent`, `MPC-HC`, `TradutorLegendas26`, `MKVToolNix`) executam exclusivamente em processos separados (`bin/` ou sistema operacional).
  - Publicacao obrigatoriamente self-contained `--onedir` com `PublishSingleFile=false` e preservacao de `LICENSES/THIRD_PARTY_NOTICES.txt`.
- **Empacotamento e Auto-Atualizacao Segura (`packaging/publish_dotnet.ps1` + `packaging/ace_setup.iss`):**
  - Gera distribuicao `dist/dotnet/ACE/` (`ACE.exe`, `LICENSES/`, `.env.example`, `bin/LEIA-ME.txt`), `ACE-v{versao}-win64.zip`, `ACE-v{versao}-Setup.exe` (`PrivilegesRequired=lowest`) e `SHA256SUMS.txt` validado, além de executar smoke `--mock-check` e `--check`.
  - Nunca copiar `.env`, `preferencias.json`, `*.db*` ou `*.pdb` no pacote distribuido.
- **Modo Desenvolvedor (`ACE_DEV_MODE`):**
  - Desativado por padrao; alternavel em **Configuracoes -> Geral** e aplicado ao vivo. Oculta metadados tecnicos (`AniList ID`, `EpisodeId`, `Hash`, `Retries`), `Ferramentas Dev`, console `INFO`/`DEBUG`, `Resetar Erro` e `Forcar Busca Futura` do usuario comum.
- **O que NAO fazer (guardado por Fitness Functions em `tests/Ace.Architecture.Tests/`):**
  - `Ace.Domain`, `Ace.Ports`, `Ace.Services` e `Ace.Presentation` nunca podem referenciar `Avalonia`, `Microsoft.Data.Sqlite` ou `System.Net.Http`.
  - `Ace.Presentation` e `Ace.Desktop` respeitam o teto de **250 linhas** por arquivo `.cs` / `.axaml`.
  - `TreatWarningsAsErrors=true` e `PublishSingleFile=false` sao obrigatorios.
  - Nenhum codigo Python legado (`.py` na raiz, `src/`, `tests/` ou `packaging/`) pode ser reintroduzido no repositorio (`RepositorioNaoContemCodigoPythonLegado`).
  - Nao sobrescrever arquivos em seeding no qBittorrent; manter downloads temporarios isolados e usar hardlink NTFS atomico na Biblioteca.

---

## 2. Conceitos e Regras de Dominio (Glossario Vivo)

- **Value Objects de Dominio (`src/Ace.Domain/Models.cs` e `CatalogModels.cs`):** `MediaIdentity`, `SearchProfile` (`ModoDownload`, `PreferirBatch`, `RecapPolicy`), `ReleaseCandidate`, `TorrentFileEntry`, `TrackedEpisode`, `TorrentStatus`, `TrackedMedia`, `SeasonCatalogEntry`, `PostProcessRequest`, `PostProcessResult`, `PlayerSessionStatus`, `ResultadoLimpezaSobrasDisco`, `ResultadoMigracaoBiblioteca`, `ResultadoReconciliacaoBatch`.
- **Anime Title Hell e Blindagem de Releases (`ReleaseParser` e `ReleaseSanitizacao`):** titulos em Romaji, Ingles, algarismos romanos (`II`..`X`) e sinonimos do AniList; remocao previa de tokens tecnicos (`DDP 2.0`, `AAC 2.0`, `5.1`, `H.264/H.265`, `10bit`, anos, aliases pos-`|`); validacao estrita de temporada e pontuacao priorizando `PT-BR` e `Multi-Sub` sobre `English-Sub` e `English Dub`.
- **Suporte Nativo a Batches (`BatchFileResolver`, `CoordenadorBatchesService`, `ReconciliadorBatchLocalService`):** batches nunca casam como episodio unico; arquivos sao mapeados deterministicamente ignorando extras (`NCOP`, `NCED`, `OP`, `ED`, `PV`, `CM`, `OVA`, `Extras/`, `Specials/`); prioridade seletiva no qBittorrent em `OnDemand` e `Faixa`; protecao de `torrent_hash` compartilhado contra exclusao acidental.
- **Politica de Recaps (`.5`):** episodios `.5` sao ignorados por padrao na contagem sequencial principal.
- **Maquina de Estados do Episodio:**
  `AGUARDANDO_EXIBICAO` -> `NA_JANELA_DE_BUSCA` -> `BAIXANDO` -> `TRADUZINDO_LEGENDA` -> `PRONTO_PARA_ASSISTIR` -> `EM_ANDAMENTO` -> `ASSISTIDO`.
- **Check-in de Reproducao:** progresso >= `85%` (`LIMIAR_ASSISTIDO_RATIO`) marca automaticamente o episodio como assistido (`IsWatched = true`).
- **Carencia Pos-Exibicao (30 min) e Bloqueio de Futuros:** episodio so e liberado para busca quando `AiringAtUtc + 30 min <= agoraUtc`, com auto-cura na sincronizacao (`CatalogoWatchlistService`) e botao desabilitado como **"Aguardando Exibicao"** no card.

---

## 3. Gotchas e Armadilhas Superadas (Anti-Fragilidade)

1. **Concorrencia SQLite WAL e Esquema v1:** conexoes isoladas com `PRAGMA busy_timeout=30000; PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;`, `SemaphoreSlim` nas escritas criticas e preservacao de compatibilidade com bancos `omnime.db` (`tests/Fixtures/ace_v1_9_fixture.db` validado em `SqliteRepositoryTests`).
2. **File Lock de Torrents em Seed no Windows:** pos-processamento inicia apenas em `progress == 1.0` e estado em seed. Para `ORIGINAL_PT`, cria **hardlink NTFS atomico** via `WindowsNtfsFileSystemAdapter` (com fallback para copia entre volumes); para traduzidos, o `TradutorLegendas26` grava diretamente na Biblioteca.
3. **Subprocessos Sidecar UTF-8 sem Janela:** chamadas CLI externas (`TradutorLegendas26`, `mkvmerge`, `winget`, `mpc-hc64`) usam `CreateNoWindow = true` e `PYTHONUTF8=1` / `PYTHONIOENCODING=utf-8` no ambiente filho do tradutor.
4. **qBittorrent Zero-Config Isolado:** perfil `--profile` em `qbittorrent_profile/`, loopback `127.0.0.1:18080`, `PBKDF2-HMAC-SHA512` no `qBittorrent.ini` e senha armazenada apenas no `.env`.
5. **Convencoes de Codificacao (`perfil_caio`):** comentarios, docstrings XML, textos de UI e documentacao em Portugues do Brasil, zero emojis em `.md`, arquivos `Presentation`/`Desktop` <= `250` linhas.

---

## 4. Comandos Uteis

```powershell
# Compilar Release (0 warnings obrigatorio)
dotnet build ACE.sln --configuration Release

# Executar toda a suite xUnit
dotnet test ACE.sln --configuration Release --no-build --verbosity minimal

# Diagnostico e modo mock offline
dotnet run --project src/Ace.Desktop --configuration Release -- --check
dotnet run --project src/Ace.Desktop --configuration Release -- --mock-check
dotnet run --project src/Ace.Desktop --configuration Release -- --mock

# Gerar pacote portatil, Setup.exe e SHA256SUMS.txt
pwsh -NoProfile -ExecutionPolicy Bypass -File packaging\publish_dotnet.ps1 -OutputRoot dist\dotnet -ComInstalador
```

---

## 5. Mapa da Documentacao

- [README.md](README.md): visao geral, instalacao, comandos e recursos do usuario final.
- [CHANGELOG.md](CHANGELOG.md): historico versionado de mudancas e decisoes concluidas.
- [docs/README.md](docs/README.md): indice central da documentacao tecnica sob `docs/`.
- [docs/arquitetura/CONTEXTO.md](docs/arquitetura/CONTEXTO.md): contexto arquitetural completo, contratos hexagonais e estado da versao atual.
- [docs/arquitetura/CUTOVER_RC_ACE_V2.md](docs/arquitetura/CUTOVER_RC_ACE_V2.md): protocolo de homologacao RC e checklist final da `v2.0.0`.
