# CLAUDE.md — Transferência e recuperação dos agentes residentes Infodive

**Data de transferência:** 10/12/2026. **Prioridade:** P0 — recuperar os dois agentes independentes. Este arquivo é a orientação de trabalho para o Claude Code, não uma autorização para modificar produção, consumir crédito adicional ou ampliar permissões.

## 1. Objetivo original (não reinterpretar)

O proprietário tinha dois agentes residentes, CRM Infodive e Agente Financeiro, que usavam o Codex como executor interativo: investigavam o código, faziam alterações, executavam comandos/testes e produziam entregas. A solicitação original era somente trocar a inteligência usada pelos agentes pela API da OpenAI, aproveitando os créditos existentes, após problemas de quota no caminho anterior. O proprietário informou que tinha US$ 37 de crédito na API; esse é o valor originalmente informado, não o saldo atual verificado. A escolha da API OpenAI está encerrada. O teto de gastos dos agentes é US$ 10, sendo US$ 4,75 por agente e US$ 0,50 de reserva global; preservar também os limites mensais vigentes.

A intervenção anterior introduziu uma camada Responses R2 de geração de código em chamada única, com ferramentas vazias, numerosos adaptadores, admissões e preparação de contexto. Isso reduziu a capacidade de investigação e correção interativa, provocou bloqueios repetidos e aumentou a dependência de intervenções manuais. Não repetir essa estratégia. A Factory histórica não é requisito para a operação dos agentes e está fora do escopo deste trabalho.

**Missão do Claude Code:** recuperar a operação dos dois agentes existentes com a API OpenAI já configurada, preservando o executor de desenvolvimento interativo sempre que tecnicamente possível e alterando apenas configuração de modelo/provedor ou o adaptador mínimo indispensável. Não substituir os agentes por processos Claude Code nem trocar sua API OpenAI pela Anthropic sem decisão expressa do proprietário. O Claude Code é a ferramenta do operador para realizar esta recuperação, não o novo runtime dos agentes.

## 2. Fontes obrigatórias de continuidade

Repositórios GitHub (owner: leandrosilveiradepaula):
- https://github.com/leandrosilveiradepaula/ai-product-factory — histórico e documentação; branch `docs/recuperacao-agentes-residentes-20261210`.
- https://github.com/leandrosilveiradepaula/crm-infodive — produto CRM.
- https://github.com/leandrosilveiradepaula/Agente-Financeiro — produto Financeiro.

Leia primeiro a versão do plano de recuperação fixada no commit `bb3057be6726a3306e8633ce23ca0631c9dffa7d`:
- `ai-product-factory/docs/PLANO_RECUPERACAO_AGENTES_RESIDENTES.md`
- https://github.com/leandrosilveiradepaula/ai-product-factory/blob/bb3057be6726a3306e8633ce23ca0631c9dffa7d/docs/PLANO_RECUPERACAO_AGENTES_RESIDENTES.md
- Meta https://github.com/leandrosilveiradepaula/ai-product-factory/issues/1727 — leia a seção PRIORIDADE VIGENTE antes do histórico.

Se a branch ou issue avançar, reconciliar com os fatos atuais. As instruções antigas de certificação da Factory aplicam-se à Factory, não autorizam retomar sua implantação neste trabalho. Ler AGENTS.md/MEMORY.md dos produtos quando trabalhar no respectivo código. A skill Clinia é de UI/UX, não de recuperação operacional; não acioná-la neste bloco.

## 3. Onde está a implementação real

A VPS é `srv1319424`; o acesso SSH já utilizado pelo proprietário no Windows foi `ssh root@76.13.228.147` (porta 22). O acesso deve ser confirmado pelo proprietário e utilizado somente para operações autorizadas. Use aprovação normal de ferramentas e comandos; não habilite bypass de permissões. Não solicitar, imprimir, copiar para o chat ou colocar em arquivos do Git senhas, chaves privadas, credenciais, variáveis de ambiente completas ou dados sensíveis.

| Componente | Caminho na VPS |
| --- | --- |
| Executor original CRM | `/opt/crm-autonomo/agent/` (`agent.py`, `campaign.py`) |
| Executor original Financeiro | `/opt/infodive-agents/` (`engine.py`, auxiliares) |
| Binário interativo compartilhado | `/opt/crm-autonomo/runtime/node_modules/.bin/codex` |
| Runtime atualmente selecionado | `/opt/infodive-responses-20261209-r2/crm/` e `/opt/infodive-responses-20261209-r2/financeiro/` |
| Estado CRM | `/var/lib/crm-autonomo/` |
| Estado Financeiro | `/var/lib/infodive-agents/agente-financeiro/` |
| Políticas originais CRM | `/etc/crm-autonomo/scope.json` |
| Políticas originais Financeiro | `/etc/infodive-agents/projects/agente-financeiro.json` |
| Políticas, grants e pacotes atuais | `/etc/infodive-responses/` |
| Handoffs e evidências | `/root/infodive-product-objective-handoffs/` |

Serviços systemd (verificar a configuração efetiva e os drop-ins antes de modificar):
- `crm-autonomo-worker.service`, `crm-autonomo-control.service`
- `infodive-agent-worker@agente-financeiro.service`, `infodive-agent-control@agente-financeiro.service`
- `infodive-promotion-crm-r35.timer`, `infodive-promotion-r34.timer` (e respectivos `.service`)
- `infodive-agents-collect.timer`, `infodive-agents-panel.service` (painel/observabilidade; preservar)

Os quatro serviços worker/control estavam ativos, mas apontavam para Responses R2 por drop-ins `90-infodive-responses-20261209.conf`. As unidades base ainda apontam para os executores antigos. Os timers de promoção também apontavam para o runtime R2. O Codex CLI 0.174.0 foi executado com `--version` com sucesso sob ambos os usuários reais (`crm-auto-code`, `ia-w-agente-financeiro`). Os logs históricos do Financeiro mostram 37 turnos concluídos e 353 comandos concluídos, mas também falhas de quota em 08/12. O binário disponível não prova quota atual nem compatibilidade de cobrança. A API Responses funcionou depois, com recibos conciliados. Verificar a configuração efetiva do CLI e a modalidade de autenticação sem expor credenciais e sem nova chamada paga apenas para sondar. Não supor que retirar o drop-in seja suficiente.

## 4. Ponto de retorno existente — preservar

Snapshot verificado em `/root/infodive-product-objective-handoffs/resident-recovery-baseline-20261210`.
- 581 arquivos, dos quais 36 cópias SQLite verificadas. O snapshot inicial de 579 arquivos tinha 414689943 bytes; duas políticas antigas foram adicionadas. Cópias root-only. Ledgers e arquivos de inbox/outbox foram comparados. Não é uma imagem completa da VPS nem snapshot global atômico; revalidar quiescência e ponto de retorno do alvo imediatamente antes de uma mudança.
- `manifest-with-legacy-policies.json` SHA-256 `a505407ca6cc76f815a3dbc59cb02b8979301f011f975bbd5549be2de066626e`.
- `restore-matrix.json` SHA-256 `921e92c1b6c705278f11a8cf9d3f14110f991dfcfbae4d68aa96221b917b5e32`.
- Outros checkpoints: `/root/infodive-autonomia-r2-3sw7h9n3`, `/root/infodive-r21-recovery-0es8eayd`, `/root/resident-recuperacao-r21`. Não restaurar esses checkpoints às cegas.

Não reverter bancos de estado e registros financeiros para versões anteriores, apagar filas ou sobrescrever código original. Não restaurar snapshot sobre o ambiente ativo. Preparar rollback reversível e limitado ao agente alvo.

## 5. Estado financeiro e tarefas — snapshot, não saldo atual

Cada agente tem teto US$ 4,75. Consultar os dados atuais antes de tomar decisões, sem revelar conteúdos sensíveis.

| Agente | Custo anterior | Custo liquidado no ledger | Reservas incertas | Disponível calculado |
| --- | ---: | ---: | ---: | ---: |
| CRM | 0,025504 | 0,473956 | 2,181920 | 2,068620 |
| Financeiro | 0,048359 | 0,411396 | 2,523377 | 1,766868 |

Ledgers: `<estado do agente>/code/responses-budget/budget.sqlite3`. Estado controlador CRM: `/var/lib/crm-autonomo/control/state.sqlite3`; Financeiro: `/var/lib/infodive-agents/agente-financeiro/control/state.json`. Estado resumido: `control/continuous-status.json`. Preservar tentativas, recibos, reservas incertas, estados terminais, autorizações e merges. Nunca somar reservas de tentativas DONE como despesa. O saldo disponível não constitui autorização de nova missão.

CRM #310: quatro execuções de implementação DONE, sem alterações, custos agregados US$ 0,084149. Autorizações de execução única consumidas. Não criar uma quinta versão nem reusar os grants antigos. Financeiro #91 e recuperação única UNCERTAIN, sem candidato; não repetir. Entregas anteriores preservadas: CRM PR #300 e Financeiro PRs #86, #89 e #90 já integradas. A última leitura indicava CRM sem nova missão e Financeiro bloqueado, sem tentativas PENDING. Reconciliar estado real.

Atenção: políticas originais têm `auto_merge=true`; campanha CRM tinha limite diário nulo. Não reativar essas permissões. O CRM tinha 122 JSONs na inbox, 61 sem outbox homônima (60 auto-*); não interpretar esses arquivos como novos trabalhos autorizados. Reconciliar identidade, estado e recibo antes de reativar leitores antigos. Não remover evidências para forçar retomada.

## 6. Plano de execução — ordem obrigatória

P0.0 diagnóstico documentado; P0.1 inventário de unidades e executores concluído; P0.2 snapshot e matriz preparados. P0.3 é o próximo passo, não concluído.

1. Leia as fontes, confira GitHub/VPS, reconcilie estado e descubra exatamente a forma de autenticação e configuração de modelo que o executor original utiliza. Consulte documentação oficial quando necessário. Verifique se é possível manter o Codex CLI como executor interativo usando a API OpenAI escolhida, dentro do orçamento. A troca do modelo é o objetivo, não eliminar um binário pelo nome.
2. Identifique a menor mudança tecnicamente suficiente. Preserve o ciclo original de leitura/edição/teste/reparo, isolamento, filas e evidências. Não reconstruir os agentes nem fazer outro planejador/controlador/gerador de chamada única. Se for necessário um adaptador de transporte ou contabilização, limitar-se a esse componente, justificar e demonstrar por que as alternativas simples não resolvem.
3. Recupere primeiro o CRM. Antes da troca, confirme inexistência de jobs ativos e proteção contra replay, preserve o estado atual, mantenha merge humano e teto financeiro efetivo por missão. Não usar uma chave/API diferente nem ampliar acesso. Não executar nova inferência sem missão e custo autorizados; não gastar em sondagens. Solicite autorização específica somente em gate realmente necessário. Não alterar o Financeiro neste bloco.
4. Comprove funcionamento com uma tarefa funcional legítima e autorizada: investigação de dependências pelo agente, edição isolada, execução e correção de testes, PR/CI exata, QA independente aplicável, sem deploy nem merge automático. Não aceitar mock, preflight ou serviço ativo como recuperação funcional. Escolha nova tarefa adequada quando as anteriores estiverem consumidas; não reabrir #310 ou #91.
5. Após o CRM comprovar funcionamento, recupere Financeiro reproduzindo apenas a mudança mínima validada. Demonstre continuidade autônoma de ambos e isolamento de falhas. Factory permanece fora até decisão explícita posterior do proprietário.

## 7. Como trabalhar e reportar

Trabalhe em blocos completos, sem solicitar comandos sucessivos de "prossiga". Não prometa prazos sem base. Não repetir chamadas pagas porque o prompt anterior foi incompleto. Não confundir testes de infraestrutura com evolução do produto. Antes de trocar serviços ou publicar alterações, mostre o delta e riscos reais e respeite as autorizações vigentes. Sem deploy, migrations de produção, auto-merge, alteração de RBAC, exposição de segredos, aumento de orçamento ou liberação de reservas incertas.

Mantenha um registro durável no plano de recuperação (branch de documentação, sem alterar main) e na issue #1727, com ação, evidência, estado real, decisões e próxima ação. Preserve o histórico. A cada nova sessão leia o plano primeiro. Não usar o antigo indicador 5/6 como certificação atual. Se houver erro, identificar causa antes de repetir e trabalhar apenas no impedimento necessário. Só considerar o projeto recuperado quando os dois agentes produzirem entregas funcionais independentes com a API escolhida.

## Primeira tarefa

Comece agora pela P0.3: diagnostique a compatibilidade do executor original CRM com a API OpenAI já configurada e estabeleça o delta mínimo de recuperação, usando os arquivos e evidências reais da VPS. Reutilize o executor e a infraestrutura existente. Faça as etapas seguras e reversíveis do bloco; não realize uma nova chamada paga, reative políticas irrestritas nem altere os dois agentes simultaneamente. Reporte somente resultados verificados e o impedimento real que exigir decisão humana. Não se desvie para UX/UI ou Factory.

## 8. Notas operacionais de continuidade (atualizar a cada sessão)

- **Acesso à VPS a partir do Claude Code na nuvem:** o contêiner da nuvem não tem SSH nem chave para a VPS. O acesso é feito por uma sessão Remote Control no Windows do proprietário (`desktop-gohvp40`), que usa a chave SSH local já existente (alias `ssh hostinger-vps`, chave id_ed25519_hostinger). A sessão em nuvem coordena e documenta; a sessão local executa os comandos e devolve as saídas, sem imprimir segredos.
- **Onde registrar:** plano em `docs/PLANO_RECUPERACAO_AGENTES_RESIDENTES.md` nesta branch (`docs/recuperacao-agentes-residentes-20261210`) e meta #1727. Não alterar `main`.
- **Sessão 10/12/2026 ~04:40 UTC:** plano (commit `bb3057b`) e #1727 lidos. Bloco de diagnóstico somente leitura de P0.3 (CRM) solicitado via Remote Control; nenhum serviço alterado, nenhuma inferência paga.
- **Diagnóstico 10/12 ~04:50 UTC (seção 9 do plano):** o executor original já usava a API OpenAI por chave de projeto (LoadCredential `openai`, sem auth.json/config.toml); parou por `Quota exceeded` em 08/12; a mesma chave funciona hoje. SSH: usar o alias `ssh hostinger-vps` (o `ssh root@76.13.228.147` direto falha por publickey).
- **Cutover CRM 10/12 05:04 UTC (seção 11 do plano):** aplicado com auto-merge e sem limite diário (decisão do proprietário); bloqueado pela OpenAI com `codex_byok_restricted_by_api_credit_promo` (organização no benefício de créditos mensais da assinatura ChatGPT). CRM parado aguardando decisão: cancelar benefício / executor compatível com Responses / rollback R2.
- **CRM recuperado 10/12 06:12 UTC (seção 12 do plano):** sem Codex; executor `recovery/openai-exec/openai_exec.py` (API Responses, loop interativo) atrás do guard de custo. PR #312 integrada por auto-merge com CI verde. Financeiro em migração com a mesma mudança.
- **Financeiro recuperado 10/12 06:26 UTC (seção 13 do plano):** mesma troca; PR Agente-Financeiro #92 com CI verde e auto-merge. #91 e #84 marcadas como bloqueadas no state.json para evitar replay. Ambos os agentes ligados e autônomos. Pendências: reparo da CRM #313, destino da #311, reservas UNCERTAIN (limitam o saldo).
