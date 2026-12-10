# Plano de recuperação dos agentes residentes — Factory+Agent

**Decisão de 10/12/2026, 01:21 BRT — prioridade P0.**  
**Estado: recuperação pendente. Não confundir serviço ativo com agente funcional.**  
Proprietário: Infodive. Controle de continuidade: [meta #1727](https://github.com/leandrosilveiradepaula/ai-product-factory/issues/1727).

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
- Leitura real 30b1df8e470d4e6c820809788218bc25: fontes originais ainda existem, usam workspace-write e rede desabilitada no sandbox de execução. O binário Codex original do CRM existe. A instalação efetiva do binário Financeiro ainda deve ser localizada pelo caminho real da unidade/engine, sem supor que seja o mesmo caminho do CRM.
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
- [ ] **P0.1 — Identificar a última configuração simples utilizável.** Comparar unidades base/drop-ins e versões dos executores antes/depois; conferir os índices e hashes dos backups, recibos e logs das últimas execuções boas. Confirmar o binário real do Financeiro e a origem da quota. Produzir uma matriz de arquivos/unidades a restaurar e de estado que não pode ser revertido. Próximo trabalho imediato.
- [ ] **P0.2 — Preservar ponto de retorno do estado atual.** Capturar cópias consistentes dos ledgers e estado de controle, configurações e hashes; verificar capacidade de leitura/restore isolado. Preservar autorizações, filas, reservas e PRs já integradas. Preparar reversão mínima e reversível; não restaurar DB histórico por cima do atual. Verificar ausência de jobs ativos antes de trocar runtime.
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

**Próxima ação única:** P0.1 — recuperar a configuração de referência do executor original e identificar o delta mínimo de reversão. Não pedir autorização de uma quinta chamada; não fazer outra versão de contexto preparado; não retomar integração com a Factory.
