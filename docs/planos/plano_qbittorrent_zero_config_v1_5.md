# Plano de Implementação v1.5.0 — qBittorrent Zero-Config, Perfil Isolado e Diagnóstico Inteligente

## 1. Objetivo e Escopo

Eliminar a fricção de configuração e operação do **qBittorrent** para usuários comuns do **Omnime** através de um **Modo Automático Gerenciado (Zero-Config)** baseado em perfil isolado (`--profile`), preservando 100% de retrocompatibilidade para usuários avançados que já possuem instância própria ou remota.

- **Dentro do escopo (v1.5.0):** qBittorrent Zero-Config com perfil isolado, geração segura de senha/hash `PBKDF2-HMAC-SHA512`, auto-start controlado, diagnóstico inteligente de conexão, UI Gerenciado vs. Avançado com Progressive Disclosure, proteção contra consumo de `retry_count` com downloader offline e cobertura completa com Fakes determinísticos.
- **Fora do escopo (reservado para v1.6.0 / v1.7.0):** faixa global de onboarding 1-clique, simplificação dos cartões MPC-HC/Tradutor, Progressive Disclosure na aba Geral/modais de anime e auto-atualizador do Omnime.

```mermaid
flowchart TD
    UI["UI PySide6: ModalConfigQBittorrentQt + SidebarQt + FooterQt"] --> PRES["Presentation Zero-GUI: qbittorrent_presenter.py + sidebar_counters.py"]
    UI --> CTRL["ControladorConfiguracao / ControladorFerramentas"]
    CTRL --> ORQ["OrquestradorOmnime"]
    ORQ --> PIPE["PipelineEpisodiosService"]
    ORQ --> DPORT["DownloaderPort"]
    ORQ --> MPORT["ManagedQBittorrentPort"]
    ORQ --> CPORT["ConfigStorePort"]
    DPORT -.-> QBAD["QBittorrentAdapter (WebUI API + Diagnostico)"]
    MPORT -.-> QBMGR["QBittorrentProcessManager (Auto-Start + Shutdown Limpo)"]
    QBMGR --> QBINI["qbittorrent_ini.py (Atualizador Qt INI Atomico)"]
    QBMGR --> PBKDF["qbittorrent_pbkdf2.py (PBKDF2-HMAC-SHA512)"]
    QBMGR --> DET["DetectorFerramentas (bin/ + Sistema)"]
    CTRL --> INST["InstaladorDependencias (Winget qBittorrent.qBittorrent)"]
    CPORT -.-> STORE["EnvJsonConfigStore (.env + preferencias.json)"]
```

---

## 2. Decisões Técnicas e Blindagens

1. **Porta isolada:** `18080`, com fallback determinístico em `18080..18099` apenas se outro serviço ocupar a porta (sempre verificando antes se a própria WebUI gerenciada já responde).
2. **Hash PBKDF2 compatível com qBittorrent 4.x / 5.x:** `PBKDF2-HMAC-SHA512`, salt de 16 bytes (`secrets.token_bytes(16)`), `100_000` iterações, chave derivada de 64 bytes -> `WebUI\Password_PBKDF2="@ByteArray(<b64_salt>:<b64_key>)"`. Senha em texto claro armazenada exclusivamente no `.env`, nunca em `preferencias.json` nem logs.
3. **Encerramento limpo:** no Modo Gerenciado, chama `POST /api/v2/app/shutdown` (`app_shutdown()`) ao fechar o Omnime por padrão (nunca `kill()`/`terminate()`), com opção discreta *"Manter em segundo plano (seeding) ao fechar o Omnime"*. No Modo Avançado, nunca encerra o qBittorrent do usuário.
4. **Migração retrocompatível v1.4 -> v1.5:** se `QBITTORRENT_MODO` estiver ausente, infere `"avancado"` quando já existir `.env` com `QBITTORRENT_URL` ou `QBITTORRENT_PASSWORD` customizados sem `qbittorrent_profile`; em instalações novas, assume `"gerenciado"`.
5. **Particularidades do qBittorrent no Windows:**
   - `--profile=<pasta>` grava o INI em `<pasta>/qBittorrent/config/qBittorrent.ini`.
   - Gravação obrigatória de `[LegalNotice]` com `Accepted=true` para não travar a WebUI na primeira execução.
   - Início discreto combinando `CREATE_NO_WINDOW`, `STARTUPINFO(SW_SHOWMINNOACTIVE)` e chaves no INI (`StartMinimized=true`, `Systray=true`, `MinimizeToTray=true`, `NoSplashScreen=true`, `CheckForUpdates=false`).
   - `WebUI\UseUPnP=false` + `WebUI\Address=127.0.0.1` + `Session\Port` dedicada (`49152..65535`) na criação do perfil.
   - Aviso inline sobre solicitação UAC durante instalação via Winget (`qBittorrent.qBittorrent`), com fallback direto para o site oficial e detecção em `bin/qbittorrent/`.

---

## 3. Alterações por Camada Hexagonal

### Componente 1 — Domínio e Portas (`omnime/domain/` e `omnime/ports/`)
- [enums.py](../../omnime/domain/enums.py): adicionar `ModoQBittorrent` e `StatusConexaoDownloader`.
- `omnime/domain/downloader_diagnostics.py` (`[NEW]`): Value Object imutável `DiagnosticoConexaoDownloader`.
- [downloader_port.py](../../omnime/ports/downloader_port.py): manter `DownloaderPort` retrocompatível e definir `DownloaderDiagnosticsPort`.
- `omnime/ports/managed_qbittorrent_port.py` (`[NEW]`): protocolo `ManagedQBittorrentPort` e `ResultadoPreparacaoQB`.
- [tool_installer_port.py](../../omnime/ports/tool_installer_port.py) e [\_\_init\_\_.py](../../omnime/ports/__init__.py): adicionar `WINGET_ID_QBITTORRENT` e exportar novas portas.

### Componente 2 — Infraestrutura Isolada (`omnime/infra/`, `omnime/detector_ferramentas.py`, `omnime/preferencias_portateis.py`)
- `omnime/infra/qbittorrent_pbkdf2.py` (`[NEW]`): geração de senha (`secrets`) e hash `PBKDF2-HMAC-SHA512`.
- `omnime/infra/qbittorrent_ini.py` (`[NEW]`): atualizador linha-a-linha atômico sem `configparser` preservando casing e comentários do Qt INI.
- `omnime/infra/qbittorrent_process_manager.py` (`[NEW]`): implementação de `ManagedQBittorrentPort` com lock, cooldown, resolução de porta e encerramento limpo.
- [detector_ferramentas.py](../../omnime/detector_ferramentas.py): detecção portátil em `bin/qbittorrent/` antes do sistema.
- [instalador_dependencias.py](../../omnime/infra/instalador_dependencias.py): constante `WINGET_ID_QBITTORRENT`.
- [paths.py](../../omnime/infra/paths.py), [config_store.py](../../omnime/infra/config_store.py) e [preferencias_portateis.py](../../omnime/preferencias_portateis.py): caminho padrão do perfil isolado, novos campos em `ConfiguracaoSistema`, inferência retrocompatível e remoção do fallback `"adminadmin"`.

### Componente 3 — Adaptador qBittorrent (`omnime/adapters/`)
- [qbittorrent_adapter.py](../../omnime/adapters/qbittorrent_adapter.py): implementar `diagnosticar_conexao()` e `encerrar_aplicacao()`, removendo o default `"adminadmin"`.

### Componente 4 — Orquestrador, Pipeline, Bootstrap e CLI
- [bootstrap.py](../../omnime/bootstrap.py): fábrica `criar_gerenciador_qbittorrent()`.
- [orquestrador.py](../../omnime/orquestrador.py): métodos `diagnosticar_qbittorrent()`, `garantir_qbittorrent_pronto()`, diagnóstico no status do sistema e shutdown gerenciado.
- [pipeline_episodios.py](../../omnime/services/pipeline_episodios.py): não consumir `retry_count` quando o downloader estiver offline.
- [diagnostico_sistema.py](../../omnime/services/diagnostico_sistema.py) e [Omnime.py](../../Omnime.py): diagnóstico passivo sem iniciar o qBittorrent no `--check`.

### Componente 5 — Presentation Zero-GUI e Controladores
- [dtos.py](../../omnime/presentation/dtos.py), [contracts.py](../../omnime/presentation/contracts.py), [protocols.py](../../omnime/presentation/protocols.py): `TOOL_QBITTORRENT`, campos opcionais em `AppConfigDTO`/`SystemStatusDTO` e `preparar_qbittorrent_gerenciado()`.
- `omnime/presentation/qbittorrent_presenter.py` (`[NEW]`): ViewModel Zero-GUI e mensagens orientadas à ação em PT-BR.
- [sidebar_counters.py](../../omnime/presentation/sidebar_counters.py): badges específicos para código de diagnóstico.
- [controlador_ferramentas.py](../../omnime/controlador_ferramentas.py), [controlador_configuracao.py](../../omnime/controlador_configuracao.py), [controlador_catalogo.py](../../omnime/controlador_catalogo.py), [controlador.py](../../omnime/controlador.py) e [prototipo_interface_omnime.py](../../prototipo_interface_omnime.py).

### Componente 6 — Interface PySide6 (`omnime/ui/pyside6/`)
- `omnime/ui/pyside6/modal_config_qbittorrent.py` (`[NEW]`): seção Gerenciado vs. Avançado com Progressive Disclosure.
- [modal_config.py](../../omnime/ui/pyside6/modal_config.py), [sidebar.py](../../omnime/ui/pyside6/sidebar.py) e [app.py](../../omnime/ui/pyside6/app.py).

### Componente 7 — Versão, Empacotamento, Higiene e Testes
- [versao.py](../../omnime/versao.py): atualizar para `1.5.0` e registrar URL de download oficial do qBittorrent.
- [.gitignore](../../.gitignore), [.env.example](../../.env.example), [build.py](../../packaging/build.py), [README.md](../../README.md), [AGENTS.md](../../AGENTS.md) e [CONTEXTO.md](../arquitetura/CONTEXTO.md).
- Testes unitários em `tests/unit/` cobrindo PBKDF2, Qt INI, gerenciador de processo, adaptador, presenter/UI e proteção de retries do pipeline.

---

## 4. Verificação

```powershell
.\venv\Scripts\pytest.exe tests\unit -v
.\venv\Scripts\ruff.exe check omnime tests packaging Omnime.py
.\venv\Scripts\mypy.exe omnime
.\venv\Scripts\python.exe Omnime.py --check
```
