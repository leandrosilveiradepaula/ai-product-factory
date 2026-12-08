# Preparação pré-cadastro — plano de transição e evidências

Data: 08/12/2026. Fase D0, documentação somente, por solicitação do proprietário (sem acesso ao computador). Este plano fecha o trabalho preparatório que pode ser feito pelo GitHub, não autoriza execução de D1/D2. Complementa o [checklist R0–R3](ONBOARDING_CHECKLIST.md). Não altera o guardião, ruleset, VPS, agentes ou produto.

## Evidências GitHub verificadas em 08/12/2026

- Base main: `4377ca195a8ba6fd3992227bd3b357e2332ab19d`. [CI validate #47460061402](https://github.com/leandrosilveiradepaula/ai-product-factory/actions/runs/47460061402) de push nessa base, completed/success. Isto não certifica product_ready.
- [Ruleset 24457514 — Protect main - human release](https://github.com/leandrosilveiradepaula/ai-product-factory/rules/24457514): active; default branch; bypass_actors=[]; proíbe deleção e non-fast-forward; requer PR e status checks estritos `test` e `factory-acceptance`, ambos associados à integração GitHub Actions 15368. Configuração de PR: required_approving_review_count=0, require_code_owner_review=false, require_last_push_approval=false. Portanto não confundir nome do ruleset com aprovação humana tecnicamente obrigatória; a política de release e o controle de credenciais permanecem necessários. Não alterar configuração sem decisão específica.
- [.github/workflows/validate.yml](https://github.com/leandrosilveiradepaula/ai-product-factory/blob/4377ca195a8ba6fd3992227bd3b357e2332ab19d/.github/workflows/validate.yml) lê o script de foco da base da PR, valida head/repo e executa testes; factory-acceptance depende de test. [Guardião](https://github.com/leandrosilveiradepaula/ai-product-factory/blob/4377ca195a8ba6fd3992227bd3b357e2332ab19d/scripts/check_block1_focus.py) admite somente B1–B4 com intents advance ou repair-regression; rejeita documentação-only advance. Não há via legítima verificada para integrar a branch documental como avanço novo sem transição de governança. Não abrir PR para obter CI previsivelmente reprovada nem declarar metadata falsa.
- PRs em aberto observadas: #1692 (workspace Console), #1474 (dependências Actions), #1668 (runtime), #1522, #1516, #1504, #1493, #1472, #1430, #1347. Não fechar, mergear ou alterar essas PRs; reavaliar somente conflitos concretos no próximo SHA.
- Os conectores disponíveis não concedem administração geral da VPS ou do executor Factory. Não foi possível inspecionar os arquivos instalados, versões/hashes, estado/leases, credenciais efetivas, backup/restore ou catálogo de skills. Os arquivos de preparação do motor de uma sessão anterior não estão disponíveis nos caminhos locais consultados. Não inferir proveniência ou recuperabilidade de instalação. Nenhum comando de produção executado.

## D1: proposta de mudança legítima de governança (não executada)

Objetivo: permitir evolução Opção C e documentação de governança sem desativar proteção nem falsificar certificação.

1. Registrar aprovação do proprietário do SHA documental, direção e mudança de governança específica (DEC-01/02). Reconciliar ruleset, workflow, base e privilégios reais no momento da execução.
2. Elaborar um candidato restrito de transição do guardião e seus testes, com revisão independente do código confiável da base. Especificar famílias separadas de intenção: documentação de governança aprovada; entrega de requisito Opção C autorizado; certificação/reparo legado conforme critérios antigos. A declaração não concede permissão; verificar autorização e escopo em fonte confiável fora da PR. Preservar repo/origem/base/head, diff real, paths protegidos, cross-repo read-only, gates de segurança, evidência por SHA, regras de produção e distinção entre tarefa e certificação.
3. Manter os checks obrigatórios e revisão humana da mudança protegida. Provar em testes negativos rejeição de metadata falsa, PR sem autorização, mudança protegida por builder comum, rename/path traversal, SHA divergente e tentativa de falsificar PASS. Não usar o guardião do candidato como única fonte confiável.
4. Como o guardião da base não reconhece o novo mandato e o ruleset ativo não tem bypass, a transição inicial requer caminho administrativo legítimo **deliberado e executado pelo proprietário/admin**, com autorização específica, avaliação da política efetiva e revisão do candidato. Se não houver caminho comprovado, parar D1; não instruir alteração improvisada para forçar merge. Não remover checks globalmente, fazer push direto, mudar nome de check, usar incidente falso ou ampliar credenciais. Não conceder auto-merge ao runtime.
5. Após mudança de governança validada e aprovada, integrar o conjunto documental pelo fluxo normal com os checks exigidos. Confirmar AGENTS/contratos na main e SHA efetivo, sem alterar execução de projetos. Somente então considerar D1 concluída.

O desenho exato do caminho administrativo permanece pendente; esta revisão é leitura, não proposta de contorno técnico. O proprietário pode aprovar documentos pelo celular, mas execução D1 requer capacidade administrativa e decisão separada.

## D2: roteiro de inspeção quando houver acesso administrativo à VPS

Usar procedimentos oficiais do operador. A inspeção deve produzir, sem segredos, recibo de nome/estado dos serviços Factory legado e agente novo, controlador/worker versão e hash, fonte/commit do motor, installer e testes correspondentes; lease/fila e repo-alvo; UID/sandbox e permissões efetivas; CPU/RAM/disco e capacidade; estado persistente e prova de backup/restore isolado; perfis/modelos, skills e mecanismo de carregamento/ativação compatível; regras locais de escopo e merge humano. Nunca imprimir env de serviços, arquivo de chave, token, URL com credencial ou dados de clientes. Não executar testes pagos para sondar.

Não iniciar cadastro com executor concorrente, fonte instalada sem versão reproduzível, estado sem recuperação ou habilidade de revisão obrigatória indisponível. A primeira etapa será evidência read-only; alteração/pausa/exceção específica será decisão operacional posterior. Não afetar CRM ou Financeiro.

## Trabalho preparado em D0

- [Primeira missão proposta](FIRST_AGENT_MISSION.md): entrega real do lado Factory, não mudança do motor.
- [Minuta de skills mínimas](MINIMUM_SKILLS_DRAFTS.md): instruções e casos de validação para builder/reviewer; não são pacotes instaláveis e não são consideradas aprovadas/ativas.
- Checklist atualizado e documentação consolidada. Nada depende de o operador voltar ao computador para ler ou revisar estes arquivos.

## Retomada única quando o proprietário estiver no computador

A próxima sessão não começa com instalação. Retomar exatamente a branch `docs/option-c-agent-integration-20261208`, reconciliar seu HEAD e a main reais e usar o índice [README](README.md). Não depender de memória do chat, não refazer a documentação, não cadastrar a Factory ou iniciar agentes por antecipação.

| Ordem | Ação | Resultado/limite |
|---|---|---|
| 1 | Confirmar aprovação documental DEC-01 no SHA final e autorização do trabalho de D1 | Escopo e direção fixados, nenhuma aprovação implícita de deploy/custos |
| 2 | Coletar preflight read-only da VPS quando operador tiver acesso; pode ocorrer enquanto D1 é preparado | Inventário de serviços/versões/estado/capacidade, sem secrets nem mutações; lista de lacunas reais |
| 3 | Resolver a transição legítima de D1 com proprietário/admin, revisão independente e checks mantidos; integrar documentação pelo fluxo normal | Mandato efetivo na main, sem voltar à certificação como prioridade da frente |
| 4 | Completar precondições R2/R3: origem/restauração do motor, exclusão de escrita concorrente, configuração/skills e modelos compatíveis, custo/egress, tarefa/paths, aprovação de cadastro | Cadastro dedicado, auditoria geral desabilitada, merge humano, sem mudança de CRM/Financeiro |
| 5 | Autorizar Start e admitir uma tarefa específica OPTC-D3-01 pelo mecanismo existente do motor | Builder e revisor independentes, implementação do adaptador inicialmente inativo e testes isolados; D3 não prova D4 |
| 6 | Após revisão/gates, comprovar primeira entrega real pela integração (D4) | Recibos, CI/review/SHA, integração conforme gate humano e continuidade/replay comprovados; não iniciar UI antes desta prova |

A primeira inspeção administrativa pode usar comandos read-only de inventário, sem imprimir ambiente, arquivos de chaves ou conteúdo de configuração privada. Exemplos a confirmar no host (não executados nesta sessão):

```bash
systemctl list-unit-files 'ai-product-factory*' 'infodive-agent-*' 'crm-autonomo*' --no-pager
systemctl list-units --all 'ai-product-factory*' 'infodive-agent-*' 'crm-autonomo*' --no-pager
systemctl list-timers --all --no-pager
nproc
free -h
df -h /
for p in /opt/infodive-agents/engine.py /opt/infodive-agents/primitives.py /opt/infodive-agents/admin.py /opt/crm-autonomo/agent/agent.py /opt/crm-autonomo/agent/campaign.py; do
  if test -f "$p"; then sha256sum "$p"; fi
done
```

Os paths acima são candidatos históricos, não prova de instalação atual. Comparar hashes com artefatos/fonte confiáveis; não ler ou divulgar arquivos de credencial, logs com dados privados ou variáveis de ambiente. Estado de unit não comprova quiescência: usar leases/recibos e controles oficiais disponíveis. Não instalar, reiniciar, parar ou habilitar serviços com base apenas nesta lista. Ausência de arquivo/serviço é lacuna a investigar. Backup/restore, modelo e skill set exigem confirmação adicional; não declarar R2 concluído com este inventário parcial.

**Regra de encerramento D0:** pacote revisado, decisões registradas e branch versionada; aprovação final ainda é do proprietário. Não criar mais documentos ou gates por formalidade. A próxima atividade executável depende de autorização D1 e capacidade administrativa real. 

## Condições restantes

DEC-01: revisão e aprovação formal do pacote; DEC-02: transição legítima de guardião; DEC-03/04: provenance/quiescência e tarefa real confirmada; DEC-05/08: perfil/LLM, egress, orçamento e skill set efetivos; DEC-06/07: transporte, validade offline e recuperação. Usar a lista única do checklist. Não abrir outras frentes ou criar uma nova certificação documental.
