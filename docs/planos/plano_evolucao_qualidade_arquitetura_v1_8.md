# Plano v1.8.0 — Evolução de Qualidade, CI/CD e Governança Arquitetural

Este plano consolida as ações de qualidade, automação de esteira, fechamento de brechas arquiteturais e redução de dívida estrutural do **Omnime** após a entrega da **v1.7.0**, mantendo intactas a arquitetura hexagonal, a camada `presentation/` 100% Zero-GUI e a política de privacidade (sem exposição de segredos em `.env`).

---

## 1. Contexto e Linha de Base Empírica (v1.7.0)

Medição obtida sobre a base atual em código-fonte, análise estática e execução da suíte unitária:

- **Escala de código-fonte (`omnime/`):** 153 arquivos `.py` / 25.496 LOC totais.
- **Escala e tempo da suíte de testes (`tests/`):** 56 arquivos / 12.874 LOC (`tests/unit/` com 51 arquivos / 12.242 LOC / **421 casos** executados em **~165s**, além de `tests/fakes/`).
- **Cobertura global (`omnime/`):** **86,63% de linhas** (`15.733 / 18.162`) e **64,07% de branches** (`2.377 / 3.710`); **0 de 153 arquivos** com 0% de cobertura.
- **Cobertura do núcleo não-GUI:** **86,39% de linhas** e **68,06% de branches**.
- **Análise estática atual:** `ruff` (`E,F,W`, ign. `E501`) com **0 erros**; `mypy` gradual com **0 erros** em 153 arquivos; prévia do `ruff` endurecido (`E,F,W,B,C90,UP,SIM,I`) aponta **1.196 achados** (**1.122** `--fix` seguros, **26** `--unsafe-fixes` e **48** manuais).

> Nota metodológica: como `pytest-cov` ainda não está instalado no `venv/` local, os percentuais de linhas e branches desta linha de base foram coletados com tracer determinístico baseado na biblioteca padrão (`sys.settrace` + `ast`), cuja medição não contabiliza `match`/`case`, `try`/`except` como par explícito nem curto-circuito de `IfExp`/`BoolOp`. Ao habilitar `pytest-cov --cov-branch`, pequenas variações de branch podem ocorrer.

### Cobertura Detalhada por Camada (`omnime/` — 153 arquivos)

| Camada | Arquivos | Linhas Cobertas | % Linhas | Branches Cobertos | % Branches | Leitura Arquitetural |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| `domain` | 8 | 845 / 860 | **98,26%** | 115 / 134 | **85,82%** | Excelência no núcleo puro de domínio |
| `repositories` | 3 | 185 / 197 | **93,91%** | 18 / 22 | **81,82%** | Persistência SQLite muito bem coberta |
| `ports` | 15 | 265 / 283 | **93,64%** | 0 / 0 | **100,00%** | Contratos puramente declarativos |
| `presentation` | 20 | 1.979 / 2.154 | **91,88%** | 248 / 322 | **77,02%** | Valida na prática o investimento Zero-GUI |
| `ui/pyside6` | 36 | 4.752 / 5.450 | **87,19%** | 446 / 872 | **51,15%** | Alta instanciação, com 426 branches de interação descobertos |
| `adapters` | 9 | 1.088 / 1.259 | **86,42%** | 221 / 298 | **74,16%** | Boa cobertura de integração com fakes e mocks |
| `ui` (fachada/suporte) | 6 | 148 / 172 | **86,05%** | 24 / 36 | **66,67%** | Cobertura consistente |
| `infra` | 15 | 1.547 / 1.800 | **85,94%** | 343 / 496 | **69,15%** | Sólida, com ponto fraco em `aplicador_atualizacao.py` (`46,9% B`) |
| `services` | 24 | 2.870 / 3.381 | **84,89%** | 681 / 1.006 | **67,69%** | 325 branches de erro/borda sem teste |
| `(raiz)` (controladores/orquestrador) | 17 | 2.054 / 2.606 | **78,82%** | 281 / 524 | **53,63%** | Pior camada não-GUI, concentrando controladores e God Facades |

---

## 2. Prioridade P0 — Blindagem da v1.7.0, CI/CD e Velocidade da Suíte

1. **Cobrir o fluxo de auto-atualização (`v1.7.0`):**
   - Criar suíte unitária dedicada para `omnime/controlador_atualizacao.py`, elevando sua cobertura de **23,3% L / 0,0% B (`0/34`)** para **`>= 75%` de branches** (cobrindo checagem silenciosa no boot, versão ignorada, falha de rede, fluxo de download/aplicação em modo `frozen` vs. código-fonte e atualização do tradutor sidecar).
   - Reforçar os testes de `omnime/infra/aplicador_atualizacao.py` (elevando de **`46,9%` (`15/32`)** para **`>= 75%` de branches**) e de `omnime/ui/pyside6/modal_config_sobre.py` (**`11,5% B` (`3/26`)**).
2. **Automatizar CI/CD no GitHub Actions:**
   - Criar `.github/workflows/tests.yml` executando `ruff check`, `mypy omnime`, `pytest tests/unit -v` (com `pytest-cov`) e smoke headless `Omnime.py --check`.
   - Criar `.github/workflows/release.yml` acionado por tags `v*`, validando a suíte e executando `packaging/build.py --pacote-release` para gerar `.exe` (`--onedir`), `.zip` limpo e `SHA256SUMS.txt`.
3. **Remover gargalo de ~55s na suíte unitária:**
   - Isolar chamadas reais de rede nos dois testes mais lentos de `tests/unit/test_controlador_app.py`: `test_save_settings_propaga_adaptadores_para_todos_subservicos` (~36,4s) e `test_omnime_entrypoint_check_mode` (~18,7s).
   - Mockar `QBittorrentAdapter.diagnosticar_conexao` / `obter_status_sistema` e `garantir_qbittorrent_pronto`, eliminando timeouts reais e levando o tempo total da suíte para **`< 60s`**.

---

## 3. Prioridade P1 — Governança AST, `ruff` Endurecido, Shims e Decomposição

1. **Fechar os pontos cegos das Fitness Functions AST (`tests/unit/test_arquitetura_hexagonal_dry.py`):**
   - Proibir imports diretos de `omnime.infra` a partir de `omnime/services/` e `omnime/controlador*.py`, eliminando os 6 vazamentos existentes (`catalogo_watchlist.py`, `diagnostico_sistema.py`, `pipeline_episodios.py`, `tradutor_sinopses_service.py`, `controlador_configuracao.py` e `controlador_ferramentas.py`).
   - Proteger `omnime/domain/` contra dependências de camadas externas.
   - Validar conformidade (`isinstance`) em **todas as 15 portas** de `omnime/ports/`, incluindo os dublês em `tests/fakes/`.
   - Bloquear também `os.getenv` e `from os import environ` nas camadas puras.
   - Adicionar verificação automática de consistência entre `InfoVersao.NUMERO` e as versões documentadas em `docs/README.md` e `docs/arquitetura/CONTEXTO.md`.
2. **Endurecer `[tool.ruff.lint]` no `pyproject.toml` em duas ondas:**
   - **Onda 1:** habilitar `B`, `I`, `UP017`, `UP015` e `UP012`, refatorando os 6 alertas `B023` (4 em `omnime/ui/pyside6/modal_config_sidecar.py` linhas 279–287 — atualmente bloqueador estático sem defeito funcional ativo em runtime — e 2 em testes).
   - **Onda 2:** habilitar `UP045`, `UP035` e `C901` com teto gradual de complexidade.
3. **Aplicar política de TTL zero para shims legados:**
   - Migrar os **58 arquivos** consumidores de `omnime.contratos_ui` (30 de produção/raiz + 28 de testes), os **8 arquivos** de `omnime.mapeadores_ui` (4 produção + 4 testes) e os **7 testes** de `omnime.config` para os módulos canônicos em `omnime/presentation/`.
   - Remover todos os 5 módulos shim após a migração, incluindo os 2 shims mortos em `omnime/services/` (`baixador_releases.py` e `instalador_dependencias.py`).
4. **Desmontar God Facades por composição e reduzir complexidade:**
   - Decompor `ControladorApp` (`omnime/controlador.py`, 60 métodos / 573 LOC / `47,7% B`) injetando os 7 sub-protocolos ISP já definidos em `omnime/presentation/protocols.py` diretamente nos painéis e modais.
   - Fatiar `OrquestradorOmnime` (`omnime/orquestrador.py`, 61 métodos / 825 LOC / `63,3% B`) por contexto de negócio, elevando a cobertura de branches da camada `(raiz)` de **53,63% para `>= 70%`**.
   - Refatorar `inicializar_episodios_obra` / `_sincronizar_episodios_calendario` (pico atual de **CC 34**) e corrigir o *drift* documental (`v1.4.0`/`v1.6.0` -> `v1.7.0`) em `docs/README.md` e `docs/arquitetura/CONTEXTO.md`.

---

## 4. Prioridade P2 — Métricas Objetivas de Coesão e Smoke E2E

1. **Formalizar métricas objetivas de coesão:**
   - Adotar no `pyproject.toml` e nas revisões o tripé: complexidade ciclomática **`CC <= 12`**, limite explícito de métodos públicos em fachadas e gate de cobertura via `pytest-cov` em `[project.optional-dependencies].dev` (**`>= 85%` de linhas** e **`>= 65%` de branches** no núcleo não-GUI).
2. **Adicionar suíte E2E enxuta:**
   - Criar teste E2E determinístico em `tests/e2e/` exercitando um ciclo real com SQLite temporário (`tmp_path`), fakes externos e CLI `Omnime.py --check`, integrado ao workflow de CI.

---

## 5. Critérios de Verificação

Ao concluir as etapas deste plano, todos os comandos abaixo devem executar sem erros no ambiente virtual local:

```powershell
.\venv\Scripts\pytest.exe tests\unit -v
.\venv\Scripts\ruff.exe check omnime tests packaging Omnime.py
.\venv\Scripts\mypy.exe omnime
.\venv\Scripts\python.exe Omnime.py --check
```

Metas objetivas de saída:
- Suíte unitária executando em **`< 60s`** com todos os testes verdes.
- `omnime/controlador_atualizacao.py` e `omnime/infra/aplicador_atualizacao.py` com **`>= 75%` de branches**.
- Camada `(raiz)` com **`>= 70%` de branches** e zero shims legados remanescentes.
- Workflows `.github/workflows/tests.yml` e `.github/workflows/release.yml` ativos e verdes.
