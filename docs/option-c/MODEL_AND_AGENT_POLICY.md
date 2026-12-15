# Política de LLMs, papéis e revisão independente

Status D0 — especificação proposta, não modelo habilitado. Decisão: seleção por papel/agent profile e projeto, com executor econômico quando suficiente e revisor independente mais capaz. O proprietário escolhe e aprova os perfis. Não instalar Orca nem substituir o motor atual por uma nova plataforma nesta frente.

## Referências pesquisadas em 08/12/2026

- VirtusLab Orca: [Choosing agents](https://orca.virtuslab.com/stable/authoring/choosing-agents.html), [Settings](https://orca.virtuslab.com/stable/using/settings.html), [How Orca works](https://orca.virtuslab.com/stable/getting-started/how-it-works.html). Papéis configuráveis de planning/coding/review, CLI/modelo/effort, tier econômico, revisão independente e ciclo de correção controlado por código. Distinção entre limitação pedida por prompt e enforcement real do harness.
- Orcacode: [tiered worker routing](https://orcapods.ai/blog/introducing-orcacode). Exemplo de faixas local/econômica/intermediária/fronteira e delegação com limites; abordagem descrita como experimental. Não adotar preços ou nomes como configuração vigente.
- Inspiração, não requisito de compatibilidade ou escolha de produto. Factory já possui [multi-agent architecture](../MULTI_AGENT_ARCHITECTURE.md), [model executor](../MODEL_EXECUTOR.md), [Codex policy](../CODEX_POLICY.md) e seleção de provedores. Reusar capacidades existentes que não conflitem com a opção C; não duplicar registry, cost ledger ou orquestrador.

## Responsabilidades e modelo

| Papel | Trabalho | Faixa inicial recomendada (a selecionar) | Ferramentas |
|---|---|---|---|
| Planner/Product | requisito, decomposição e critérios de aceite de bloco | capaz/intermediária; forte em ambiguidades | leitura, saída estruturada |
| Engineering lead | dependências, riscos, escopos, revisão do plano quando necessário | forte para arquitetura/risco; econômico em triagem simples | leitura, decisão de plano sujeita à política |
| Executor | código e testes em tarefa delimitada | econômico compatível com coding/edição; intermediário em complexidade | workspace isolado, somente paths autorizados |
| Reviewer | examinar diff/requisitos, regressões e erros; aprovar/reprovar tecnicamente | mais capaz que o executor padrão; outro modelo/provedor se aprovado | read-only, sem edição ou merge |
| Especialista | segurança, UX visual, regras sensíveis quando necessário | capaz e compatível com a tarefa (visão se UX) | read-only/QA isolado |
| Controller/CI | git, fila, locks, validações, orçamento, publicação e recibos | **sem LLM** para operações determinísticas | ferramentas confiáveis escopadas |

Papéis não são seis processos nem seis chamadas por tarefa. Para primeira entrega: plano existente ou simples, um executor e um revisor separado, CI determinística. Especialistas sob risco real. Revisão de cada candidata de implementação continua obrigatória; não reduzir para economizar.

Os papéis podem ser especializados em produto, arquitetura, UX, front-end, backend, dados, integração, QA, review, segurança e operação conforme [catálogo e política de skills](SKILLS_AND_SPECIALISTS.md). Um perfil não é só um modelo: precisa das skills e ferramentas efetivamente compatíveis e aprovadas. A equipe mínima da primeira integração é builder + revisor independente. Não ativar toda a equipe por padrão.

## Configuração futura (sem valores ativos)

Perfil versionado: `profile_id`, `profile_version`, `role`, referência/digest da instrução de papel, skills obrigatórias/opcionais com versões/digests conforme [catálogo](SKILLS_AND_SPECIALISTS.md), `provider_id`, `harness_id`/adapter, `model_id` exato, `reasoning_effort` quando suportado, capacidades (coding/tools/visão/contexto), região/egress e classificação de dados, credencial por referência privada, modo de ferramentas, máximos de contexto/output/tempo/tentativas, teto de custo por tarefa e conjunto de fallback aprovado. Separar identidade do provedor, modelo e CLI; uma API de chat barata não é automaticamente um executor de código. Compatibilidade deve ser validada sem gasto de sondagem não autorizado.

Hierarquia para preferência: configuração global aprovada → override por projeto aprovado → override por tarefa/papel aprovado. Mais específico vence somente dentro dos limites superiores de acesso, risco e custo. Em cada admissão, congelar snapshot de configuração e modelo pretendido; registrar o efetivo. Mudanças de modelo ou esforço não afetam silenciosamente tarefa ativa. Fallback previsto em ordem e dentro de orçamento; caso contrário tarefa bloqueada com diagnóstico. Não auto-selecionar fornecedor desconhecido nem reduzir revisão a um modelo mais fraco por quota.

Tela futura de configuração: selecionar provedor, modelo por função, esforço, fallback, teto e capacidade; indicar disponibilidade e custo previsto/medido com fonte e data; separar edição de política e autorização efetiva; permitir configuração por produto sem afetar outros projetos. Não desenhar/implementar UI nesta fase.

## Fluxo de revisão e custo

1. Controller monta contexto mínimo suficiente (requisitos, regras, escopo e base), reserva custo autorizado e executa o perfil escolhido.
2. Ferramentas determinísticas conferem diff, lint, typecheck, testes, segurança/escopo. Falha comprovada volta ao executor com diagnóstico; não gastar revisão premium em candidata com CI já reprovada.
3. Revisor independente, nova sessão sem cadeia privada de raciocínio do executor, recebe requisitos, regras, diff do SHA candidato e resultados reais. Saída estruturada: verdict, achados com severidade, caminho/linha, evidência, requisito afetado, correção/justificativa. Resultado incompleto, incerto ou sem evidência não é PASS.
4. Achados críticos ou altos aplicáveis bloqueiam; revisão devolve feedback, executor corrige. Novo SHA exige revalidação e revisão. Revisor não escreve patch, altera critérios ou declara release. Divergências de alto risco exigem humano.
5. Controller aplica gates determinísticos e gate humano existente, observa resultado e registra recibos. Revisão forte não substitui testes nem autorização.

## Revisão de subtarefas e revisão final

A documentação do [Orca — review and fix loops](https://orca.virtuslab.com/stable/authoring/review.html) diferencia revisão durante a execução e revisão de todo o conjunto final. Adotar o princípio, não a implementação: subtarefa pode receber feedback barato e focado; a candidata integrada final exige revisão independente cobrindo todo o diff e interações entre módulos. Se uma única tarefa já constitui o candidato final e foi revisada naquele SHA/escopo, reutilizar seu recibo válido; não chamar o revisor duas vezes por formalidade. Novo SHA ou mudança relevante de contexto invalida a aprovação. Não considerar achado não verificado como resolvido pela palavra do executor. O orçamento deve reservar o review final antes de admitir o trabalho. O revisor precisa ter capacidade e acesso read-only efetivos; restrição apenas por prompt não basta. Nem todos os harnesses aceitam os mesmos modelos, esforço ou limites de ferramenta.

## Economia mensurável

Custo total por entrega aceita = soma das chamadas de planejamento + execução + reparo + revisão + especialistas, com cache e preços versionados quando disponíveis. Avaliar também tempo, retries, defeitos pós-merge e cobertura de requisitos. Uma LLM barata que exige vários reparos pode custar mais; não presumir ganho. Agrupar correções relacionadas e reutilizar contexto aprovado; evitar rever código inalterado e usar modelos para operações determinísticas. Não otimizar por contagem de tokens isolada.

Teto por tarefa/projeto e reserva para revisão obrigatória; falha de orçamento impede somente a admissão dependente. Sem limite artificial de chamadas por dia; há limites reais de custo/tempo/concorrência. Não modificar os tetos atuais da Factory ou dos agentes. Não criar custo novo nem fallback pago não aprovado. Provedores de menor custo ou locais/privados são candidatos condicionais a capacidade, egress e evidências; modelo exato, preços, disponibilidade e orçamento serão definidos pelo proprietário. Nenhuma chave no Git.

## Critérios de aceite

- Selecionar perfis distintos em dois papéis e observar modelo/harness efetivos no recibo, sem alterar config global.
- Verificar revisão independente, read-only, bloqueio em falha e retorno ao executor; novo SHA invalida review.
- Rejeitar modelo incompatível, egress proibido, perfil não aprovado, fallback fora do teto e custo desconhecido.
- Medir custo total por entrega válida sem afrouxar requisitos; comparar em tarefas legítimas autorizadas, não gastar apenas para benchmark.
