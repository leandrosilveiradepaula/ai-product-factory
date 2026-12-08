# Requisitos, critérios e backlog inicial

Status D0. IDs vinculam tarefa, regra, teste e recibo. Não transformar esta lista de objetivos em uma segunda fila. O backlog aprovado da Factory será a autoridade de intenção; motor controla execução. Prioridades e fases em [PROJECT_PLAN](../../PROJECT_PLAN.md).

| ID | Requisito | Aceite objetivo futuro | Fase |
|---|---|---|---|
| FR-01 | Gestão de produto separada da execução | Factory emite tarefa real autorizada e observa recibo/PR sem executar código diretamente | D3–D4 |
| FR-02 | Admissão idempotente | Mesmo envelope reenviado 2x resulta em uma tarefa; divergência rejeitada | D3 |
| FR-03 | Exclusão de executores | Tentativa de segundo executor para alvo autorizado falha sem escrita | D2 |
| FR-04 | Perfis de LLM configuráveis | Dois papéis recebem modelos explicitamente selecionados e recibos comprovam modelo efetivo | D5 |
| FR-05 | Review independente | Revisor read-only distinto reprova defeito, executor repara, novo SHA passa CI e nova revisão | D4–D5 |
| FR-06 | Continuidade | Durante indisponibilidade controlada da Factory, tarefa já autorizada continua e recibo reconcilia sem duplicata | D4 |
| FR-07 | Dependências e bloqueios isolados | A bloqueada não impede B independente elegível; C dependente aguarda sem claim/chamada LLM e é liberada automaticamente após evidência válida do pré-requisito; ciclos/incompatibilidades não liberam | D4/D6 |
| FR-08 | Integração protegida | SHA divergente, CI/review falhos ou gate humano pendente não integram; merge observado reconcilia uma vez | D4 |
| FR-09 | Custos e limites | Perfis/ledger existentes registram custo por papel/tarefa; teto e fallback não autorizado bloqueiam | D5 |
| FR-10 | Estado e memória | Requisito, política, tarefa, PR, evidência e decisão são rastreáveis; não reabrir terminal | D3–D4 |
| FR-11 | Experiência | Mudança de UI futura possui referências, critérios, screenshots reais e QA independente, além de CI | D6 quando aplicável |
| FR-12 | Greenfield | Jornada de produto real especificamente autorizado, não demo ou tarefa sintética; prova separada | D6, não requisito do primeiro piloto |
| FR-13 | Especialização por skills | Perfil selecionado resolve skills obrigatórias aprovadas por papel, versões e compatibilidade; recibo registra conjunto efetivo e bloqueia incompatibilidade | D2–D5 |
| FR-14 | Painel operacional mínimo | Exibir projeto, estado agregado, subagentes reais, estado individual e PRs com links diretos; qualquer subagente rodando implica projeto Rodando; Parado somente com evidência; aguardo por outro agente/CI/gate/ausência de trabalho é normal, com motivo breve quando útil; Parado só após parada/quiescência e Sem dados quando não verificável. Não incluir métricas, logs ou kanban nesta visão | D6, depois da prova operacional |
| NFR-01 | Domínio protegido | Testes de arquitetura rejeitam dependências proibidas e alteração sensível por executor comum | D1/D3 |
| NFR-02 | Segurança | Testes negativos de credenciais, egress, tenant, escopo, replay e privilégios; sem segredo nos logs | D2–D5 |
| NFR-03 | Recuperação | Crash entre publicação/recibo reconcilia sem duplicar PR ou chamada paga | D4 |
| NFR-04 | Simplicidade | Reutilizar motor existente; nenhum novo orquestrador nem store de execução concorrente | Todas |
| NFR-05 | Não regressão | CRM/Financeiro inalterados; gates legados e histórico preservados; alterações permitidas apenas no alvo e fase | Todas |
| NFR-06 | Auditabilidade | Evidências de código e CI por SHA, review e modelo/custo por tarefa; desconhecido explicitado | D3–D5 |
| NFR-07 | Integridade das skills | Skill aprovada/versionada, projeção read-only; tentativa de adulteração, instalação não aprovada ou ampliação de ferramenta/egress é rejeitada | D2–D5 |

Mapeamento: FR-01/02/03/06/07/10 → BR-01/02/03/04/05; FR-04/05/09 → BR-07/09/10; FR-08 → BR-05/06/08/12; FR-11/12 → BR-11/12; FR-13/NFR-07 → BR-16/17/06/13/15; FR-14 → BR-02/03/04/12/16; demais NFRs → BR-06/13/14/15 e demais aplicáveis.

## Limites de produto e casos de uso

A Factory tem como finalidade desenvolver/evoluir produtos reais sob direção do proprietário: intake e entendimento, especificação e arquitetura, backlog, execução delegada, revisão/aceite, release conforme risco e acompanhamento. Projetos existentes e greenfield são fluxos distintos; descoberta e planejamento de greenfield exigem autorização legítima do alvo. O usuário/operador decide produto, regras, prioridades, modelos, orçamento e gates de alto risco; planejador transforma intenção em tarefas; executor realiza trabalho; revisor avalia; controller faz decisões mecânicas e reconciliação. Isso não implica novos papéis de Auth/RBAC neste momento.

Não objetivos da primeira integração: reescrever a Factory, migrar todo código para novas pastas, converter CRM/Financeiro em pilotos concorrentes, automatizar merge produtivo, substituir Supabase ou GitHub, criar microsserviços, implementar catálogo completo de LLMs, redesign ou perseguir 19/19 como condição prévia ao handoff. Manter proteção, documentação de produto e evidências existentes. As entregas são guiadas por [Definition of Ready](WORK_ITEM_PROTOCOL.md) e casos de [aceitação](ACCEPTANCE_SCENARIOS.md).

## Backlog autorizado nesta fase

- D0-01: consolidar mandato, arquitetura, regras e segurança.
- D0-02: consolidar integração, estado, exclusão mútua e recuperação.
- D0-03: especificar seleção de modelos, revisão e custo.
- D0-04: revisar coerência documental, preservar histórico, submeter ao proprietário.

D1–D6 são objetivos futuros, não issues executáveis aprovadas. Não inscrever Factory no motor, criar tarefa operacional, executar CI sintético, alterar guardião, escolher piloto ou gastar LLM nesta fase.

## Definition of Done

Uma tarefa de código futura exige requisito/tarefa versionados, diff dentro de escopo, testes existentes preservados e regressões relevantes, CI e review independente no SHA final, evidência de aceite, registro de custo e bloqueios, autorização aplicável. Tarefa concluída, candidata pronta, merge observado, release e produto certificado são estados diferentes. Para D0: Markdown consistente e versionado, links válidos, nenhuma alteração operacional, pendências explicitadas. A aprovação humana documental não prova implementação.
