# Arquitetura — separação de gestão, domínio e execução

Status: proposta D0. Decisão base [ADR-001](adr/001-independent-factory-agent-runtime.md).

## Visão

```text
Console (Next.js) -> API/BFF -> Application use cases -> Domain + Policies
                                     |                       ^
                                     v                       |
                                Ports/contracts ------------+
                                     |
                     adapters (Supabase, GitHub, Vercel, agent gateway)
                                     |
                     task handoff / evidence reconciliation
                                     |
             motor residente independente: controller + workers + review
                                     |
                        GitHub candidate / CI / human release
```

Os adaptadores dependem de interfaces internas; as regras internas nunca importam adaptadores. Setas de comunicação não são setas de dependência de código. O motor residente não fica dentro do processo da API nem depende de o Console estar online. Não implantar novos serviços, filas distribuídas, banco ou gateway público sem necessidade demonstrada.

## Camadas lógicas

| Camada | Responsabilidade | Proibido |
|---|---|---|
| Front-end | telas, estado de apresentação, interação, acessibilidade | autorização de negócio, secrets, escrita privilegiada direta |
| API/BFF | autenticar, validar schema de entrada, chamar caso de uso, apresentar saída | implementar regra de negócio ou contornar domínio |
| Application | coordenar casos de uso, transações, ports, autorização determinística | depender de UI ou SDK de fornecedor para definir invariantes |
| Domain | entidades, estados válidos, invariantes e critérios de negócio, funções puras quando possível | rede, arquivos, banco, LLM, GitHub, framework web |
| Policies | regras determinísticas de admissão, custo, risco, escopo, release, autorização | delegar decisão a prompt/modelo, efeitos externos |
| Contracts/ports | tipos versionados e interfaces para entrada/saída | dependência de SDK de implementação |
| Infrastructure | adaptadores DB/GitHub/Vercel/provedores, transporte, persistência e reconciliação | decidir regra de negócio |
| Agent runtime | execução independente e checkpoints locais, isolamento, reparo, revisão e evidência | decidir autorização superior, alterar suas proteções, controlar Factory inteira |

Domínio e policies são server-side; não são um microsserviço obrigatório. A pasta sozinha não é segurança: ver [SECURITY](SECURITY.md).

## Estrutura-alvo, não refatoração em massa

Manter `apps/console/`, `src/ai_product_factory/`, `schemas/`, `config/`, `supabase/`, `tests/`. Evolução incremental: `domain/`, `policies/`, `application/`, `contracts/`, `api/`, `infrastructure/`, `integrations/` sob o pacote Python, quando a mudança real justificar. Inventariar e reutilizar antes: `models.py`, `state_machine.py`, `gates.py`, `cost_policy.py`, `release_policy*.py`, `execution_team_planner.py`, `control_plane.py`, `project_memory.py`, `github_rest.py`, `supabase_*.py`. Não declarar mapeamento completo de regras antes de inspeção. O [mapa inicial de domínio e legado](DOMAIN_AND_LEGACY_MAP.md) identifica invariantes já observadas e caminhos de proteção, sem movimentação em massa. TypeScript atual mantém fronteiras do BFF; sem duplicar regras de negócio em TS e Python.

O motor residente permanece em ciclo e repositório/artefato próprios; sua localização versionada e governança devem ser confirmadas antes de mudança. Não copiar engine inteiro para a Factory.

## Fonte oficial por assunto

- Factory: intenção de produto, requisitos, prioridades, critérios, autorização, política e projeção do acompanhamento.
- Motor: claim, checkpoints, estado operacional, tentativas, execução e recibos de consumo da tarefa admitida.
- GitHub: código, branch, commits, PR, checks/CI, merge observado. Plataforma de deploy: release/health observados.
- Não replicar uma fila de execução com duas autoridades. Factory pode persistir intenção/outbox e projeção somente para entrega e reconciliação; não reexecutar diretamente a tarefa entregue.
- Política superior assinada/verificada e envelope local limitam o motor. O controlador local rejeita escopo divergente; nenhuma autorização implícita por texto do modelo.

## Paralelismo

Um executor responsável por repo/alvo; dentro dele, worktrees/escopos independentes e dependências explícitas permitem múltiplos trabalhos. Um único integrador valida base, conflitos e SHA atual antes da integração. Falha de uma tarefa não bloqueia outra independente. Não prometer essa capacidade como instalada; a primeira prova não requer reescrever o scheduler.

## Proteção de continuidade

Se Factory falhar: concluir tarefas já admitidas dentro da validade e limites, persistir recibos; não admitir novas permissões. Se o motor falhar: Factory exibe indisponibilidade e não despacha um executor concorrente. Se GitHub/CI falhar: bloquear integração afetada e conservar trabalho; não declarar aprovação. Produção só com gate humano vigente.
