# Worker rollout com histórico de migration reconciliado — 30/11/2026

## Incidentes reais

- O primeiro disparo assinado da VPS em 23:00 UTC produziu o run original
  46532490804 (nove jobs success), atestado 46532501487 (preflight success)
  e heartbeat único no Supabase associado a ce43b183. A API de listagem
  retornou nome estático do workflow; a leitura individual retornou
  `name=VPS timer evidence`, `display_title=VPS timer evidence`,
  `workflow_id=369288414`, caminho oficial e evento workflow_dispatch.
  O observer 46532815686 pulou todos os jobs porque a condição aceitava
  somente o nome estático. Aceitar o alias fixo apenas com a identidade
  oficial preserva os controles; a assinatura, SHA, jobs e CP continuam
  obrigatórios. Nenhum PASS baseado no nome.
- O controlador root de rollout mantém o worker em 663546bf, mesmo com
  main ce43b183, merge humano e CI success. O journal às 22:56 UTC registrou
  `dependency_or_database_or_unit_rollout_requires_admin`. O diff contém
  três arquivos de migrations adicionados, todos exatamente aplicados.

## Recibos reais do Control Plane (somente leitura)

Projeto Supabase `fjplmxfcshhbmzgvyqlm`, tabela
`supabase_migrations.schema_migrations`, consultada em 30/11/2026.
Os blobs abaixo foram calculados a partir dos bytes do histórico de
statements no PostgreSQL e comparados com a árvore Git de main ce43b183.
Não executar essas migrations novamente.

| Arquivo | Versão registrada | Git blob |
|---|---|---|
| 20261118162404_operator_blocked_work_recovery.sql | 20261118162404 | dbe015cd0f8e94101906c6f1765dbaecbddd1b3e |
| 20261118170616_blocked_recovery_trigger_function_acl.sql | 20261118170616 | ad43c4542bd4ac08c85697e24e2c854d47bf8a51 |
| 20261130191500_project_interrupted_work_restart_v3.sql | 20261130195731 | 899d85082ae9bf05807b8fb0ad6006e4b59965b6 |

A versão do terceiro registro difere do nome do arquivo; o recibo
identifica a versão realmente aplicada e os bytes, sem renomear histórico.
As ACLs aplicadas continuam service_role-only / SECURITY INVOKER.

## Contrato de instalação administrativa

O controlador instalado em /usr/local/libexec permanece root-reviewed,
independente do checkout. O arquivo privado
/etc/ai-product-factory/worker-rollout-applied-migrations.json
é uma aprovação administrativa de histórico efetivamente aplicado,
não uma declaração gerada pelo código candidato. O controlador não recebe
credencial Supabase. Somente adições de migrations com caminho literal,
modo 100644, blob e SHA256 exatos podem passar; versão aplicada é retida
no journal. Mudanças/removals em migrations, arquivos sem recibo, dependências,
unidades instaladas e Edge functions continuam bloqueadas. Não se aceita
aprovação de um hash desconhecido nem se amplia ACL.

Depois do merge humano e CI, instalar a cópia revisada e os três recibos
com o procedimento de administração. Não alterar HEAD ou pin manualmente:
o controlador já existente verifica merge OWNER, última CI push, ancestry,
worktree limpo, lease/processos, pin, journal/rollback e estado dos timers.
A matrícula do recibo não autoriza aplicar/rollback SQL nem executar modelos.
Remover ou revisar o recibo quando uma migration for revertida. Se houver
nova migration, exigir a prova real e aprovação root específica para ela.
Apenas atualização de código; sem Preview Console por política explícita.

Instalação: após merge humano e CI verde, no servidor já autorizado, buscar
origin/main no checkout worker e executar o instalador versionado do SHA
exato com os argumentos `/opt/ai-product-factory/worker <SHA-main>`.
O instalador conserva uma cópia root-only do controlador anterior, não
substitui um recibo diferente já instalado, não altera o token e não
executa SQL. Ele inicia somente o serviço de rollout já instalado, que
reaplica todos os controles de merge/CI/ancestry/pin. O JSON versionado
é inerte até a matrícula administrativa.
