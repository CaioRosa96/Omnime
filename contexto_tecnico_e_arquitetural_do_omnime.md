# Omnime - Contexto Tecnico e Arquitetural (CONTEXTO.md)

Documento de memoria tecnica do projeto **Omnime**. Consolida o escopo, as decisoes arquiteturais fechadas, os contratos de integracao e os riscos mapeados. Este arquivo e a fonte de verdade para desenvolvedores e agentes de IA e deve ser atualizado conforme as decisoes forem confirmadas.

Status: **Arquitetura Base Definida / Pronto para Prototipacao (MVP)**.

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
- **Janela de varredura inteligente:**
  1. Caso o horario de *simulcast* seja conhecido, o scheduler aguarda 10 minutos apos o horario de streaming. Caso apenas o horario de TV japonesa (`JST`) esteja disponivel, aguarda 45 minutos apos a exibicao.
  2. **Backoff progressivo de busca:**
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
  - Verificacao de episodio ja baixado (idempotencia por hash/episodio) para impedir downloads duplicados.

### 3.4 Download e protecao de arquivos em Seed

- **Decisao consolidada:** Abstrair o cliente de torrent pela porta `DownloaderPort`, utilizando o **qBittorrent via WebUI API** (`qbittorrent-api`) como implementacao padrao. Nao embutir `libtorrent` no processo Python.
- **Cuidado operacional critico (File Lock em Seeding):**
  - Enquanto o torrent estiver ativo em *seeding* no qBittorrent, o sistema operacional mantem handles abertos no arquivo `.mkv` original.
  - O Omnime somente deve disparar o pos-processamento quando o estado do torrent confirmar 100% de conclusao de disco (`progress == 1.0` e estado em `uploading`, `stalledUP`, `queuedUP` ou `pausedUP`).
  - O arquivo original na pasta de downloads do qBittorrent **nunca deve ser sobrescrito ou excluido** pelo pos-processador enquanto estiver em seed. O arquivo final traduzido deve ser gerado com sufixo (`<nome>_PT-BR.mkv`) diretamente no diretorio final da biblioteca de midia do usuario (`--output-dir`).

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

## 5. Arquitetura (MVC Desktop + Portas, Adaptadores e Dominio por Composicao)

O aplicativo combina a arquitetura **MVC Desktop Standalone** do `TradutorLegendas26` na camada de apresentacao com **Arquitetura Hexagonal (5 Portas e Adaptadores)** e **Value Objects imutaveis** (`@dataclass(frozen=True, slots=True)`) no nucleo.

```
+-------------------------------------------------------------------+
|  View: InterfaceGrafica (omnime/interface.py + omnime/ui/*)       |
|  CustomTkinter + Pillow (CTkImage) - Zero logica de negocio/rede  |
+---------------------------------+---------------------------------+
                                  | Callbacks / DTOs (self.after)
                                  v
+-------------------------------------------------------------------+
|  Controller: ControladorApp (omnime/controlador.py)               |
+---------------------------------+---------------------------------+
                                  |
                                  v
+-------------------------------------------------------------------+
|  Model / Core: OrquestradorOmnime (omnime/orquestrador.py)        |
|  Scheduler com Backoff + Maquina de Estados + Repositorio SQLite  |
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
  (+TMDB)      (+Prowlarr)     (WebUI API)      (Subprocess CLI)  (clsid2/exe)
```

### 5.1 As Cinco Portas (`typing.Protocol`)
- **`MetadataPort`:** Consulta calendarios, metadados de obras e atualizacoes de episodios (`AniListAdapter`, `AnimeScheduleAdapter`; futuro `TmdbAdapter`).
- **`IndexerPort`:** Realiza buscas por releases via RSS/API e retorna candidatos normalizados (`NyaaRssAdapter`; futuro `ProwlarrAdapter`).
- **`DownloaderPort`:** Enfileira magnets/torrents, consulta progresso e verifica conclusao de I/O (`QBittorrentAdapter`).
- **`PostProcessorPort`:** Inspeciona trilhas de midia local e executa enriquecimento/traducao de legendas (`TradutorLegendasCliAdapter`).
- **`PlayerPort`:** Abre episodios no player local com retomada de timestamp, monitora a posicao reproduzida e aplica a regra de episodio assistido (`MpcHcAdapter`).

### 5.2 Dominio por Composicao (Sem Heranca Profunda)
Em vez de arvores rigidas de heranca (`MediaItem -> AnimeSeason -> ...`), que quebram em casos hibridos como Filmes de Anime ou OVAs:
- **`MediaIdentity` (Value Object):** `media_id`, `external_ids` (AniList, MAL, TMDB), `canonical_title`, `aliases`, `media_type` (`ANIME_TV`, `ANIME_MOVIE`, `SERIES`, `MOVIE`).
- **`SearchProfile` (Value Object):** `preferred_groups`, `resolution`, `codec`, `target_subtitle_lang`, `recap_policy`.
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
3. **Cenario A (Ja possui legenda no idioma de destino, exit code `2`):** O Omnime vincula/copia o arquivo para a biblioteca final e marca o episodio como `Pronto para Assistir`.
4. **Cenario B (Traducao executada com sucesso, exit code `0`):** O `TradutorLegendas26` gera o `.mkv` remuxado na pasta da biblioteca, retorna o JSON estruturado no `stdout` e o Omnime registra `processed_file_path` no SQLite marcando como `Pronto para Assistir`.
5. **Reproducao:** O usuario clica em `Assistir` no card do Omnime; o `MpcHcAdapter` abre o video no `mpc-hc64.exe`, acompanha o tempo assistido e salva onde parou ou marca como `Assistido`.

---

## 7. Decisoes Fechadas para o MVP

1. **Aplicacao Desktop Standalone (Sem Servidor Web / Sem Tela Preta em Producao):**
   - **Linguagem e UI:** Python 3.11+ com **CustomTkinter** + **Pillow (`CTkImage`)**, seguindo a mesma arquitetura MVC, paleta de temas (`omnime/ui/tema.py`) e empacotamento `PyInstaller --windowed` (`packaging/build.py` + `iniciar.bat`) do `TradutorLegendas26`.
   - **Ambiente de Desenvolvimento vs. Usuario Final:** Durante o desenvolvimento (`iniciar.bat` / terminal), o console permanece visivel para diagnostico completo junto a gaveta retratil de logs no `FooterView`. Na distribuicao final (`--windowed`), o aplicativo abre diretamente a janela grafica sem nenhuma tela preta de terminal.
   - **Estrategia de Performance Visual no CustomTkinter:** Divisao da Grade Semanal em abas por dia da semana (`Seg` a `Dom` + `Minha Watchlist`), renderizando apenas ~6 a 10 cards por aba, aliada a cache em disco de capas redimensionadas (`cache_capas/`) carregadas em background via `ThreadPoolExecutor`.
2. **Fonte de Calendario e Metadados:**
   - **AniList GraphQL** (`airingSchedule`) como base imediata sem necessidade de chave de API, preparado para receber chave opcional do **AnimeSchedule API v3**.
3. **Contrato com TradutorLegendas26:**
   - **CLI Headless via `subprocess`** com `creationflags=subprocess.CREATE_NO_WINDOW` no Windows, leitura de `exit code` padronizado e payload JSON na saida padrao.
4. **Player Local e Controle de Progresso:**
   - **MPC-HC (`clsid2/mpc-hc`)** via `PlayerPort` (`MpcHcAdapter`), com Web Interface local estritamente em `127.0.0.1:13579` e fallback via Registro/INI.
5. **Persistencia Local:**
   - **SQLite 3 em modo WAL** (`PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;`) com `timeout=30.0`, garantindo concorrencia segura entre o loop do scheduler, o monitoramento do player e a interface grafica.
6. **Politica Padrao para Recaps e Delays:**
   - Episodios `.5` (recaps) ignorados por padrao na progressao principal; atrasos tratam-se via *backoff progressivo* na janela de busca RSS.
7. **Seguranca e Configuracao:**
   - Credenciais do qBittorrent, chaves opcionais e caminhos locais armazenados em `.env` / configuracao local fora do controle de versao, validados na inicializacao.

---

## 8. Proximos Passos de Implementacao

1. **No repositorio `TradutorLegendas26`:** Implementar o entrypoint CLI (`tradutor/cli.py`) expondo o modo `--headless` conectado ao `OrquestradorTraducoes` existente, com suporte a `--output-dir`, `--anime-title` e `--anilist-id`, e testes unitarios cobrindo os codigos de retorno (`0` a `5`).
2. **No repositorio `Omnime` — Back-end (Antigravity):**
   - Inicializar estrutura de pacotes (`omnime/domain`, `omnime/ports`, `omnime/repositories`, `omnime/adapters`, `omnime/services`, `omnime/controlador.py`, `omnime/orquestrador.py`).
   - Implementar os Value Objects de dominio, `ReleaseParser` e o repositorio SQLite WAL.
   - Implementar e testar isoladamente os 5 adaptadores: `AniListAdapter`, `NyaaRssAdapter`, `QBittorrentAdapter`, `TradutorLegendasCliAdapter` e `MpcHcAdapter`.
3. **No repositorio `Omnime` — Front-end (Argon Web + Integracao MVC):**
   - Desenvolver os componentes `CustomTkinter` (`omnime/ui/` e `omnime/interface.py`) aderindo rigorosamente ao contrato de DTOs e metodos definido em `especificacao_interface_mvc_customtkinter_omnime.md`.
