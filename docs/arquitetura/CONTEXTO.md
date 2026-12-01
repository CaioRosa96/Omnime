# Omnime - Contexto Tecnico e Arquitetural (CONTEXTO.md)

Documento de memoria tecnica do projeto **Omnime**. Consolida o escopo, as decisoes arquiteturais fechadas, os contratos de integracao e os riscos mapeados. Este arquivo e a fonte de verdade para desenvolvedores e agentes de IA e deve ser atualizado conforme as decisoes forem confirmadas.

Status: **v1.9.0 — Assistente Inicial 4/4, MKVToolNix, Gestao de Armazenamento, Linguagem Humana e Instalador Windows**.

---

## 1. Visao Geral

Aplicativo desktop central de gerenciamento de multimidia (Media PVR) que automatiza o ciclo ponta a ponta: descobrir lancamentos da temporada, acompanhar episodios, buscar torrents, gerenciar downloads, validar metadados de transmissao, acionar o pos-processamento de traducao de legendas e acompanhar a reproducao no player.

- **Escopo inicial (MVP):** animes de temporada.
- **Escopo futuro (arquitetura preparada):** filmes, series e outras midias.
- **Diferencial:** fluxo visual baseado em grade semanal de lancamentos (estilo AnimeSchedule) com automacao completa apos a selecao do usuario, integrando traducao automatica resiliente com protecao de contexto (glossarios via AniList) quando o release nao possui legenda no idioma de destino e retomada automatica de reproducao via MPC-HC.

---

## 2. Requisitos Funcionais

1. **Listagem da temporada** com capas, sinopse e horario de lancamento (referencia visual: https://animeschedule.net/).
2. **Selecao pelo usuario** dos animes a acompanhar (Watchlist), permitindo configurar perfil de qualidade, grupo preferido e idioma de legenda desejado.
3. **Agendamento e busca automatica no Nyaa** (https://nyaa.si/) disparados conforme a janela de transmissao/simulcast do episodio.
4. **Download via torrent** integrado ao qBittorrent via WebUI API.
5. **Check-in de informacoes de transmissao:** total de episodios previstos, deteccao de atrasos (delays) e filtragem de episodios de recapitulacao (recaps).
6. **Pos-processamento de legenda sob demanda:** inspecao do arquivo baixado e acionamento automatico do **TradutorLegendas26** (processo independente via CLI Headless) caso o episodio nao contenha legenda no idioma preferido do usuario.
7. **Reproducao integrada e controle de episodios assistidos:** abertura do episodio pronto diretamente pela interface do Omnime utilizando o player **MPC-HC (`clsid2/mpc-hc`)**, retomada automatica do exato segundo onde o usuario parou e marcacao automatica de episodio assistido.

---

## 3. Especificacao Tecnica por Requisito

### 3.1 Listagem da temporada, capas e horarios

| Fonte | Papel na Arquitetura | Pontos Fortes | Limitacoes |
|---|---|---|---|
| **AniList (GraphQL)** | Catalogo Primario | Gratuita, estavel, leitura sem chave; fornece capas em alta resolucao, `airingSchedule` (timestamp UTC), sinopse, estudio, titulos oficiais, `synonyms` e personagens. | Nao detalha atrasos de simulcast de ultima hora com tanta granularidade quanto o AnimeSchedule. |
| **AnimeSchedule.net** | Enriquecedor de Calendario | Horarios de streaming/simulcast precisos e flags explicitas de `is_delayed` e `is_recap`. | Rotas completas da API v3 exigem autenticacao/chave. |
| **Jikan (MAL)** | Fallback Secundario | API REST simples sem autenticacao. | Rate limits mais restritos. |

**Decisao consolidada:**
- **MVP imediato:** AniList GraphQL (`Page.media` + `airingSchedule`) como fonte primaria autossuficiente para metadados, sinonimos e timestamps UTC de exibicao.
- **Enriquecimento:** Adaptador complementar para AnimeSchedule focado em horarios de *simulcast* (streaming legendado) e sinalizacao de *delays/recaps*.

### 3.2 Selecao e estrategia de agendamento (Polling com Backoff)

O horario de exibicao na TV japonesa (`JST Broadcast`) nao coincide com a disponibilidade do release no Nyaa, pois grupos como *SubsPlease* e *Erai-raws* dependem do lancamento em plataformas de *simulcast* (que ocorre tipicamente de 30 a 90 minutos apos a TV japonesa).

- **Conversao de fuso:** Todos os horarios sao armazenados internamente em UTC e convertidos na camada de apresentacao para o fuso local do usuario.
- **Janela de varredura inteligente e bloqueio de episodios futuros:**
  1. **Carencia pos-exibicao (30 min):** Todo episodio so e liberado para busca apos `airingAt + 30 minutos` (`CARENCIA_POS_EXIBICAO_MINUTOS = 30` em `omnime/domain/formatadores.py`), reduzindo tentativas vazias antes dos releases de *simulcast* e respeitando o `airing_schedule` nos modos `PADRAO`, `FAIXA` e `ON_DEMAND`.
  2. **Guarda e auto-cura:** O `PipelineEpisodiosService` e o `GerenciadorPlayerService` bloqueiam ou rebaixam episodios ainda nao liberados para `AGUARDANDO_EXIBICAO`, enquanto o `CatalogoWatchlistService` reconcilia datas futuras na sincronizacao (incluindo obras de 2 cours fora da estacao atual via `AniListAdapter.obter_calendario_obra`) e o `CardEpisodio` mantem o botao desabilitado como **"Aguardando Exibição"**.
  3. **Backoff progressivo de busca:**
     - Primeiros 30 minutos da janela: consulta a cada **5 minutos**.
     - De 30 minutos a 2 horas: consulta a cada **15 minutos**.
     - Apos 2 horas (atraso nao anunciado): consulta a cada **60 minutos** ate encontrar ou atingir o timeout de 48 horas.
- **Otimizacao de rede (Batch RSS):** Uma unica requisicao ao feed RSS geral da categoria de animes no Nyaa retorna os ultimos 75 lancamentos, permitindo verificar simultaneamente todos os animes que estao na janela de espera sem multiplicar requisicoes HTTP.
- **Estados visuais do episodio:** `Aguardando Exibicao`, `Na Janela de Busca`, `Baixando`, `Traduzindo Legenda`, `Pronto para Assistir`, `Em Andamento`, `Assistido`, `Atrasado/Erro`.

### 3.3 Busca no Nyaa e filtragem

- **Canal primario:** Nyaa RSS (`https://nyaa.si/?page=rss&q=...&c=1_2&f=0`). Leve, estruturado em XML e imune a alteracoes visuais de DOM.
- **Regras de selecao por anime (`SearchProfile`):**
  - Grupos de release priorizados (ex.: `SubsPlease`, `Erai-raws`, `Judas`);
  - Resolucao alvo (`1080p`, `720p`);
  - Codec de video (`x264`, `x265`/`HEVC`);
  - Preferencia opcional por pacotes de temporada (`preferir_batch`, com padrao coerente por modo: ativo em `PADRAO`/`FAIXA` e sob escolha em `ON_DEMAND`), priorizacao de releases `PT-BR`/`Multi-Sub` sobre `English-Sub`/`English Dub`, validacao de temporada (`S02` vs `S01` e `S01-S02`) e fallback com queries direcionadas por episodio (`S02E01`);
  - Verificacao de episodio ja baixado e reuso de pacotes Batch ativos/concluidos (com cache intra-ciclo de buscas no Nyaa) para impedir downloads e requisicoes duplicadas.

### 3.4 Download, Batches Seletivos e protecao de arquivos em Seed

- **Decisao consolidada:** Abstrair o cliente de torrent pela porta `DownloaderPort`, utilizando o **qBittorrent via WebUI API** (`qbittorrent-api`) como implementacao padrao. Nao embutir `libtorrent` no processo Python.
- **Suporte a Pacotes de Temporada (Batches) e Prioridade Seletiva (`ON_DEMAND` / `FAIXA`):**
  - `DownloaderPort` e `QBittorrentAdapter` expoem inspecao granular de arquivos (`listar_arquivos_torrent -> list[TorrentFileEntry]`), controle de prioridade (`definir_prioridade_arquivos` via `torrents_file_priority`), resolucao deterministica por episodio (`obter_arquivo_episodio` via `ResolvedorArquivosBatchService`, ignorando extras/OP/ED/OVA e sem fallback inseguro para o maior arquivo em batches) e validacao de conclusao individual (`esta_concluido_para_processamento(hash, episode_number)`).
  - Nos modos `ON_DEMAND` e `FAIXA`, apenas os arquivos da janela/faixa ativa recebem prioridade `1` (demais arquivos nao concluidos recebem `0`), liberando prioridade `1` nos proximos arquivos do mesmo `torrent_hash` conforme `GerenciadorOnDemand.verificar_e_avancar_janela()` avanca.
  - Torrents com `torrent_hash` compartilhado entre multiplos episodios sao protegidos contra remocao acidental ao cancelar substituicoes individuais, e o utilitario `ReconciliadorBatchLocalService` ("Reconciliar Batch" na Watchlist) reconcilia pastas locais em `_temp_downloads/<anime>/` corrigindo vinculos trocados e atualizando versoes `TDL` para `ORIGINAL_PT` sem modificar arquivos em seeding.
- **Cuidado operacional critico (File Lock em Seeding e Hardlink NTFS):**
  - Enquanto o torrent estiver ativo em *seeding* no qBittorrent, o sistema operacional mantem handles abertos no arquivo `.mkv` original.
  - O Omnime somente deve disparar o pos-processamento quando o estado do torrent confirmar 100% de conclusao de disco (`progress == 1.0` e estado em `uploading`, `stalledUP`, `queuedUP` ou `pausedUP`).
  - O arquivo original na pasta de downloads do qBittorrent **nunca deve ser sobrescrito ou excluido** pelo pos-processador enquanto estiver em seed. Para releases que ja possuem legenda PT-BR nativa (`ORIGINAL_PT`), `vincular_ou_copiar_video_para_biblioteca` cria um **hardlink NTFS atomico** na pasta final da biblioteca (com fallback automatico para `shutil.copy2` quando em volumes/filesystems distintos), consumindo 0 bytes extras, mantendo compatibilidade total com acesso local via SMB/celular e deduplicando inodes na `MigradorBibliotecaService`. Para releases traduzidos (`TDL`), o arquivo final deve ser gerado com sufixo (`<nome>_PT-BR.mkv`) diretamente no diretorio final da biblioteca (`--output-dir`).

### 3.5 Check-in de informacoes (recaps, delays e contagem de episodios)

- **Politica padrao para Recaps (`.5`):** Ignorar por padrao na contagem sequencial principal, evitando que um episodio `06.5` seja confundido com o episodio `07`. Configuravel por anime (`ignorar`, `baixar_separado`).
- **Revalidacao de metadados:** Animes que estreiam sem total de episodios definido (`episodes: null` no AniList) tem seus metadados reconsultados semanalmente ate a confirmacao do total do *cour*.

### 3.6 Reproducao de Video e Controle de Progresso via MPC-HC

O usuario acessa e reproduz os episodios finais diretamente pela plataforma do **Omnime**, utilizando o fork **MPC-HC (`clsid2/mpc-hc`)** por seu suporte nativo a LAV Filters e renderizacao precisa de legendas `.ass` de fansubs (libass / XySubFilter).

- **Localizacao do binario (`mpc-hc64.exe`):** Segue o mesmo padrao de descoberta do `GerenciadorConfig` do `TradutorLegendas26`: pasta customizada configurada pelo usuario, pasta portatil local (`bin/mpc-hc/`), instalacao padrao do sistema (`C:\Program Files\MPC-HC\`) ou `PATH`.
- **Disparo e retomada de reproducao:** O `MpcHcAdapter` inicia o player via `subprocess.Popen` com `creationflags=subprocess.CREATE_NO_WINDOW`, passando o caminho do arquivo final da biblioteca (`processed_file_path`) e as flags nativas `/play /start <playback_position_ms>`.
- **Captura de progresso em background (sem bloquear a UI):**
  - **Mecanismo primario (Tempo real):** Consulta periodica (a cada 2 a 3 segundos enquanto o processo do player estiver ativo) a Web Interface local nativa do MPC-HC (`http://127.0.0.1:13579/variables.html`), obrigatoriamente restrita a loopback (`WebServerLocalhostOnly=1`).
  - **Mecanismo de fallback (Sem rede):** Leitura da chave de registro `HKEY_CURRENT_USER\Software\MPC-HC\MPC-HC\Settings\FilePositions` via `winreg` (ou leitura do arquivo `mpc-hc64.ini` no modo portatil) assim que o processo do player for encerrado.
- **Regra de negocio de check-in:**
  - Se `position / duration < 0.85`: mantem o episodio como `Em Andamento`, persiste `playback_position_ms` e `duration_ms` no SQLite e exibe no card a acao `Continuar (MM:SS)`.
  - Se `position / duration >= 0.85`: marca automaticamente `is_watched = True` (`Assistido`) e destaca o proximo episodio da sequencia.

---

## 4. Mitigacao da Variacao de Titulos ("Anime Title Hell")

Releases de anime frequentemente divergem do padrao ocidental `Nome.S01E01` e alternam entre Romaji, Ingles e abreviacoes de fansub.

1. **Mapeamento rico na origem:** Ao adicionar um anime na Watchlist, o Omnime persiste no SQLite o `anilist_id`, `title_romaji`, `title_english`, `title_native` e toda a lista de `synonyms` retornada pelo AniList.
2. **Tabela local de Aliases:** Suporte a aliases customizados pelo usuario por anime.
3. **Parsing deterministico de releases:** Uso de parser estruturado de nomenclatura de fansubs (`anitomy` / regex especializado) para isolar `[Grupo]`, `Titulo`, `Episodio`, `Temporada/Cour`, `Resolucao` e `[CRC32]`.
4. **Propagacao de identidade para o Tradutor:** Como o Omnime ja conhece a identidade exata do anime no AniList, ele repassa o titulo canonico e o `anilist_id` diretamente ao **TradutorLegendas26**, eliminando a necessidade de o tradutor adivinhar o nome da obra a partir do nome bruto do arquivo `.mkv`.

---

## 5. Arquitetura (Apresentacao Zero-GUI + Portas, Adaptadores e Dominio por Composicao)

O aplicativo combina uma camada de apresentacao desacoplada de toolkit (`omnime/presentation/` + `ControladorApp` composto pelos 7 subcontroladores ISP + fachada `omnime/ui/factory.py` com implementacao nativa exclusiva em `omnime/ui/pyside6/`) com **Arquitetura Hexagonal (Portas e Adaptadores)** e **Value Objects imutaveis** (`@dataclass(frozen=True, slots=True)`) no nucleo.

```
+-------------------------------------------------------------------+
|  View (Qt 6): omnime/ui/pyside6/app.py                            |
|  Humble Views PySide6 (Qt 6) + Pillow - Zero logica/I/O           |
+---------------------------------+---------------------------------+
                                  | DTOs + InterfaceGraficaPort.dispatch
                                  v
+-------------------------------------------------------------------+
|  Presentation Zero-GUI (omnime/presentation/) + Controladores     |
|  Contracts, Presenters, Reducers, Theme Tokens, Mappers           |
+---------------------------------+---------------------------------+
                                  |
                                  v
+-------------------------------------------------------------------+
|  Model / Core: OrquestradorOmnime + Composition Root (bootstrap)  |
|  Scheduler + Maquina de Estados + Eventos tipados (AppEvent)      |
+----+--------------+---------------+-----------------+-------------+
     |              |               |                 |
     v              v               v                 v             v
+----------+  +-----------+  +-------------+  +---------------+  +------------+
| Metadata |  |  Indexer  |  | Downloader  |  | PostProcessor |  |   Player   |
|   Port   |  |   Port    |  |    Port     |  |     Port      |  |    Port    |
+----+-----+  +-----+-----+  +------+------+  +-------+-------+  +-----+------+
     |              |               |                 |                |
     v              v               v                 v                v
  AniList         Nyaa         qBittorrent       TradutorLegendas    MPC-HC
  Adapter      RSS Adapter       Adapter           CliAdapter       Adapter
 (+CoverCache)                   (WebUI API)      (Subprocess CLI)  (clsid2/exe)
```

Portas de infraestrutura complementares (`RepositoryPort`, `ConfigStorePort`, `CoverCachePort`, `SystemLauncherPort`, `ToolInstallerPort`, `AdapterFactoryPort`) desacoplam SQLite WAL, armazenamento `.env` + `preferencias.json` (`EnvJsonConfigStore`), cache de temporada (`SeasonCacheStore`), instaladores sidecar e utilitarios do SO (`omnime/infra/`), com conformidade validada por fitness functions AST em `tests/unit/test_arquitetura_hexagonal_dry.py`.

### 5.1 As Cinco Portas Principais (`typing.Protocol`)
- **`MetadataPort`:** Consulta grade da temporada (`SeasonCatalogEntry`), busca global, identidades, calendarios e capas (`AniListAdapter`).
- **`IndexerPort`:** Realiza buscas por releases via RSS/API e retorna candidatos normalizados (`NyaaRssAdapter`; futuro `ProwlarrAdapter`).
- **`DownloaderPort`:** Enfileira magnets/torrents, consulta `TorrentStatus` individual ou em lote e verifica conclusao de I/O (`QBittorrentAdapter`).
- **`PostProcessorPort`:** Inspeciona trilhas de midia local e executa enriquecimento/traducao de legendas (`TradutorLegendasCliAdapter`).
- **`PlayerPort`:** Abre episodios no player local com retomada de timestamp, monitora a posicao reproduzida e aplica a regra de episodio assistido (`MpcHcAdapter`).

### 5.2 Dominio por Composicao (Sem Heranca Profunda)
Em vez de arvores rigidas de heranca (`MediaItem -> AnimeSeason -> ...`), que quebram em casos hibridos como Filmes de Anime ou OVAs:
- **`MediaIdentity` (Value Object):** `media_id`, `external_ids` (AniList, MAL, TMDB), `canonical_title`, `aliases`, `media_type` (`ANIME_TV`, `ANIME_MOVIE`, `SERIES`, `MOVIE`).
- **`SearchProfile` (Value Object):** `preferred_groups`, `resolution`, `codec`, `target_subtitle_lang`, `recap_policy`.
- **`TrackedMedia` / `SeasonCatalogEntry` / `TorrentStatus` (Value Objects de Fronteira):** Tipagem imutavel entre repositorio SQLite, adaptadores, servicos e camada `presentation/`.
- **`TrackedEpisode` (Entidade de Estado):** `episode_number`, `airing_at_utc`, `status`, `torrent_hash`, `raw_file_path`, `processed_file_path`, `retry_count`, `playback_position_ms`, `duration_ms`, `is_watched`, `last_watched_at_utc`.

---

## 6. Integracao Independente com o TradutorLegendas26

### 6.1 Decisao Arquitetural: Independentes, porem Comunicaveis
O **Omnime** e o **TradutorLegendas26** permanecem em **repositorios e executaveis totalmente independentes**, comunicando-se via contrato formal de linha de comando (`PostProcessorPort` -> `subprocess`):
- Preserva a responsabilidade unica de cada projeto (PVR continuo vs. Pipeline batch de traducao/muxing).
- Evita acoplamento de interface grafica ou dependencias cruzadas.
- Isola falhas de rede (Circuit Breaker do Google Translate) e picos de CPU/disco (`mkvmerge` / `Whisperfile`) em processos filhos efemeros.

### 6.2 Fluxo Ponta a Ponta Automatizado
1. O `QBittorrentAdapter` detecta que o download do arquivo `.mkv` terminou (`progress == 1.0` e estado em seed).
2. O Omnime invoca o `TradutorLegendas26` em modo `--headless` (com `--skip-if-target-exists`, `--output-dir` apontando para a Biblioteca do usuario, `--anime-title` e `--anilist-id`).
3. **Cenario A (Ja possui legenda no idioma de destino, exit code `2`):** O Omnime vincula/copia o arquivo da pasta temporaria irma (`<nome_biblioteca>_temp_downloads` ou `OMNIME_TEMP_DOWNLOADS_DIR`, com suporte retroativo ao `_temp_downloads` legado) para a biblioteca final via hardlink NTFS atomico (com fallback para copia entre volumes) e marca o episodio como `Pronto para Assistir`. Copias antigas identicas podem ser deduplicadas sob demanda via `OtimizadorBibliotecaService` em Config -> Geral.
4. **Cenario B (Traducao executada com sucesso, exit code `0`):** O `TradutorLegendas26` gera o `.mkv` remuxado na pasta da biblioteca, retorna o JSON estruturado no `stdout` e o Omnime registra `processed_file_path` no SQLite marcando como `Pronto para Assistir`.
5. **Reproducao e Limpeza:** O usuario clica em `Assistir` no card do Omnime; o `MpcHcAdapter` abre o video no `mpc-hc64.exe`, acompanha o tempo assistido e salva onde parou ou marca como `Assistido`. Ao excluir um episodio concluido ou remover uma obra da Watchlist, torrents no qBittorrent e arquivos temporarios exclusivos sao removidos preservando batches compartilhados, enquanto o botao `Pasta` abre exclusivamente a Biblioteca.

---

## 7. Decisoes Fechadas para o MVP

1. **Aplicacao Desktop Standalone (Sem Servidor Web / Sem Tela Preta em Producao):**
   - **Linguagem e UI:** Python 3.11+ com camada de apresentacao Zero-GUI (`omnime/presentation/`) e interface nativa **PySide6 (Qt 6)** em `omnime/ui/pyside6/` instanciada via `omnime/ui/factory.py`, com empacotamento `PyInstaller --windowed` (`packaging/build.py` em modo `--onedir` + `LICENSES/` para LGPLv3 no PySide6, junto a `iniciar.bat`).
   - **Ambiente de Desenvolvimento vs. Usuario Final:** Durante o desenvolvimento (`iniciar.bat` / terminal), o console permanece visivel para diagnostico completo junto a gaveta retratil de logs no `FooterQt`. Na distribuicao final (`--windowed`), o aplicativo abre diretamente a janela grafica sem nenhuma tela preta de terminal, com geometria inicial adaptada a resolucao e escala DPI (`calcular_geometria_janela_principal` em `omnime/presentation/geometria.py`) para preservar o rodape visivel acima da barra de tarefas.
   - **Modo Desenvolvedor (`OMNIME_DEV_MODE`):** Desativado por padrao e alternavel ao vivo em `Config -> Geral` (com aba `Integrações` rolavel e rodape contextual). Quando ativo, libera no `FooterQt` o console com seletor `INFO`/`DEBUG` e `Limpar Console`, `Pasta de Logs`, `Ferramentas Dev` (`ModalFerramentasDevQt` com atalhos para banco/cache, limpeza de cache de temporada/capas com confirmacao inline e diagnostico sem credenciais), metadados tecnicos nos cards e as acoes `Resetar Erro` e `Forçar Busca (Dev)` restritas a esse modo.
   - **Estrategia de Performance Visual no PySide6:** Divisao da Grade Semanal em abas por dia da semana (`Seg` a `Dom` + `Todos` + `Minha Watchlist`), com diff in-place, cache de cards por ID e paginacao de `24` itens com botao **Carregar mais**. Capas em `cache_capas/` sao baixadas com `requests.Session` thread-local (HTTP Keep-Alive, `4` workers, gravacao atomica `.tmp` via `CoverCacheAdapter` e deduplicacao em voo) e decodificadas/redimensionadas em background pelo `CarregadorCapas` / `CarregadorCapasQt` (`ThreadPoolExecutor` + ajuste DPI + cache LRU de `250` entradas). A busca usa debounce de `200ms`/`500ms`, a ponte Qt (`_PonteSinaisQt`) despacha callbacks cross-thread sem polling, o `FooterQt` limita o console a `400` linhas, o `QBittorrentAdapter` consulta torrents ativos em lote (`obter_status_torrents_em_lote`) e a watchlist carrega episodios em consulta unica (`listar_episodios_agrupados`).
2. **Fonte de Calendario e Metadados:**
   - **AniList GraphQL** (`airingSchedule`) como base imediata sem necessidade de chave de API, preparado para receber chave opcional do **AnimeSchedule API v3**.
3. **Contrato com TradutorLegendas26:**
   - **CLI Headless via `subprocess`** com `creationflags=subprocess.CREATE_NO_WINDOW` e `env` forcando `PYTHONUTF8=1` e `PYTHONIOENCODING=utf-8` no Windows, leitura de `exit code` padronizado e payload JSON na saida padrao.
4. **Player Local e Controle de Progresso:**
   - **MPC-HC (`clsid2/mpc-hc`)** via `PlayerPort` (`MpcHcAdapter`), com Web Interface local estritamente em `127.0.0.1:13579` e fallback via Registro/INI.
5. **Persistencia Local:**
   - **SQLite 3 em modo WAL** (`PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;`) com `timeout=30.0`, garantindo concorrencia segura entre o loop do scheduler, o monitoramento do player e a interface grafica.
6. **Politica Padrao para Recaps e Delays:**
   - Episodios `.5` (recaps) ignorados por padrao na progressao principal; atrasos tratam-se via *backoff progressivo* na janela de busca RSS.
7. **Seguranca e Configuracao:**
   - Credenciais do qBittorrent, chaves opcionais e caminhos locais armazenados em `.env` / configuracao local fora do controle de versao, validados na inicializacao.

---

## 8. Estado Atual e Evolucao (v1.9.0)

1. **Assistente Inicial Bloqueante 4/4, MKVToolNix, Limpeza Segura de Sobras e Instalador Windows (v1.9.0):**
   - `WizardConfiguracaoInicialQt` e `wizard_inicial_presenter.py`: janela inicia bloqueada no assistente de 3 etapas (pasta + 3 perfis iniciais -> checklist 4/4 com opcoes individuais por ferramenta e preparo automatico -> conclusao) travando agendador e grade ate que `qBittorrent`, `MPC-HC`, `TradutorLegendas` e `MKVToolNix` estejam prontos; sondagem TCP rapida de loopback no `QBittorrentAdapter` e correcao de `QFont::setPointSize(-1)` no boot.
   - Suporte integral Sidecar ao `MKVToolNix` (`DetectorFerramentas.detectar_mkvtoolnix`, instalacao Winget, injecao de `PATH` em `TradutorLegendasCliAdapter` e suporte em `ControladorFerramentas`).
   - `LimpezaOrfaosService` + `ArmazenamentoControllerPort` + `storage_presenter.py` + `PainelLimpezaSobrasQt`: resumo deduplicado de disco em **Config -> Geral**, ocultacao contextual da migracao legada, painel inline com 2 checkboxes independentes protegendo ativos/batches por caminho/inode/`torrent_hash` e revisao de linguagem em PT-BR.
   - `packaging/omnime_setup.iss` + `packaging/inno_installer.py`: instalador Windows `Omnime-v1.9.0-Setup.exe` (`PrivilegesRequired=lowest`, PT-BR, `--onedir` sem `--add-binary`, protecao de dados locais) integrado em `packaging/build.py --pacote-release --com-instalador` e `.github/workflows/release.yml` com manifesto `SHA256SUMS.txt` multi-artefato.
2. **Qualidade, CI/CD, Governanca AST e Decomposicao Estrutural (v1.8.0 / v1.8.1):**
   - Esteira GitHub Actions em `.github/workflows/tests.yml` (executando `ruff`, `mypy`, `pytest` com `pytest-cov --cov-branch` e gate automatizado de `>= 85%` de linhas e `>= 65%` de branches no nucleo nao-GUI, `tests/e2e` e `Omnime.py --check`) e `.github/workflows/release.yml` (build sidecar `--onedir`, validacao LGPLv3/SHA-256 e publicacao em tags `v*`), alem de suite smoke E2E deterministica em `tests/e2e/` e blindagem da auto-atualizacao (`controlador_atualizacao.py` e `aplicador_atualizacao.py` com `100%` de branches).
   - Eliminacao dos 5 shims legados e fechamento dos 6 vazamentos de `omnime.infra` via novas portas (`SeasonCachePort` e `SynopsisCachePort`), expansao das fitness functions AST (`TestMetricasCoesaoAst`, isolamento de `domain/`, bloqueio de `os.getenv`/`environ`, conformidade `isinstance` em todas as portas e fakes), endurecimento de `[tool.ruff.lint]` com `CC <= 12` (`pyproject.toml`), protecao contra estouro de `MAX_PATH` em nomes de pastas de obras longas (`sanitizar_nome_pasta`) e decomposicao ISP/SRP de `ControladorApp` (`ControladorDiagnostico`, `ControladorEventos`) e `OrquestradorOmnime` (`CoordenadorCicloPipelineService`, `CoordenadorBibliotecaService`, `GerenciadorQBittorrentService`).
3. **Verificador e Auto-Atualizador Seguro + Primeira Release Compilada (`UpdaterPort`, `verificador_atualizacao.py`, `aplicador_atualizacao.py`, `controlador_atualizacao.py`, `BannerAtualizacaoQt`):**
   - Verificacao silenciosa opcional no boot (`OMNIME_VERIFICAR_ATUALIZACOES`) e manual na aba **Sobre** para Omnime e `TradutorDeLegendas` em `bin/`, com validacao **SHA-256** obrigatoria, restricao HTTPS a hosts oficiais do GitHub, staging anti-ZipSlip e substituicao `--onedir` com backup/rollback quando `sys.frozen=True` (ou link para GitHub Releases quando em codigo-fonte).
   - Empacotamento oficial via `packaging/build.py --pacote-release --com-instalador` gerando `dist/Omnime/Omnime.exe`, `LICENSES/` (LGPLv3 + terceiros), `Omnime-v1.9.0-win64.zip`, `Omnime-v1.9.0-Setup.exe` e `SHA256SUMS.txt`.
3. **Onboarding 1-Clique, Progressive Disclosure e MPC-HC Zero-Config (`onboarding_presenter.py`, `BannerOnboardingQt`, `SecaoExpansivelQt`, `mpchc_registro.py`):**
   - Faixa inicial nao-bloqueante exibindo checklist dos 3 servicos essenciais com acao unica `preparar_todos_servicos()` e persistencia `OMNIME_ONBOARDING_DISPENSADO` em `preferencias.json`.
   - Secoes avancadas recolhidas por padrao na aba Geral, nos cartoes Sidecar e nos modais de Acompanhamento e Perfil de Anime, alem de configuracao automatica da Web Interface do MPC-HC no Registro HKCU e recuperacao Just-in-Time ("Tentar Novamente" em `ERRO` e prompt inline para player ausente).
4. **qBittorrent Zero-Config, Perfil Isolado e Diagnostico Inteligente (`omnime/infra/qbittorrent_*.py`, `GerenciadorQBittorrentService`, `QBittorrentAdapter`):**
   - Modo Automatico Gerenciado com `--profile=<pasta>` em `qbittorrent_profile/`, gravacao atomica de `qBittorrent.ini` sem `configparser` (`[LegalNotice] Accepted=true`, loopback `127.0.0.1:18080`, `WebUI\UseUPnP=false`, `StartMinimized=true`), geracao de senha aleatoria e hash `PBKDF2-HMAC-SHA512`, auto-start serializado com cooldown, encerramento gracioso via `app_shutdown()` e modo avancado retrocompativel.
   - `QBittorrentAdapter.diagnosticar_conexao()` distingue `NAO_INSTALADO`, `OFFLINE_RECUSADO`, `AUTH_INVALIDA`, `IP_BANIDO`, `TIMEOUT` e `PORTA_OUTRO_SERVICO`, e o `PipelineEpisodiosService` preserva `retry_count` quando o downloader esta offline.
5. **Integracao CLI com `TradutorLegendas26`:** `TradutorLegendasCliAdapter` executa o processo filho via CLI Headless (`--headless`, `--output-dir`, `--anime-title`, `--anilist-id`, `PYTHONUTF8=1`) com tratamento completo dos codigos de retorno (`0` a `5`) descrito em `docs/especificacoes/contrato_cli_tradutorlegendas26.md`.
6. **Nucleo Hexagonal e Coordenadores de Contexto (`omnime/domain`, `omnime/ports`, `omnime/infra`, `omnime/repositories`, `omnime/adapters`, `omnime/services`, `omnime/bootstrap.py`, `omnime/events.py`):**
   - Value Objects imutaveis (`MediaIdentity`, `SearchProfile`, `ReleaseCandidate`, `TrackedEpisode`, `TrackedMedia`, `TorrentStatus`, `SeasonCatalogEntry`, `PlayerSessionStatus`, `DiagnosticoConexaoDownloader`, etc.).
   - `OrquestradorOmnime` composto por coordenadores de contexto dedicados (`CatalogoWatchlistService`, `CoordenadorCicloPipelineService`, `CoordenadorBibliotecaService`, `GerenciadorPlayerService`, `GerenciadorQBittorrentService`).
   - Persistencia SQLite 3 WAL com migracoes versionadas por `PRAGMA user_version` e configuracoes desacopladas em `EnvJsonConfigStore` (`.env` + `preferencias.json`) sem mutacao continua de `os.environ`.
   - Adaptadores isolados (`AniListAdapter` + `CoverCacheAdapter`, `GoogleTranslateAdapter`, `NyaaRssAdapter`, `QBittorrentAdapter`, `TradutorLegendasCliAdapter`, `MpcHcAdapter`) montados no Composition Root (`omnime/bootstrap.py`), com `InfoVersao` (`omnime/versao.py`) atuando como Fonte Unica da Verdade para versao, titulo e URLs.
7. **Camada de Apresentacao Zero-GUI, Subcontroladores ISP e Front-end PySide6 (`omnime/presentation/` + `omnime/ui/factory.py`):**
   - Contratos (`InterfaceGraficaPort`, os 7 subprotocolos ISP em `omnime/presentation/protocols.py`, DTOs e `EpisodeUiStatus`), presenters (`qbittorrent_presenter.py`, etc.), tokens de tema e maquinas de estado puros e testaveis sem GUI.
   - `ControladorApp` decomposto nos subcontroladores `ControladorCatalogo`, `ControladorEpisodios`, `ControladorConfiguracao`, `ControladorFerramentas`, `ControladorDiagnostico`, `ControladorAtualizacao` e `DespachanteEventosUI`, injetando apenas as portas ISP necessarias nos paineis e modais de `omnime/ui/pyside6/`.
   - Implementacao exclusiva nativa em PySide6 (Qt 6) isolada em `omnime/ui/pyside6/` com folhas QSS geradas a partir de `TEMAS`, dispatch cross-thread nativo (`_PonteSinaisQt`), `QStackedWidget` por filtro, seletores trimestrais PT-BR (`Jan-Mar`..`Out-Dez`), chips compactos, menu contextual `Mais`, estados vazios orientativos, secao `SecaoQBittorrentQt` com Progressive Disclosure e distribuicao sidecar LGPLv3 (`packaging/build.py --onedir`). Legado CustomTkinter/Tkinter removido na v1.3.0.
