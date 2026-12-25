# Plano de Implementação v1.6.0 — Onboarding 1-Clique, Progressive Disclosure Global e MPC-HC Zero-Config

## 1. Objetivo

Reduzir a fricção de primeiro uso e simplificar a experiência diária do usuário comum em todo o **Omnime** através de **Onboarding em 1 Clique**, **Progressive Disclosure Global** nas telas de configuração e seleção de animes, **configuração automática do MPC-HC no Registro do Windows** e **recuperação Just-in-Time** em erros de episódio e player ausente.

---

## 2. Componentes da Entrega

1. **Faixa de Primeiro Uso ("Preparar Omnime em 1 Clique"):**
   - `omnime/presentation/onboarding_presenter.py`: presenter Zero-GUI (`OnboardingItemVM`, `OnboardingBannerVM`, `apresentar_banner_onboarding()` e `formatar_status_rodape_completo()`).
   - Persistência não sensível `OMNIME_ONBOARDING_DISPENSADO` em `ConfiguracaoSistema`, `EnvJsonConfigStore`, `PreferenciasPortateis` e `AppConfigDTO`.
   - Orquestração idempotente `preparar_todos_servicos()` e `dispensar_onboarding()` em `ControladorConfiguracao` / `ControladorApp` / `MockControladorApp`.
   - `omnime/ui/pyside6/banner_onboarding_qt.py` integrado em `InterfaceGraficaQt` (`app.py`).
2. **MPC-HC Zero-Config (Registro HKCU) e Simplificação Sidecar:**
   - `omnime/infra/mpchc_registro.py`: habilita `EnableWebServer=1`, `WebServerPort=13579`, `WebServerLocalhostOnly=1` e `RememberFilePos=1` em `HKCU\Software\MPC-HC\MPC-HC\Settings` quando o player estiver fechado.
   - `omnime/ui/pyside6/secao_expansivel_qt.py` + `modal_config_sidecar.py`: visão padrão limpa com botão **"Instalar automaticamente"** (priorizando portátil sem UAC) e opções avançadas recolhidas.
3. **Progressive Disclosure na Aba Geral e Modais de Anime:**
   - `modal_config_armazenamento.py` + `modal_config.py`: opções avançadas de armazenamento/sistema e `Modo Desenvolvedor` recolhidos por padrão; botão de migração legada contextual.
   - `modal_selecao_download.py` e `modal_perfil_anime.py`: linguagem orientada ao benefício, resumo de qualidade quando fechado, seções avançadas recolhidas e correção integral de acentuação PT-BR.
4. **Recuperação Just-in-Time:**
   - `episode_card_presenter.py` + `card_episodio.py`: botão **"Tentar Novamente"** para usuário comum em episódios com `ERRO`.
   - `controlador_episodios.py` + `app.py`: aviso inline não-bloqueante ao clicar em **"Assistir"** com MPC-HC ausente, oferecendo instalação em 1 clique.
5. **Versão, Documentação e Testes:**
   - `InfoVersao.NUMERO = "1.6.0"`, `CHANGELOG.md`, `README.md`, `AGENTS.md`, `CONTEXTO.md` e suíte de testes unitários determinísticos com Fakes.

---

## 3. Verificação

```powershell
.\venv\Scripts\ruff.exe check omnime tests packaging Omnime.py
.\venv\Scripts\mypy.exe omnime
.\venv\Scripts\python.exe Omnime.py --check
.\venv\Scripts\pytest.exe tests\unit -q --tb=short
```
