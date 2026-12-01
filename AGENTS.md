# Contexto e Instrucoes para Agentes de IA (AGENTS.md)

Este documento centraliza a memoria tecnica, decisoes arquiteturais, regras de dominio e convencoes operacionais para desenvolvedores e agentes atuando no repositorio **Omnime**.

---

## 1. Decisoes Arquiteturais (ADRs Resumidas)

- **Padrao Arquitetural:** Camada de apresentacao MVC desacoplada de toolkit (`omnime/presentation/` Zero-GUI + `ControladorApp` e subcontroladores + `omnime/ui/factory.py`, com implementacao exclusiva nativa em `omnime/ui/pyside6/`) combinada a Arquitetura Hexagonal (Portas e Adaptadores em `omnime/ports/`, `omnime/adapters/`, `omnime/infra/`, `omnime/repositories/` e Composition Root em `omnime/bootstrap.py`) no nucleo (`OrquestradorOmnime`).
- **Stack Tecnologica:** Python 3.11+, PySide6 (Qt 6), Pillow (`QPixmap`), SQLite 3 em modo WAL com migracoes versionadas (`PRAGMA user_version`), `qbittorrent-api`, `pytest`, `ruff` e `mypy`.
- **Desacoplamento de Front-end (`presentation/` vs `ui/`):**
  - `omnime/presentation/`: 100% Zero-GUI e sem I/O (`contracts.py` com protocolos `InterfaceGraficaPort` usando `dispatch`/`schedule`/`run`/`close`, sub-protocolos de controlador, DTOs e `EpisodeUiStatus`; `mappers.py`; `theme_tokens.py`; `profile_options.py`; `episode_card_presenter.py`; `anime_card_presenter.py`; `watchlist_state.py`; `sidebar_counters.py`; `season_grid_state.py`; `geometria.py`; `diagnostic_formatter.py`).
  - `omnime/ui/pyside6/`: implementacao Humble View em Qt 6 (`app.py` com `InterfaceGraficaQt`, `tema_qss.py` com QSS dinamica por tema, paineis `header.py`, `sidebar.py`, `footer.py`, `grade_semanal.py`, `watchlist.py`, cards e modais). `omnime/ui/__init__.py` atua como fachada lazy sem importar toolkits no boot.
  - `Omnime.py --check` executa diagnostico sem importar `PySide6`.
- **Desacoplamento de Motores, Infraestrutura e Ferramentas:**
  - **Arquitetura Sidecar de Dependencias Externas (Mera Agregacao GPL / LGPLv3):** O executavel principal e empacotado limpo sem `--add-binary`. Utilitarios externos (MPC-HC, TradutorLegendas, MKVToolNix) residem exclusivamente na pasta `bin/` externa ou no sistema operacional. Em builds `pyside6`, `--onefile` e bloqueado e `LICENSES/` e preservado.
  - **Infraestrutura Isolada (`omnime/infra/`):** `paths.py`, `config_store.py` (`EnvJsonConfigStore` sem mutar `os.environ` em runtime, mantendo `.env` + `preferencias.json` sincronizados sem vazar segredos), `season_cache_store.py` (`SeasonCachePort`), `synopsis_cache_store.py` (`SynopsisCachePort`), `mpchc_ini.py`, `mpchc_registro.py`, `qbittorrent_pbkdf2.py`, `qbittorrent_ini.py`, `qbittorrent_process_manager.py`, `system_launcher.py`, `baixador_releases.py`, `instalador_dependencias.py`, `verificador_atualizacao.py` e `aplicador_atualizacao.py`. Os 5 shims legados (`contratos_ui.py`, `mapeadores_ui.py`, `config.py`, `services/baixador_releases.py`, `services/instalador_dependencias.py`) foram removidos.
  - **Verificador e Auto-Atualizador Seguro (`UpdaterPort`):** `VerificadorAtualizacaoGithub` + `AplicadorAtualizacaoOmnime` + `ControladorAtualizacao` validam assinaturas **SHA-256** (`SHA256SUMS.txt` / `asset.digest`), restringem URLs a `https://` de hosts GitHub e aplicam substituicao `--onedir` (quando `sys.frozen=True`) com backup `.bak`, rollback e preservacao total de `.env`, `preferencias.json`, `omnime.db*`, `Biblioteca/` e `bin/`. `packaging/build.py --pacote-release --com-instalador` (com `packaging/inno_installer.py` e `packaging/omnime_setup.iss`) gera distribuicao `--onedir`, `LICENSES/`, `.zip` portatil, instalador `Omnime-v{versao}-Setup.exe` (`PrivilegesRequired=lowest`) e `SHA256SUMS.txt` multi-artefato, mantendo selecao exclusiva do `.zip` no auto-atualizador.
  - **Eventos e Composition Root:** `omnime/events.py` define `AppEvent` tipado (`LogEmitido`, `WatchlistAlterada`, `EpisodioAtualizado`, `CicloConcluido`) e `omnime/bootstrap.py` centraliza a montagem de adaptadores, `ConfigStorePort`, `ManagedQBittorrentPort` e `AdapterFactoryPort`.
  - O **TradutorLegendas26** roda como processo filho isolado via CLI Headless (`subprocess.run` com `CREATE_NO_WINDOW`) com deteccao automatica e injecao de `MKVToolNix` (`mkvmerge.exe`) no `PATH`.
  - O **qBittorrent** e gerenciado exclusivamente via WebUI API (`DownloaderPort`) com sondagem TCP loopback rapida, modo **Zero-Config em perfil isolado** (`--profile=<pasta>`, porta loopback `18080`, `WebUI\UseUPnP=false`, `[LegalNotice] Accepted=true`, hash `PBKDF2-HMAC-SHA512` no `qBittorrent.ini`, senha somente no `.env`, auto-start minimizado e encerramento gracioso via `app_shutdown()`) ou modo avancado manual. Nunca embutir `libtorrent`.
  - **Assistente Inicial Bloqueante e Limpeza Segura de Disco:** `WizardConfiguracaoInicialQt` (`wizard_inicial_presenter.py`) bloqueia a interface e o agendador ate que `4/4` dependencias (`qBittorrent`, `MPC-HC`, `TradutorLegendas`, `MKVToolNix`) estejam prontas; `LimpezaOrfaosService` (`ArmazenamentoControllerPort`, `storage_presenter.py`, `PainelLimpezaSobrasQt`) mede espaco deduplicado por inode e limpa sobras seletivamente protegendo arquivos/inodes ativos e `torrent_hash` compartilhados.
  - O **MPC-HC (`clsid2/mpc-hc`)** e acionado via `subprocess.Popen` com flags nativas `/play /start <ms>`, e seu progresso e monitorado via Web Interface local `127.0.0.1:13579/variables.html` com fallback no Registro do Windows (`winreg`) ou INI portatil (`mpchc_ini.py`).
- **Performance de UI, Capas e Rede:**
  - `CarregadorCapasQt` (`omnime/ui/pyside6/carregador_capas_qt.py`) + `CarregadorCapas` (`omnime/ui/carregador_capas.py`): decodificacao e resize `LANCZOS` ajustado ao fator DPI em `ThreadPoolExecutor` dedicado (`max_workers=2`), com deduplicacao concorrente, cache LRU (`250` entradas) e conversao de `PIL.Image` para `QPixmap` exclusivamente na thread da GUI.
  - `AniListAdapter` + `CoverCacheAdapter` (`omnime/adapters/cover_cache_adapter.py`) + `GoogleTranslateAdapter` (`omnime/adapters/google_translate_adapter.py`) e `ControladorCatalogo`: `requests.Session` thread-local (HTTP Keep-Alive), gravacao atomica (`.tmp` + `os.replace`), pool de `4` workers para capas com deduplicacao em voo (`_capas_em_download`), traducao resiliente sob demanda de sinopses em PT-BR (`TradutorSinopsesService` + `SynopsisCacheStore` com disjuntor e backoff exponencial) e carga inicial do cache em background.
  - `PainelGradeSemanalQt` (filtro local independente do dia, seletores trimestrais PT-BR `Jan-Mar`..`Out-Dez` + ano `1970..ano+1`, ordenacao e sinopse expansivel in-place), `PainelWatchlistQt` (`QStackedWidget` com containers independentes por filtro, chips compactos, menu contextual `Mais`, estado vazio orientativo, recolhimento persistido com resumo de baixados/progresso/espaco deduplicado via `StorageStatsService`, limpeza inline de assistidos e ordenacao), `HeaderQt` (Busca Global dedicada com debounce no `ModalBuscaGlobalQt`), `GestorAtalhosQt` + aba **Atalhos** (`QKeySequenceEdit`), `FooterQt`, `RepositorioSqlite` e `QBittorrentAdapter`: diff por estado, cache de cards por ID, paginacao de `24` itens com botao **Carregar mais**, debounce de busca (`200ms`/`500ms`), limite de `400` linhas no console do rodape, consulta em lote (`obter_status_torrents_em_lote`) e carregamento O(1) da watchlist (`listar_episodios_agrupados`).
  - **Geometria Inicial Dinamica:** `calcular_geometria_janela_principal` (`omnime/presentation/geometria.py`) ajusta a janela principal conforme resolucao disponivel para manter o rodape visivel acima da barra de tarefas sem depender de tela cheia.
- **Modo Desenvolvedor (`OMNIME_DEV_MODE`):**
  - Configuravel via switch em **Config -> Geral** (`ModalConfiguracoesQt` com abas `Geral`, `Integrações` rolavel com botao `Testar Conexão` no qBittorrent, `Atalhos` e `Sobre`, apontando para `https://github.com/CaioRosa96/Omnime`), persistido em `.env` e `preferencias.json` (padrao `false`) e aplicado ao vivo via `set_dev_mode()`.
  - Desabilitado por padrao: oculta botoes de log (`Console de Logs`, `Pasta de Logs`), `Ferramentas Dev` (`ModalFerramentasDevQt`), atalhos de banco/cache, limpeza de cache com confirmacao inline, diagnostico sem segredos, nivel `INFO`/`DEBUG`, metadados tecnicos (`AniList ID`, `ID`, `Retries`, `UTC`, `Hash`), `Resetar Erro` e `Forçar Busca (Dev)` (`forcar_futuro=True`).
- **O que NAO fazer (guardado por Fitness Functions AST em `tests/unit/test_arquitetura_hexagonal_dry.py`):**
  - Proibir `tkinter`, `_tkinter` e `customtkinter` em todo o repositorio `omnime/`, e nao importar `PySide6` fora de `omnime/ui/pyside6/`.
  - Nao importar `omnime.adapters`, `omnime.repositories`, `GerenciadorConfig` ou mutar/ler `os.environ`/`os.getenv` em `presentation/`, `ui/`, `controlador*.py`, `services/` ou `orquestrador.py`, nem importar `omnime.infra` em `services/`, `controlador*.py`, `ports/` ou `orquestrador.py`.
  - Respeitar o teto de complexidade ciclomática `CC <= 12` (`ruff C901`) e os limites de métodos públicos em fachadas verificados por `TestMetricasCoesaoAst`.
  - Nao chamar rede, SQLite ou subprocessos em `presentation/` ou `ui/`.
  - Nao copiar `.env` em `packaging/build.py`.
  - Nao sobrescrever arquivos em seeding na pasta do qBittorrent.
  - Nao utilizar `pip install` global; usar apenas o `venv/` local.

---

## 2. Conceitos e Regras de Dominio (Glossario Vivo)

- **Value Objects de Dominio (`omnime/domain/models.py` e `catalog_models.py`):** `MediaIdentity`, `SearchProfile` (com `preferir_batch: Optional[bool]`), `ReleaseCandidate` (com metadados de batch e flags de legenda/audio), `TorrentFileEntry`, `TrackedEpisode`, `TorrentStatus`, `TrackedMedia`, `SeasonCatalogEntry`, `PostProcessRequest`, `PostProcessResult`, `PlayerSessionStatus`, `ResultadoMigracaoBiblioteca`, `ResultadoReconciliacaoBatch` — imutaveis (`@dataclass(frozen=True, slots=True)`) com colecoes congeladas defensivamente (`MappingProxyType` e `tuple`).
- **Anime Title Hell e Blindagem de Releases (`ReleaseParser` e `release_sanitizacao.py`):** Titulos em Romaji, Ingles, algarismos romanos (`II`..`X`) e sinonimos mapeados do AniList, com remocao previa de numeros tecnicos (`DDP 2.0`, `AAC 2.0`, `5.1`, `H.264/H.265`, `10bit`, anos, aliases pos-`|`), validacao estrita de temporada (`S02` vs `S01`, aceitando multi-temporada `S01-S02`) e pontuacao priorizando `PT-BR` (`+35`) e `Multi-Sub` (`+25`) sobre `English-Sub` exclusivo (`-10`) e `English Dub` exclusivo (`-30`).
- **Suporte Nativo a Batches (`ResolvedorArquivosBatchService`, `CoordenadorBatchesService` e `ReconciliadorBatchLocalService`):**
  - Batches (`01-13`, `S02E01-E13`, `[Batch]`, `Complete`, `S02` sem `E##`, `S01-S02`) nunca casam como episodio unico em `ranquear_melhor_release`.
  - `ResolvedorArquivosBatchService` mapeia cada episodio ao seu arquivo exato ignorando extras (`NCOP`, `NCED`, `OP`, `ED`, `PV`, `CM`, `OVA`, `Extras/`, `Specials/`) e recaps `.5` conforme `RecapPolicy`, retornando `None` quando o episodio alvo nao consta num torrent com `>= 2` videos (sem fallback para o maior `.mkv`).
  - No pipeline, buscas sao agrupadas por `anilist_id` com cache intra-ciclo do Nyaa, reuso automatico de batch ativo/concluido, fan-out seguro por episodio, prioridade seletiva de arquivos (`torrents_file_priority`: `1` na janela/faixa ativa e `0` nos demais em `ON_DEMAND` e `FAIXA`, avancando junto com `GerenciadorOnDemand`), protecao contra exclusao de `torrent_hash` compartilhado e acao **"Reconciliar Batch"** na Watchlist sem tocar arquivos em seeding.
- **Politica de Recaps (.5):** Episodios `.5` sao ignorados por padrao na numeracao sequencial do cour, evitando adiantar falsamente a contagem principal.
- **Maquina de Estados do Episodio:**
  `AGUARDANDO_EXIBICAO` -> `NA_JANELA_DE_BUSCA` -> `BAIXANDO` -> `TRADUZINDO_LEGENDA` -> `PRONTO_PARA_ASSISTIR` -> `EM_ANDAMENTO` -> `ASSISTIDO`.
- **Regra de Check-in de Reproducao:** Progresso >= 85% (`LIMIAR_ASSISTIDO_RATIO`) marca automaticamente o episodio como assistido (`is_watched = True`).
- **Regra de Carencia Pos-Exibicao (30 min) e Bloqueio de Futuros:** Um episodio so e liberado para busca quando `airing_at_utc + CARENCIA_POS_EXIBICAO_MINUTOS (30)` <= `agora_utc` (`episodio_liberado_para_busca` em `omnime/domain/formatadores.py`). A regra rege `PADRAO`, `FAIXA` e `ON_DEMAND` (`GerenciadorOnDemand`), guarda e rebaixa episodios prematuros no `PipelineEpisodiosService` e ao desmarcar assistido no `GerenciadorPlayerService`, aplica auto-cura de datas na sincronizacao (`CatalogoWatchlistService`, incluindo obras de 2 cours via `AniListAdapter.obter_calendario_obra`) e mantem o botao desabilitado como **"Aguardando Exibição"** no `CardEpisodio`.

---

## 3. Gotchas e Armadilhas Superadas (Anti-Fragilidade)

1. **Concorrencia no SQLite WAL:**
   Conexoes isoladas com `PRAGMA busy_timeout=30000;`, `PRAGMA journal_mode=WAL;`, `PRAGMA synchronous=NORMAL;`, protecao de escrita com `threading.RLock()` e controle de esquema via `PRAGMA user_version` (`SCHEMA_VERSION`).
2. **File Lock de Torrents em Seed no Windows:**
   O arquivo so pode ser inspecionado ou traduzido quando o torrent alcancar `progress == 1.0` e estado em seed (`uploading`, `stalledUP`, `queuedUP`, `pausedUP`). Para episodios `ORIGINAL_PT`, o Omnime disponibiliza o video na biblioteca via **hardlink NTFS atomico (`os.link` + `os.replace`)** com fallback automatico para `shutil.copy2` entre volumes distintos (deduplicando inodes na migracao e em `OtimizadorBibliotecaService` via SHA-256), e o arquivo remuxado pelo tradutor (`TDL`) e gravado diretamente na biblioteca — nunca substituindo o arquivo original em seed. Por padrao, torrents/downloads temporarios residem na pasta irma `<nome_biblioteca>_temp_downloads` (ou em `OMNIME_TEMP_DOWNLOADS_DIR`, mantendo compatibilidade com o legado `_temp_downloads`), e a exclusao de episodios/obras remove torrents e sobras temporarias apenas quando nenhum outro episodio ativo compartilha o mesmo `torrent_hash` ou `raw_file_path`, enquanto o botao **Pasta** sempre abre a Biblioteca.
3. **Thread-Safety na Interface Grafica:**
   Atualizacoes vindas de threads em segundo plano atravessam `InterfaceGraficaPort.dispatch(callback)` e `schedule(delay_ms, callback)`: em `InterfaceGraficaQt` (`omnime/ui/pyside6/app.py`), `_PonteSinaisQt` transporta callbacks via Qt Signal para o loop principal nativo.
4. **Isolamento e Encoding UTF-8 de Processos e Logs:**
   Todas as chamadas `subprocess` para executaveis externos (`TradutorLegendas26.exe`, `mkvmerge`, etc.) contem `creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0`. No `TradutorLegendasCliAdapter`, o ambiente filho recebe `PYTHONUTF8="1"` e `PYTHONIOENCODING="utf-8"`. O `logger.py` usa `NullHandler()` no import e ativa arquivos de log somente via `setup_logger()` no boot.
5. **Convencoes de Codificacao e Documentacao (`perfil_caio`):**
   Docstrings, comentarios e documentacao em Portugues do Brasil, sem emojis, com classes coesas e arquivos com teto recomendado de ~200 linhas.

---

## 4. Convencoes e Comandos Uteis

- **Ativacao do Ambiente Virtual:**
  ```powershell
  .\venv\Scripts\Activate.ps1
  ```
- **Execucao dos Testes Unitarios:**
  ```powershell
  .\venv\Scripts\pytest.exe tests\unit -v
  ```
- **Validacao Estatica (Lint e Tipos):**
  ```powershell
  .\venv\Scripts\ruff.exe check omnime tests packaging Omnime.py
  .\venv\Scripts\mypy.exe omnime
  ```
- **Inicializacao e Diagnostico da Aplicacao (v1.9.0):**
  ```powershell
  .\venv\Scripts\python.exe Omnime.py --check
  .\venv\Scripts\python.exe Omnime.py
  ```

---

## 5. Mapa da Documentacao

- [README.md](README.md): visao geral, instalacao, comandos e recursos do usuario final.
- [CHANGELOG.md](CHANGELOG.md): historico versionado de mudancas e decisoes concluidas.
- [docs/README.md](docs/README.md): indice central da documentacao tecnica sob `docs/`.
- [docs/arquitetura/CONTEXTO.md](docs/arquitetura/CONTEXTO.md): contexto arquitetural completo, contratos hexagonais e historico de decisoes.
