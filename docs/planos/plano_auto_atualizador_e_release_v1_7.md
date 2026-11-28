# Plano v1.7.0 — Verificador, Auto-Atualizador Seguro e Primeira Release Compilada

Este plano organiza a entrega da versão **1.7.0** do **Omnime**, consolidando o mecanismo de verificação e atualização segura (para o próprio Omnime `--onedir` e para o utilitário sidecar `TradutorDeLegendas` em `bin/`), a conformidade legal de distribuição em `LICENSES/` e o empacotamento oficial Windows (`Omnime.exe`, `.zip` e `SHA256SUMS.txt`).

---

## Objetivos

1. **Verificador e Auto-Atualizador Seguro do Omnime:**
   - Consultar releases no GitHub (`CaioRosa96/Omnime`) comparando versão SemVer e ignorando `draft` / `prerelease`.
   - Exigir verificação criptográfica **SHA-256** (`SHA256SUMS.txt` ou `asset.digest`) via `hmac.compare_digest` antes de extrair qualquer pacote.
   - Restringir downloads exclusivamente a URLs `https://` de domínios oficiais do GitHub e aplicar proteção anti-ZipSlip na extração.
   - Suportar explicitamente `sys.frozen`:
     - Em executável compilado (`--onedir`), baixar e validar em pasta temporária de staging, gerar script `.cmd` desacoplado com backup `.bak` e rollback automático, substituindo **apenas** `Omnime.exe`, `_internal/`, `LICENSES/` e `.env.example`, preservando intactos `.env`, `preferencias.json`, `omnime.db*`, `Biblioteca/`, `cache_capas/`, `logs/`, `bin/` e `qbittorrent_profile/`.
     - Em execução via código-fonte (`sys.frozen == False`), notificar normalmente e oferecer abertura direta da página de Releases no navegador.
2. **Atualização do Tradutor de Legendas em `bin/`:**
   - Corrigir a URL oficial em `InfoVersao.URL_TRADUTOR_REPO` para `https://github.com/CaioRosa96/TradutorDeLegendas`.
   - Validar SHA-256 também no `InstaladorDependencias.baixar_tradutor()` e gravar manifesto `.versao.json` em `bin/TradutorLegendas/`.
   - Permitir verificar e atualizar o executável portátil em `bin/` diretamente pela aba **Sobre** e pelo cartão correspondente em **Config -> Integrações**.
3. **Empacotamento e Primeira Release Compilada (`v1.7.0`):**
   - Versionar `LICENSES/PySide6-LGPLv3.txt` e `LICENSES/THIRD_PARTY_NOTICES.txt`.
   - Estender `packaging/build.py` com `--pacote-release` para gerar `dist/Omnime/Omnime.exe`, `dist/Omnime-v1.7.0-win64.zip` (sem segredos ou dados locais) e `dist/SHA256SUMS.txt`.
   - Validar o binário compilado em smoke test isolado (`Omnime.exe --check`).

---

## Decisões Arquiteturais e Regras Preservadas

- **Zero-GUI e Fronteiras Hexagonais:** lógica de apresentação de atualização isolada em `omnime/presentation/update_presenter.py`; porta formal `UpdaterPort` em `omnime/ports/updater_port.py`; subcontrolador dedicado `omnime/controlador_atualizacao.py`.
- **Feedback Inline e Discreto:** `BannerAtualizacaoQt` na janela principal (dispensável e com opção de ignorar versão) + bloco **Atualizações** na aba **Sobre**, sem modais bloqueantes no boot.
- **Privacidade e Falha Silenciosa no Boot:** se o repositório estiver privado, sem release publicada (`404`) ou offline durante a checagem automática, nenhum erro visual interrompe o usuário.
