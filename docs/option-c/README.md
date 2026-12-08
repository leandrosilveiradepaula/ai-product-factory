# Opção C — documentação de arquitetura e execução

**Candidato para revisão do proprietário, 08/12/2026.** Somente Markdown nesta branch; nada instalado ou ativado. A opção C foi escolhida pelo proprietário, assim como o trabalho documental e a seleção de modelos por agente. Detalhes de implementação a seguir são proposta para aprovação, não autorização operacional.

## Referências oficiais e únicas

| Tema | Documento |
|---|---|
| Mandato e foco | [AGENTS](../../AGENTS.md) |
| Decisões e continuidade | [MEMORY](../../MEMORY.md) |
| Fases e prioridades | [PROJECT_PLAN](../../PROJECT_PLAN.md) |
| Arquitetura e dependências | [ARCHITECTURE](ARCHITECTURE.md) |
| Regras numeradas | [BUSINESS_RULES](BUSINESS_RULES.md) |
| Segurança e proteção do domínio | [SECURITY](SECURITY.md) |
| Integração e estados | [INTEGRATION_CONTRACT](INTEGRATION_CONTRACT.md) |
| Seleção de modelos, revisão e custos | [MODEL_AND_AGENT_POLICY](MODEL_AND_AGENT_POLICY.md) |
| Perfis, competências, catálogo e ciclo de vida das skills | [SKILLS_AND_SPECIALISTS](SKILLS_AND_SPECIALISTS.md) |
| Requisitos, critérios e backlog inicial | [REQUIREMENTS_AND_ACCEPTANCE](REQUIREMENTS_AND_ACCEPTANCE.md) |
| Padrões de desenvolvimento e PRs | [DEVELOPMENT_STANDARDS](DEVELOPMENT_STANDARDS.md) |
| Experiência e design | [DESIGN_AND_EXPERIENCE](DESIGN_AND_EXPERIENCE.md) |
| Operação, incidentes e rollback | [OPERATIONS](OPERATIONS.md) |
| Decisão arquitetural | [ADR-001](adr/001-independent-factory-agent-runtime.md) |
| Preparação das tarefas e handoff | [WORK_ITEM_PROTOCOL](WORK_ITEM_PROTOCOL.md) |
| Mapa inicial de regras e fronteiras legadas | [DOMAIN_AND_LEGACY_MAP](DOMAIN_AND_LEGACY_MAP.md) |
| Checklist pré-cadastro e decisões pendentes | [ONBOARDING_CHECKLIST](ONBOARDING_CHECKLIST.md) |
| Cenários verificáveis de aceitação | [ACCEPTANCE_SCENARIOS](ACCEPTANCE_SCENARIOS.md) |
| Evidências de governança e preparação pré-cadastro | [PRE_INSTALLATION_PLAN](PRE_INSTALLATION_PLAN.md) |
| Primeira missão proposta, ainda não executável | [FIRST_AGENT_MISSION](FIRST_AGENT_MISSION.md) |
| Minutas das skills iniciais, não instaláveis | [MINIMUM_SKILLS_DRAFTS](MINIMUM_SKILLS_DRAFTS.md) |

## Como ler o acervo anterior

Não mover nem reescrever os contratos históricos de evidência, testes ou segurança nesta fase. A base é `4377ca195a8ba6fd3992227bd3b357e2332ab19d`. O runtime legado, seu guardião B1–B4, seus gates e estados permanecem intactos. A proposta substitui a prioridade exclusiva de certificação **somente após aprovação documental**; não altera o guardião executável automaticamente. [ARCHITECTURE](../ARCHITECTURE.md), [MULTI_AGENT_ARCHITECTURE](../MULTI_AGENT_ARCHITECTURE.md), [MODEL_EXECUTOR](../MODEL_EXECUTOR.md) e [CODEX_POLICY](../CODEX_POLICY.md) descrevem o desenho legado. Seus conceitos úteis devem ser reaproveitados, não duplicados. [PRODUCT_EXPERIENCE_CONTRACT](../PRODUCT_EXPERIENCE_CONTRACT.md), [QUALITY_GATES](../QUALITY_GATES.md) e [RELEASE_AUTONOMY](../RELEASE_AUTONOMY.md) mantêm controles aplicáveis. Não marcar antigas provas como atuais.

## Revisão obrigatória

Aprovar ou corrigir arquitetura, fronteiras, política de modelos e critérios antes de qualquer código. Seleção de piloto, modelos concretos, preços, orçamentos, dados permitidos, skills mínimas/versões e compatibilidade real, configuração de cadastro e transição do guardião continuam pendentes. Não abrir PR de execução ou iniciar agente nesta fase.
