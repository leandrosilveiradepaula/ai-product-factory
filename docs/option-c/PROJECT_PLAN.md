# PROJECT_PLAN.md — opção C: Factory + agentes independentes

> **Estado em 10/12/2026.** Pacote aprovado pelo proprietário em 08/12 (DEC-01, commit `718ca1a`). D1: PR #1723 integrada (roteador da base) e ativação da autoridade assinada pela PR #1731. Os avisos de "somente documentação"/"fase D0" abaixo são do snapshot aprovado; o estado vivo está em [INTEGRACAO_CONTINUIDADE](INTEGRACAO_CONTINUIDADE.md) e o handoff vigente em [CLAUDE_INTEGRACAO_FACTORY_AGENTES](CLAUDE_INTEGRACAO_FACTORY_AGENTES.md).

**Proposta documental de 08/12/2026. Fase vigente D0, somente documentação.** O plano é uma sequência de entregas, não autorização de execução futura. Não alterar runtime, VPS ou agentes atuais.

## Resultado desejado

Factory planeja produto e governa o trabalho; motor residente aceita tarefas autorizadas, implementa, valida e devolve evidências, sem depender do Console para concluir trabalho já admitido. Domínio protegido e seleção de LLMs por papel com revisão independente. Uma única fonte oficial para cada estado.

## Sequência de trabalho

| ID | Fase | Entrega e critério de saída | Condição de entrada |
|---|---|---|---|
| D0 | Documentação | ADR, arquitetura, regras, segurança, integração, política de modelos, perfis/skills de especialistas, requisitos/aceite, protocolo de tarefa, mapa legado, operações e checklist consistentes e revisados pelo proprietário | Autorizada somente documentação |
| D1 | Compatibilidade de governança | Plano/contrato executável de foco coerente com opção C, sem perda de proteção; tests negativos e revisão humana | Aprovação D0 e autorização específica; não falsificar metadata B1–B4 |
| D2 | Admissão isolada | Um executor autorizado para a Factory; exclusão mútua comprovada, escopo mínimo, auditoria geral inicialmente desligada, merge humano | D1; operador pode acessar VPS e aprova cadastro/custos/credenciais; comprovar perfis e skills mínimas compatíveis antes de ativar |
| D3 | Contrato de entrega | Envio idempotente de tarefa real, registro local, retorno de recibo e reconciliação de GitHub; nenhum novo orquestrador | D2 e tarefa real autorizada; piloto não concorre com agentes existentes |
| D4 | Prova operacional | Uma entrega legítima com revisão independente e CI no SHA exato, retorno à Factory, recuperação de falha e trabalho autorizado durante indisponibilidade da Factory | D3; gate humano mantido para merge que publica produção |
| D5 | Modelos e equipes | Seleção por papel/projeto/tarefa; modelos econômicos + revisão capaz; perfis/skills versionados, orçamento/egress/capacidade verificados, avaliação de custo por entrega aceita | Política aprovada; pode ser incorporada minimamente em D3/D4 se necessária, sem atrasar a prova por catálogo amplo |
| D6 | Evolução seletiva | Maior paralelismo seguro, visão operacional mínima projeto → especialistas → PRs (FR-14), UX/QA, gestão e eventualmente greenfield real; desativar redundâncias apenas após equivalência operacional | Evidência D4/D5, plano aprovado, rollback e novo escopo quando necessário |

D1–D6 não iniciadas. O [checklist R0–R3](ONBOARDING_CHECKLIST.md) separa aprovação documental, transição do guardião, preflight do motor e entrada isolada. Não há caminho de bypass para D1. O [protocolo de trabalho](WORK_ITEM_PROTOCOL.md) e [matriz de aceite](ACCEPTANCE_SCENARIOS.md) orientam cada fase. A equipe mínima para a primeira entrega é builder de integração + revisor independente, com skills mínimas verificadas, CI determinística e plano existente. O catálogo completo não é precondição. Ver [skills e especialistas](SKILLS_AND_SPECIALISTS.md). O piloto e modelos concretos não foram selecionados; não inventar projeto descartável. Não expandir o escopo durante uma tarefa. Trabalhar em blocos completos até o gate de risco real; dentro de uma fase, tarefas independentes continuam.

## Preparação para início (D0)

[Plano pré-cadastro](PRE_INSTALLATION_PLAN.md) registra a proteção efetiva da main e o impedimento de governança; [primeira missão OPTC-D3-01](FIRST_AGENT_MISSION.md) detalha o candidato inicial do lado Factory, ainda não autorizado; [minutas de skills](MINIMUM_SKILLS_DRAFTS.md) preparam builder/reviewer. Não abrir issue executável, instalar skill ou ativar agente antes dos respectivos gates R0–R3. O inventário read-only da VPS pode ocorrer em paralelo à preparação de D1 quando houver acesso, sem antecipar qualquer alteração de D2. A sequência única de retomada consta em PRE_INSTALLATION_PLAN. D4 é prova operacional distinta de D3.

## Critérios e backlog

- [Requisitos e aceite](REQUIREMENTS_AND_ACCEPTANCE.md) define a matriz e o backlog inicial por ID.
- [Contrato de integração](INTEGRATION_CONTRACT.md) define responsabilidades e fonte de verdade. Não duplicar backlog operacional em Markdown.
- [Operações](OPERATIONS.md) define preflight, recuperação e rollback.
- D0 não conta como execução real, entrega integrada ou 19/19. Certificação global fica em trilha própria, preservando [contrato existente](../FINALIZATION_EXECUTION_CONTRACT.md).

Histórico anterior integral: [PROJECT_PLAN.md no SHA base](https://github.com/leandrosilveiradepaula/ai-product-factory/tree/4377ca195a8ba6fd3992227bd3b357e2332ab19d/PROJECT_PLAN.md). O plano anterior não foi apagado da história nem o runtime alterado.
