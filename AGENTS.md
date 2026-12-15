## PRIORIDADE VINCULANTE — FECHAMENTO DOS 19 CRITÉRIOS (09/11/2026)

**PLANO OBRIGATÓRIO:** [docs/PLANO_CERTIFICACAO_19_CRITERIOS.md](docs/PLANO_CERTIFICACAO_19_CRITERIOS.md). **MEMÓRIA OPERACIONAL OBRIGATÓRIA:** [MEMORY.md](MEMORY.md) (ler antes de decidir próximo trabalho; estado histórico deve ser reconciliado com GitHub/Supabase). Antes de gerar novo trabalho, ler o plano e reconciliar o certificado persistido no SHA da `main`. Seguir **B1 inventário → B2 segurança/runtime → B3 Console/UX → B4 jornada real/E2E**, sem desviar para outro produto ou expandir funcionalidades fora de defeito que bloqueie a certificação. Não contar sucesso de CI como `product_ready`. Executar autonomamente etapas seguras e somente solicitar ação humana em gates reais (produção/merge, acesso, custo, migration ou ação irreversível). O baseline histórico de 09/11 era 9 PASS, 3 PARTIAL, 7 MISSING; recalcular no Control Plane antes de reportar. **"Prossiga" significa continuar esse plano.**

# PRIORIDADE VIGENTE — CERTIFICAÇÃO DA FACTORY (27/10/2026)

**Antes de qualquer nova issue, PR ou run:** ler o [contrato de finalização](docs/FINALIZATION_EXECUTION_CONTRACT.md) e conferir SHA/CI/Control Plane reais. As notas abaixo são histórico e não anulam esta prioridade.

Ordem: verificar independentemente os seis domínios no SHA corrente; reutilizar as Provas 1/2 e cenários já comprovados da Prova 3; usar o **CRM Infodive como piloto existing** somente com Start/trabalho legítimos, sem reabrir Change Sets terminais. A F6 greenfield exige **produto novo, real e explicitamente autorizado**. O Service Desk independente foi aposentado, está `stopped` e integra o CRM como módulo: sua PR #10, o run 503 e o antigo procedimento de recovery não devem ser reativados.

Sem projeto descartável, test-only Start, benchmark SQL 63, chamadas pagas apenas para sondar, credenciais copiadas, migrations não autorizadas, relaxamento de RLS ou auto-merge. Orquestração determinística em Python; Codex executor seletivo. Produção só por merge humano. **`product_ready=false` até avaliação independente, durável, atual e íntegra dos seis domínios.**

---

## 26/10/2026 — Evidências atuais e limite de certificação global (candidato)

- A PR #1105 foi mergeada humanamente em `main=112ec58d2043b07426c4c498cd278bb6c888da05`. A migration versionada `20261025214000_repin_terminal_repair_history.sql` foi aplicada com autorização explícita no Supabase Factory; versão registrada `20261025235649`. A função segue `SECURITY INVOKER`: `service_role` pode executar, `anon` e `authenticated` não podem.
- Reconciliação real `project.delivery_target.reconciled` em `2026-10-26T00:26:07Z`: `updated`, `github_actions_exact_sha`, SHA `0429872652e8cb2bc0e9cde618bf5e848190e186` → `08257c0d545bf98c7f34ae40d8b2e221468764ab`, geração `12→13` e versão `11→12`. Não reabrir o Change Set concluído `673a2fc7-5f8c-40da-8bec-18ff6bb7eeed`.
- A auditoria global antiga `#40211772093` era `product_ready=false`, seis domínios não verificados. CI, homologação real CRM e um scheduler verde **não** criam uma avaliação independente atual do produto inteiro.
- Neste candidato, o observer global rejeita status `Vercel` de projeto/tenant não pertencentes à Factory e impede `product_ready=true` enquanto o status do deployment exato está `pending`. Esse é um controle de integridade da evidência, **não** uma certificação de UX, segurança ou operações. CI exata é necessária antes de qualquer merge humano.
- As seções anteriores documentam *candidatos históricos*; não devem ser interpretadas como estado atual de migration, merge ou prova. Nenhuma alteração de Console, RLS, API paga, CRM ou produção é feita nesta branch.

## 25/10/2026 — Re-pin não produtivo vs histórico terminal de CI repair

A Factory corrigiu a captura autenticada do Console na PR #1104 (merge humano `4585ef50ccee5dcb6740cda7221af0f58990b0f4`), CI pós-merge 2/2 verde, sem novo deployment do Console. **A certificação global permanece `product_ready=false`.**

O scheduler `candidate-repin` do projeto existente CRM mostrou falhas recorrentes: workflow [#40234666427](https://github.com/leandrosilveiradepaula/ai-product-factory/actions/runs/40234666427) e anteriores; log Supabase registrou HTTP 409 da RPC `factory_repin_nonproduction_target_v1`. O CRM está `running`, `factory_control_quiescent=true`, sem Change Sets ativos, mas há dois `repair_pending` históricos sem lease, ligados à tarefa-raiz **completed** `401d0fda-7932-435d-ae0d-955801ad2b83` e ao Change Set **completed** `673a2fc7-5f8c-40da-8bec-18ff6bb7eeed`. Isso não representa novo trabalho executável e **não autoriza reprocessar esse Change Set**.

A migration candidata `20261025214000_repin_terminal_repair_history.sql` mantém a RPC CAS `SECURITY INVOKER` e service_role-only; só exclui do predicado de trabalho ativo um run `repair_pending` com `metadata.change_set_id` referenciando exatamente Change Set `completed` do mesmo projeto, `root_task_id` igual à tarefa `completed`, e **ambos** run/CS sem lease e sem expiry. Todos os outros estados, evidências de GitHub/CI, version/generation CAS, produção e gates permanecem fail-closed. Nunca modificar runs antigos, criar política RLS permissiva, auto-merge ou usar modelo pago para esse diagnóstico. Migration de produção **requer autorização humana separada** após merge e CI.

## Segurança de navegador autenticado / Vercel — 25/10/2026

Um site arbitrário sob `*.vercel.app` **não pertence necessariamente à Factory**. Antes de enviar `x-vercel-trusted-oidc-idp-token` ou credenciais de um operador temporário de Supabase Auth, resolver, verificar e capturar **somente** a origem canônica do Console ou hostname de deployment vinculado a `ai-product-factory-console` na equipe `leandros-projects-102e32ab`, sem URL arbitrária. Resposta de `/api/health` com SHA/service não certifica domínio/projeto. Status Vercel do GitHub precisa apontar a deployment do projeto oficial no SHA exato. Hosts/tenant malformados e provas contraditórias falham fechados. Capturas autenticadas que provisionam acesso sensível não devem ser disparadas por mudanças só em scripts de teste; `workflow_dispatch` requer autorização consciente. CI de regressão usa mocks, zero credenciais e zero rede, sem trocar gate humano de merge por auto-merge. Auditar scripts, workflows e operadores temporários antes de autenticar. `product_ready` não decorre deste gate isolado.

## 25/10/2026 — Provas 2/3 e certificação exata de Preview (PR candidata)

Após merge humano do CRM #197 em `preview/hardening-release-candidate` (merge SHA `08257c0d545bf98c7f34ae40d8b2e221468764ab`), a Factory observou CI pós-merge 4/4, Vercel READY, Playwright success no mesmo SHA, run `eafd1ac1-b57d-47d9-98eb-55a90003e6db` `integrated` e Change Set `673a2fc7-5f8c-40da-8bec-18ff6bb7eeed` `completed`; evento `change_set.nonproduction_merge.observed` declara `production_released=false`. A Prova 2 em **homologação** está comprovada. A Prova 3 possui regressões PostgreSQL isoladas de resiliência e fatos operacionais, mas isso **não** substitui avaliação global de seis domínios.

O auditor OWNER legado `/factory-journey-audit` continua exigindo `operations` de **produção** e não deve ser relaxado para aprovar Preview. O candidato opt-in `scope=nonproduction`, descrito em `docs/JOURNEY_NONPRODUCTION_EVIDENCE.md`, requer proveniência de todas as ondas de CI repair, SHA do PR, deployment/browser do candidato, evento atômico de merge humano, novo snapshot de browser no SHA de merge e vínculo de projeto/run/epoch. Retorna um status tipado independente `integrated_nonproduction`, com `human_release_observed` e `operations` ainda não alcançados, `product_ready=false`, sem escrita, sem modelo pago, sem release e sem alteração de RLS. Código candidato só vale após CI e merge humano da PR da Factory. Não repetir Starts, não ressuscitar runs históricos, não inventar produção.

## Prova 2 — continuação OWNER de greenfield já criado (PR #1079, candidato de 23/10/2026)

Objetivo: demonstrar a autonomia da **Factory** usando o Service Desk real, não concluir o produto Service Desk manualmente. O Start original do Console foi autenticado e auditado até Implementação; o Change Set histórico bloqueado pelo merge prematuro de PR #7 deve permanecer bloqueado, sem falso backfill ou aprovação retroativa. A PR #5 do Service Desk, corrigida manualmente, é evidência técnica externa, **não** autoria do executor Factory.

A migration versionada \`20261023214000_factory_greenfield_owner_continuation.sql\`, após **merge humano e aplicação explicitamente autorizada**, estende a RPC OWNER existente apenas para um \`project_kind=greenfield\` com intake Console original comprovado, bootstrap root concluído, par request/operator/anexos/auditorias exatos e projeto \`running\` sem outro ciclo ativo. Idempotência e auditoria \`github-owner\` continuam obrigatórias. Novo pedido legítimo deve ser publicado na issue operacional #1055 como comentário do OWNER, primeira linha exata \`/factory-start infodive-service-desk\`, seguido de escopo real de prova 2. Não simular ator, não chamar SQL ad hoc como Start, não reutilizar a antiga run bloqueada.

**Limites:** PR #1079 não aplica migration, não faz auto-merge nem autoriza custo de LLM. O Preview obrigatório do Service Desk já possui política positiva \`provider=vercel, mode=github, required=true\` registrada por RPC, mas um Preview hospedado sem banco pode retornar \`/api/session=503\` e não é browser-evidence PASS. Exigir PR/CI/QA e Preview SHA-exatos da **nova** linhagem até gate humano; release só após merge humano observado. Prova 2 permanece NÃO PASS enquanto a Factory não produzir essa cadeia real. Prova 3 inicia depois.

## Retomada de planejamento paga somente do estágio pendente (23/10/2026 — candidato)

Quando Product Stage falhar após `reconciliation` e `gap_analysis` efetivamente concluídas por causa do teto interno, **não usar** `factory_retry_failed_run`: ele volta a enfileirar todos os estágios e pode gastar novamente. A RPC nova `factory_resume_failed_product_planning_v1` exige source run `failed` por `reserved provider cost exceeds remaining budget`, geração atual, projeto ativo, source `github-owner`/`factory-console`, evidência de `run.stage.recorded` e `product.stage.persisted` do mesmo run/task, snapshot exato e último `gap_analysis` sem escrita posterior. Cria **somente** novo run com `stages=['planning']`, sem alterar source run nem reiniciar modelo. A leitura Python revalida checkpoint, projeto, snapshot, candidate SHA e epoch antes de qualquer chamada paga. SQL e CLI são server-side/fail-closed.

Ativação não é implícita: primeiro CI/QA de PostgreSQL isolado → merge humano → deploy broker OIDC OWNER-first restritivo → migration autorizada → revisão do ledger e teto interno aprovado → comando OWNER na issue #1055 `/factory-resume-planning run=<root_uuid>`. Exige comentário GitHub original, UID/issue/sender imutáveis; cron, dispatch e usuários não-OWNER não podem chamar a nova RPC pelo broker. Não alterar orçamento, não comprar créditos e não usar modelo para teste de readiness. Release sempre aguarda merge humano.

## Start autenticado por GitHub OWNER (canal sem Console; rollout sujeito a gates)

Um novo ciclo de **projeto existing ou greenfield previamente criado com intake Console atômico verificado** pode ser admitido somente por comentário GitHub OWNER no ponto operacional fixo #1055, comando exato na primeira linha `/factory-start <project_key>`, e descrição de escopo nas linhas seguintes (até 6000 caracteres). Não inventar um Start por SQL ad hoc, por ferramenta administrativa, por comentário de terceiros ou pela mera existência de `factory_runs`. O parser deve validar identidade imutável repo/owner/sender/comment/issue, main, evento `created`, e o broker OIDC restringe exclusivamente a nova RPC a `issue_comment` do OWNER no workflow principal. O evento é **público**: jamais colocar segredos ou informação confidencial na descrição.

A RPC versionada `factory_enqueue_github_owner_continuation_v1`, SECURITY INVOKER/service-role-only, registra `source=github-owner`, par exato de auditoria humana/sistema, request id derivado do GitHub comment id, geração do controle e task/run sob lock único. O leitor de jornada deve aceitar essa proveniência apenas quando os recibos e root metadata correspondem, em paralelo ao caminho Console anterior. Estado pausado/parado, greenfield sem intake Console original e bootstrap concluído, geração inválida, ciclo já ativo ou replay divergente bloqueiam. Wake de `workflow_dispatch` ocorre somente após commit e é best-effort; failure não cancela Start e cron pode recuperar. A Factory não aplica migration/deploy broker/produção, não amplia quota, não executa benchmark pago ou auto-merge implicitamente. Ordem de ativação: CI/QA → merge humano → deploy restritivo do broker autorizado → migration autorizada → comando OWNER legítimo → auditoria da jornada exata.

# AGENTS.md

## Regra principal

Este repositorio implementa uma fabrica autonoma de desenvolvimento. O objetivo nao e maximizar chamadas de agentes; e maximizar resultado confiavel com o minimo de custo e intervencao humana.

## Ordem de preferencia de execucao

1. Ferramenta direta e deterministica.
2. ChatGPT/orquestrador com acesso direto ao repositorio/servico.
3. Agente especializado de baixo custo.
4. Codex somente quando a complexidade justificar.

Enquanto a autenticacao autonoma do Codex nao estiver disponivel, uma tarefa realmente classificada para Codex pode usar handoff manual duravel: a Factory prepara a GitHub Issue, espera o PR produzido pelo operador no Codex e retoma automaticamente em CI. Isso nao transforma complexidade em gate de produto e nao bloqueia tarefas Direct/API independentes.

## Nao usar Codex para

- discovery;
- PRD;
- documentacao;
- operacoes GitHub simples;
- operacoes Supabase simples;
- deploy/configuracao simples no Vercel;
- alteracoes pequenas e localizadas;
- leitura de logs e consolidacao de resultados.

## Considerar Codex para

- refatoracao grande em muitos arquivos;
- debug profundo com varias camadas;
- implementacao complexa com muitos ciclos editar/testar/corrigir;
- migracao mecanica extensa;
- investigacao de codebase muito ampla quando o executor direto nao for suficiente.

## Gates humanos

Nunca executar automaticamente:
- exclusao ou perda potencial de dados de producao;
- deploy de alto impacto em producao;
- criacao de servico pago recorrente sem aprovacao;
- alteracoes sensiveis de autenticacao/permissao que ampliem acesso;
- mudanca material de requisito de produto.

## Disciplina de commits e consumo de CI

Para reduzir GitHub Actions e Vercel sem reduzir cobertura:

- agrupe alteracoes relacionadas em um unico commit antes de atualizar uma branch remota quando a ferramenta suportar tree/commit atomico;
- nao publique um commit intermediario por arquivo apenas para montar a mesma mudanca;
- quando commits sucessivos forem inevitaveis, mantenha apenas o head mais recente como candidato e deixe CI/Preview cancelar ou ignorar trabalho obsoleto;
- abra/atualize PR somente quando existir um candidato coerente; evite churn de head que dispare validacoes e Previews sem valor;
- nunca contorne o budget de Preview para compensar excesso de commits; corrija a origem do churn.

## Regra de merge e release

O operador/orquestrador esta autorizado a executar diretamente merges de PRs elegiveis quando o merge **nao publica producao** e todos os gates aplicaveis estiverem verdes. Nesses casos nao e necessario pedir confirmacao humana a cada PR.

Condicoes minimas para merge operacional autonomo:
- CI e acceptance aplicaveis verdes;
- PR mergeable e head SHA ainda igual ao SHA verificado;
- nenhuma mudanca material de requisito;
- nenhuma perda/destruicao de dados;
- nenhuma ampliacao de acesso sensivel;
- nenhuma criacao de servico pago recorrente;
- o merge nao dispara release de producao.

Isso e autorizacao do operador, nao capacidade do runtime. O adapter GitHub da Factory continua sem funcao de merge automatico e o recurso GitHub auto-merge nao deve ser habilitado como atalho.

CI verde, quality gate e Preview verificado nao autorizam merge de producao. Quando o merge do PR publica producao, a Factory deve parar em `awaiting_release`. Esse merge continua sendo uma acao humana explicita.

A acao humana pode acontecer no GitHub ou, quando o Console de producao estiver explicitamente ativado com credencial dedicada e allowlist, pelo botao administrativo de merge do proprio Console. Isso nao e auto-merge: nao existe scheduler, agente, runtime Python ou adapter capaz de acionar esse caminho. O Console revalida release report, PR aberto, branch base, repository allowlist e SHA candidato exato antes de chamar o GitHub. O release observer continua reconciliando uma acao humana ja realizada.

Migrations de producao seguem a mesma fronteira humana. Quando um gate duravel declara `requested_action=apply_control_plane_migration`, um administrador pode aplicar a migration pelo Console somente por clique explicito. O Console busca o SQL apenas do arquivo versionado no SHA candidato, revalida PR/checks/politica, usa credencial Supabase Management dedicada somente server-side e aplica pelo endpoint oficial de migrations. Scheduler, runtime Python e agentes nao podem acionar esse caminho automaticamente.

## Semantica de prontidao

Nunca use "pronto", "concluido", "100%" ou equivalente para um produto inteiro com base apenas em uma tarefa, PR, CI verde, Preview, release candidate ou fluxo parcial validado.

A Factory deve distinguir explicitamente quatro escopos:

1. **work_item_complete**: a tarefa/change set atual cumpriu seus criterios e evidencias;
2. **release_candidate_ready**: o SHA candidato cumpriu os gates aplicaveis para chegar ao gate humano de producao;
3. **release_completed**: um release humano foi observado e reconciliado;
4. **product_ready**: o produto inteiro passou por auditoria global e possui evidencias atuais de seguranca, autorizacao/isolamento, observabilidade/operacao, estrategia de testes, experiencia de produto (quando aplicavel), documentacao/runbook e ausencia de blockers criticos conhecidos.

`release_candidate_ready` e `release_completed` **nao implicam** `product_ready`. A ausencia de issues abertas tambem nao prova prontidao do produto. Quando nao houver uma auditoria global recente e duravel, o estado de produto deve ser `not_assessed` ou `not_ready`, nunca inferido como pronto.

Antes de declarar um app/projeto pronto, reconciliar o produto como um todo e registrar explicitamente os blockers e as evidencias. Para produtos existentes importados, a auditoria inicial deve procurar divida herdada (mocks/no-ops, seguranca/RBAC/RLS, observabilidade, testes/E2E, UX/a11y/responsividade, documentacao e operacao), mesmo que a tarefa atual nao toque essas areas.

## Regra obrigatoria: cinco blocos por ciclo de desenvolvimento

Ao receber "prossiga", "continue" ou pedido equivalente para desenvolver a Factory, tratar a rodada como um **ciclo de entrega**, nunca como um unico commit, teste ou ajuste.

1. Antes de editar, identificar **cinco blocos substanciais** ligados a prioridade atual (por exemplo: fluxo operacional, workers, seguranca/concorrencia, interface, testes/evidencias).
2. Executar os cinco blocos na mesma rodada, de forma autonoma. Um bloco deve produzir mudanca funcional, integracao, correcao ou evidencia verificavel; consultar status de CI, isoladamente, nao conta como bloco.
3. Agrupar mudancas relacionadas em uma PR e minimizar commits/workflows desnecessarios. Nao abrir PR para cada pequena correcao.
4. Validar testes e CI, investigar falhas e corrigir quando possivel. Para Console, exigir Preview verificado no SHA exato quando aplicavel.
5. **Nao encerrar a rodada apos o primeiro commit, primeira verificacao ou primeiro bloco.** Entregar um relatorio consolidado apenas apos os cinco blocos ou diante de um bloqueio externo real.
6. Se um bloco depender de credencial, permissao, custo ou gate humano, registrar o impedimento e prosseguir nos blocos independentes.
7. Nunca afirmar que os cinco blocos foram concluidos sem evidencias. Distinguir claramente implementado, testado, pendente e bloqueado.
8. Os gates existentes prevalecem: nao realizar merge de producao, migration de producao, ampliacao sensivel de acesso, compra ou outra acao irreversivel sem autorizacao humana especifica.

**Criterio de encerramento:** cinco blocos substanciais concluidos e verificados, ou impossibilidade real de continuar com seguranca. Respostas de progresso e commits isolados nao substituem esse criterio.


## Política de testes: offline-first antes de modelos pagos

Em toda evolução da Factory, executar primeiro testes unitários, regressões,
contratos, simulações determinísticas, PostgreSQL local, CI e Preview/browser
quando aplicável. Nunca consumir API de modelo apenas para smoke, readiness,
credenciais/quota ou tentativa de resolver falha reproduzível sem modelo.
Usar modelo pago somente para capacidade que realmente necessita de semântica
de LLM, após preflight estrutural e dentro do ledger/budget/reserva real.
Custo pago desconhecido bloqueia; nenhuma compra automática.

O auditor separado \`scripts/audit_offline_product_preflight.py\` é somente
leitura e nunca reabre runs. \`source_preflight=verified\` não significa
Product Stage concluído nem E2E verificado. \`docs/OFFLINE_PRODUCT_PREFLIGHT.md\`
é o procedimento operacional.

## Execucao direta de auditorias gratuitas

Se o conector GitHub da conversa nao expuser workflow_dispatch, preferir o
canal owner-only de issue_comment com o comando exato
`/factory-offline-preflight <project_key> <run_uuid>` na issue da Factory.
O job usa workflow main ja autorizado, apenas GET, parsing estrito e
permissoes read-only de GitHub. Nao converter isso em Start/retry/merge
automaticos ou autorizacao para uso de modelo pago.


## Admissao de fonte antes de qualquer modelo pago

Em continuacoes `platform` com `reconciliation`, verificar governanca,
SHA exato e escopo por GET antes de enviar prompt ao modelo.
Recibos estruturalmente invalidos ou contraditorios bloqueiam consumo
pago com motivo fixo redigido; nao gravar erros vindos do provedor.

Arquivos ausentes podem ser novos arquivos a desenvolver; trechos omitidos
ou truncados podem representar trabalho complexo, nunca gate humano automatico.
Classificar escopo como `complete`, `partial`, `new_files_only` ou
`unscoped`, sem afirmar codigo verificado quando nao foi inspecionado.
Sem chamadas LLM de sondagem, sem hardcodes de cliente, nem auto-merge,
migrations ou alteracao de budget.

## Evidencia executada versus simulacao em Product Stage

Nunca considerar `requires_model=true`, `deferred=true` ou modos
`placeholder/mock/fixture/simulated/dry_run` como Discovery,
Specification, Planning ou Reconciliation concluidos. O worker deve
falhar fechado antes de gravar status `completed` ou avançar a run.
Modelos pagos so podem produzir progresso real dentro do ledger; resultados
deterministicos genuinos continuam possiveis sem esses marcadores.

Planning nao pode concluir uma run sem um array `tasks` e pelo menos
uma tarefa acionavel ou decisao material ainda nao resolvida. Se nao houver
trabalho, registrar o impedimento tecnico como evidencia: nunca fabricar
tarefas nem marcar a implementacao ou E2E como realizada.


## Change Set para projeto platform

`factory_projects.project_kind='platform'` e classe operacional valida,
distinta de `existing` importado (exige PR Preview fixado) e de
`greenfield`. O Product Stage, o work-unit builder, o claim de
integracao e o integrador devem aceitar somente este tipo explicito
gravado no Control Plane. Para platform, capturar `main` no SHA exato,
congelar a fonte do Change Set e rejeitar deriva do SHA antes de
materializar integracao; PR final tem base `main` protegida.
Nunca escrever/mergear diretamente em `main` pelo runtime.

Quando uma run real ficar blocked ANTES de produzir qualquer commit,
nao pagar Discovery/Planning novamente sem necessidade. Uma recuperacao
pontual so pode ocorrer por RPC versionada, explicitamente autorizada,
com provas de escopo, identidade do run, generation, work unit sem
base/output e blocker imutavel. Proibido retry generico ou repassar a
mesma run de Product Stage ao modelo.


## Auditoria E2E de um Start ou continuation iniciado por humano

Nao inferir prontida completa da Factory somente por CI, PR ou release.
O auditor `autonomy_journey_reader` deve aceitar somente: (1) Start real
e autenticado em `factory_project_execution_commands`, ou (2)
continuation humano do Console com par de audit events e mesmo
project_id/root_task_id/root_run_id/request_id e metadata de origem exata.
Tarefa enfileirada sozinha nao e pedido humano.

No fluxo Change Set, a integracao pode copiar arquivos verificados para um
novo commit sem herdar a ancestralidade da Work Unit: exigir blob identico
nos SHAs imutaveis de output e primeiro candidato. Reparo posterior de PR
so e aceito com `reconcile_pr_candidate` vinculada a create_pr original,
mesma branch, repo, id, paths e compare GitHub fast-forward. Sem esse
recibo, candidate drift continua bloqueado. Release requer gate registrado,
merge humano observado, report released e estado do projeto reconciliado.
Auditoria permanece GET-only, sem LLM, Start, write, merge ou deploy.


Para auditoria read-only apos um merge humano, usar somente o comando
owner-only `/factory-journey-audit <project_key> <root_run_uuid> <cutoff_utc>`
em issue real ou `workflow_dispatch` explicito; nao usar /factory-wake
como substituto. Parser obrigatorio antes do OIDC, job exclusivo sem
permissao de escrita, sem modelo e sem executor, artifact sanitized.

## Fencing de geracao apos Pause/Resume

Uma claim roteada Direct/Codex possui geracao imutavel em
`factory_runs.metadata.execution_generation`. Comandos humanos
`start`, `resume` e `restart` mudam a geracao do projeto.
**Nunca** autorize uma nova chamada paga, escrita GitHub, disparo CI,
deployment Preview, specialist review/reparo ou claim antigo apenas
porque o projeto voltou ao estado `running`. Compare a geracao da
claim com a geracao atual e verifique a mesma no RPC privilegiado
`factory_assert_project_execution_epoch` (server-side, sem nova
credencial, sem grant publico). A ausencia de geracao em run roteada
e qualquer divergencia devem ser classificadas como
`project_execution_epoch_revoked`, estado duravel de espera/
reconciliacao, **nao como trabalho concluido**.

A observacao de um merge humano ja ocorrido pode reconciliar
read-only o release com a autorizacao operacional atual; nao deve
reexecutar a claim antiga nem chamar auto-merge. Continue exigindo
SHA do PR, release receipt, policy, gate humano de producao e
idempotencia. Uma chamada externa aceita antes da pausa nao pode
ser cancelada retroativamente.

## Recuperacao de CI e integracao

Uma falha de CI nativa so pode abrir reparo quando a evidencia pertence ao
PR, branch e SHA candidato exatos. O reparo tem no maximo tres tentativas;
infraestrutura, runner, permissao, quota ou evidencia desconhecida bloqueiam
sem patch especulativo. Um SHA reparado com CI verde deve persistir o recibo
`passed` antes de seguir para especialistas ou Preview. Se uma queda ocorrer
apos o commit de integracao e antes da gravacao no Control Plane, a retomada
aceita apenas o commit com parent, proveniencia e conteudo integral exatos;
movimento concorrente de branch continua bloqueado. Isso nunca autoriza merge
automatico, migracao de producao ou chamada paga de modelo.


## CONTROLE EXECUTÁVEL DE FOCO B1–B4 (10/11/2026)

**Objetivo único:** finalizar e certificar os 19 critérios da AI Product Factory; trabalhar exclusivamente no repositório `leandrosilveiradepaula/ai-product-factory`. CRM, Service Desk, Agente SQL e outros projetos são, nesta frente, **somente fontes de evidência de leitura**. Não criar issues, branches, commits, PRs, migrations, releases ou Starts em outros repositórios sem autorização humana nova, explícita e específica.

Antes de cada implementação reconciliar este arquivo, `PROJECT_PLAN.md`, `docs/STATUS.md`, `docs/OPERATIONS.md`, `docs/AUTH_ACTIVATION_READINESS.md`, `MEMORY.md`, `docs/PLANO_CERTIFICACAO_19_CRITERIOS.md`, SHA atual da `main`, CI e certificado durável no Supabase. Selecionar a **lacuna de prova independente** de um dos 19 critérios, não uma tarefa lateral de conveniência. Trabalhar em blocos substanciais, não PRs cosméticas ou uma pausa a cada pequeno teste.

Cada PR deve cumprir [`docs/BLOCK1_FOCUS_CONTRACT.md`](docs/BLOCK1_FOCUS_CONTRACT.md): declarar bloco, critério exato, aceite baseado em Supabase/SHA, escopo Factory e cross-repo somente leitura. `validate/test` deve verificar o contrato com `scripts/check_block1_focus.py`. O guardião de escopo não promove um PASS, não concede credenciais, não autoriza merge, não relaxa RLS ou gates e não substitui revisão humana.

**Aceite de progresso:** somente o certificado independente persistido no Control Plane no SHA do merge pode elevar o contador. Nenhum `passed` antigo pode cair silenciosamente, mesmo se outro subir; `CI verde`, mais linhas de código, testes negativos e PRs novas não são avanço por si. Produção = merge humano; sem auto-merge, compra/crédito, modelo pago sondado, Start sintético, migration ou acesso sensível sem gate real.


## FRENTE OPÇÃO C — integração Factory ↔ agentes residentes (10/12/2026)

O proprietário escolheu a Opção C: Factory e agentes residentes independentes, integrados por contrato. Para essa frente valem, nesta ordem, a decisão explícita do proprietário, [docs/option-c/AGENTS_OPTION_C.md](docs/option-c/AGENTS_OPTION_C.md) e os documentos de [docs/option-c/](docs/option-c/README.md); o estado vivo está em [INTEGRACAO_CONTINUIDADE](docs/option-c/INTEGRACAO_CONTINUIDADE.md). A trilha histórica de certificação B1–B4 e seus 19 critérios continua íntegra e vale para o seu próprio escopo; não é precondição da integração. PRs da frente usam `Factory-Intent: governance-docs` ou `option-c-delivery` com grant assinado pelo dono (ver `scripts/option_c_ci_trust.json` e issue de autoridade). Grant não é merge, release ou certificação; merge da Factory continua humano. Não reconstruir os agentes CRM/Financeiro nem criar fila executora paralela.
