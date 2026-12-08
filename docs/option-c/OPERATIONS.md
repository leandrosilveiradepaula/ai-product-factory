# Operações — preflight, incidentes e recuperação

Status D0. Este é runbook proposto, sem comandos de mudança, não altera o [runbook vigente](../OPERATIONS.md).

## Antes de qualquer ativação futura

Confirmar aprovação documental e fase, SHA/CI, guardião executável, política e gate humano; verificar executor original, leases/timers/filas e ausência de concorrência para o repo/alvo. Não desligar Factory ou outros agentes como consequência implícita da documentação. Obter autorização explícita de configuração/credenciais/custo; preservar backup/restauração e isolamento. Cadastro inicial exclusivo da integração, auditoria geral desligada, merge humano; nunca remover a proteção de concorrência de forma geral.

Detalhar origem/versionamento, backup/restore, estado, credenciais e exclusão de concorrência segundo o [checklist de cadastro](ONBOARDING_CHECKLIST.md). Registro de RPO/RTO e retenção de recibos é decisão pendente, não valor presumido. Não abrir porta pública para painel ou motor por conveniência. Em pausa/stop/revogação, aplicar geração/fence e verificar efeitos pendentes conforme [contrato](INTEGRATION_CONTRACT.md).

## Operação normal

O motor funciona independente de computador/Console. Estado real é obtido por recibos e health de serviço autorizado; GitHub comprova PR/CI/merge, não processo instantâneo, custo ou deploy por si. A Factory pode observar projeções stale com timestamp. Registrar tarefa, SHA, fase, modelo efetivo, custo medido/estimado, último progresso, impedimento e próxima ação nos recibos e diagnóstico; não despejar esses dados no painel principal. O [contrato da visão operacional mínima](DESIGN_AND_EXPERIENCE.md#visão-operacional-mínima--decisão-do-proprietário-de-08122026) limita o painel a projeto → agentes → PRs com links GitHub e estados verificáveis; detalhes técnicos ficam nas fontes apropriadas. Monitorando sem trabalho elegível não é falha.

## Incidentes

| Caso | Conduta |
|---|---|
| CI falhou | Reparar com evidência e tentativas limitadas; não integrar; tarefas independentes continuam |
| Quota/modelo indisponível | Fallback explicitamente aprovado e compatível, ou bloquear só dependente |
| Factory/Console fora | Tarefas já admitidas e válidas continuam; persistir recibos, reconciliar ao voltar |
| Publicação incerta | Consultar ref/PR/head/diff antes de repetir; preservar candidato e histórico |
| Conflito de escopo/concorrência | Rejeitar escrita e isolar; nenhuma segunda autoridade |
| Segurança/custo | Parar efeito de risco, registrar e solicitar decisão específica; não abrir acesso ou gastar por conta própria |
| Sem tarefas reais | Monitorar; não forçar auditoria repetida, PR vazia ou projeto fictício |

## Rollback e continuidade

Rollback futuro por configuração/versão verificada, sem apagar histórico ou forçar main. Antes de retomar executor antigo, comprovar novo motor quiescente, reconciliar tarefas/PRs e autorização. Nunca reprocessar run terminal automaticamente. Release e migration de produção exigem decisão humana separada; seguir contrato existente. Sem restore comprovado, não fingir recuperabilidade.

## Relato

Informar fato observável, hora/fonte, estado de tarefa, candidato/PR/CI/review, decisão humana necessária e limites de verificação. Não prometer tarefa em andamento sem recibo, produto pronto sem certificação ou execução em background do ChatGPT. D0 não muda a VPS.
