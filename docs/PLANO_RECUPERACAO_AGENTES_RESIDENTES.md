# Plano de recuperação dos agentes residentes — Factory+Agent

**Decisão de 10/12/2026, 01:21 BRT — prioridade P0.**  
**Estado: recuperação pendente. Não confundir serviço ativo com agente funcional.**  
Proprietário: Infodive. Controle de continuidade: [meta #1727](https://github.com/leandrosilveiradepaula/ai-product-factory/issues/1727).

## 0. Escopo original — correção vinculante do proprietário, 10/12/2026 01:33 BRT

**Decisão já tomada: usar a API da OpenAI (ChatGPT), com os créditos existentes.** O proprietário esclareceu expressamente que tinha US$ 37 de crédito na API e que essa decisão foi discutida e tomada em 09/12. O teto de US$ 10 para os agentes, com US$ 0,50 de reserva global e US$ 4,75 por agente, continua vigente. US$ 37 é o saldo informado originalmente, não uma leitura atual da conta. Não confundir assinatura ChatGPT com a API, não rediscutir modalidade de cobrança, contratar outra LLM, trocar provedor ou pedir nova chave sem evidência de impedimento real.

O pedido original era somente trocar a inteligência usada pelos dois agentes que já funcionavam com Codex. Preservar agentes, funções, filas, isolamento e capacidade de pesquisar código, editar, testar e corrigir interativamente. Alterar somente a configuração de modelo/provedor ou adaptador mínimo necessário para usar a API OpenAI já configurada. Não criar outro executor de chamada única, novas filas, planejadores ou admissões específicas.

**Ordem prática P0.3:** verificar a compatibilidade do executor interativo original com a API OpenAI já configurada, incluindo contabilização monetária e limites vigentes, sem nova inferência de sondagem. A API funcionou nas execuções Responses recentes com recibos conciliados; não presumir por isso que o caminho do CLI está configurado corretamente. Usar a credencial já existente pelos mecanismos autorizados, sem expor ou copiar segredos. Reconciliar tarefas antigas para impedir replay e manter merge humano. Recuperar primeiro CRM, depois Financeiro. Factory fora desse bloco.

Esta correção substitui a discussão anterior sobre assinatura, GPT Terra e elegibilidade. Não voltar a perguntar qual provedor utilizar. Não reexecutar #310 ou #91 consumidas. Não ampliar orçamento ou permissões. Se houver impedimento técnico específico, documentar evidência e resolver apenas esse impedimento.

## 1. Leia isto antes de qualquer novo trabalho

O proprietário informou que, antes das mudanças de integração, os dois agentes simples estavam funcionando. A implantação tornou a operação mais complexa e os agentes deixaram de entregar como esperado. A prioridade agora é **restabelecer os agentes independentes**, não completar a integração nem elevar indicadores de certificação da Factory.

Quando o proprietário disser "prossiga", retomar o primeiro item incompleto da seção 5, após confrontar este documento com a VPS e o GitHub. Não inventar uma nova estratégia a cada turno. Registrar a ação, resultado e próximo passo aqui e na meta #1727. Este plano pertence ao escopo Factory+Agent (agentes residentes); os documentos históricos de certificação da Factory continuam válidos para seu próprio escopo, mas não autorizam reativá-la neste trabalho.

**Definição de sucesso:** cada agente recebe objetivo funcional, pesquisa o código necessário, implementa e corrige em candidato isolado, executa testes pertinentes, entrega PR verificável, aguarda o merge humano aplicável e retoma outra tarefa autorizada sem depender de comandos sucessivos. O produto funciona antes de qualquer reintegração.

## 2. O erro de arquitetura e a decisão de recuperação

A migração trocou um executor de desenvolvimento interativo (Codex, workspace isolado, investigação e testes locais) por propostas de código de chamada única. No caminho Responses atual, o contrato exige ferramentas vazias e um pacote pré-montado. A cada dependência desconhecida, o modelo retorna blocked; o operador acrescenta contexto, código de admissão e outra autorização. Isso reproduz a dependência humana que o projeto deveria eliminar.

A sequência da CRM #310 comprova o problema:
| Execução | Causa declarada de bloqueio | Custo USD | Resultado |
| --- | --- | ---: | --- |
| Original | Contexto de teste DOM insuficiente | 0,018048 | Sem código |
| Revisada | Âncora de inserção ausente | 0,023495 | Sem código |
| Corrigida | Gatilhos, menu/foco e prova de não mutação insuficientes | 0,024238 | Sem código |
| Contexto preparado | Modelo exigiu prova de gates já executados pelo controlador | 0,018368 | Sem código |
| Total | Quatro execuções liquidadas, sem entrega | 0,084149 | Nenhuma PR |

A redução do contexto e a separação de QA são melhorias aproveitáveis, mas não recuperam a capacidade interativa. Não são motivo para uma quinta chamada. O Financeiro #91 e sua recuperação única terminaram UNCERTAIN, sem candidato e sem causa específica comprovada; não se deve atribuir todas as falhas ao mesmo mecanismo.

**Decisão:** recuperar primeiro a execução simples existente; preservar as mudanças úteis como componentes separados e desligados do caminho crítico quando necessário. Se o executor original estiver bloqueado por quota, resolver somente esse impedimento no provedor/transporte, ou usar um executor interativo compatível comprovado. Não substituir o desenvolvimento por mais um gerador de chamada única. Não modificar simultaneamente os dois agentes.

## 3. Baseline e evidências — snapshot de 10/12/2026

### O que se sabe e o que ainda precisa ser comprovado

- Relato do proprietário: ambos operavam antes da intervenção. Tratar esse relato como requisito de recuperação, não como certificação retroativa de cada execução.
- Registro histórico de 08/12: serviços residentes Financeiro ativos e sandbox PASS; primeira entrega completa do executor original ainda precisa ser reconciliada com os logs e PRs. Também houve relato de quota exceeded. Não presumir que a credencial/quota antiga continua disponível.
- Em 09/12, o runtime Responses R2 passou a ser utilizado. Houve entregas reais posteriores, inclusive Financeiro [#86](https://github.com/leandrosilveiradepaula/Agente-Financeiro/pull/86), [#89](https://github.com/leandrosilveiradepaula/Agente-Financeiro/pull/89), [#90](https://github.com/leandrosilveiradepaula/Agente-Financeiro/pull/90) e CRM [#300](https://github.com/leandrosilveiradepaula/crm-infodive/pull/300). Preservar esses merges. Isso não significa que a configuração atual esteja funcional.
- Leitura real da VPS nesta revisão (jobs 3f2b7937c919469a821ffecaf227da32 e 6e60a3a764bc4f05acb30861d8f3055a): os quatro serviços worker/control estão ativos e carregam drop-in 90-infodive-responses-20261209.conf. CRM: RESPONSES_SEM_NOVA_MISSAO / NO_NEW_SOURCE_FINGERPRINT. Financeiro: RESPONSES_CONTINUOUS_BLOCKED / UNRESOLVED_TASK_OR_PUBLICATION. Nenhuma tentativa PENDING. Não há entrega #310 nem #91.
- Leitura real 30b1df8e470d4e6c820809788218bc25: fontes originais ainda existem, usam workspace-write e rede desabilitada no sandbox de execução. O binário Codex original do CRM existe. Confirmado posteriormente que ambos usam o mesmo binário Codex CLI 0.174.0 em /opt/crm-autonomo/runtime/node_modules/.bin/codex, executável pelos dois usuários reais.
- Backups da transição existem, mas sua completude e capacidade de restauração ainda não estão provadas. Não aplicar rollback cego.

### Inventário operacional para recuperação

| Agente | Origem anterior preservada | Serviços |
| --- | --- | --- |
| CRM | /opt/crm-autonomo/agent (agent.py, campaign.py) | crm-autonomo-worker.service; crm-autonomo-control.service |
| Financeiro | /opt/infodive-agents (engine.py e auxiliares) | infodive-agent-worker@agente-financeiro.service; infodive-agent-control@agente-financeiro.service |

Runtime introduzido: /opt/infodive-responses-20261209-r2 (crm e financeiro). A camada foi selecionada por drop-ins dos serviços. Os timers de promoção permanecem ativos; inspecionar a relação com o executor antes de alternar. Não remover nem sobrescrever os códigos anteriores.

Pontos de recuperação a verificar:
- /root/infodive-autonomia-r2-3sw7h9n3 (index.json e oito arquivos); SHA-256 do índice cc7114a02225b34dfdb24ad80d39f828082cbc21650a00d5dcbeb671f55fce08.
- /root/infodive-r21-recovery-0es8eayd (index.json e arquivos old-*); SHA-256 do índice 74df8dc04bb4ef783d42896b06a47af2ae87f4634fdc754a0eb28b3698eb1012.
- /root/resident-recuperacao-r21: instalador e testes da R2.1; documentação histórica, não instrução para executar novamente.

### Contabilidade — não perder ao recuperar

Valores em USD, a partir dos ledgers somente leitura e das políticas vigentes. Não somar reservas liberadas de chamadas DONE como despesa.

| Agente | Tentativas no ledger | Custo liquidado | Custo anterior | Reserva incerta preservada | Disponível |
| --- | ---: | ---: | ---: | ---: | ---: |
| CRM | 19 (18 DONE, 1 UNCERTAIN) | 0,473956 | 0,025504 | 2,181920 | 2,068620 |
| Financeiro | 19 (15 DONE, 4 UNCERTAIN) | 0,411396 | 0,048359 | 2,523377 | 1,766868 |

Teto acumulado por agente: 4,75 USD; reserva global de 0,50 USD não utilizável sem decisão do proprietário. Limites mensais adicionais continuam valendo. O saldo disponível não constitui autorização de nova missão. Preservar integralmente reservas incertas, recibos, tentativas consumidas, estados de filas e histórico de Git/CI; não apagar DB, resetar contador ou gerar nova identidade para repetir tentativa já autorizada.

## 4. Arquitetura mínima a preservar

- **Agente por produto:** execução independente, repositório próprio, objetivo e fila próprios. O desenvolvedor precisa consultar dependências e executar testes/correções em workspace isolado; não depender de um prompt perfeito.
- **Controlador:** autorização do escopo, orçamento total da missão, isolamento, credenciais fora do workspace, ferramentas permitidas, recibos, linhagem do candidato, tratamento de falhas e gate de publicação. A autorização de uma missão não autoriza gastos ilimitados; orçamento contabilizado a cada chamada. O modelo não precisa decidir se o próprio controlador aplicou suas verificações.
- **Factory:** por enquanto, observar resultados e, futuramente, encaminhar objetivos autorizados. Não substituir o ciclo do agente, não assumir o controle dos dois runtimes, não tornar integração um pré-requisito para funcionarem.
- **QA:** validar a funcionalidade de verdade. Usar os testes existentes e acrescentar os necessários, proporcionalmente ao escopo. CRM respeita contrato Clinia e QA autenticado/visual independente; CI não substitui avaliação funcional. Não aceitar saída sintética como entrega.

## 5. Ordem obrigatória de recuperação (não pular etapas)

- [x] **P0.0 — Reconhecer regressão e congelar a abordagem anterior.** Quatro chamadas CRM sem código, Financeiro #91 sem candidato. Registrar este plano; não nova versão de admissão #310 nem novo gasto.
- [x] **P0.1 — Identificar a configuração simples anterior e suas condições de recuperação.** Comparar unidades base/drop-ins e versões dos executores antes/depois; conferir os índices e hashes dos backups, recibos e logs das últimas execuções boas. Confirmar o binário real do Financeiro e a origem da quota. Produzir uma matriz de arquivos/unidades a restaurar e de estado que não pode ser revertido. Inventário e matriz de restauração concluídos; a quota atual e a compatibilidade financeira do executor são gates de P0.3, não comprovados.
- [x] **P0.2 — Preservar ponto de retorno do estado atual.** Capturar cópias consistentes dos ledgers e estado de controle, configurações e hashes; verificar capacidade de leitura/restore isolado. Preservar autorizações, filas, reservas e PRs já integradas. Preparar reversão mínima e reversível; não restaurar DB histórico por cima do atual. Snapshot verificável criado e matriz preparada. Reconfirmar ausência de jobs ativos e fazer checagem final consistente sob quiescência imediatamente antes da troca; o snapshot com serviços ativos não é atômico global.
- [ ] **P0.3 — Recuperar CRM isoladamente.** Preferir o executor interativo original comprovado, com orçamento/controlador compatível e sem alteração de produção. Se quota/autenticação impedir, tratar exclusivamente essa causa. Validar com tarefa real já autorizada ou uma nova missão funcional de escopo aprovado (não repetir #310 consumida). Se depender de gasto ou autorização fora do vigente, solicitar uma única decisão específica. Validar pesquisa de dependência, edição, testes e reparo pelo próprio agente; confirmar PR e CI no SHA exato, QA autenticado/visual quando aplicável. Não avançar no Financeiro enquanto CRM não demonstrar funcionamento.
- [ ] **P0.4 — Recuperar Financeiro isoladamente.** Reutilizar apenas o que foi comprovado no CRM; manter seu isolamento, orçamento e histórico. Não reexecutar #91 ou reservas UNCERTAIN. Comprovar entrega funcional independente, testes, PR/CI e merge humano.
- [ ] **P0.5 — Provar continuidade dos dois agentes independentes.** Após integração humana, cada um seleciona próxima tarefa autorizada sem comando adicional; falha de um não paralisa o outro. Mostrar evidência de atividade real, não apenas serviço ativo. Painel indica estado verdadeiro e próxima ação.
- [ ] **P1 — Reavaliar integração com a Factory.** Somente depois de ambos operarem de forma independente e com decisão explícita sobre o escopo de integração. Começar pelo acompanhamento/encaminhamento de objetivos sem substituir os executores. Nunca reiniciar a Factory como efeito colateral da recuperação.

## 6. Regras para não voltar ao ciclo anterior

1. Não fazer outra execução #310 sob qualquer das quatro autorizações consumidas. Não reabrir #91. Não criar missão v5 para contornar limite.
2. Não adicionar uma camada nova quando uma configuração existente funciona. Reutilizar o executor antes de escrever um substituto; alteração estrutural exige motivo concreto e evidência de vantagem.
3. Não confundir preflight, mocks, teste de instalação, serviço ativo ou CI verde com entrega. Mostrar PR, mudança funcional, testes reais, QA aplicável e resultado de integração.
4. Não solicitar "prossiga" a cada operação segura. Executar o bloco autorizado de ponta a ponta; parar apenas em dependência real, ausência de autorização, risco de produção, custo adicional ou merge humano. Não presumir autorização para gastos, permissões ou deploy.
5. Não aumentar orçamento, liberar reservas incertas, expor credenciais, alterar RBAC, desabilitar segurança, fazer merge automático ou deploy. O objetivo é recuperar autonomia dentro dos controles, não remover os controles.
6. Se uma abordagem falhar, identificar a causa e revisar a premissa estrutural antes de repetir. Não transformar a solução de um caso em nova sequência de patches específicos.
7. Antes de cada resposta de status, consultar a fonte real. Em caso de regressão, reportar o que regrediu, não repetir o antigo "5 de 6". Esse número era evidência histórica, não certificação atual dos dois agentes.
8. Atualizar este arquivo somente com evidência ou decisão real; preservar histórico. Toda nova sessão neste projeto deve ler o plano antes de agir. Meta #1727 aponta para a versão durável.

## 7. Registro de continuidade

**10/12/2026 — 01:21 BRT.** Pedido do proprietário: parar, pensar e documentar a recuperação, lembrando que os dois agentes simples estavam funcionando antes da intervenção. Leitura de VPS confirma fontes antigas, backups, drop-ins R2 e estados atuais. Nesta etapa, somente diagnóstico de leitura e documentação; nenhum serviço alterado ou reiniciado, nenhum novo gasto, nenhuma mudança de produto. Os backups encontrados não são ainda um rollback verificado.

**Próxima ação única vigente:** P0.3 — aplicar a configuração mínima da API OpenAI já escolhida ao executor interativo original somente no CRM, após verificar compatibilidade e controles, usando os mesmos mecanismos existentes, com orçamento monetário verificável por missão, reconciliação da fila e merge humano. Não reativar a campanha antiga de modo irrestrito, não pedir autorização de uma quinta chamada #310, não refazer o gerador de chamada única, não retomar integração com a Factory. Se o executor anterior não oferecer limite financeiro compatível, resolver somente a fronteira de orçamento/provedor antes de liberar qualquer inferência; não presumir que a quota atual está resolvida.


## 8. Atualização de recuperação — 10/12/2026, após 01:26 BRT

**P0.1: inventário e delta de restauração concluídos. P0.2: ponto de retorno verificado. P0.3: ainda não executado.**

- Correção de escopo solicitada pelo proprietário: a skill crm-clinia-ux se aplica a UI/UX do CRM, não à recuperação de agentes, transportes, serviços, filas, orçamento ou infraestrutura. Não carregar a skill nestes blocos; usá-la somente quando houver efetivo trabalho de interface do CRM. QA visual permanece exigível quando houver mudança funcional de interface.
- Evidência 0cbcb022cfd145328447899a847095e6: os quatro serviços apontam atualmente para o runtime Responses R2 via drop-in 90-infodive-responses-20261209.conf. As quatro unidades base continuam apontando para os executores originais. Os timers de promoção apontam para o runtime R2, portanto não devem continuar acionando o fluxo antigo durante eventual troca de executor. O binário Financeiro é o mesmo do CRM, conforme engine.py e validação sob UID real (5ac88deab738405d8d34c96ebd75304e): codex-cli 0.174.0, ambos exit 0. Isso comprova disponibilidade local do executável, não quota ou autenticação atual do provedor.
- Logs Financeiro anteriores à migração: 43 arquivos classificados, 37 eventos turn.completed e 353 command_execution concluídos, 6 turn.failed e 12 ocorrências de quota. Últimas falhas de quota em 08/12/2026 22:08–22:09 UTC. Evidência de atividade interativa real; não equivale a 37 entregas/PRs. A configuração simples já teve bloqueio de quota antes da mudança, portanto a restauração sozinha não comprova recuperação. As inferências Responses posteriores foram conciliadas, mas isso não comprova que o caminho do Codex original tem quota disponível hoje. Não realizar chamada paga de sondagem.
- Evidência e947caad7a9b48679a6b80cd0785156e: CRM tem 122 JSONs na inbox, 61 sem arquivo de mesmo nome na outbox (60 prefixo auto-); essa comparação não demonstra 61 missões pendentes ou autorizadas. Financeiro tem 60 JSONs e nenhum sem arquivo homônimo. Controles sem missão ativa de Responses no momento da leitura. Reconciliar a identidade e o estado terminal de cada trabalho antes de reativar o leitor antigo. Não apagar ou reaproveitar grants e reservas.
- Evidência d1583dbdcb6247feb6b6765999bf6c58: políticas antigas habilitam auto_merge nos dois agentes. Campanha CRM possui max_launches_per_day=null e max_retries_per_block=2; max_paid_runs=2 da raiz não é prova de teto em USD para a campanha. Não há comprovação de enforcement monetário por missão no caminho original do Codex CLI. Não reativar as políticas antigas sem preservar merge humano, autorização específica e orçamento acumulado atual. Não remover controles nem ampliar credenciais.
- Backups de código R2/R2.1 existem; são checkpoints da transição, não imagens integrais garantidamente anteriores à integração. Evitar rollback dos códigos R2 por tentativa/erro. O delta mínimo de seleção do executor está nos drop-ins das unidades, preservando o código original e o código atual.
- Snapshot VPS verificado f9805084e0a447acb898f65754f783e2: /root/infodive-product-objective-handoffs/resident-recovery-baseline-20261210, 579 arquivos (36 cópias SQLite com quick_check PASS), 414689943 bytes, manifest SHA-256 51b9df4dffb1620f5f994704cff981e1236299065650a249c5f476e03b8db7b9. Ledgers antes/depois idênticos, cópias das tentativas idênticas aos originais, bytes dos arquivos de inbox/outbox conferidos. Snapshot de leitura com serviços ativos; não afirmar atomicidade global nem restauração completa de VPS. Cópias root-only.
- Complemento e matriz ed4a91f4a7c94ced9db56f16f42941c1: 581 arquivos incluindo políticas antigas, manifest-with-legacy-policies SHA-256 a505407ca6cc76f815a3dbc59cb02b8979301f011f975bbd5549be2de066626e, restore-matrix.json SHA-256 921e92c1b6c705278f11a8cf9d3f14110f991dfcfbae4d68aa96221b917b5e32, quatro pares unidade base/drop-in verificados. Matriz apenas preparada, não aplicada.
- Custo e reservas preservados: CRM 19 tentativas, 473956 microUSD liquidado no ledger, 2181920 microUSD incerto; Financeiro 19, 411396 microUSD liquidado, 2523377 microUSD incerto. Custos anteriores e tetos da seção 3 permanecem válidos. Nenhuma nova inferência, nenhuma troca de serviço, nenhum deploy nesta revisão.

**Próxima etapa P0.3:** preservar o executor interativo original do CRM e usar a API OpenAI já escolhida, conforme a correção de escopo da seção 0. Primeiro provar a possibilidade de uma missão autorizada com teto monetário aplicável, impedir leitura de trabalhos antigos/consumidos, garantir política de merge humano e desativar a promoção R2 apenas na transição do CRM. Não criar uma nova Factory, outra camada de geração compacta ou outro mecanismo de missões #310. Se a quota/provedor permanecer bloqueado ou não houver limite financeiro comprovado, registrar o impedimento específico e resolver somente ele. Não alterar o Financeiro enquanto o CRM não estiver comprovadamente funcional.

## 9. P0.3 — diagnóstico do executor original (10/12/2026, ~04:50 UTC, somente leitura)

Leitura via SSH (alias `hostinger-vps` do computador do proprietário). Nenhuma unidade alterada, nenhuma chamada paga, nenhum segredo impresso.

- **O executor original já usava a API OpenAI por chave de projeto, não ChatGPT/OAuth.** CODEX_HOME de `crm-auto-code` e `ia-w-agente-financeiro` não tem config.toml nem auth.json; a chave entra por `LoadCredential=openai:` → `OPENAI_API_KEY`/`CODEX_API_KEY`. Sessões registram model_provider=openai, codex-cli 0.174.0, modelo padrão `gpt-6.2-sol` (o código não passa `-m`).
- **Causa da parada original: `Quota exceeded` na API, não falha do executor.** CRM: 25 execuções Codex concluídas, última OK 08/12 20:14 UTC, primeira falha 20:37, 18 falhas depois. Financeiro: 37 concluídas, última OK 20:36, primeira falha 20:41, 6 falhas. Os logs com falha contêm apenas `Quota exceeded` + `turn.failed`.
- **A mesma credencial funciona hoje:** CRM e Financeiro usam a mesma chave de projeto; o runtime R2 lê a mesma credencial systemd e obteve respostas com usage em 10/12 03:42–04:16 UTC.
- **Conclusão:** a troca da inteligência para a API já estava feita no executor original; o que faltava era crédito. O delta mínimo provável é reverter a seleção de ExecStart do CRM (drop-in 90 → original), parar o timer de promoção r35, fixar modelo e desligar auto-merge, sem novo adaptador de geração.
- **Riscos antes do cutover:** (1) `/etc/crm-autonomo/scope.json` tem `campaign.auto_merge=true`, `allow_publish=true`, `max_launches_per_day=null`; Financeiro `auto_merge=true`. (2) Codex não tem teto em USD; histórico CRM ≈ 500k tokens de entrada por run (≈ 89% em cache) — necessário controle de lançamento ligado ao ledger existente. (3) Inbox CRM 183 / outbox 64; restore-matrix marca 61 + 60 jobs sem resultado como `unmatched_is_not_authorized_pending` — verificar a regra de seleção do worker antes de religar.
- **Em andamento:** análise de seleção de jobs/replay, preços e custo por run, conferência do ledger e preparo (não aplicado) do delta do CRM com rollback.

## 10. P0.3 — delta mínimo do CRM preparado (10/12/2026, ~05:05 UTC, não aplicado)

Leitura e preparo sem alteração de produção e sem chamada paga. Rascunhos no computador do proprietário (`Downloads\CRM-Autonomia\cutover-crm\`).

- **Replay:** o worker original (agent.py:298-315) executa job de inbox `pr*-*`/`auto-*` sem outbox homônima; hoje 61/61 têm outbox → 0 jobs órfãos. Os "61 unmatched" da restore-matrix não seguem esse critério. Tarefas `responses:*` (incl. #310 v1–v4) ficam em chaves que o original ignora (TASKS com 4 ids). Issue #310 é descartada por discover() (título com dois domínios) — proteção existe, mas frágil.
- **Seleção autônoma ao religar:** fingerprints de auditoria referem-se a main 2cb9da4; main atual 7cbda43 → discover_audit enfileira auditoria `commercial` (resíduo verificável da #251 em ProposalService/AccountService, distinto da #300). Missão escolhida pelo próprio agente, não por admissão manual.
- **Merge/publicação:** PR criada pelo control como draft (token github do control); com `auto_merge=false` fica AGUARDA_MERGE_HUMANO e bloqueia novos lançamentos até decisão humana.
- **Custo:** código original não tem portão em USD (só lançamentos/dia). Tarifa oficial gpt-6.1-terra (developers.openai.com/api/docs/pricing, 10/12): 0,50 input / 0,025 cached / 2,50 output USD/MTok. Liquidação conservadora 2× (1,00/0,05/5,00), coerente com o ledger existente (1,0/5,0). Histórico de 25 runs Codex CRM: p90 843k input (782k cache), 7,7k output → ≈ US$ 0,15 por run no p90 com a tarifa conservadora.
- **Ledger confirmado:** CRM DONE 18 = 473956, UNCERTAIN 1 = 2181920, PENDING 0, prior 25504, saldo 2068620 µUSD. Financeiro DONE 15 = 411396, UNCERTAIN 4 = 2523377, PENDING 0. O gasto Codex legado de 08/12 não está no ledger.
- **Delta proposto (adaptador mínimo de contabilização, justificado pela ausência de teto em USD no Codex):** (1) drop-ins `95-recovery-original-executor.conf` em worker/control com ExecStart original (90 preservado; rollback = remover 95; hashes base/90 conferem com a restore-matrix); (2) scope.json: `auto_merge=false`, `max_launches_per_day=5` (4 já contados hoje pelo R2), `max_retries_per_block=2` inalterado; (3) parar só `infodive-promotion-crm-r35.timer`; (4) wrapper Python montado por `BindReadOnlyPaths` apenas no namespace do worker CRM sobre o caminho fixo do codex: lock, recusa replay de `codex-<jid>`, recusa se prior+DONE+PENDING+UNCERTAIN+reserva > 4,75 USD, grava PENDING no ledger existente, força `model=gpt-6.1-terra`, repassa JSONL intacto, liquida DONE por `turn.completed` ou UNCERTAIN. Reserva 0,40 USD/run. Código original, Financeiro e binário compartilhado não são alterados.
- **Gate:** autorização do proprietário para o cutover e gasto (cartão de decisão em 10/12 ~05:05 UTC). Testes do wrapper sem custo (cópia do ledger + codex falso) em andamento.

## 11. P0.3 — cutover do CRM aplicado e impedimento real do provedor (10/12/2026, 05:04–05:06 UTC)

**Decisão do proprietário (05:03 UTC):** autorizado o cutover do CRM para o executor original, **mantendo auto-merge ligado e sem limite diário de runs**, como os agentes funcionavam. Isso substitui as restrições anteriores deste plano sobre auto-merge/limite diário. Único controle acrescentado: portão em USD (guard do binário codex, teto 4,75 USD do CRM incluindo prior+DONE+PENDING+UNCERTAIN, reserva 0,40/run, tarifa 2× oficial, gpt-6.1-terra effort medium). Guard testado antes sem custo: 31/31 PASS.

- Aplicado: backup em `/root/infodive-product-objective-handoffs/crm-cutover-20261210T050443Z/`; `infodive-promotion-crm-r35.timer` stop+disable; guard `/opt/crm-autonomo/recovery/bin/codex`, `/etc/crm-autonomo/codex-budget.json`, drop-ins 95 em worker/control. scope.json inalterado. ExecStart efetivo = `/opt/crm-autonomo/agent/agent.py`.
- Execução: 05:04:55 PR242_MERGEADA → 05:05:02 NOVA_TAREFA_IDENTIFICADA (auditoria commercial, main 7cbda43) → 05:05:39 CODEX_EM_EXECUCAO `auto-commercial-7cbda43a2618-16` → 05:05:50 CODEX_TASK_ERROR.
- **Causa:** a OpenAI recusou com HTTP 400 `codex_byok_restricted_by_api_credit_promo`: "This organization cannot be used for Codex usage because it is enrolled in the monthly API Credits benefit with ChatGPT subscriptions…". A organização está no benefício de créditos mensais de API da assinatura ChatGPT; nessa condição o Codex com chave de API é bloqueado, enquanto a API Responses é permitida (por isso o R2 conseguia chamar). Não é falha do agente, do guard ou da chave. Não contornar.
- Estado: worker e control CRM parados (enabled); campanha congelada em CODEX_EM_EXECUCAO (attempts 16, failures 0, retry não consumido). Ledger: `codex-auto-commercial-7cbda43a2618-16` UNCERTAIN com reserva 400000 µUSD (custo real provavelmente 0; recusa antes da inferência) — mantida, não liberada. Financeiro intocado, mesma organização → mesmo bloqueio.
- **Decisão pendente do proprietário:** (a) cancelar o benefício em platform.openai.com → Billing (restaura o original sem código; uso passa a ser pago); (b) manter créditos e trocar só o binário codex por executor interativo compatível com a API Responses, preservando agent.py/filas/PRs; (c) rollback ao R2 (remover drop-ins 95, daemon-reload, start, reabilitar r35).

## 12. CRM recuperado com a API OpenAI, sem Codex (10/12/2026, 05:12–06:12 UTC)

**Decisão do proprietário (05:12 UTC):** não usar mais o Codex; os agentes devem usar a API OpenAI comum. Mantidos agent.py/campaign.py, filas, PRs, auto-merge e ausência de limite diário; trocado somente o executor.

- **Executor substituto:** `recovery/openai-exec/openai_exec.py` (nesta branch). Imita o subconjunto do `codex exec` usado pelos agentes (argv, prompt por stdin, JSONL thread.started/item.*/turn.completed{usage}, `--output-last-message` com JSON do `--output-schema`). Loop interativo na API Responses com ferramentas `shell`, `write_file`, `replace_in_file`; comandos sob bwrap sem rede e sem `/run/credentials`; injeta AGENTS.md e skills `$nome` como o Codex; teto por run (400000 µUSD) e usage exato reportado para liquidação. Testes sem custo: `test_openai_exec.py` (10/10 na VPS, inclusive rede bloqueada).
- **Instalação CRM:** `/opt/crm-autonomo/recovery/openai-exec/openai_exec.py`, chamado pelo guard (`/etc/crm-autonomo/codex-budget.json`: real_node=/usr/bin/python3, real_codex_js=openai_exec.py; binding executor `openai-exec`). Backup/rollback: `/root/infodive-product-objective-handoffs/crm-openai-exec-switch-20261210T052029Z/` (restaurar codex.guard.bak e codex-budget.json.bak).
- **Resultado real (CRM religado 05:21 UTC):**
  - Job 17 (commercial): 21 comandos, 5 arquivos, US$ 0,134 → [PR #311](https://github.com/leandrosilveiradepaula/crm-infodive/pull/311); CI falhou (teste importava módulo inexistente). Job 18 (reparo): US$ 0,059, outcome blocked com diff → rejeitado pelo código original; bloco commercial atingiu limite de tentativas (uma consumida pela falha Codex do job 16). #311 aberta, sem merge.
  - Job 12 (contracts-automations): 18 comandos, PASS, US$ 0,094 → [PR #312](https://github.com/leandrosilveiradepaula/crm-infodive/pull/312) (ContractService, contracts/actions.ts, teste Vitest novo); CI validate, nextjs-local-e2e e postgres-transactions 16/17 success; **auto-merge 06:12 UTC, commit 50dc7362**.
  - Gasto CRM hoje US$ 0,287; saldo ≈ US$ 1,38 do teto 4,75; reservas UNCERTAIN (2,18 + 0,40 do job 16) retidas, não liberadas.
- Ajuste do executor após o job 18 (commit 0df6697): conferir imports dos testes e reverter o workspace quando o outcome for no_change/blocked.
- **P0.3 concluído** com entrega real integrada. CRM segue autônomo (próxima missão: operations).
- **P0.4 em andamento:** mesma troca no Financeiro (guard e config próprios, ledger próprio, drop-ins 95, timer r34 parado, política original inalterada, reservas UNCERTAIN preservadas).

## 13. Financeiro recuperado; dois agentes independentes com a API OpenAI (10/12/2026, 06:18–06:30 UTC)

- **Financeiro:** mesma troca mínima do CRM, com guard, config (`/etc/infodive-agents/codex-budget-agente-financeiro.json`) e executor próprios em `/opt/infodive-agents/recovery/`; drop-ins 95 com ExecStart original; política original inalterada (auto-merge ligado); `infodive-promotion-r34.timer` parado e desabilitado. Testes sem custo 10/10 no namespace do worker Financeiro. Religado 06:20 UTC.
- **Entrega real Financeiro:** auditoria do produto, US$ 0,075 → [PR #92](https://github.com/leandrosilveiradepaula/Agente-Financeiro/pull/92) (`lib/generateExecutiveSummary.ts` + `tests/generate-executive-summary.test.ts`); CI "TypeScript, full tests and production build (isolated)" success; **auto-merge 06:26 UTC, commit 4896683c**. Agente iniciou a próxima auditoria sozinho.
- **Proteção de replay Financeiro:** o engine original aceita qualquer issue aberta do dono; #91 (proibida de repetir) e #84 (decisão administrativa) foram marcadas como bloqueadas no `control/state.json` (somente acréscimo; backup preservado). Editar essas issues faz o agente tratá-las como novas.
- **CRM:** executor atualizado (commit 0df6697) com worker ocioso, testes 10/10. [PR #313](https://github.com/leandrosilveiradepaula/crm-infodive/pull/313) (operations, US$ 0,122, executada antes da atualização) com CI vermelho pelo mesmo motivo da #311 (import inexistente); o ciclo original deve lançar reparo. #311 parada no limite de tentativas.
- **Custos (teto 4,75/agente):** CRM 4 execuções API US$ 0,409, saldo ≈ US$ 1,26. Financeiro US$ 0,075 liquidado, saldo ≈ US$ 1,69 (1,29 com a reserva do job em curso). Reservas UNCERTAIN preservadas: CRM 2,58, Financeiro 2,52.
- **Observação:** o repositório Financeiro tem integração Vercel pré-existente; merges na main podem publicar. Nada de deploy foi alterado.
- **Rollback:** Financeiro em `/root/infodive-product-objective-handoffs/fin-openai-exec-20261210T061922Z/` (remover drop-ins 95, restaurar state.json, reabilitar r34, daemon-reload); executor CRM anterior em `crm-openai-exec-update-20261210T061811Z/`.
- **Estado:** P0.3 e P0.4 concluídos com entregas reais integradas (CRM #312, Financeiro #92). P0.5 em observação: ambos seguem ligados e escolhendo tarefas sozinhos. Próximas ações: acompanhar reparo da #313, decidir com o proprietário o destino da #311 e a eventual reconciliação das reservas UNCERTAIN (saldo limita ~3 runs por agente).

## 14. Continuidade comprovada e parada por orçamento (10/12/2026, leitura 11:45 UTC)

- **P0.5 evidenciado:** desde 06:20 UTC o CRM fez 13 execuções API e integrou 7 PRs (#312–#318, última 09:46 UTC); o Financeiro fez 17 execuções e integrou 15 PRs (#92–#106, última 08:06 UTC), todas com CI verde e auto-merge, escolhendo tarefas sozinhos. Sem erro do executor/isolamento. (#319–#321 do crm-infodive vieram de outra frente, não do agente.)
- **Parada:** guard recusou lançamentos (BUDGET_GUARD_INSUFFICIENT) — CRM 09:48 UTC (saldo US$ 0,38), Financeiro ~08:08 UTC (US$ 0,33), abaixo da reserva de 0,40. Composição: liquidado hoje a 2× a tarifa oficial CRM 1,29 / Fin 1,44 (real ≈ US$ 1,37 somados); reservas UNCERTAIN antigas CRM 2,58 / Fin 2,52.
- **Efeito colateral:** cada recusa do guard conta como falha no controle original → bloqueadas por limite de tentativas: CRM contracts-automations e operations; Financeiro última auditoria. #311 (CRM) aberta com CI vermelho, anterior ao ajuste do executor.
- **Decisão pendente do proprietário (11:50 UTC):** teto/orçamento e liberação das reservas UNCERTAIN. Depois: desbloquear as 3 tarefas (backup), fechar #311, acompanhar primeiro job de cada agente.

## 15. Reconciliação de orçamento, religamento e painel (10/12/2026, 11:48–12:15 UTC)

- **Decisão escrita do proprietário (11:48 UTC, "confirmo"):** manter teto US$ 4,75/agente; liberar as 6 reservas UNCERTAIN; tarifa oficial gpt-6.1-terra; fechar CRM #311.
- **Reservas:** encerradas sem apagar linhas, com método/evidência: job 16 CRM = 0 (HTTP 400 antes de inferência); 5 do R2 sem response id = US$ 0,19 cada (maior custo real observado por execução; corrigível com o painel de uso da OpenAI). Backup: `/root/infodive-product-objective-handoffs/budget-reconcile-20261210T114901Z/`.
- **Tarifa:** guards passaram à tarifa oficial (0,50/0,025/2,50 USD/MTok); execuções de hoje re-liquidadas. Gasto real API hoje: CRM US$ 0,73, Financeiro US$ 0,91. Saldo após reconciliação: CRM ≈ 2,93 (+0,40 em execução), Financeiro ≈ 2,63.
- **Desbloqueio:** CRM contracts-automations e operations, Financeiro última auditoria (só falhas por BUDGET_GUARD_INSUFFICIENT zeradas). #311 fechada; bloco comercial refeito em branch nova.
- **Religados 11:50 UTC:** Financeiro integrou #107, #108, #109 (CI verde, auto-merge); CRM integrou #325 (validate, postgres 16/17, e2e).
- **Painel:** lia arquivos do R2. Coletor e textos ajustados via drop-ins `92-recovery-openai-exec.conf` (painel e coletor); mostra estado real, executor openai-exec, modelo, política auto-merge, última PR, execuções, custo, saldo e fila. Rollback: remover os drop-ins 92 e daemon-reload; backup `panel-recovery-20261210T115317Z/`.
- **Limitação conhecida:** sem saldo, o guard recusa e o controle original conta falha; após 3 recusas a tarefa bloqueia e precisa ser desbloqueada (resolver exigiria editar o código original). Ritmo atual ≈ 8 h por US$ 3 por agente.
