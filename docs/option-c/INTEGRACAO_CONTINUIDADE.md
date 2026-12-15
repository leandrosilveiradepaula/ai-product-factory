# Integração Factory ↔ agentes — continuidade (Claude Code)

Frente separada da recuperação dos agentes. Handoff vigente: [CLAUDE_INTEGRACAO_FACTORY_AGENTES.md](../../CLAUDE_INTEGRACAO_FACTORY_AGENTES.md). Branch de trabalho: `claude/project-thread-ft5dh2` (derivada de `docs/option-c-agent-integration-20261208` @ `968e41a`). Plano de recuperação dos agentes continua em `docs/recuperacao-agentes-residentes-20261210` e não é alterado aqui.

## Reconciliação — 10/12/2026, ~12:45 UTC (leitura GitHub/Supabase, sem efeitos)

**Agentes (GitHub).** Recuperação concluída e preservada: executor `openai_exec` + guard de custo, auto-merge ligado. Hoje: Financeiro integrou #92–#110 (todas "Agente - Auditoria funcional do produto", modo auditoria, sem objetivo de produto vindo de fora); CRM integrou #312–#318 e #325 (blocos da campanha). Issues abertas do dono: Financeiro #91 e #84 (bloqueadas no state.json) e #23; CRM #247/#248/#251/#252/#310 e antigas.
**Outra frente escreve no CRM:** PRs `feat/*` e `chore/sprint-status-*` (Stories 5.x/6.1/9.1/10.x, #319–#335) com merges a cada poucos minutos. Não é o agente residente nem a Factory. Considerar como segundo escritor no mesmo repo antes de despachar trabalho da Factory para o CRM (AC-03).

**Factory.** main `4377ca1` (05/12). Runner `Factory autonomous runner` disparado a cada 15 min, `schedule-probe` sem trabalho. Supabase `fjplmxfcshhbmzgvyqlm`: projetos `ai-product-factory` (132 tarefas), `crm-infodive` (87, último run 05/11), `dark-channel-studio`, `infodive-service-desk`, `agente-sql-financeiro`; **não existe projeto para `Agente-Financeiro`**. Rotas usadas até hoje: só `direct` (executor próprio da Factory); rota `codex` (handoff manual) nunca usada. CRM tem 6 runs `repair_pending` e 6 `blocked` antigos (novembro), parados.
**Ruleset** #24457514 "Protect main - human release" ativo.

**PR #1723 (D1).** Draft, head `8b8ffd5`, mergeable `clean`, CI do head: `test` e `factory-acceptance` success (há um `factory-acceptance` cancelado anterior), 0 reviews.

## Revisão independente de #1723 (Claude Code, 10/12/2026)

Revisor diferente do autor original. Escopo lido: diff completo (11 arquivos, +871), `validate.yml`, `check_block1_focus.py`, `option_c_ci_authority.py`, `option_c_focus_candidate.py`, `option_c_ci_trust.json` e os três arquivos de teste. Testes reexecutados no head exato: `pytest tests/test_option_c_ci_authority.py tests/test_option_c_focus_candidate.py tests/test_option_c_legacy_diff_security.py` → **34 passed**.

- Correção real: `--no-renames --no-ext-diff --no-textconv` no inventário legado fecha a omissão da origem de rename em caminhos protegidos. Semântica B1–B4 intacta.
- Roteador carregado do SHA base via `git show` e `python -I -B`; com intenção fora de `governance-docs`/`option-c-delivery` cai no guardião legado. Com `enabled=false` (estado da PR) falha fechado antes de rede. Correto.
- Permissões do job `test`: só leitura (`contents`, `issues`, `pull-requests`); token só chega ao roteador da base.
- Grant assinado: vinculado a repo/PR/base/head/policy digest/paths, janela ≤ 24 h, comentário do dono relido antes e depois. Exige `main == base` no momento do check (re-run se a main andar).
- Limite operacional (não defeito): cada PR `option-c-delivery` exige novo grant RSA assinado pelo dono para o head exato; cada push novo exige outro. É fricção alta para trabalho contínuo. A ativação (chave, issue de autoridade, política de paths) é decisão separada do merge.
- Achados bloqueantes: nenhum. Merge continua humano (ruleset).

## Desenho mínimo da integração (proposta para D3/D4, reaproveitando o existente)

A Factory já tem o mecanismo de handoff do contrato (`manual_codex_handoff.py`, ligado no runner por `FACTORY_CODEX_MANUAL_FALLBACK_ENABLED`): cria issue no repo do produto com marcador `Factory run: <id>`, espera PR com o mesmo marcador e adota a PR (`factory_adopt_manual_codex_pr`). O Financeiro já consome issues abertas do dono antes de cair em auditoria. Portanto:

1. **Factory → agente:** issue no repo do produto com envelope v1 (bloco estruturado) + marcador; idempotente pelo marcador. Sem nova fila.
2. **Agente:** delta mínimo de admissão — aceitar issue com envelope válido da identidade da Factory, priorizá-la sobre auditoria, citar o marcador no corpo da PR. Um agente por vez.
3. **Agente → Factory (recibo):** a Factory localiza a PR pelo marcador (aberta ou já integrada), confere checks no SHA exato e merge observado no GitHub e projeta o estado. Ajuste necessário: hoje `find_open_pull_request_containing` só vê PR aberta e o agente faz auto-merge.

Pendências de decisão e evidência: política de merge das PRs vindas da Factory; código de admissão real dos agentes (leitura na VPS pendente); D1 merge/ativação.

## 10/12/2026, ~13:10 UTC — decisões e D1

- **Decisão do Leandro (12:36 UTC):** PRs originadas de tarefas da Factory seguem o auto-merge do agente com CI exato; a Factory só observa o merge. O adaptador usa `merge_policy = agent_auto_merge_exact_ci`.
- **D3 antecipado (autoria Claude Code, não do agente residente):** `src/ai_product_factory/resident_agent_handoff.py` + `tests/test_resident_agent_handoff.py` (15 testes). Envelope v1 com digest, issue idempotente por `Factory-Task:`/`Factory-Envelope:`, recibo tipado a partir do GitHub (queued, validating, repairing, awaiting_merge, integrated, candidate_closed, closed_without_candidate, uncertain). Desligado por padrão (`FACTORY_RESIDENT_HANDOFF_ENABLED`, `FACTORY_RESIDENT_HANDOFF_TARGETS`). Ainda não ligado ao runner nem ao Supabase.
- **#1723:** revisão independente por subagente separado (pedido do Leandro): aprovada com correções menores. Correções no commit `16dcea5` da própria PR: guardião e `scripts/option_c_*` em SENSITIVE; CRLF; motivo do bloqueio; teste do roteador; docs históricas; revogação = excluir comentário. Aberto para DEC-02: workflow de `pull_request` vem do candidato e ruleset exige 0 aprovações.
- **Acesso VPS:** a nuvem deste projeto (ambiente padrão) recusa conexão na porta 22; só via computador do Leandro (Remote Control) ou ambiente com rede ampla.

## 10/12/2026, ~12:50 UTC — leitura da VPS (somente leitura, via computador do Leandro)

- Serviços dos agentes ativos com drop-ins 95 (executor `openai_exec` via guard) e painel 92; recuperação preservada. Saldos do guard: CRM ≈ US$ 2,85, Financeiro ≈ US$ 2,34 (teto 4,75 cada). VPS 1 vCPU, 3,9 GB RAM.
- **Financeiro (`/opt/infodive-agents/engine.py`):** `discover()` (l.161–175) aceita issues abertas cujo autor é o dono (`all_owner_issues=true`), sem label; chave `issue-<n>-<digest título+corpo>`; depois cai em auditoria. Um ativo por vez. PR: título `Agente - <título>`, corpo com `Issue: <n>`, branch `codex/infodive-agent-agente-financeiro-*`; auto-merge com CI exato (l.308–318) salvo `needs_review`. Não fecha issues. l.22 recusa explicitamente os repos CRM e Factory; `DENY` (l.16) bloqueia `scripts/`, `.github/`, `policy` etc.; paginação limita 1000 issues.
- **CRM (`/opt/crm-autonomo/agent/campaign.py`):** issues do dono só entram se o título casar com um dos 4 blocos fixos (`TASKS`); corpo da PR não cita a issue. Integração do CRM exige mais adaptação; fica para depois do Financeiro.
- **Factory na VPS:** workers SQL-InfoDive (`direct`/`product`, ociosos), `vps-wake` (dispara o runner GitHub a cada 15 min), `worker-rollout` (atualiza worker após merge humano), `factory-visual-qa`. Nenhuma instância do motor residente para o repo da Factory.

### Consequência para o desenho
- Financeiro: o recibo pode se ligar pela linha `Issue: <n>` da PR (issue ligada ao digest do envelope), sem mudar o corpo de PR do agente. Único delta necessário no agente: aceitar também issues do app da Factory que tragam envelope válido (hoje só aceita o dono).
- D2 (instância dedicada ao repo da Factory) tem bloqueios concretos: recusa explícita na l.22, `DENY` de `scripts/`/`.github/`, paginação com milhares de issues, `worker.lock` global e memória para um worker por vez. Prioridade proposta: D4 com o Financeiro antes de D2.

## 10/12/2026, 12:53 UTC — #1723 integrada (merge humano)

- main `e3da6eff18f6b743064ccc520da99a3a5cf47033`. Roteador Opção C ativo no workflow a partir da base; `option_c_ci_trust.json` com `enabled=false`; guardião e `scripts/option_c_*` exigem human-review. O `worker-rollout` da VPS deve atualizar o worker para esse SHA (verificar).
- **D1 ainda não fechado:** falta ativar a autoridade (issue de autoridade do dono, par de chaves RSA com a privada sob custódia do dono, política de paths) por uma PR separada que altera `scripts/option_c_ci_trust.json`, e decidir DEC-02 (workflow vem do candidato; ruleset com 0 aprovações). Sem ativação, PRs só-documentação (pacote Opção C) e entregas `option-c-delivery` não passam no guardião.

## 10/12/2026, ~13:40 UTC — ativação D1 preparada

- Decisão do Leandro: chave no PC dele, ele assina cada grant. Par RSA 3072 gerado em `C:\Users\Leandro Silveira\.infodive-option-c` (privada só lá; SHA-256 do PEM público `daab3247…7842b`).
- Issue de autoridade #1730 (aberta, do dono). PR #1731 (`claude/option-c-activation`): `option_c_ci_trust.json` habilitado, política com caminhos exatos, `scripts/option_c_sign_grant.py`; CI verde; aguarda merge humano.
- Branches prontas para depois da ativação: `claude/option-c-docs` (pacote Opção C aditivo: root AGENTS/MEMORY/PROJECT_PLAN só recebem seção nova; cópias completas em `docs/option-c/AGENTS_OPTION_C.md`, `PROJECT_PLAN.md`, `MEMORY.md`, porque substituir os arquivos da main quebrava 5 testes legados) e `claude/option-c-delivery` (adaptador + teste; suíte completa local 3486 passed, 1 falha ambiental pré-existente deselecionada).
- Fluxo por PR: comentário-placeholder na #1730 → dono roda o assinador com `--pr`/`--comment-id` → comentário editado com o JSON → corpo da PR com `Factory-Authorization: ghc-<id>`.

## 14/12/2026 — primeira tarefa D4 (FIN-001)

- Leandro escolheu (18:12 UTC) a tarefa "Busca e filtro no histórico de consultas" para o Agente-Financeiro.
- Envelope: `docs/option-c/envelope-fin-001.json` (base main 8f11053, validade 21/12, risco baixo, caminhos restritos a QueryHistoryPanel/lib/history e testes). Render validado: idempotency_key a64eba09…3c3c.
- Despacho bloqueado até: (1) ajuste de intake no engine do Financeiro aplicado via PC do Leandro; (2) app da Factory com issues:write no Agente-Financeiro. Estado em 14/12 18:15 UTC: PC offline, #1731 aberta.

## 15/12/2026 — D4 concluído (FIN-001 ida e volta real)

- 13:32 UTC: ajuste de intake aplicado no engine do Financeiro (aceita issue de `factory_issue_author` com envelope). Backup/rollback em /root/infodive-product-objective-handoffs/fin-factory-intake-20261215T133135Z/.
- Chave do GitHub App da Factory não existe na VPS (só nos secrets do Actions). Leandro decidiu (13:34) despachar a FIN-001 pela conta dele.
- 13:35: `resident_agent_handoff --mode dispatch` criou a issue Agente-Financeiro #152 (idempotency a64eba09…).
- 13:37: agente abriu a PR #153; CI exato verde; auto-merge 13:40 (merge 14ddfaa). Arquivos: QueryHistoryPanel.tsx, lib/history.ts, tests/history.test.ts, tests/query-history-panel.test.tsx — todos dentro de allowed_paths.
- 14:06: reconcile = `integrated` com SHA do merge. Issue #152 segue aberta (o agente nunca fecha issues).
- Pendências: despacho pelo app (workflow no Actions), ligar adapter ao runner/Supabase, PR #1731, D2, DEC-02, saldo do guard do Financeiro (~US$0,26 após esta execução, a confirmar).

## 15/12/2026 15:16 UTC — D1/D3 integrados na main

- #1731 (ativação), #1749 (revisor independente em modo sombra) e #1750 (adaptador + pacote de documentação, caminho legado com human-review) integradas. main = 002de4a.
- Leandro dispensou assinatura manual de grants: governança futura segue o revisor independente (docs/option-c-bootstrap/D1-AUTONOMOUS-GOVERNANCE.md).
- Revisor em sombra já publicou `governance-review (shadow)` na #1750 (resultado `skipped`: falta o secret `GOVERNANCE_REVIEW_API_KEY`).
- Teto do guard do Financeiro subiu para US$6,75 (15/12 14:09 UTC).
- Pendências: secret do revisor (dono); PR do roteador aceitando o atestado do revisor; despacho pelo app da Factory (workflow Actions); adapter no runner/Supabase; D2 (instância dedicada, blockers mapeados); DEC-02; 2º objetivo de produto.
