# Índice da Documentação Técnica — Omnime

Este diretório centraliza os documentos técnicos vivos de arquitetura e contratos de integração do **Omnime**. O histórico de versões e decisões já concluídas fica consolidado em [CHANGELOG.md](../CHANGELOG.md).

---

## Estrutura de Documentos

### Arquitetura
- [Contexto Técnico e Arquitetural (CONTEXTO.md)](arquitetura/CONTEXTO.md): visão completa dos requisitos funcionais, decisões do MVP, máquina de estados, regras de domínio, contratos hexagonais, interface PySide6 e estado atual da versão **v1.9.0**.

### Especificações de Integração
- [Contrato CLI Headless com TradutorLegendas26](especificacoes/contrato_cli_tradutorlegendas26.md): protocolo de flags, variáveis de ambiente UTF-8, códigos de retorno (`0` a `5`) e payload JSON trocado por processo filho.

### Planos
- [Plano v1.5.0 — qBittorrent Zero-Config e Perfil Isolado](planos/plano_qbittorrent_zero_config_v1_5.md): modo automático gerenciado com `--profile`, `PBKDF2-HMAC-SHA512`, auto-start controlado e diagnóstico inteligente.
- [Plano v1.6.0 — Onboarding 1-Clique e Progressive Disclosure Global](planos/plano_onboarding_progressive_disclosure_v1_6.md): faixa de primeiro uso, MPC-HC Zero-Config no Registro HKCU, simplificação dos modais e recuperação Just-in-Time.
- [Plano v1.7.0 — Auto-Atualizador Seguro e Primeira Release Compilada](planos/plano_auto_atualizador_e_release_v1_7.md): verificador SemVer + SHA-256, atualização atômica `--onedir` com rollback, atualização do Tradutor em `bin/` e geração de `.exe` + `.zip` + `SHA256SUMS.txt`.
- [Plano v1.8.0 — Evolução de Qualidade, CI/CD e Governança Arquitetural](planos/plano_evolucao_qualidade_arquitetura_v1_8.md): blindagem da auto-atualização (`v1.7.0`), esteira GitHub Actions, aceleração da suíte unitária, fechamento das fitness functions AST, eliminação de shims e decomposição de fachadas.
- [Plano v1.9.0 — Assistente Inicial Bloqueante, MKVToolNix, Linguagem Humana e Gestão de Armazenamento](planos/plano_qol_wizard_e_armazenamento_v1_9.md): wizard inicial bloqueante 4/4, detecção/instalação do MKVToolNix, remoção de warning `QFont(-1)`, revisão de rótulos técnicos, resumo vivo de disco e limpeza segura de sobras.

---

## Navegação na Raiz

- [README Principal do Projeto](../README.md)
- [Histórico de Versões (CHANGELOG.md)](../CHANGELOG.md)
- [Contexto e Regras para Agentes de IA (AGENTS.md)](../AGENTS.md)
