# Histórico de Versões (Changelog)

Todas as mudanças relevantes deste projeto são documentadas neste arquivo, seguindo o padrão [Keep a Changelog](https://keepachangelog.com/pt-BR/1.0.0/) e o esquema de versionamento semântico.

---

## [Não lançado]

### Corrigido
- **Dublados PT-BR:** AnimeFire via API real `https://api.animefire.one` (`/animes/pesquisar?audio=dublado`, `/anime/{id}`, `/episode/{id}`), com fixtures capturadas ao vivo; stream é HLS (.m3u8), não MP4. LegendasBR removida (`legendasbr.com` NXDOMAIN em 1.1.1.1 e 8.8.8.8). Falhas de fonte expostas em `IndexerDubladoComposto.UltimosErros`.

## [2.0.0] - 2026-12-25

### Adicionado
- **Plataforma Nativa em C# / .NET 10 + Avalonia 12.2.1 (`ACE.sln`):**
  - Reescrita completa da aplicação em **Arquitetura Hexagonal** e **Presentation Zero-GUI** distribuída nos projetos `Ace.Domain`, `Ace.Ports`, `Ace.Services`, `Ace.Presentation`, `Ace.Adapters.Persistence`, `Ace.Adapters.Integrations`, `Ace.Adapters.System` e `Ace.Desktop`.
  - Paridade funcional completa com o Omnime `v1.9.0`: Grade Semanal AniList com cache LRU de capas (`CoverBitmapCache`), sinopses traduzidas em PT-BR com seletor de temporada/ano e Busca Global; Watchlist com perfis (`Padrão`, `Sob Demanda`, `Faixa`), batches e substituição automática PT-BR; qBittorrent Zero-Config (`PBKDF2-HMAC-SHA512`) + MPC-HC WebUI/Registro + TradutorLegendas26 CLI Headless + MKVToolNix; Assistente Inicial bloqueante `4/4`; Gestão de Armazenamento (deduplicação, limpeza segura de órfãos e migração da Biblioteca); Atalhos personalizáveis; 4 temas visuais; System Tray; Modo Desenvolvedor e Auto-Atualizador com validação **SHA-256**.
  - Nova identidade visual com logotipo animado (`AceLogoControl`) e micro-animações de ícones na interface desktop.
  - **Segredo Interativo Opcional (Mera Agregação Sidecar):** easter egg retrô oculto acessível pelas barras de pesquisa, com provisionamento 100% sob demanda e verificação criptográfica `SHA-256` em `bin/doom/` (isolado por processo sidecar com `Chocolate Doom 3.1.1` sob `GPLv2` e conteúdo livre `Freedoom: Phase 1` sob `BSD-3-Clause`, mantendo 0 MB extras no instalador e 0% de uso em repouso), documentado em `LICENSES/THIRD_PARTY_NOTICES.txt`.
  - Suíte automatizada **xUnit** completa cobrindo `Ace.Domain.Tests`, `Ace.Services.Tests`, `Ace.Adapters.Tests` (incluindo regressão de esquema com `tests/Fixtures/ace_v1_9_fixture.db`), `Ace.Presentation.Tests`, `Ace.Desktop.Tests`, `Ace.E2E.Tests` e `Ace.Architecture.Tests` (fronteiras hexagonais, teto de 250 linhas em `Presentation`/`Desktop`, `TreatWarningsAsErrors`, `PublishSingleFile=false` e guarda contra código Python legado).
- **Pipeline de Publicação e CI/CD .NET 10:**
  - Script `packaging/publish_dotnet.ps1` e script `packaging/ace_setup.iss` (Inno Setup 6) gerando distribuição self-contained `win-x64` `--onedir`, `ACE-v2.0.0-win64.zip`, `ACE-v2.0.0-Setup.exe`, `SHA256SUMS.txt` e validação smoke `--mock-check` / `--check`.
  - Workflow oficial de release `.github/workflows/release-dotnet.yml` e pipeline de qualidade `.github/workflows/tests.yml` unificado em `.NET 10`.

### Alterado
- **Renomeação Oficial para ACE (Acervo Central de Entretenimento) e Repositório `CaioRosa96/ACE`:**
  - Identidade visual, executável (`ACE.exe`), janela, atalhos, logs, URLs oficiais de release e variáveis `ACE_*` padronizados, mantendo compatibilidade retroativa automática na leitura de `omnime.db`, chaves `OMNIME_*` no `.env` e formato legado de `preferencias.json`.
- **Integração Sidecar do Tradutor:** `TdlCliSidecarAdapter` preserva suporte opcional para apontar manualmente para um script externo `TradutorLegendas26.py` via `TRADUTOR_PYTHON_PATH`.
- Atualização completa de `README.md`, `AGENTS.md`, `docs/README.md`, `docs/arquitetura/CONTEXTO.md` e `docs/arquitetura/CUTOVER_RC_ACE_V2.md`.

### Corrigido
- Adiamento da inicialização automática do qBittorrent em instalações virgens até a conclusão do Assistente Inicial (`GarantirGerenciadoNoBootAsync`).
- Ordenação correta do argumento `/start <ms>` antes de `/play` ao abrir episódios no MPC-HC.
- Correção do link oficial de releases do `TradutorDeLegendas` na aba de Integrações.

### Removido
- **Cutover Limpo do Legado Python / PySide6:**
  - Remoção integral do código-fonte Python (`ace/`, `ACE.py`, `prototipo_interface_ace.py`), dependências e configurações (`requirements.txt`, `pyproject.toml`, `pytest.ini`), suíte de testes Python (`tests/unit/`, `tests/e2e/`, `tests/fakes/`, `tests/conftest.py`), scripts de empacotamento PyInstaller (`packaging/build.py`, `packaging/inno_installer.py`), licença `LICENSES/PySide6-LGPLv3.txt` e workflow legado `.github/workflows/release.yml`, bem como o job Python de `.github/workflows/tests.yml`.

---

## [1.9.0] - 2026-12-01

### Adicionado
- **Assistente de Configuração Inicial Bloqueante (`WizardConfiguracaoInicialQt` + `wizard_inicial_presenter.py`):**
  - Bloqueia o acesso à Grade Semanal/Watchlist e mantém o agendador pausado no boot enquanto as 4 ferramentas essenciais (**qBittorrent**, **MPC-HC**, **Tradutor de Legendas** e **MKVToolNix**) não estiverem prontas (`4/4`).
  - Passo 1 com escolha da pasta da Biblioteca (com espaço livre no disco) e 3 perfis iniciais (**Recomendado**, **Compacto** e **Personalizado**); Passo 2 com progresso automático **Instalar e Preparar Tudo**, opções individuais por ferramenta (`Preparar / Conectar`, `Baixar Portátil`, `Instalar (Winget)`, `Detectar`) e acesso à configuração manual; Passo 3 de conclusão para liberar a interface e sincronizar a temporada.
- **Suporte Completo ao MKVToolNix Sidecar (`detector_ferramentas.py`, `instalador_dependencias.py`, `tradutor_cli_adapter.py`, `controlador_ferramentas.py`):**
  - Detecção automática de `mkvmerge.exe` (portátil em `bin/mkvtoolnix/`, registro ou `PATH`), instalação silenciosa via Winget (`MoritzBunkus.MKVToolNix`), injeção automática no `PATH` do subprocesso tradutor, status real na sidebar/onboarding (`4/4`) e verificação no `Omnime.py --check`.
- **Resumo Vivo de Armazenamento e Limpeza Segura de Sobras (`LimpezaOrfaosService`, `ArmazenamentoControllerPort`, `storage_presenter.py`, `PainelLimpezaSobrasQt`):**
  - Resumo deduplicado por inode em **Config -> Geral** (`Biblioteca`, `Downloads em andamento` sem dupla contagem de hardlinks, `Livre no disco` e contagem de sobras limpáveis) com atualização automática após operações.
  - Fluxo inline não-bloqueante (**Limpar Sobras e Órfãos**) com dois checkboxes independentes (`[x]` sobras de downloads e episódios já assistidos; `[ ]` vídeos na Biblioteca fora da Watchlist atual), proteção estrita de episódios ativos/batches por caminho, inode e `torrent_hash`, tolerância a arquivos em uso (`PermissionError`) e atualização automática no SQLite.
- **Instalador Windows 1-Clique e Pipeline de Release Dual (`packaging/omnime_setup.iss`, `packaging/inno_installer.py`, `.github/workflows/release.yml`):**
  - Geração de `Omnime-v{versao}-Setup.exe` via Inno Setup 6 (`PrivilegesRequired=lowest` em `{localappdata}\Programs\Omnime`, Português do Brasil, atalhos opcionais e preservação integral de `.env`, bancos, `Biblioteca/`, `bin/` e `qbittorrent_profile/` em upgrades) mantendo conformidade LGPLv3/GPL `--onedir` sem `--add-binary`.
  - Nova flag `--com-instalador` em `packaging/build.py` e publicação dual (`Setup.exe`, `.zip` portátil e `SHA256SUMS.txt` multi-artefato) com seleção exclusiva do `.zip` preservada no `VerificadorAtualizacaoGithub`.
- Suítes unitárias dedicadas `tests/unit/test_mkvtoolnix_e_wizard_inicial.py`, `tests/unit/test_limpeza_orfaos_e_qol_armazenamento.py` e `tests/unit/test_instalador_inno_e_release.py`.

### Corrigido
- **Sondagem TCP rápida no `QBittorrentAdapter`:** evita múltiplas esperas longas de timeout quando a WebUI local está fechada, acelerando a resposta inicial do Wizard para menos de 1 segundo em instalações limpas.
- **Proteção contra boot prematuro em instalações virgens:** `ControladorConfiguracao.garantir_qbittorrent_boot()` não inicia nem grava perfil antes do Wizard quando `.env` e `preferencias.json` ainda não existem; `atualizar_status()` não pula o Passo 1 antes da confirmação do usuário.
- Eliminado o aviso de console `QFont::setPointSize: Point size <= 0 (-1)` na inicialização do Qt (`InterfaceGraficaQt`).

### Alterado
- **Revisão Global de Linguagem em PT-BR (QoL):** substituição de termos técnicos em painéis, cartões e modais (`Otimizar Espaço em Disco`, `Vincular Pacote de Episódios`, `Limpar vídeos assistidos`, `Nomes Alternativos`, `Priorizar pacotes completos`, `Endereço Web`, entre outros) e ocultação do botão `Mover Pasta Temporária Antiga` quando `_temp_downloads` não existe.
- Atualização de `InfoVersao.NUMERO` para `1.9.0` e documentação técnica sincronizada (`README.md`, `AGENTS.md`, `docs/README.md`, `docs/arquitetura/CONTEXTO.md` e `packaging/build.py`).

---

## [1.8.1] - 2026-12-01

### Corrigido
- Proteção contra estouro de `MAX_PATH` (260 caracteres no Windows, que causava prefixo `\\?\` e erro `file://?/...` em players como VLC) em `sanitizar_nome_pasta` (`omnime/services/caminhos_pipeline.py`), aplicando limite de 80 caracteres (`LIMITE_NOME_PASTA_WINDOWS`) com corte em limite de palavra + sufixo hash determinístico SHA-256 (`_xxxxxx`) e neutralização de nomes reservados do Windows (`CON`, `PRN`, `AUX`, `NUL`, `COM1`–`COM9`, `LPT1`–`LPT9`).
- Adicionado teste de regressão dedicado em `tests/unit/test_orquestrador.py`.

---

## [1.8.0] - 2026-12-01

### Adicionado
- **Esteira CI/CD no GitHub Actions:**
  - `.github/workflows/tests.yml`: executa `ruff check`, `mypy`, suíte unitária com `pytest-cov --cov-branch`, gate automatizado de cobertura do núcleo não-GUI (`>= 85%` de linhas e `>= 65%` de branches), suíte smoke E2E e diagnóstico headless `Omnime.py --check`.
  - `.github/workflows/release.yml`: acionado em tags `v*` (ou `workflow_dispatch`), valida toda a suíte, confere aderência da tag com `InfoVersao.NUMERO`, compila a distribuição `--onedir` via `packaging/build.py --pacote-release`, valida LGPLv3/`SHA256SUMS.txt`/ausência de `.env` e publica a GitHub Release.
- **Novas Portas Hexagonais e Subcontroladores ISP:**
  - Portas `SeasonCachePort` (`omnime/ports/season_cache_port.py`) e `SynopsisCachePort` (`omnime/ports/synopsis_cache_port.py`), eliminando o acoplamento direto de serviços e controladores com `omnime.infra`.
  - Subcontroladores `ControladorDiagnostico` (`omnime/controlador_diagnostico.py`) e `ControladorEventos` (`omnime/controlador_eventos.py`), além dos coordenadores `CoordenadorCicloPipelineService`, `CoordenadorBibliotecaService` e `GerenciadorQBittorrentService` extraídos de `OrquestradorOmnime`.
- **Cobertura, Fitness Functions AST e Suíte E2E:**
  - Suíte unitária dedicada `tests/unit/test_controlador_atualizacao.py` e reforço completo de `aplicador_atualizacao.py` e `modal_config_sobre.py` (`100%` de branches nos 3 módulos).
  - Suíte `tests/unit/test_decomposicao_controladores_e_orquestrador.py` e expansão das Fitness Functions AST em `tests/unit/test_arquitetura_hexagonal_dry.py` (guarda de `omnime.infra`, isolamento de `omnime/domain/`, validação `@runtime_checkable`/`isinstance` em todas as portas e fakes, bloqueio de `os.getenv`/`os.environ`, consistência documental de versão e `TestMetricasCoesaoAst` com limites de métodos em fachadas).
  - Suíte smoke E2E determinística em `tests/e2e/test_smoke_e2e_ciclo_completo.py` com SQLite em `tmp_path`, carência pós-exibição de 30 minutos e validação headless de `Omnime.py --check`.

### Alterado
- **Desacoplamento ISP na Camada Visual e Redução de Complexidade:**
  - Painéis e modais em `omnime/ui/pyside6/` desacoplados via os 7 sub-protocolos ISP de `omnime/presentation/protocols.py` (`resolver_subcontrolador_isp`).
  - `[tool.ruff.lint]` endurecido no `pyproject.toml` com `B`, `I`, `UP017`, `UP015`, `UP012`, `UP045`, `UP035` e `C901` (`max-complexity = 12`), além de `pytest-cov` em `[project.optional-dependencies].dev` e configuração `[tool.coverage.run]`/`[tool.coverage.report]`.
  - Refatoração de funções complexas (incluindo `inicializar_episodios_obra` e `_sincronizar_episodios_calendario`, reduzidas de `CC 34` para `CC <= 10`) e isolamento de chamadas de rede em `tests/unit/test_controlador_app.py` (reduzindo a suíte unitária para `< 50s`).
- Atualização de `InfoVersao.NUMERO` para `1.8.0` e sincronização da documentação (`README.md`, `AGENTS.md`, `docs/README.md`, `docs/arquitetura/CONTEXTO.md` e `packaging/build.py`).

### Removido
- Remoção integral dos 5 shims legados após migração de todos os consumidores para `omnime/presentation/` e `omnime/infra/`: `omnime/contratos_ui.py`, `omnime/mapeadores_ui.py`, `omnime/config.py`, `omnime/services/baixador_releases.py` e `omnime/services/instalador_dependencias.py`.

---

## [1.7.0] - 2026-11-28

### Adicionado
- **Verificador e Auto-Atualizador Seguro (`Omnime` + `TradutorDeLegendas`):**
  - Nova porta hexagonal `UpdaterPort` (`omnime/ports/updater_port.py`), presenter puro `update_presenter.py` e subcontrolador `ControladorAtualizacao`.
  - Verificador SemVer e manifesto local `.versao.json` em `omnime/infra/verificador_atualizacao.py` consultando GitHub Releases API de forma silenciosa no boot (quando `OMNIME_VERIFICAR_ATUALIZACOES=true`) e sob demanda na aba **Sobre**.
  - Validacao criptografica **SHA-256** obrigatoria (`SHA256SUMS.txt` ou `asset.digest`) via `hmac.compare_digest`, restricao estrita a URLs `https://` de dominios oficiais do GitHub e protecao anti-ZipSlip.
  - Aplicador atomico `--onedir` (`omnime/infra/aplicador_atualizacao.py`) com suporte explicito a `sys.frozen`: realiza staging em pasta temporaria, valida presenca de `Omnime.exe` + `_internal/`, gera helper `.cmd` desacoplado com backup `.bak` e rollback automatico preservando intactos `.env`, `preferencias.json`, `omnime.db*`, `Biblioteca/`, `cache_capas/`, `logs/`, `bin/` e `qbittorrent_profile/`. Em codigo-fonte (`sys.frozen=False`), direciona para a pagina de Releases no navegador.
  - Faixa discreta `BannerAtualizacaoQt` (com opcoes **Atualizar e Reiniciar** / **Ver no GitHub**, **Depois** e **Ignorar versao**), bloco **Atualizacoes** na aba **Sobre** e botao **Atualizar Tradutor** para instalacoes portateis em `bin/`.
- **Conformidade LGPLv3/Sidecar e Empacotamento de Release:**
  - Pasta `LICENSES/` versionada (`PySide6-LGPLv3.txt` e `THIRD_PARTY_NOTICES.txt`).
  - Flag `--pacote-release` em `packaging/build.py` gerando `dist/Omnime/Omnime.exe` (`--onedir`), `dist/Omnime-v1.7.0-win64.zip` (limpo, sem `.env`, bancos ou binarios de terceiros em `bin/`) e `dist/SHA256SUMS.txt`.
- Suites de testes unitarios `tests/unit/test_atualizador_seguro.py` e `tests/unit/test_atualizacao_ui.py`.

### Corrigido
- Corrigida `InfoVersao.URL_TRADUTOR_REPO` para `https://github.com/CaioRosa96/TradutorDeLegendas` e adicionada validacao SHA-256 em `InstaladorDependencias.baixar_tradutor()`.

---

## [1.6.0] - 2026-11-28

### Adicionado
- **Faixa de Primeiro Uso ("Preparar Omnime em 1 Clique")** (`BannerOnboardingQt` + `onboarding_presenter.py`): checklist visual de 3 serviços essenciais (Downloads, Player e Legendas) com botão único **Preparar tudo automaticamente**, atalho para configuração manual e dispensa persistida em `OMNIME_ONBOARDING_DISPENSADO`.
- **MPC-HC Zero-Config no Registro HKCU** (`omnime/infra/mpchc_registro.py`): habilitação automática de `EnableWebServer=1`, `WebServerPort=13579`, `WebServerLocalhostOnly=1` e `RememberFilePos=1` em `HKCU\Software\MPC-HC\MPC-HC\Settings` ao detectar ou instalar MPC-HC do sistema quando fechado.
- Componente reutilizável `SecaoExpansivelQt` para aplicar Progressive Disclosure uniforme nos diálogos de configuração e acompanhamento.
- Recuperação **Just-in-Time**: botão **Tentar Novamente** para usuário comum em episódios com `ERRO` e aviso inline ao clicar em **Assistir** com o MPC-HC ausente, oferecendo instalação portátil em 1 clique.

### Alterado
- **Progressive Disclosure Global** na aba `Geral` (opções avançadas de armazenamento e Modo Desenvolvedor recolhidos por padrão, espaço livre exibido sob a pasta da Biblioteca e botão de migração legada contextual), nos cartões Sidecar (`Instalar automaticamente` em destaque e caminhos/Winget recolhidos) e nos modais de **Acompanhar Anime** e **Editar Perfil** (linguagem orientada ao benefício e correção integral da acentuação PT-BR).
- Coerência de status no rodapé ocioso cobrindo qualquer serviço essencial pendente (`formatar_status_rodape_completo`).
- Atualização de `InfoVersao.NUMERO` para `1.6.0` e documentação técnica.

---

## [1.5.0] - 2026-11-28

### Adicionado
- **Modo Automático Gerenciado (Zero-Config) do qBittorrent** com perfil isolado (`--profile`) em `qbittorrent_profile/`, mantendo configurações e torrents pessoais do usuário intocados.
- Geração automática de senha forte via `secrets` e hash nativo `PBKDF2-HMAC-SHA512` em `omnime/infra/qbittorrent_pbkdf2.py`, com senha armazenada exclusivamente no `.env`.
- Atualizador atômico linha-a-linha de INI do Qt sem `configparser` (`omnime/infra/qbittorrent_ini.py`), garantindo `[LegalNotice] Accepted=true`, `WebUI\Address=127.0.0.1`, `WebUI\UseUPnP=false`, inicialização minimizada na bandeja e porta BitTorrent dedicada.
- Gerenciador de processo e ciclo de vida `QBittorrentProcessManager` (`ManagedQBittorrentPort` em `omnime/infra/qbittorrent_process_manager.py`) com resolução de porta dedicada (`18080..18099`), trava contra corrida no auto-start, cooldown de falha e encerramento limpo via `app_shutdown()`.
- Diagnóstico granular de conexão no `QBittorrentAdapter` (`DiagnosticoConexaoDownloader` e `StatusConexaoDownloader`), diferenciando `NAO_INSTALADO`, `OFFLINE_RECUSADO`, `AUTH_INVALIDA`, `IP_BANIDO`, `TIMEOUT` e `PORTA_OUTRO_SERVICO`.
- Nova seção `SecaoQBittorrentQt` na aba `Integrações` com Progressive Disclosure (**Modo Automático Gerenciado** vs. **Modo Avançado**), botão **Preparar e Conectar Agora** e instalação assistida via Winget (`qBittorrent.qBittorrent`).
- Suíte de testes unitários determinísticos com Fakes em `tests/unit/test_qbittorrent_zero_config.py` e `tests/unit/test_qbittorrent_presenter_e_ui.py`.

### Alterado
- Inferência retrocompatível de `QBITTORRENT_MODO` em `EnvJsonConfigStore` (`.env` legado sem `QBITTORRENT_MODO` assume `avancado`; instalações novas assumem `gerenciado` na porta `18080`) e remoção do fallback hardcoded `"adminadmin"`.
- Detecção portátil de `bin/qbittorrent/qbittorrent.exe` em `DetectorFerramentas`.
- Proteção no `PipelineEpisodiosService` para não consumir `retry_count` quando o downloader estiver offline.
- Diagnóstico passivo no `Omnime.py --check` exibindo modo e código de status do qBittorrent sem disparar o cliente torrent nem importar `PySide6`.
- Atualização de `InfoVersao.NUMERO` para `1.5.0`, `.gitignore`, `.env.example`, `packaging/build.py` e documentação técnica (`README.md`, `AGENTS.md`, `docs/arquitetura/CONTEXTO.md`).

---

## [1.4.0] - 2026-11-28

### Adicionado
- Criação do guia oficial do projeto em `README.md`, deste histórico centralizado em `CHANGELOG.md` e do índice técnico em `docs/README.md`.

### Alterado
- Reorganização estrutural da documentação na raiz movendo `CONTEXTO.md` para `docs/arquitetura/CONTEXTO.md` e o contrato CLI com `TradutorLegendas26` para `docs/especificacoes/contrato_cli_tradutorlegendas26.md` preservando o histórico no Git.
- Atualização de `pyproject.toml` (`readme = "README.md"`), `AGENTS.md` (com Mapa da Documentação), `docs/arquitetura/CONTEXTO.md` e `InfoVersao.NUMERO` (`1.4.0`).

### Removido
- Limpeza de duplicatas preliminares, prompts pontuais, planos já concluídos e especificação legada do antigo front-end CustomTkinter na árvore versionada, mantendo o registro histórico consolidado neste changelog e nos commits anteriores.

---

## [1.3.0] - 2026-11-28

### Alterado
- Consolidação exclusiva do **PySide6 (Qt 6)** em `omnime/ui/pyside6/` como interface gráfica única do Omnime (`BACKENDS_UI_SUPORTADOS = ("pyside6",)` em `omnime/ui/factory.py`).
- Simplificação de `Omnime.py`, `prototipo_interface_omnime.py` e `packaging/build.py` (distribuição `--onedir` em conformidade LGPLv3 sem `--add-binary`).
- Portada a limpeza automática de `entry_tradutor_python` em `omnime/ui/pyside6/modal_config_sidecar.py` quando o executável do Tradutor é alterado manualmente.
- Endurecimento da Fitness Function AST em `tests/unit/test_arquitetura_hexagonal_dry.py` proibindo `tkinter`, `_tkinter` e `customtkinter` em 100% do pacote `omnime/`, além da migração integral da suíte de testes para widgets `*Qt` e camada `omnime/presentation/` Zero-GUI.

### Removido
- Remoção completa do pacote legado `omnime/ui/ctk/`, do shim `omnime/interface.py`, da flag `--ui ctk`, da dependência `customtkinter`, da função `garantir_tcl_tk_windows()`, da chave `"ctk_mode"` em `TEMAS`, do cache `_cache_ctk` e das fixtures Tcl/Tk de `tests/conftest.py`.

---

## [1.2.0] - 2026-11-27

### Adicionado
- Seletor de temporadas na Grade Semanal em Português do Brasil por trimestre (`Jan–Mar`, `Abr–Jun`, `Jul–Set`, `Out–Dez`), com suporte bilíngue no parser em `omnime/presentation/profile_options.py`.
- Botão inline **Testar Conexão** na aba `Integrações` (`ModalConfiguracoesQt`), validando WebUI do qBittorrent sob demanda pela fronteira hexagonal sem salvar `.env` nem registrar credenciais.
- Chips compactos de perfil na Watchlist, menu contextual **Mais** (`Vincular Pacote (Batch)`, `Limpar assistidos`, `Remover da Watchlist`), estados vazios orientativos com CTA para a Grade Semanal e barra de progresso de conclusão na faixa recolhida.
- Atalho contextual **Configurar serviços** na Sidebar quando houver integração ausente ou offline.

### Alterado
- Polimento de textos e acentuação PT-BR em toda a interface PySide6, eliminação de repetição nos títulos de episódios (ex.: `Episódio 08` em vez de `Ep. 08 - Episodio 08`) e destaque visual `Hoje • HH:MM` + borda diferenciada nos cards acompanhados da Grade.
- Ocultação de barra de progresso quando ocioso no rodapé e nos cartões de episódio sem download ou reprodução ativa.

---

## [1.1.1] - 2026-11-27

### Alterado
- Centralização de versão, título e URLs oficiais em `InfoVersao` (`omnime/versao.py`) como Fonte Única da Verdade sincronizada dinamicamente com `pyproject.toml`, janela, logger e diagnóstico.
- Ajuste no carregamento de fontes Qt para eliminar warnings de `QFont` em runtime.

### Corrigido
- Correção de loop na auditoria periódica, tratamento de erros em episódios já marcados como assistidos e resumo conciso de tracebacks em log.

---

## [1.1.0] - 2026-11-27

### Adicionado
- Interface desktop nativa em **PySide6 (Qt 6)** em `omnime/ui/pyside6/` com folhas de estilo QSS dinâmicas (4 temas: `Escuro`, `Clean`, `Alto Contraste` e `MS-DOS Retrô`), ponte cross-thread `_PonteSinaisQt` e containers independentes em `QStackedWidget`.
- Tradução automática e sob demanda de sinopses para PT-BR (`TradutorSinopsesService`, `GoogleTranslateAdapter` e `SynopsisCacheStore` com disjuntor e backoff exponencial).
- Busca Global de animes no AniList (`ModalBuscaGlobalQt`), seletor de temporadas históricas (`1970` até o próximo ano), métricas de espaço deduplicado (`StorageStatsService`), recolhimento persistido de obras e atalhos de teclado personalizáveis (`GestorAtalhosQt`).

---

## [1.0.0] - 2026-11-25

### Adicionado
- Núcleo desacoplado em **Arquitetura Hexagonal (Portas e Adaptadores)** com camada de apresentação Zero-GUI (`omnime/presentation/`), Composition Root (`omnime/bootstrap.py`), Value Objects imutáveis e eventos tipados (`AppEvent`).
- Suporte nativo a pacotes de temporada (**Batches**) com prioridade seletiva de arquivos no qBittorrent (`ON_DEMAND` e `FAIXA`), cache intra-ciclo do Nyaa e reconciliador local de batches sem modificar arquivos em seeding.
- Proteção de seeding com downloads isolados em `<biblioteca>_temp_downloads` e vinculação na Biblioteca via **hardlink NTFS atômico** (com fallback automático para cópia entre volumes e deduplicação SHA-256).
- Integração CLI Headless com **TradutorLegendas26**, monitoramento e retomada automática de reprodução com check-in >= 85% via **MPC-HC**, persistência SQLite WAL com migrações versionadas e empacotamento Sidecar (`packaging/build.py` sem `--add-binary`).
- Base inicial construída com suporte temporário a CustomTkinter, substituído pela interface PySide6 a partir da v1.1.0 e removido definitivamente na v1.3.0.
