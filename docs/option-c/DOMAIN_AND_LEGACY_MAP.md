# Mapa inicial do domínio e das fronteiras legadas

Status D0. Inspeção read-only da base Factory `4377ca195a8ba6fd3992227bd3b357e2332ab19d`, em 08/12/2026. Não é inventário exaustivo, autorização de edição ou prova de comportamento em produção. Este mapa existe para impedir reimplementação acidental e identificar quais invariantes precisam ser caracterizadas antes de tocar código.

## Componentes examinados

| Arquivo existente em src/ai_product_factory/ | Responsabilidade observada | Destino lógico / regra |
|---|---|---|
| [state_machine.py](https://github.com/leandrosilveiradepaula/ai-product-factory/blob/4377ca195a8ba6fd3992227bd3b357e2332ab19d/src/ai_product_factory/state_machine.py) | Transições de lifecycle, rejeição de saltos inválidos; lifecycle não prova release humano | Domínio; BR-05/08/12 |
| [project_execution_control.py](https://github.com/leandrosilveiradepaula/ai-product-factory/blob/4377ca195a8ba6fd3992227bd3b357e2332ab19d/src/ai_product_factory/project_execution_control.py) | Estado draft/running/pausing/paused/stopping/stopped, CAS de versão, geração, ator e quiescência | Domínio/policy; BR-01/02/04/15 |
| [cost_policy.py](https://github.com/leandrosilveiradepaula/ai-product-factory/blob/4377ca195a8ba6fd3992227bd3b357e2332ab19d/src/ai_product_factory/cost_policy.py) | Decisão determinística de teto com Decimal; reserva desconhecida negada em modo estrito | Policy; BR-09/10 |
| [release_policy_engine.py](https://github.com/leandrosilveiradepaula/ai-product-factory/blob/4377ca195a8ba6fd3992227bd3b357e2332ab19d/src/ai_product_factory/release_policy_engine.py) | Política exige proibição de auto-merge produtivo, gate humano, avaliação de DoD/custo/rollback | Policy; BR-06/08/12 |
| [execution_team_planner.py](https://github.com/leandrosilveiradepaula/ai-product-factory/blob/4377ca195a8ba6fd3992227bd3b357e2332ab19d/src/ai_product_factory/execution_team_planner.py) | Papéis, capacidades, conflitos de escopo, separação de lanes builder/especialista | Aplicação/policy; BR-02/07/09 |
| [architecture_guardian.py](https://github.com/leandrosilveiradepaula/ai-product-factory/blob/4377ca195a8ba6fd3992227bd3b357e2332ab19d/src/ai_product_factory/architecture_guardian.py) | Classificação estática de riscos de diff, segredos, SQL, RLS e workflows; não substitui QA real | Verificação confiável, fora do poder de edição comum; BR-06/13 |
| [scripts/check_block1_focus.py](https://github.com/leandrosilveiradepaula/ai-product-factory/blob/4377ca195a8ba6fd3992227bd3b357e2332ab19d/scripts/check_block1_focus.py) | Guardião de identidade, SHA, caminho, metadados e foco B1–B4; carregado da base conforme contrato existente | Governança protegida; D1, nunca contornar |

Mapeamento preliminar por inventário de nomes (não auditoria integral de implementação): `models.py`, `gates.py`, `definition_of_done.py`, `agent_scheduler.py`, `cost_observability.py`, `project_memory.py`, `project_brain.py`, `control_plane.py`, `github_rest.py`, `supabase_*.py`, `runtime_worker.py`, `change_set_worker.py`, `release_followup_queue.py`, `apps/console/app/`, `apps/console/lib/`. Inventariar entrypoints e chamadas reais somente para o primeiro fluxo selecionado, ampliando conforme trabalho concreto. Não classificar todo arquivo por nome e não movimentar o pacote em massa.

## Proteção prática — proposta de matriz de escrita

| Família | Escrita pelo agente executor comum? | Tratamento |
|---|---|---|
| UI / API / aplicação / adaptador da tarefa | Somente arquivos concretos do envelope | Teste, revisão, CI e escopo |
| Domínio e policies, incluindo módulos legados que guardam invariantes | Não por padrão | Tarefa separada, caracterização de comportamento, autorização específica, revisão humana |
| Contratos de autenticação/autorização, RLS, migrations, segurança, segredos, custo e release | Não por padrão | Gate de risco e revisão independente; aplicação produtiva separada |
| AGENTS, MEMORY normativo, plano, regras, workflows, scripts de guarda, testes de caracterização, configuração de credenciais/limites | Não por executor de tarefa funcional | Decisão de governança e revisão humana; acrescentar testes de regressão em arquivos permitidos sem enfraquecer anteriores |
| Motor compartilhado, unidade de serviço, instalador, política local | Não pelo executor da Factory | Versão independente, administrador autorizado; não permitir autoalteração do executor |

A matriz não é allowlist executável. D1/D2 deve derivar paths e verificadores exatos, inclusive dependências indiretas, de cada base real. Uma mudança em adapter/API que contorne invariantes é tão sensível quanto modificar o domínio. A regra aplicável é a interseção de política Factory, limites locais e credencial real.

## Princípios de extração incremental

Para cada tarefa, identificar regra atualmente executada, entrypoints e transação/fonte autoritativa; preservar contratos externos e testes de caracterização; extrair somente o necessário; manter interfaces antigas por compatibilidade quando preciso. Não duplicar decisões de autorização em TypeScript, Python e SQL: domínio define semântica; o limite de dados/efeitos (RPC/RLS, controller, GitHub) deve impor a mesma invariante no local apropriado, e falhar fechado. Não substituir RLS por código de aplicação.

O domínio conhece regras e tipos, não Supabase/GitHub/LLM. A aplicação orquestra ports e efeitos, o adapter traduz IO. Teste futuro de dependência não pode apenas verificar nomes de pastas. A fronteira da escrita deve estar protegida fora do processo que gera código.

## Separação de responsabilidade do motor

O motor residente deve ter fonte, versão/hashes, testes, contrato e mecanismo de instalação/rollback próprios, verificáveis. Não assumir que a cópia de arquivos na VPS está versionada ou restaurável. A Factory não recebe permissão de editar esse motor por estar integrando-se a ele. Registrar versão de controller/worker/adapter em recibos futuros; compatibilidade de protocolo testada antes de upgrade.
