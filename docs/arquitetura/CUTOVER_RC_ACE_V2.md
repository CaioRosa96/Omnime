# Guia Operacional de RC e Cutover — ACE v2.0.0 (.NET 10 + Avalonia)

Este documento registra o protocolo de validação em Release Candidate (`v2.0.0-rc.1`) e o *cutover* da branch `feat/ace` para a promoção `v2.0.0`.

> **Status do Cutover Técnico:** Concluído na branch `feat/ace` e consolidado em [CHANGELOG.md](../../CHANGELOG.md) (`v2.0.0-rc.1`). Todo o código, testes, scripts de empacotamento e jobs de CI legados em Python/PySide6 foram removidos, permanecendo exclusivamente o suporte opcional em `TdlCliSidecarAdapter` para script externo do usuário (`TradutorPythonPath`) e o banco de regressão `tests/Fixtures/ace_v1_9_fixture.db`.

---

## 1. Pré-requisitos e Validação de Dados Reais (Cópia Segura)

Antes de substituir a instalação de produção (`v1.9.0`), execute os testes abaixo utilizando uma **cópia isolada** dos dados locais:

1. Copie `omnime.db`, `omnime.db-wal` (se existir), `preferencias.json` e `.env` para uma pasta temporária de homologação (nunca aponte o binário RC diretamente para o diretório de produção antes de concluir a validação).
2. Execute o diagnóstico CLI no pacote publicado em `dist/dotnet/ACE/`:
   ```powershell
   $env:ACE_DB_PATH = "<pasta-homologacao>\ace.db"
   $env:ACE_LIBRARY_DIR = "<pasta-homologacao>\Biblioteca"
   .\dist\dotnet\ACE\ACE.exe --check
   ```
   Confirme a detecção automática do banco (`PRAGMA user_version = 1`, `journal=wal`), de `qBittorrent`, `TradutorLegendas`, `MKVToolNix` e `MPC-HC`.
3. Valide a interface em modo simulado:
   ```powershell
   .\dist\dotnet\ACE\ACE.exe --mock-check
   .\dist\dotnet\ACE\ACE.exe --mock
   ```

---

## 2. Checklist E2E da Semana de RC (`v2.0.0-rc.1`)

- [ ] Abertura de cópia do banco real `omnime.db` (`v1.9.0`) sem perda de watchlist, perfis de busca, aliases ou episódios assistidos.
- [ ] Ciclo completo AniList GraphQL -> Nyaa RSS -> qBittorrent WebUI -> TradutorLegendas CLI Headless -> hardlink NTFS em `Biblioteca/` -> MPC-HC WebUI (`/variables.html`) -> check-in >= 85% assistido.
- [ ] Validação dos quatro temas visuais (`escuro`, `claro`, `alto_contraste`, `ms_dos`) e persistência em `preferencias.json`.
- [ ] Validação do System Tray (`Abrir ACE`, `Executar Ciclo Agora`, `Sair`) e consumo estável de memória em repouso.
- [ ] Upgrade via `ACE-v2.0.0-rc.1-Setup.exe` preservando `.env`, `preferencias.json`, `ace.db*`, `Biblioteca/`, `cache_capas/`, `logs/`, `bin/` e `qbittorrent_profile/`.

---

## 3. Procedimento de Cutover e Promoção (`v2.0.0`)

1. [x] Remover o código, testes, empacotamento e workflows Python/PySide6 legados na branch `feat/ace`, mantendo `.github/workflows/tests.yml` exclusivo para `.NET 10` e `.github/workflows/release-dotnet.yml` como pipeline oficial de release.
2. [ ] Renomear o repositório GitHub de `CaioRosa96/Omnime` para `CaioRosa96/ACE` (quando aplicável).
3. [ ] Atualizar as URLs de repositório (`AppPublisherURL`, `AppSupportURL`, `AppUpdatesURL` em [packaging/ace_setup.iss](../../packaging/ace_setup.iss) e constantes em [src/Ace.Domain/InfoVersao.cs](../../src/Ace.Domain/InfoVersao.cs) / [README.md](../../README.md)) caso o repositório seja renomeado.
4. [ ] Atualizar `<Version>` e `<InformationalVersion>` em [Directory.Build.props](../../Directory.Build.props) para `2.0.0`.
5. [ ] Realizar o merge de `feat/ace` para `master` e publicar a tag `v2.0.0`.
