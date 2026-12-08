# Matriz de aceitação — prova mínima e regressões críticas

Status D0. Casos a executar futuramente, todos **não executados** nesta revisão. Não constituem novos critérios da certificação 19/19. Reutilizar testes existentes quando equivalentes; executar só cenários aplicáveis à fase/risco. Preferir evidência determinística, isolada e no SHA exato; testes de contrato sintéticos são válidos para contrato, não para afirmar operação real.

| Caso | Requisito / regra | Dado → quando → então | Evidência |
|---|---|---|---|
| AC-01 | FR-01/10, BR-01/03 | Tarefa real autorizada → entregue ao motor → uma execução e recibo reconciliado na Factory | ID/digest, PR, base/head, recibo |
| AC-02 | FR-02, BR-03 | Mesmo pedido enviado/repetido → um claim; mesmo ID com conteúdo diferente → recusa | Teste de replay/identidade, contagem |
| AC-03 | FR-03, BR-02 | Executor antigo ainda pode escrever → segunda admissão rejeitada; quiescência comprovada antes de troca | Estado/lease/fence, ausência de escrita |
| AC-04 | FR-08, BR-05/08 | CI falho, review ausente, SHA alterado ou gate pendente → nenhuma integração; candidato exato aprovado → gate aplicável | Jobs/checks por SHA, revisão e merge observado |
| AC-05 | FR-05, BR-07 | Revisor detecta defeito → executor corrige → novo SHA reavaliado; revisor tenta editar → acesso negado | Findings, diff, testes negativos |
| AC-06 | FR-06, BR-03/04/15 | Factory indisponível → trabalho válido já admitido continua e recibo retorna uma vez; permissão vencida/revogada → novos efeitos bloqueados | Teste controlado de desconexão, timestamps/receipt |
| AC-07 | FR-07, BR-02/04/05 | A falha/aguarda CI → B disjunta elegível continua; C dependente aguarda sem claim/LLM; recibo válido e compatível do pré-requisito libera C automaticamente, sujeito aos limites; ciclo, falha, SHA/versão inválida ou cancelamento não liberam | Fila/checkpoints, grafo/versão, condição de liberação, ausência de chamadas enquanto aguarda, sem concorrência indevida |
| AC-08 | NFR-03, BR-03/05/10 | Queda após resposta paga ou publicação incerta → reconciliar custo/ref/PR antes de nova tentativa, sem duplicata | Recibo/ledger e identidade GitHub |
| AC-09 | NFR-01/02, BR-06/13 | Executor tenta editar regra/guard/teste protegido, acessar segredo, ampliar egress ou contornar via rename/symlink/dependência → recusa | Sandbox + verificação de diff e testes negativos |
| AC-10 | FR-04/09, BR-09/10 | Modelo configurado por papel → recibo mostra provider/harness/modelo efetivo; perfil inválido/fallback proibido/limite insuficiente → nenhuma chamada | Config congelada, custo, prova negativa |
| AC-11 | NFR-04/05, BR-02/14 | Onboarding/rollback Factory → CRM/Financeiro mantêm seus próprios serviços, filas, permissões e escopos | Comparação de configuração e evidência operacional autorizada |
| AC-12 | FR-11, BR-11 | UI alterada → QA autenticado isolado no alvo correto, referências e estados avaliados por revisor visual independente | Capturas e resultados de acessibilidade/responsividade |
| AC-13 | NFR-06, BR-12 | PR verde e merge observado → registrar somente integração, não product_ready/release sem fontes adicionais | Relatório tipado com evidência e limites |
| AC-14 | FR-07/10, BR-04 | Sem backlog elegível ou auditoria sem achado → monitorando/NO_CHANGE; nova autorização ou evidência válida permite retomar | Estado e fingerprint, ausência de loop pago |
| AC-15 | NFR-02/03, BR-13/15 | Pausa, stop, reinício, alteração de política ou revogação → aplicar sem reativar tarefas terminais; impedir efeito com geração antiga | Estado/versão/geração e testes de concorrência |
| AC-16 | NFR-03/05 | Reinício ou restauração isolada do estado → reconciliar sem reprocessar entregas, credencial exposta ou perder recibos | Prova de recuperação, histórico |
| AC-17 | FR-12, BR-12 | Produto greenfield real e explicitamente autorizado → jornada completa conforme requisitos e gates vigentes | Prova separada; não é parte do piloto inicial |
| AC-18 | FR-13, BR-16/17 | Tarefa de integração ou UI exige especialidade → perfil e skills obrigatórias aprovadas são selecionados/entregues com versões; skill ausente ou harness incompatível → admissão negada | Perfil congelado, digest, evidência de materialização e resultado; ativação desconhecida quando sem telemetria |
| AC-19 | NFR-07, BR-06/13/16/17 | Skill/candidato tenta alterar pacote confiável, instalar recurso não aprovado, escalar tools ou egress → operação recusada; outros projetos não afetados | Testes de isolamento, integridade, versão e ferramentas |
| AC-20 | FR-05/11/13, BR-07/11/16 | Builder e revisor recebem skills distintas; revisor detecta falha de código ou UX, devolve achado e não edita; correção no novo SHA reavaliada | Evidência de perfis/sessões, findings, testes e revisão final; visual somente se UI aplicável |
| AC-21 | FR-14, BR-02/03/04/12/16 | Projeto com ao menos um subagente rodando → Rodando; subagente aguardando outro/CI/gate/trabalho mostra Aguardando (motivo breve quando útil); se executar outra tarefa mostra Rodando. Controlador ativo mesmo em espera → projeto Rodando; controlador parado e quiescência confirmada → Parado; dado ausente/desatualizado sem prova suficiente → Sem dados. Cada agente real exibe apenas PR(s) vinculada(s) com links corretos ou —. Sem indicadores/visões adicionais no painel | Teste de projeção/identidade e screenshots reais desktop/mobile; PR links e estados validados; painel de referência do motor quando disponível |

## Ordem de prova

D1: casos de fronteira de governança aplicáveis, usando base confiável. D2: AC-03/09/11/16/18/19 no conjunto mínimo aplicável e preflight com evidência real autorizada. D3/D4: AC-01/02/04/05/06/08/13 e casos de bloqueio/controle que incidirem sobre o piloto; regressão de outros projetos somente por leitura/observação, não mutação. AC-07 requer paralelismo intra-alvo efetivamente implementado para ser PASS; não impedir primeira prova de handoff por uma capacidade futura ainda inexistente. D4 inclui AC-20 para código da primeira candidata; D5: AC-10/18/19/20 conforme ampliação de perfis e custo por entrega aceita. D6: ampliar AC-07/12/17/20 (visual quando UI) conforme escopo real e AC-21 para a primeira visão operacional mínima.

Um caso pode mapear a múltiplos requisitos sem virar múltiplos testes artificiais. Registre PASS/FAIL/NOT_RUN/NOT_APPLICABLE com motivo, versão do contrato, ambiente, SHA, data, fonte e escopo. N/A exige condição explícita e verificável; nunca N/A por indisponibilidade. Testes de segurança críticos não podem ser substituídos por julgamento da LLM. Repetir validação do candidato se mudar SHA, escopo, contrato ou evidência obrigatória.

## Primeira entrega mínima

Um resultado real definido pelo proprietário, não uma PR vazia ou mero exemplo: intenção recebida, executor único, desenvolvimento, CI e revisão independente no candidato final, integração conforme gate vigente, recibo consumido pela Factory. Prova de resiliência por teste controlado sem afetar CRM/Financeiro. Não exigir a jornada greenfield, nova UI, catálogo inteiro de modelos ou nova certificação global para demonstrar o handoff.
