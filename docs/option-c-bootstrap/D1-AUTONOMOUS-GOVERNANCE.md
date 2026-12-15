# D1 — Governança autônoma da Factory (proposta de desenho)

Estado: DESENHO, não implementado. Decisão do dono (Leandro, 15/12/2026 14:42 UTC): trocar a assinatura
manual por commit por revisão autônoma independente por IA, inclusive para arquivos críticos.
Até o roteador novo ser integrado, o roteador vigente (grants RSA) continua valendo e nada é afrouxado antes.

## Princípio
O revisor autônomo substitui o *grant do dono por commit*. Ele não pode ser a mesma instância que escreveu
a mudança, e não pode ser contornado por quem escreve.

## Mecanismo
1. Workflow de revisão carregado do BASE (não do candidato), disparado por `workflow_run`/evento confiável,
   com token somente-leitura sobre o diff do head exato.
2. Revisor = modelo e sessão diferentes do autor, com rubrica versionada no BASE (escopo, segurança, regressão
   das proteções, compatibilidade Opção C). Saída: veredito JSON com SHA do head, digest da rubrica e do diff.
3. Atestado publicado como check run `governance-review` pela identidade do app da Factory
   (`infodive-ai-product-factory[bot]`), cuja chave só existe nos secrets do Actions. O autor (Claude Code)
   nunca tem essa chave.
4. O roteador (`option_c_ci_authority.py`) passa a aceitar esse check run no lugar do comentário RSA do dono,
   exigindo: app correto, head SHA exato, veredito `approve`, rubrica atual, atestado recente.
5. Push novo invalida o atestado; a revisão roda de novo sozinha. Sem ação humana por commit.

## Invariantes determinísticas (não decididas pela IA)
- Nenhuma mudança pode remover/desabilitar o próprio roteador, o guardião B1–B4 ou o teste que os exercita.
- Chave pública/identidade do app e flag de habilitação só mudam com revisor aprovando E sem reduzir o interruptor do dono.
- Segredos, migrações e deploy continuam fora de qualquer atestado.
- Alteração do autor em `.github/workflows/` não vale para a própria execução (workflow vem do BASE).

## Controle que permanece com o dono (não é assinatura por commit)
- Interruptor: `enabled:false` em `option_c_ci_trust.json` ou revogar o app derruba tudo.
- Teto de custo do revisor e log de auditoria (veredito, digests, SHA) em cada PR.
- Reversão: toda PR é revertível por `git revert`; atestado inválido bloqueia merge.

## Implantação
1. PR do roteador novo (última assinatura do dono no sistema vigente, pois muda arquivo crítico).
2. Modo sombra: revisor roda nas PRs #1747 e #1748 sem ser exigido; comparar com o resultado esperado.
3. Exigir o atestado; aposentar o fluxo de grant RSA para `governance-docs` e `option-c-delivery`.

## O que só o dono pode fornecer
- Credencial do modelo revisor e chave do app como secrets do repositório (nunca no chat).
- Habilitar o app com `checks:write` no ai-product-factory.

## Estado da implantação (15/12/2026) — modo sombra

- `scripts/governance_review.py` + `.github/workflows/governance-review-shadow.yml` (PR #1749). Publica o check run
  `governance-review (shadow)` com conclusão `neutral` no head exato. O roteador NÃO lê esse check ainda e nenhum
  merge depende dele.
- Gatilho `workflow_run` após `validate`: o GitHub executa o arquivo do branch padrão, então uma PR não altera o
  workflow que a revisa nem expõe a credencial a texto controlado pelo candidato. O candidato é lido só pela API REST.
- **Modelo revisor:** modelo OpenAI (padrão `gpt-6.1-terra`, configurável pela variável `GOVERNANCE_REVIEW_MODEL`),
  deliberadamente diferente do autor (Claude). Mesma família de API já usada pelos agentes residentes. Chamada única
  por head, com `store:false`, saída JSON estrita e limite de 120 KB / 80 arquivos; acima disso o resultado é `skipped`.
- Invariantes determinísticas (código, não IA): remoção/renomeação de guardiões e seus testes, remoção de funções de
  teste de guardião, texto com cara de segredo, `pull_request_target` com checkout do candidato, remoção do interruptor
  `enabled`. Violação impede `would_approve` mesmo que o modelo aprove.
- Sem credencial o resultado é `skipped` (nunca aprovado).

### Próximos passos
1. Acumular resultados em sombra nas PRs seguintes (#1747/#1748 ao sincronizarem após o merge da #1749).
2. PR seguinte: roteador aceita o atestado do revisor (identidade do app `infodive-ai-product-factory[bot]`, head
   exato, rubrica atual) no lugar do grant RSA para `governance-docs` e `option-c-delivery`; depois, para o crítico.

### Ações só do dono (sem colar nada no chat)
1. Repositório > Settings > Secrets and variables > Actions > New repository secret: `GOVERNANCE_REVIEW_API_KEY`
   (chave de API do modelo revisor; pode ser um projeto de chave separado com teto de gasto).
2. Opcional: Variables > `GOVERNANCE_REVIEW_MODEL` para trocar o modelo.
3. Para a fase seguinte (atestado pelo app): garantir que o app da Factory tem `checks: write` no repositório.

## Estado da implantação (15/12/2026) — merge autônomo

- `.github/workflows/factory-auto-merge.yml` + `scripts/factory_auto_merge.py` rodam do branch padrão (`workflow_run`
  após `validate` e `governance-review-shadow`). Merge squash com o SHA exato do head, só quando `test` e
  `factory-acceptance` estão verdes nesse head e a PR é de branch `claude/*` do próprio repositório.
- Classe `low_risk`: só backlog/envelopes JSON, docs `.md` e adições puras a `tests/test_resident_agent_planner.py`; decidido por regra, sem IA.
- Classe `reviewed`: qualquer outra mudança, inclusive guardião, roteador, workflows e `src/`. Exige o check run
  `governance-review` (app github-actions) com `success`, preso ao head exato, ao digest do diff recalculado e à versão
  atual da rubrica, e nenhuma violação de invariante. Rubrica v2: rejeita só por autorização/escopo/segredos/CI/interruptor/contrato Opção C;
  qualidade e riscos teóricos viram `risks`, não rejeição.
- Fora de qualquer atestado (como definido acima): migrações (`supabase/migrations/`), `deploy/` e texto com cara de segredo. Essas PRs não são mescladas pelo sistema.
- Interruptor do dono: `enabled` em `scripts/factory_auto_merge.json`, lido do branch padrão. Uma PR não pode remover o campo nem
  religar um `false` (invariante). Sem variáveis de repositório.
- Limite conhecido: o ruleset exige branch atualizada; se outra PR entrar antes, a PR fica `not_eligible` até o autor atualizar o branch e o CI rodar de novo
  (o `GITHUB_TOKEN` não dispara CI em push próprio).
- Diferença para o desenho original: o atestado sai da identidade do Actions (`github-actions`), não do app `infodive-ai-product-factory[bot]`, porque
  `checks: write` do app no repositório ainda não foi confirmado. A verificação do app é um endurecimento posterior.
