# Padrões de desenvolvimento

Status D0. Aplicável ao futuro trabalho autorizado; sem alteração de CI/guard nesta fase.

- Começar por tarefa/ID, requisito, regras e critérios; ler AGENTS/MEMORY/PROJECT_PLAN e reconciliar evidências. Não inventar melhorias fora do mandato.
- Reutilizar módulos e contratos existentes. Alterar apenas paths autorizados; domínio/policies sensíveis e testes de caracterização não são editáveis por agente comum. Separar IO e efeitos de regras puras. Sem refatoração em massa.
- Não criar agente, scheduler, store ou framework para resolver o que uma função determinística existente já faz. Não usar LLM para git, lint, cálculo de custo ou verificação mecânica.
- Blocos coerentes de funcionalidade: agrupar correções da mesma causa e adicionar testes; não aumentar PR count artificialmente. Priorizar produto/risco, não auditoria repetida de mesmo código.
- Testes: unitários de domínio, aplicação/ports, integração de adaptadores com isolamento, negativos de autorização/escopo, regressão de comportamento e E2E/visual quando aplicável. Não remover teste antigo para passar CI, não trocar fixtures reais por sucesso simulado. Novo arquivo de regressão quando preservar histórico exigir.
- Cada PR futura: tarefa/requisitos/regras, escopo e risco, base e HEAD, alterações, teste local real ou não executado, CI exata, review independente e custos, limitações, política de release. Sem segredos ou evidências fictícias.
- Guardião B1–B4 existente continua executável; não mentir com `Factory-Intent` ou metadados de certificação. D1 deve tratar transição formal com proteção equivalente, decisão humana e testes negativos.
- Agente corrige falha com evidência, não faz patch especulativo de infra. Não repetir chamada paga quando publicação é incerta. Reconciliar GitHub antes de reexecutar.
- Somente controller confiável publica refs/PR e aplica gates; revisor read-only. Merge de produção da Factory humano. Proibições e rollback em [SECURITY](SECURITY.md) e [OPERATIONS](OPERATIONS.md).
