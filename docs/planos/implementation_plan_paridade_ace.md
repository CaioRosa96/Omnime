# Plano de Paridade Completa: ACE (.NET 10 + Avalonia) vs. Omnime (`v1.9.0`)

> **Status:** Concluído e consolidado em [CHANGELOG.md](../../CHANGELOG.md) (`v2.0.0-rc.1`).

## Objetivo e Estratégia

Equalizar funcional e visualmente o **ACE (`v2.0.0-rc.1`, C# / .NET 10 + Avalonia 12)** na branch `feat/ace` ao conjunto completo de recursos do **Omnime (`v1.9.0`)**, mantendo a fluidez nativa do Avalonia e as fronteiras hexagonais (`Ace.Architecture.Tests`).

```mermaid
flowchart LR
    B6A["Bloco 6A: Experiência Principal<br/>Capas + Sinopses PT-BR + Temporada/Ano + Busca Global + Perfil do Anime"] --> B6B["Bloco 6B: Configurações & Disco<br/>qBittorrent Zero-Config no Boot + LimpezaOrfaos + MigradorBiblioteca + Modal Config"]
    B6B --> B6C["Bloco 6C: Onboarding & Avançados<br/>Wizard 4/4 + Reconciliar Batch + Substituição PT + DevMode + Atalhos + Atualizador"]
    B6C --> V["Validação Final + Publish win-x64 + Cutover v2.0"]
```

---

## Escopo Arquitetural Adotado

- **Carregamento de capas:** decodificação assíncrona nativa do Avalonia (`Avalonia.Media.Imaging.Bitmap.DecodeToWidth`) com cache LRU em memória (`CoverBitmapCache`).
- **Temas & Geometria:** `ThemeTokens` + `DynamicResource` em `MainWindow.axaml` e layout nativo do Avalonia.
- **Atalhos (`Atalhos`):** captura nativa via `KeyDown` no Avalonia persistida em `ACE_SHORTCUTS` no `preferencias.json`.

---

## Mudanças Implementadas

### Bloco 6A — Experiência Principal (Capas, Sinopses PT-BR, Temporada/Ano, Busca Global e Perfil do Anime)

1. **`Ace.Services` e `Ace.Presentation` (Contratos e Estado Zero-GUI):**
   - [PresentationDtos.cs](../../src/Ace.Presentation/PresentationDtos.cs): `TranslatedSynopsis`, `SeasonKey`, `SeasonYear` em `AnimeSeasonCardDto`, além de `ConfiguracaoSnapshotDto`, `SearchProfileEditorDto` e flags de `DevMode`.
   - [PresentationContracts.cs](../../src/Ace.Presentation/PresentationContracts.cs): expansão de `IAppControllerPort` com `SincronizarTemporadaAsync`, `BuscarAnimesGlobalAsync`, `TraduzirSinopseAsync`, `BaixarCapaAsync`, `AtualizarPerfilBuscaAsync`, `AbrirPastaBibliotecaAsync`, `AlternarRecolhimentoAnime` e `ObterAnimesRecolhidos`.
   - [MainWindowViewModel.cs](../../src/Ace.Presentation/MainWindowViewModel.cs) e [MockAppController.cs](../../src/Ace.Presentation/MockAppController.cs): seleção de trimestre PT-BR, paginação incremental, busca global, tradução de sinopses, animes recolhidos e resumo de espaço.

2. **`Ace.Desktop` (Capas Assíncronas, Sinopse Expansível, Busca Global e Modal de Perfil):**
   - [CoverBitmapCache.cs](../../src/Ace.Desktop/Infra/CoverBitmapCache.cs): cache LRU em memória (limite `250` bitmaps) + `SemaphoreSlim` com decodificação em background e despacho para `Dispatcher.UIThread`.
   - [ModalBuscaGlobal.axaml](../../src/Ace.Desktop/Modals/ModalBuscaGlobal.axaml) e [ModalPerfilAnime.axaml](../../src/Ace.Desktop/Modals/ModalPerfilAnime.axaml).
   - [MainWindow.axaml](../../src/Ace.Desktop/MainWindow.axaml), [MainWindow.axaml.cs](../../src/Ace.Desktop/MainWindow.axaml.cs) e [RealAppController.cs](../../src/Ace.Desktop/RealAppController.cs).

---

### Bloco 6B — Serviços de Armazenamento/qBittorrent e Modal de Configurações Completo

1. **`Ace.Ports` e `Ace.Services`:**
   - [GerenciadorQBittorrentService.cs](../../src/Ace.Services/GerenciadorQBittorrentService.cs)
   - [LimpezaOrfaosService.cs](../../src/Ace.Services/LimpezaOrfaosService.cs)
   - [MigradorBibliotecaService.cs](../../src/Ace.Services/MigradorBibliotecaService.cs)
   - [CoordenadorBibliotecaService.cs](../../src/Ace.Services/CoordenadorBibliotecaService.cs)

2. **`Ace.Desktop`:**
   - Integração de `QBittorrentProcessManager`, `GerenciadorQBittorrentService`, `WindowsSystemLauncher`, `WingetCliAdapter` e `GithubReleaseAdapter` em [RealAppController.cs](../../src/Ace.Desktop/RealAppController.cs) e [App.axaml.cs](../../src/Ace.Desktop/App.axaml.cs).
   - [ModalConfiguracoes.axaml](../../src/Ace.Desktop/Modals/ModalConfiguracoes.axaml) com abas Geral, Armazenamento, Integrações, Atalhos e Sobre.

---

### Bloco 6C — Onboarding, Reconciliação de Batch, Substituição PT-BR e Modo Dev

1. **`Ace.Services`:**
   - [ReconciliadorBatchLocalService.cs](../../src/Ace.Services/ReconciliadorBatchLocalService.cs)
   - [SubstituicaoPtService.cs](../../src/Ace.Services/SubstituicaoPtService.cs)

2. **`Ace.Desktop`:**
   - [WizardConfiguracaoInicial.axaml](../../src/Ace.Desktop/Modals/WizardConfiguracaoInicial.axaml) (assistente inicial `4/4`).
   - Banner de atualização, limpeza inline de assistidos, faixa resumo na Watchlist, menu contextual completo, isolamento do `DevMode` e atalhos globais de teclado em [MainWindow.axaml](../../src/Ace.Desktop/MainWindow.axaml).

---

## Verificação Executada

```powershell
dotnet build ACE.sln --configuration Release
dotnet test ACE.sln --configuration Release --no-build --verbosity minimal
dotnet run --project src/Ace.Desktop --configuration Release --no-build -- --check
dotnet run --project src/Ace.Desktop --configuration Release --no-build -- --mock-check
pwsh -NoProfile -ExecutionPolicy Bypass -File packaging\publish_dotnet.ps1 -OutputRoot dist\dotnet -ComInstalador
```
