# ADR-001 — Factory e agentes independentes (opção C)

Data: 08/12/2026. Status: direção escolhida pelo proprietário; detalhamento em revisão documental. Implementação não autorizada nesta fase.

## Contexto

Factory possui gestão de produto, especialistas, memória, governança e certificação, mas a operação histórica sofreu acoplamento, dependências e regressões de provas. Agentes residentes demonstraram evolução de repositórios existentes em 08/12, porém ainda não comprovaram greenfield completo, estabilidade prolongada, paralelismo intrarrepo ou seleção dinâmica de LLM. Não confundir volume de PRs com valor.

## Alternativas

A: incorporar motor na Factory — risco de sujeitar executor às dependências antigas. B: portar gestão da Factory para o motor — risco de reconstruir plataforma e duplicar componentes. C: independência com contrato — preservar ambos, provar integração mínima e evoluir somente por necessidade observada.

## Decisão

Opção C. Factory é gestão/autoridade de intenção e governança; motor é execução. GitHub é fonte de código/CI. Sem fusão, sem novo orquestrador, sem dupla autoridade. Arquitetura limpa e domínio protegido. Seleção de LLM por função com executor adequado ao custo/complexidade, revisor independente mais capaz e gates determinísticos. Inspirado em Orca, sem exigir seu runtime. Preservar CRM/Financeiro e políticas de produção. Não voltar à prioridade exclusiva de 19/19 na nova frente; manter certificação válida e trilha separada.

## Consequências

Necessidade de contrato mínimo, identidade idempotente, owner único do repo/alvo, revisão de governança executável e prova operacional. Risco de duplicidade mitigado por fonte de verdade e exclusão mútua. Risco de custo e qualidade mitigado por perfil, orçamento e review. Estado local do motor exige recuperação/backup verificados; não declarar disponibilidade elevada sem prova.

## Decisões pendentes

Forma mínima de transporte/handoff, projeto piloto real, modelo/provedor/effort por papel, limites de custo, política de egress, caminhos protegidos concretos, cadastro e quiescência do executor legado. Resolver somente quando necessário e com aprovação apropriada. D0 exclusivamente documentação.
