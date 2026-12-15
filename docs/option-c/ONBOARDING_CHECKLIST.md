# Readiness de cadastro e transição controlada

Status D0. Checklist de entrada futura, não execução nem autorização. O proprietário não pode cadastrar a Factory neste momento. Nenhum passo altera VPS, CI, banco ou credenciais durante D0.

## R0 — aprovação documental

- Revisar índice, AGENTS/MEMORY/plano, ADR, arquitetura, regras, segurança, protocolo de tarefa, modelos, [perfis e skills](SKILLS_AND_SPECIALISTS.md) e critérios. Aprovação registra SHA exato e decisões em aberto.
- Confirmar que a branch documental é proposta. A main ainda contém o mandato antigo de certificação. O agente não deve executar com contrato conflitante nem escolher por conta própria qual AGENTS vale.
- Registrar escolha do primeiro fluxo real, alvo e não objetivos. Os detalhes dependentes de ambiente/modelo podem permanecer pendentes até a entrada da fase respectiva; não inventar valores para fechar a lista.

## R1 — governança executável (D1, autorização separada)

No código atual, `scripts/check_block1_focus.py` aceita apenas B1–B4, intents advance/repair-regression e metadata de certificação; advance só documental é rejeitado. O workflow lê o guardião da base conforme [contrato existente](../BLOCK1_FOCUS_CONTRACT.md). Assim, a branch documental não altera essa política por si, e um patch do guardião não pode aprovar a si mesmo.

Procedimento futuro: o proprietário aprova a direção e uma mudança de governança delimitada; revisar regrasets/workflows efetivos e identificar caminho legítimo de aprovação pela política vigente. Se não houver, registrar a dependência de decisão administrativa explícita sobre transição controlada, limitada à mudança, com verificação independente e gate humano. Não usar metadata falsa, exceção de "incidente" fictício, push direto, force, retirada geral de checks ou auto-merge. Preservar validação de repo/origem/SHA/diff, escopo, fronteiras protegidas, gates humanos e segurança. Testar casos negativos, manter rastreabilidade dos antigos 19 critérios, sem declará-los aprovados. Depois de governança e documentação efetivamente aprovadas/ativas, reconciliar a main e o contrato fixado que será entregue ao agente.

A leitura efetiva em 08/12/2026 confirmou ruleset #24457514 ativo, checks test/factory-acceptance estritos e bypass vazio. Ver [plano pré-cadastro e evidências](PRE_INSTALLATION_PLAN.md). A proposta de primeira missão está em [OPTC-D3-01](FIRST_AGENT_MISSION.md), sem autorização/issue operacional; a transição administrativa ainda não está resolvida.

## R2 — inventário read-only e recuperabilidade (D2)

| Verificação | Evidência necessária antes de admitir trabalho |
|---|---|
| Origem da Factory | repo, SHA main, último CI/gates, PRs em aberto e estado dos projetos; sem reabrir históricos |
| Executor antigo | timers/services/leases/filas e dono atual do repo/alvo; ausência de escrita concorrente, não apenas flag "paused" |
| Motor compartilhado | repositório/artefato fonte, versão/hashes do controller/worker e installer, dependências, contratos e testes; verificar instalado vs aprovado |
| Estado persistente | paths e formatos de estado, histórico/recibos, backup consistente de dados/config sem divulgar secrets e procedimento de restauração testado em ambiente isolado |
| Capacidade VPS | CPU/RAM/disco, processo ativo, contenção dos projetos atuais, capacidade segura e health; não impor limites arbitrários sem medição |
| Identidade e escopo | credencial restrita ao repo, permissões efetivas mínimas, usuário/sandbox/rede; sem credenciais de produção no worker/revisor |
| Controles | scope/paths protegidos, auditoria geral desligada, merge humano da Factory, política de custo, task allowlist e comportamento de parada |
| Modelos | adapter/CLI realmente compatível por papel, modelo exato, egress, teto e reserva de revisão, fallback aprovado; nenhum teste pago implícito |
| Skills mínimas | Fonte/versões/digests, aprovação, mecanismo de descoberta/ativação suportado pela versão instalada do harness, compatibilidade com perfil e modelo, isolamento read-only, evidência e validação; não assumir que skills de ChatGPT estejam disponíveis na VPS |
| Evidências | workflows obrigatórios reais e jobs, policy de Preview, política de release; CI verde não é autorização de produção |

A versão efetiva do motor não foi inspecionada nesta revisão documental. Se fonte/hashes ou recuperação estiverem ausentes, registrar e resolver antes de cadastrar. Não alterar motor compartilhado que já atende CRM/Financeiro para liberar uma exceção de Factory sem plano independente. Backup/restore e exclusão mútua são condições de entrada, não projetos novos.

O inventário read-only acima pode ser coletado quando houver acesso administrativo, mesmo enquanto D1 aguarda sua transição legítima. Não confundir coleta com admissão, instalação ou autorização para modificar executor.

## R3 — entrada mínima e piloto

- Somente após R0–R2, aprovação do operador e acesso administrativo real, cadastrar Factory como instância dedicada, escopo mínimo, **auditoria geral desabilitada**, uma tarefa aprovada, builder de integração e revisor independente com skills mínimas verificadas, merge humano. Não entregar credencial da Factory aos agentes atuais, nem usar suas filas.
- Se a proteção do cadastro recusar a Factory, não remover globalmente. Primeiro comprovar quem pode escrever, quiescência do executor legado para alvo e configuração exata. A eventual exceção é específica, revisada, registrada e reversível.
- Escolher trabalho real de integração, com escopo não produtivo quando possível; definir claramente o que será observado e o que exige humano. O cadastro em si não prova a integração e não autoriza Start/deploy.
- Fallback da transição: suspender apenas admissão da instância nova, drenar/reconciliar trabalho, comprovar ausência de efeitos pendentes e só então restaurar executor anterior se autorizado. Manter outros agentes ativos; não forçar main ou apagar estado.

## Registro de decisões pendentes — fonte única

| ID | Decisão | Quem / quando |
|---|---|---|
| DEC-01 | Aprovação do pacote documental e precedência perante o plano histórico | Proprietário, D0 |
| DEC-02 | Transição legítima de guardião e regrasets | Proprietário/admin, D1, após leitura efetiva |
| DEC-03 | Fonte/versão/backup do motor e exclusão do executor concorrente | Operador autorizado, D2 |
| DEC-04 | Primeiro alvo/tarefa legítima e escopo de escrita | Proprietário/planejador, D2–D3 |
| DEC-05 | Perfis efetivos, egress, orçamento e fallback para executor e revisor | Proprietário, antes de primeira chamada de cada perfil |
| DEC-06 | Transporte mínimo de handoff, compatibilidade e estratégia de revogação | Engenharia, decisão revisada antes D3 |
| DEC-07 | Critérios de capacidade, expiração offline, retenção de recibos e recuperação (RPO/RTO) | Operador/engenharia, antes da respectiva ativação |
| DEC-08 | Fonte, conjunto mínimo, versões/digests de skills e compatibilidade/ativação por harness; perfis de especialidade aprovados | Proprietário/engenharia, antes de admitir tarefa com cada perfil (mínimo builder/reviewer em D2–D4) |

Não preencher com números fictícios. O documento não exige escolher um catálogo completo de modelos, greenfield, redesign ou certificação global antes de uma primeira entrega. D0 termina após revisão do proprietário; cadastro exige as precondições reais, não assinatura de checklist sem evidência.
