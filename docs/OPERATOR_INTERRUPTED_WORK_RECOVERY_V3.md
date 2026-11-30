# Recuperação operacional integrada — issue #1523

## Diagnóstico reconciliado em 30/11/2026

No SHA 663546b, a UI já invocava V2 de reparo legado. O antigo incidente Studio foi superado por entrega humana observada; a tarefa do reparo antigo está cancelada e o pedido de recuperação permanece histórico, bloqueado. Nenhuma das seis configurações de projeto possui um reparo elegível; não criar um Start artificial. O certificado de 19 critérios do SHA atual ainda não foi persistido (17 verificações positivas; execução nativa pendente). A primeira prioridade de evolução autorizada pelo proprietário é recuperar trabalho original, não repetir testes de entrega do Studio.

O Supabase registra 20261118162404 e 20261118170616, mas seus arquivos estavam fora de main. Recuperamos **exatamente o texto aplicado**; são histórico já aplicado, não novas migrations de produção.

## Comando único

O Console consulta os RPCs V3, autorizados server-side. Se o projeto estiver em execução administrativa sem trabalho ativo, sem gate pendente, e houver exatamente uma jornada V2 recuperável, a admissão verifica o projeto, época, política, prova de origem, SHA, tarefa e checkpoint original. A RPC existente de recuperação nativa faz o enfileiramento da etapa de planejamento; o comando e o wake outbox são gravados na mesma transação. Retentativa pre-provider só ocorre no mesmo run, sem uso registrado e com recibos/limites nativos. Reparo legado continua pelo V2 e não admite duplicação. Uma jornada com candidato, artefatos de entrega, estado terminal ou falha não classificada exige o recuperador especializado, não uma reabertura genérica.

O recibo deriva da execução real: queued não é running; lease válida é necessária para recovering; completed significa apenas a etapa recuperada, não autorização de merge. As referências históricas permanecem. Nenhum novo projeto, Start, modelo, mudança de orçamento, RLS permissiva ou merge automático.

## Gate e validação

A migration 20261130191500_project_interrupted_work_restart_v3.sql é nova e precisa de autorização explícita antes de aplicação. Os dois arquivos históricos são apenas reconciliação de fonte. PostgreSQL isolado executa a migration real, concorrência com IDs distintos, replay, estado/versão/ator, RLS/EXECUTE, checkpoint, wake, lease, limites e preservação do histórico; Console CI verifica a integração. Preview e aceite do caminho do Console são exigidos antes do merge humano. Não declarar a issue completamente resolvida até prova de execução legítima em produção. Erros de CI/Preview, implementação ou dependências não classificadas continuam em mecanismos específicos e devem mostrar bloqueio verdadeiro.
