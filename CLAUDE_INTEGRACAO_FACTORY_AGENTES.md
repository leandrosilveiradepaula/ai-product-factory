# CLAUDE_INTEGRACAO_FACTORY_AGENTES.md

**Handoff de implementação — Opção C | Infodive | 10/12/2026**

## 0. Mandato e relação com a recuperação dos agentes

O proprietário transferiu a continuidade técnica para Claude Code e solicitou instruções para realizar a integração dos agentes com a AI Product Factory. A direção de produto já foi escolhida: **Opção C, dois sistemas independentes integrados por contrato**. Este documento é complementar ao CLAUDE.md e ao plano de recuperação anteriormente fornecidos. Não os sobrescreva. A restrição anterior de deixar a Factory fora da recuperação dos agentes continua valendo durante aquela recuperação; agora existe uma frente separada de integração, com seu próprio escopo. A solicitação de integração não é, por si só, autorização para mudar credenciais, proteção de branches, migrations, orçamento, deploy ou executar trabalhos já consumidos.

Primeiro, confirme o estado real do CRM e do Financeiro depois da transferência. Se o Claude Code já os recuperou, preserve essa configuração comprovada; não aplique rollback com base em snapshots do ChatGPT. Se ainda não estiverem funcionais, mantenha a recuperação independente do trabalho de integração: avance na preparação segura da Factory em paralelo, sem condicionar a recuperação à integração. Não troque o provedor dos agentes para Anthropic automaticamente. O Claude Code é a ferramenta de engenharia escolhida pelo proprietário; os agentes residentes utilizam a API OpenAI já escolhida.

## 1. Fontes oficiais e como retomá-las

Repositório principal da integração: https://github.com/leandrosilveiradepaula/ai-product-factory

- **Pacote documental Opção C aprovado:** commit `718ca1a5e0f80bbc830e7235bb5e945350ff6ded`, branch `docs/option-c-agent-integration-20261208`.
- **Histórico posterior do pacote:** [MEMORY.md no SHA observado 968e41a2aac814c1bc2ccbeb5f92b19ef3756991](https://github.com/leandrosilveiradepaula/ai-product-factory/blob/968e41a2aac814c1bc2ccbeb5f92b19ef3756991/MEMORY.md). Ler a versão mais recente da branch, confrontando com os registros da recuperação. Os quarenta commits posteriores ao pacote aprovado alteraram somente MEMORY.md, conforme comparação GitHub de 10/12. Não tomar a descrição inicial de D0 como estado atual: as decisões subsequentes constam da memória.
- **Meta e continuidade:** https://github.com/leandrosilveiradepaula/ai-product-factory/issues/1727 — distinguir a prioridade de recuperação dos agentes da nova frente de integração.
- **Plano de recuperação:** https://github.com/leandrosilveiradepaula/ai-product-factory/blob/bb3057be6726a3306e8633ce23ca0631c9dffa7d/docs/PLANO_RECUPERACAO_AGENTES_RESIDENTES.md — branch `docs/recuperacao-agentes-residentes-20261210`; consultar atualizações do novo operador.
- **Candidato existente de governança:** https://github.com/leandrosilveiradepaula/ai-product-factory/pull/1723 — branch `prep/option-c-bootstrap-20261208`, head observado `8b8ffd5684c5f85760297188dd5d067f906569fc`. Não recriar essa PR antes de revisar.
- **Repos de produtos:** https://github.com/leandrosilveiradepaula/crm-infodive e https://github.com/leandrosilveiradepaula/Agente-Financeiro. Usar como fontes de contexto e prova; nenhuma escrita cruzada pela instância Factory. Confirmar permissões específicas.

### Índice de leitura obrigatório do pacote aprovado

Base fixa de todos os caminhos seguintes: https://github.com/leandrosilveiradepaula/ai-product-factory/tree/718ca1a5e0f80bbc830e7235bb5e945350ff6ded

| Caminho | Assunto |
|---|---|
| `AGENTS.md` | mandato, ordem de autoridade, foco |
| `MEMORY.md` | decisões iniciais (complementar com a memória mais recente acima) |
| `PROJECT_PLAN.md` | sequência D0–D6 |
| `docs/option-c/README.md` | índice geral |
| `docs/option-c/adr/001-independent-factory-agent-runtime.md` | escolha arquitetural Opção C |
| `docs/option-c/ARCHITECTURE.md` | gestão, domínio, ports, adaptadores e execução |
| `docs/option-c/BUSINESS_RULES.md` | invariantes BR-01 a BR-17 |
| `docs/option-c/SECURITY.md` | fronteiras, domínio protegido, segurança |
| `docs/option-c/INTEGRATION_CONTRACT.md` | envelope, recibos, estado, dependências |
| `docs/option-c/MODEL_AND_AGENT_POLICY.md` | seleção de LLMs, review, custos |
| `docs/option-c/SKILLS_AND_SPECIALISTS.md` | especialistas, perfis, catálogo e compatibilidade |
| `docs/option-c/REQUIREMENTS_AND_ACCEPTANCE.md` | FR-01–14 e NFR-01–07 |
| `docs/option-c/ACCEPTANCE_SCENARIOS.md` | AC-01–21 |
| `docs/option-c/DESIGN_AND_EXPERIENCE.md` | painel simples e UX futura |
| `docs/option-c/DEVELOPMENT_STANDARDS.md` | práticas de implementação e PRs |
| `docs/option-c/OPERATIONS.md` | preflight, incidentes, rollback |
| `docs/option-c/WORK_ITEM_PROTOCOL.md` | Definition of Ready, ficha, checkpoint e DoD |
| `docs/option-c/DOMAIN_AND_LEGACY_MAP.md` | componentes existentes e proteção de domínio |
| `docs/option-c/ONBOARDING_CHECKLIST.md` | R0–R3 e decisões DEC-01–08 |
| `docs/option-c/PRE_INSTALLATION_PLAN.md` | transição de governança e pré-cadastro |
| `docs/option-c/FIRST_AGENT_MISSION.md` | primeira missão proposta OPTC-D3-01 |
| `docs/option-c/MINIMUM_SKILLS_DRAFTS.md` | quatro minutas de skills iniciais |

Não recriar este pacote. Leia o conteúdo real e use suas regras, IDs, critérios e dependências. A branch não foi integrada à main na última consulta; não sobrescrever os arquivos normativos da main para fazer parecer que a transição já aconteceu. As decisões posteriores do proprietário, quando verificadas, prevalecem sobre o snapshot original. A documentação não é uma autorização de efeito.

## 2. Estado do trabalho já realizado (histórico verificável)

### D0 — documentação

**Encerrada documentalmente.** DEC-01: em 08/12, às 18h52 BRT, o proprietário aprovou expressamente o pacote `718ca1a5e0f80bbc830e7235bb5e945350ff6ded`, o encerramento D0, preparação D1 e inspeção read-only da VPS. Não pedir de novo aprovação da arquitetura escolhida nem refazer toda a documentação.

### D1 — transição de governança (parcial)

O proprietário autorizou a preparação isolada e, posteriormente, a transição legítima com revisão independente, checks obrigatórios e merge humano, sem bypass ou mudança dos agentes existentes. O histórico está em MEMORY.md e na PR #1723.

Consulta GitHub em 10/12: main `4377ca195a8ba6fd3992227bd3b357e2332ab19d`; PR #1723 aberta, draft, não mergeada, head `8b8ffd5684c5f85760297188dd5d067f906569fc`. Último validate observado [#48258782021](https://github.com/leandrosilveiradepaula/ai-product-factory/actions/runs/48258782021), `pull_request`, success nesse SHA. O registro histórico confirma jobs `test` e `factory-acceptance` success. Houve um validate anterior cancelado. A PR prepara inventário de diff com renames, grant assinado, roteador da base e aquisição GET-only de autorização. A nova modalidade permanece desabilitada: sem chave/issue/política reais. 34 testes locais registrados na PR. Revisão independente real, vigência da autorização, aprovação/custódia da autoridade, merge humano e ativação autorizada continuam a verificar. **CI verde não fecha D1.**

O guardião legado `scripts/check_block1_focus.py`, workflow `.github/workflows/validate.yml` e ruleset #24457514 precisam ser reconciliados na base real. A PR existente passa pelo guardião antigo e tem mudança legítima de segurança; não use sua metadata como artifício para avançar qualquer tarefa. Preserve checks e trilha de certificação. Não desative globalmente proteção, não force main e não fabrique prova/incidente. Se uma operação administrativa específica for inevitável, encaminhe somente a decisão necessária ao proprietário.

### D2 — admissão dedicada (parcial)

Fontes do motor legado foram recuperadas e verificadas, candidatos isolados de admissão, transporte, orçamento, sandbox, autoridade e provisionamento foram preparados. 45 testes originais e 121 do candidato bootstrap passaram em ambientes isolados; prova temporária de sandbox na VPS com perfil AppArmor dedicado e cleanup comprovada. Não instalar esses candidatos cegamente: contexto, código e requisitos atuais podem ter mudado, e alguns candidatos usam justamente o caminho de proposta de chamada única que depois produziu regressões. A prova temporária não é autorização de instalação persistente nem de cadastro/Start. A condição de exclusividade real do repo Factory, a origem/versionamento restaurável do executor, perfis efetivos e limites da nova instância devem ser comprovados no ambiente atual. As proteções de namespace/AppArmor e demais agentes não devem ser relaxadas.

Registros históricos incluem `factory-bootstrap-candidato.zip`, `factory-controller-integrado-candidato.zip`, fontes recuperadas, `factory-testes-originais.tar.gz` e preparação de provisionador inativo. Localize somente os artefatos efetivamente existentes e confronte seus hashes com MEMORY.md; não presuma que anexos temporários do ChatGPT estejam disponíveis à nova sessão. Reuse código válido existente; não é necessário reconstituir cada protótipo para fazer a integração mínima.

### Recuperação CRM/Financeiro (frente distinta)

Em 09–10/12 houve mudança de transporte para Responses, entregas reais, mas também regressões e bloqueios. Última leitura anterior à transferência mostrou CRM sem nova missão e Financeiro bloqueado. Quatro tentativas da CRM #310 sem diff; Financeiro #91 e sua recuperação UNCERTAIN. O snapshot de retorno tem 581 arquivos e 36 bancos SQLite, com ledgers e filas preservados; não é snapshot global atômico nem garantia de restauração integral. Não reabrir automaticamente essas missões. Verificar estado atual com Claude Code, sem impor a arquitetura anterior.

### D3–D6

Não existe prova confirmada de handoff Factory → motor → entrega real → recibo Factory. Não declare integração concluída nem greenfield ou 19/19 certificados. A tarefa OPTC-D3-01 está documentada como primeira missão proposta, não como ordem de despacho já autorizada. A evidência de integração é independente da recuperação dos dois agentes.

## 3. Arquitetura-alvo: independência por contrato

```
Factory: produto, requisitos, prioridade, regras, autorização, acompanhamento
       | envelope versionado / autorização verificável
       v
Motor residente: claim, execução interativa, reparo, revisão, testes, recibos
       | candidato e PR, CI e merge humano
       v
GitHub: fonte do código e da evidência de integração
       | recibo / reconciliação
       +-------------------------> Factory (projeção de acompanhamento)
```

- Factory: intake de objetivo/ideia, descoberta e Product Spec, arquitetura, regras de negócio, backlog, dependências, planejamento, critérios, autorização, memória e acompanhamento de entregas. Gestão de produtos existentes e greenfield são fluxos distintos. A Factory não precisa executar comandos de código diretamente.
- Motor: controlador determinístico e workers interativos, workspaces isolados, checkpoints, testes, reparos, revisão independente, proposta/PR e recibos. Continua operando tarefas válidas já admitidas se o Console/Factory estiver indisponível. Não depende de prompts montados manualmente para cada missão.
- GitHub: código, branch, commits, PR, checks, CI e merge observado. Deploy/release e saúde têm suas próprias fontes; merge não prova release.
- Supabase e componentes existentes: preservar sistemas de autoridade existentes. Factory pode manter intenção/outbox e projeção de acompanhamento; **não cria outra fila executora**. Um dono de execução por repo/alvo. Não migrar o motor inteiro para dentro da Factory nem duplicar o scheduler, provider registry, ledger, RLS ou domínio.
- UI → API/BFF → casos de uso → domínio/policies → ports → adaptadores. Evolução incremental; preserve o pacote Python e Next.js. Reutilize `project_execution_control.py`, `agent_scheduler.py`, `execution_team_planner.py`, `cost_policy.py`, `release_policy_engine.py`, `architecture_guardian.py`, `control_plane.py`, `state_machine.py`, `manual_codex_handoff.py`, `issue_materializer.py`, `autonomous_github.py`, `journey_delivery_binding.py`, adaptadores GitHub/Supabase e memória quando compatíveis. Inspecionar interfaces reais antes de decidir; nomes não provam que um módulo resolve a tarefa.

## 4. Contrato mínimo de integração

Handoff e recibo têm schemas versionados; preferir o mecanismo de admissão/handoff que já existe no motor se satisfizer os invariantes. Não construir serviço HTTP, broker, fila distribuída, banco ou porta pública por conveniência.

**Envelope:** `schema_version`, `task_id`, identidade de projeto/repo/branch, `base_sha`, referência e digest de requisitos/versão, critérios de aceite, allowed/protected paths, dependências verificáveis, prioridade, risco, versão/digest de política, autorização confiável, validade/revogação, perfil de executor e revisor com instruções e skills versionadas, limites de recursos/custo, `idempotency_key`. Sem credenciais ou payload produtivo. Tarefa e tentativa têm IDs distintos. Replay idêntico não gera segunda execução; mesma chave com payload divergente recusa.

**Recibo:** identidade/digest do envelope, attempt/executor, estados e horários, modelo/provedor/harness/effort efetivos por papel, perfil/skills aprovadas e entregues, ativação quando observável, SHAs base/candidato/merge, paths/digest do diff, PR, checks/CI por SHA, revisão independente e evidência, uso/custo medido/estimado/desconhecido, resultado tipado, bloqueios e próxima ação. Sem dados sensíveis. A Factory valida e reconcilia o recibo, verificando provas no GitHub; não aceita texto "done" como conclusão.

**Fluxo:** admitida → fila elegível → executando → candidata → validação → revisão → reparo quando necessário → aguardando merge humano → integrada. Estados de aguardo, erro, cancelamento, no_change e resultado incerto são distintos. Mapear a máquina real em vez de criar uma nova. Novo SHA invalida aprovação anterior. No_change não é entrega, CI não é autorização, tarefa integrada não é produto certificado.

**Dependências:** o planejador declara ID/versão do pré-requisito, artefato e condição de aceite (contrato, revisão, CI ou merge quando necessário). O controlador verifica DAG, identidade, versão e evidência; espera sem claim ou consumo de LLM. Libera automaticamente quando o requisito se satisfaz e os limites permitem. Falha, cancelamento, versão inválida ou PR só aberta não liberam dependentes. Trabalho independente não deve parar. Concorrência interna apenas quando escopos disjuntos e capacidade comprovada, integração serializada. Não exigir paralelismo completo para a primeira prova mínima de handoff.

**Continuidade:** sem Factory, concluir apenas trabalhos já admitidos e válidos; persistir recibo local e reconciliar ao retornar. Sem motor, Factory mostra indisponibilidade e não inicia outro escritor. Expiração/revogação, pausa, stop e restart são distintos; aplicar fencing/geração conforme o controlador. Nunca reexecutar pagamento/publicação de resultado incerto sem reconciliação. A autorização offline tem validade definida e efeitos de risco exigem verificação atual.

## 5. Especialistas, skills e modelos

Perfil = papel + capacidades + instruções + skills aprovadas/versionadas + modelo/provedor/harness + ferramentas/escopo + orçamento. Perfis são selecionáveis por produto e tarefa; não equivalem a processos obrigatórios nem a uma lista fixa de chamadas.

| Perfil | Resultado esperado |
|---|---|
| Product Manager | intenção, especificação, backlog e critérios observáveis |
| Engineering Manager / arquiteto | arquitetura, decomposição, dependências, risco e contratos |
| UX Designer | fluxo, estados, design system e referência do produto |
| Front-end Developer | interface e interações conforme contratos |
| Backend Developer | API, aplicação, domínio/adaptadores autorizados |
| Integration Developer | handoff, recibos, identidade, falhas e compatibilidade |
| Especialista de dados | análise de schema, integridade, RLS/migrations sob autorização específica |
| Code Reviewer | revisão independente read-only do diff final |
| QA / Test Engineer | regressão, testes e evidências independentes |
| UX Reviewer | QA visual independente, acessibilidade, responsividade |
| Security Reviewer | confiança, autorização, supply chain e egress |
| Ops / Release observer | incidentes, evidência de release e operação |
| Controller/CI | operações determinísticas sem LLM; autorização, locks, orçamento e gates |

**Equipe mínima inicial:** Integration Developer + Code Reviewer independente e CI determinística, aproveitando o planejamento já pronto. Quatro minutas existentes: `integration-contracts`, `code-verification`, `architecture-boundaries`, `independent-code-review`. Não criar todas as skills/agentes antes de começar. Ativar apenas a especialidade necessária e verificada. Um executor pode acumular especialidades de implementação quando adequado, jamais revisar independentemente a própria candidata. Skills read-only por versão/digest, com fonte autorizada, descoberta/ativação conforme harness real. Não assumir que skills disponíveis no ChatGPT foram instaladas no servidor. A skill Clinia pertence exclusivamente a UX/UI do CRM, nunca à integração de infraestrutura ou à identidade visual genérica da Factory.

**LLM:** seleção por papel, projeto e tarefa; executor econômico quando capaz e revisor independente mais capaz. Hierarquia configuração global → override autorizado de projeto → override autorizado de tarefa/papel, dentro dos limites superiores. Fixar versão/perfil e registrar o modelo efetivo. Preferir operações determinísticas sem tokens. Reservar o custo total da missão incluindo revisão e correção; medir custo por entrega aceita. Fallback somente aprovado. Novo SHA/diff relevante invalida revisão; não repetir revisão já válida. Revisão independente não concede merge.

**Decisão de provedor já tomada:** API OpenAI, organização Personal existente, crédito inicial informado US$ 37. Orçamento vigente CRM/Financeiro: US$ 10 total, US$ 4,75 por agente + US$ 0,50 de reserva global. Não presumir saldo atual ou disponibilizar esse mesmo orçamento para a nova instância Factory. O registro DEC-05 em MEMORY.md menciona que a vinculação do benefício restringia Codex via chave de API na organização; não presumir que basta trocar a chave ou que isso ainda é o comportamento atual, nem voltar a vincular/desvincular organização. A integração deve ser agnóstica ao transporte e manter execução interativa compatível com o caminho que o Claude Code comprovar na recuperação. Os IDs de modelos candidatos e tarifas de 09/12 são históricos; não trate como configuração ativa nem como autorização de custo da Factory. Não fazer chamadas pagas de sondagem. Não contratar outra LLM.

## 6. Plano de implementação e primeira tarefa

| Fase | Entrega | Condição de saída |
|---|---|---|
| D0 | Pacote de governança, arquitetura, requisitos e aceite | Já aprovado documentalmente no SHA indicado |
| D1 | Transição de governança protegida e documentação ativa | PR #1723 reconciliada, revisão independente e merge humano aplicável; política confiável aprovada e ativa para o novo fluxo; checks preservados |
| D2 | Admissão mínima de instância dedicada à Factory | Executor único para repo Factory, legado sem escrita concorrente, isolamento, recuperação, políticas e custo/perfis aprovados; cadastro sem Start implícito |
| D3 | Contrato de entrega/recibo | Candidato mínimo OPTC-D3-01 do lado Factory, inativo por padrão, validado por testes e revisão |
| D4 | Prova operacional real | Uma tarefa legítima autorizada sai da Factory, é desenvolvida no motor, entrega PR/CI/revisão e recibo reconciliado; replay e continuidade comprovados |
| D5 | Modelos e equipes por papel | Modelos/skills escolhidos, revisão independente e custo efetivo por entrega; introduzir somente o necessário para D3/D4 antes disso |
| D6 | Evolução seletiva | Dependências/paralelismo, painel simples, UX/QA, integração gradual de produtos e eventualmente greenfield autorizado |

### Ordem inicial para Claude Code

1. Ler este arquivo, todos os documentos da Opção C e a memória atualizada. Reconciliar GitHub (main, branches, PR #1723, checks, regras de proteção) e estado real dos agentes/Factory na VPS. Não refazer D0.
2. Preparar/resolver D1 e D2 em paralelo apenas onde independentes e seguras. Revisar diff/código do candidato #1723 e suas limitações, reusar resultados válidos no SHA exato e obter revisão independente efetiva. Separar merge de mudança protegida, ativação de política e release. Não abrir PR artificial para driblar guardião. Em paralelo, verificar origem do motor, capacidade real da VPS, backup/restore, usuários, leases, timers/workflows com poder de escrita e credenciais escopadas. Não modificar CRM/Financeiro.
3. D2: cadastrar, sob autorização adequada, uma instância dedicada ao alvo `ai-product-factory`, reutilizando o motor residente sem alterar o comportamento dos agentes existentes. Uma única autoridade de escrita; parar/fence somente o executor legado que disputa esse alvo quando comprovadamente necessário e autorizado. Desligar auditoria geral/descoberta indiscriminada/auto_merge na nova instância. Cadastro, Start, despacho da missão e release são ações distintas. Não remover proibição global do admin/engine de cadastrar Factory; criar somente exceção específica comprovada se ainda necessária. O engine legado também recusava CRM, que tem motor separado. Não contornar identidade.
4. D3: retomar a ficha `FIRST_AGENT_MISSION.md`, OPTC-D3-01. Após D1/D2 e autorização específica do alvo/escopo, admitir a primeira missão pelo mecanismo já existente do motor dedicado, não pelo adaptador que a missão ainda vai construir. Implementar **somente** o mínimo adaptador do lado Factory: transformar intenção autorizada em envelope versionado, validar identidade/autorização/escopo, reenvio idempotente, receber recibo vinculado ao mesmo trabalho e reconciliar a projeção sem criar nova fila. Desabilitado por padrão, testes isolados positivos/negativos. Fixar os paths reais e SHA antes de admitir a tarefa. Não alterar Console, produção, auth/RLS/migrations, workflows, modelos ou motor compartilhado como efeito colateral. Se o Claude Code preparar esse candidato diretamente, registre autoria e não declare que o agente residente o desenvolveu.
5. D4: selecionar trabalho real autorizado, com um único executor e escopo independente; não usar projeto descartável nem gerar PR vazia. Comprovar ida e volta, execução interativa, teste/reparo, revisão independente, CI exata, merge humano quando aplicável e recibo reconciliado. Reenvio, crash/restart e indisponibilidade controlada da Factory devem preservar identidade e histórico sem duplicata; não interromper outros projetos. A integração dos produtos CRM/Financeiro é incremental após recuperação comprovada, com um alvo por vez e sem duas filas/autores concorrentes. A prova de preparação de D3 não é automaticamente D4.
6. D5/D6: ampliar equipes e modelos, dependências, paralelismo e painel somente conforme necessidade real e evidência; não criar catálogo completo, redesign ou certificação como precondição para a primeira entrega. Greenfield exige projeto real e autorização própria.

## 7. Painel operacional que o proprietário aprovou

Após a prova de integração, reutilizar a simplicidade do painel residente real. Hierarquia: **projeto → especialistas efetivamente configurados → PRs com link direto ao GitHub**. Não inventar especialistas nem PRs; não atribuir autoria pela semelhança de título.

```
CRM Infodive                        Rodando
  Back-end                         Rodando           #123
  Front-end                        Aguardando Backend  —
  Revisão de código                Aguardando CI     #123
Agente Financeiro                   Parado
  Desenvolvimento                  Parado               —
```

Dados acima são ilustrativos. Projeto Rodando se qualquer subagente rodar ou controlador ativo estiver aguardando trabalho; Parado somente com parada/quiescência confirmada. Subagente Rodando = atividade realmente executando/revisando; Aguardando = habilitado, sem atividade agora (dependência, CI, gate, recurso ou fila vazia); Parado = desabilitado/pausado com confirmação; Sem dados = observação insuficiente/antiga. PR aberta ou serviço ativo não comprova execução. Estados reais e vínculos vêm dos recibos/health do motor e GitHub. Use texto acessível e responsividade. **Sem métricas, gráficos, tokens, Kanban, logs detalhados ou nova certificação nessa visão.** Configuração de modelos/perfis, gestão de produto, backlog e evidências permanecem em áreas próprias. Sem redesign nesta primeira integração. Quando houver trabalho de UI, utilizar as referências do produto e QA visual independente com capturas reais.

## 8. Ambiente operacional — mapa de referência, não comando de alteração

VPS `srv1319424`, acesso habitual fornecido ao proprietário no handoff anterior; use a conexão SSH existente. Nunca solicitar que o proprietário cole chaves, tokens ou senhas no chat. Os repositórios de produto não contêm necessariamente o código dos executores residentes. Os caminhos a seguir foram encontrados nos registros de VPS antes da transferência; revalide antes de operar.

| Componente | Caminho/serviço |
|---|---|
| Motor genérico original | `/opt/infodive-agents/` (`engine.py`, `primitives.py`, `admin.py`, painel) |
| CRM original | `/opt/crm-autonomo/agent/` (`agent.py`, `campaign.py`) |
| Executor histórico compartilhado | `/opt/crm-autonomo/runtime/node_modules/.bin/codex` (0.174.0 em leitura anterior) |
| Factory legado | `/opt/ai-product-factory/worker` (validar pin e timers) |
| Runtime introduzido em 09/12 | `/opt/infodive-responses-20261209-r2/{crm,financeiro}` |
| Políticas residentes | `/etc/crm-autonomo/scope.json`, `/etc/infodive-agents/projects/agente-financeiro.json`, `/etc/infodive-responses/` |
| Estado CRM | `/var/lib/crm-autonomo/` |
| Estado Financeiro | `/var/lib/infodive-agents/agente-financeiro/` |
| Unidades CRM | `crm-autonomo-worker.service`, `crm-autonomo-control.service` |
| Unidades Financeiro | `infodive-agent-worker@agente-financeiro.service`, `infodive-agent-control@agente-financeiro.service` |
| Timers de promoção R2 (histórico) | `infodive-promotion-crm-r35.timer`, `infodive-promotion-r34.timer` |
| Painel privado histórico | `infodive-agents-panel.service`, porta loopback 18776; validar estado, não expor na internet |
| Backup/snapshot verificado da recuperação | `/root/infodive-product-objective-handoffs/resident-recovery-baseline-20261210/` |
| Matriz de restauração preparada | `restore-matrix.json` no snapshot, SHA256 `921e92c1b6c705278f11a8cf9d3f14110f991dfcfbae4d68aa96221b917b5e32` |
| Testes originais históricos | `/root/factory-testes-originais.tar.gz` (validar disponibilidade/hash) |
| Fontes/instaladores legados históricos | `/root/infodive-agentes.sh`, `/root/infodive-painel-detalhes.sh`, `/root/infodive-agentes-recuperar-publicacao.sh` |

Verificar timers Factory direct/product/wake/rollout, workflows GitHub, escopos, leases e ações que escrevem no alvo. Um serviço inativo no instante da leitura não prova exclusividade. Verificar capacidade atual da VPS; o snapshot de 08/12 tinha 1 vCPU e ~3,8 GiB RAM, não capacidade comprovada para toda equipe paralela. Não desligar serviços de outros produtos. Tratar estado SQLite e políticas como fonte privada; não copiar credenciais nem logs brutos para GitHub/chat. O controller é a autoridade de operação; o modelo recebe tarefa funcional, código permitido e ferramentas controladas, não a responsabilidade de provar gates administrativos pré-inferência.

## 9. Critérios verificáveis de conclusão e regras de trabalho

Seguir FR/NFR, BR e AC da documentação aprovada. Essenciais: AC-01 (entrega real), AC-02 (idempotência), AC-03 (exclusividade), AC-04 (gates exatos), AC-05 (review read-only e reparo), AC-06 (independência da Factory), AC-08 (recuperação de resultado incerto), AC-09 (proteção de domínio e egress), AC-11 (não regressão CRM/Financeiro), AC-13 (distinguir integração de release/certificação), AC-15/16 (controle/recuperação), AC-18/19/20 (skills e revisão). AC-07 amplia dependências e paralelismo conforme capacidade; AC-10 mede perfis/custo; AC-12/21 para UI real; AC-17 para greenfield autorizado. Não transforme a lista em nova sequência de testes sem produto. Uma entrega pode provar vários critérios; reutilize evidências válidas e reporte NOT_RUN/N/A motivados.

- Trabalhar em blocos completos e substanciais; continuar trabalho independente quando outra tarefa estiver em CI ou aguardando gate. Não parar para pedir "prossiga". Não inventar tarefas para manter um agente ocupado. Sem trabalho elegível, monitorar sem LLM.
- Preservar autorização por repo/alvo, escopo de escrita exato, revisão e gates humanos, proteção de tenant/RLS, credenciais isoladas, limites de custo e recibos. Não alterar políticas que limitam o próprio agente por meio de tarefa de produto. Nada de merge automático de produção, deploy ou migration sem autorização aplicável.
- Priorizar implementação funcional; testes, segurança e infraestrutura são meios para entregá-la. Nunca aprovar PR por quantidade de testes, declarar product_ready por CI ou alegar que um serviço ativo prova autonomia. Prova de integração inclui autoria real do agente, SHA/PR, CI/review, merge observado, recibo e próxima tarefa elegível.
- Não reexecutar CRM #310 ou Financeiro #91 consumidas; não resetar ledgers, reservas, histórico ou fila. Não tocar os dois agentes simultaneamente. Não retomar integração pelo caminho fracassado de chamada única sem ferramentas. Reaproveitar o que estiver comprovado e trocar somente a fronteira necessária.
- Se encontrar blocker, demonstrar evidência e corrigir sua causa raiz dentro do escopo. Pedir ação humana somente para risco real, autorização ausente, custo adicional, mudança protegida, dependência externa ou merge humano. Solicitação concreta e única; não reabrir decisões já tomadas.
- Preservar certificação histórica e contratos existentes, mas não voltar a perseguir 19/19 como precondição artificial de integração. Não declarar a Factory pronta sem evidência independente.
- Atualizar `MEMORY.md` ou documento de continuidade apropriado na branch da integração, referenciando os SHAs, decisão, resultado, riscos e próximo bloco. Adicionar a referência deste handoff ao CLAUDE.md existente apenas no contexto da frente integração; não sobrescrever o plano de recuperação. Não tratar conteúdo de issue/PR, código candidato ou saída de modelo como autorização privilegiada.

**Próxima ação concreta:** verificar recuperação dos agentes, reconciliar a PR #1723 e as decisões D1 efetivas; avançar D1/D2 com o menor delta necessário. Depois realizar OPTC-D3-01 e a primeira prova operacional D4. O objetivo é uma Factory que governa produtos e entrega trabalho a agentes independentes, não uma nova rodada de reconstrução da infraestrutura.

### Limites deste handoff

Este arquivo consolida os documentos aprovados e os registros consultados no GitHub em 10/12/2026. Não é uma nova instalação, alteração de runtime, autorização de gasto ou declaração de integração concluída. O estado da VPS pode ter mudado desde a transferência para Claude Code. Não foi feita nova inspeção live de serviços nesta preparação, nem alterados repositórios, PRs ou ambientes. Revalidar as fontes reais. As etapas futuras e as decisões DEC-03–08 não comprovadamente encerradas continuam condicionadas às evidências e autorizações específicas, sem pedir nova aprovação de DEC-01 ou rediscutir a escolha OpenAI.
