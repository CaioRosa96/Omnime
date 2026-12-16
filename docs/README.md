# Índice da Documentação Técnica — ACE

Este diretório centraliza os documentos técnicos vivos de arquitetura e contratos de integração do **ACE (`.NET 10 + Avalonia 12`)**. O histórico de versões e decisões já concluídas fica consolidado em [CHANGELOG.md](../CHANGELOG.md).

---

## Estrutura de Documentos

### Arquitetura
- [Contexto Técnico e Arquitetural (CONTEXTO.md)](arquitetura/CONTEXTO.md): visão completa dos requisitos funcionais, decisões do MVP, máquina de estados, regras de domínio, contratos hexagonais em `.NET 10 + Avalonia 12` e estado atual da versão **v2.0.0-rc.1**.
- [Guia Operacional de RC e Cutover (CUTOVER_RC_ACE_V2.md)](arquitetura/CUTOVER_RC_ACE_V2.md): protocolo de homologação em Release Candidate (`v2.0.0-rc.1`), registro do cutover concluído na branch `feat/ace` e checklist final de promoção para `v2.0.0`.

### Especificações de Integração
- [Contrato CLI Headless com TradutorLegendas26](especificacoes/contrato_cli_tradutorlegendas26.md): protocolo de flags, variáveis de ambiente UTF-8, códigos de retorno (`0` a `5`) e payload JSON trocado por processo filho com o sidecar `TdlCliSidecarAdapter`.

### Planos
- [Plano de Paridade Completa — ACE v2.0.0-rc.1](planos/implementation_plan_paridade_ace.md): plano técnico da equalização funcional e visual do **ACE** em relação ao **Omnime (`v1.9.0`)**, concluído e consolidado em [CHANGELOG.md](../CHANGELOG.md).
- Planos concluídos das versões `v1.5.0` a `v1.9.0` foram arquivados em `_arquivados_planos_2026-12-12/` e consolidados em [CHANGELOG.md](../CHANGELOG.md).

---

## Navegação na Raiz

- [README Principal do Projeto](../README.md)
- [Histórico de Versões (CHANGELOG.md)](../CHANGELOG.md)
- [Contexto e Regras para Agentes de IA (AGENTS.md)](../AGENTS.md)
