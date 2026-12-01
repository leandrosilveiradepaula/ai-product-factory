# Scheduler assinado — correção do contrato de auditoria

Incidente observado no commit 51d52281 em 30/11/2026 e 01/12/2026 UTC.
O run original 46537140203, o recibo 46537146726 e o artifact
15434556893 são reais e concluíram com sucesso. O recibo foi lido e a
assinatura Ed25519 validada independentemente com a chave pública instalada
na VPS; seu run ID, SHA, blob do launcher e janela de ativação correspondem
à origem. Os steps de recuperação de leases, probe e alertas passaram.
O Supabase registrou exatamente o evento 21420, ator system/schedule-probe,
mesmo run, SHA, tentativa 1 e evento workflow_dispatch.
A nova ativação 46547813141 produziu outro evento válido, 21455.
O observer 46548040425 reportou waiting_verified_scheduler e pulou coleta
e persistência.

Causa concreta: a coluna public.factory_audit_events.id é bigint e seu
JSON observado contém o inteiro 21420, mas o validador exigia str
(e o fixture usava UUID). O contrato agora exige inteiro positivo
estrito, menor que 2^63; não coage números nem aceita bool, UUID,
texto, float, negativo ou overflow. Nenhuma alteração de banco, chave,
timer, launcher, acesso, orçamento ou critério de aceitação.
Preserva a identidade exata do evento na prova retida.
Falhas de seleção agora reportam somente códigos internos limitados,
sem payloads, tokens ou URLs, distinguindo rejeições reais de ausência
de recibos. As demais validações de assinatura, janela, GitHub, jobs,
artefatos, blobs, SHA, duplicidade e Control Plane permanecem obrigatórias.

O teste integrado usa chave descartável e formato real PostgREST para
exercitar bridge, admissão, os dois verificadores e retenção dos claims,
incluindo dupla reverificação e rejeição após mudar o tipo do ID.
Não é uma certificação real nem simula produção. Após merge humano,
é necessário obter novo recibo automático no SHA publicado e a
persistência independente dos 19 critérios pelo fluxo existente.
O worker já foi atualizado com sucesso para 51d52281 pelo controlador
root, sem reaplicar SQL. Esta correção não demanda reinstalação na VPS.
