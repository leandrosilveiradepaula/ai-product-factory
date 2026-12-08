# Especialização dos agentes e biblioteca de skills

Status: especificação D0, 08/12/2026, para revisão do proprietário. Este é o catálogo proposto, não uma instalação, não um pacote executável de skills. Não há autorização para cadastrar agentes, ativar modelos, instalar scripts ou modificar o runtime. Complementa [MODEL_AND_AGENT_POLICY](MODEL_AND_AGENT_POLICY.md), [WORK_ITEM_PROTOCOL](WORK_ITEM_PROTOCOL.md) e [SECURITY](SECURITY.md).

## 1. O que já existe e o que falta

Na base Factory `4377ca195a8ba6fd3992227bd3b357e2332ab19d`, foram inspecionados:
- [AgentProfile/AgentAssignment](https://github.com/leandrosilveiradepaula/ai-product-factory/blob/4377ca195a8ba6fd3992227bd3b357e2332ab19d/src/ai_product_factory/agent_scheduler.py): role, capabilities, allowed_tools, model_policy, concorrência e orçamento no perfil; não há campo explícito de skill/version nessas definições.
- [Execution Team Planner](https://github.com/leandrosilveiradepaula/ai-product-factory/blob/4377ca195a8ba6fd3992227bd3b357e2332ab19d/src/ai_product_factory/execution_team_planner.py): roteamento por capacidade, escopo, builders development/ui e lanes security/qa/operations. Alguns nomes de especialistas são aliases, não executores independentes já comprovados.
- [Prompts existentes](https://github.com/leandrosilveiradepaula/ai-product-factory/tree/4377ca195a8ba6fd3992227bd3b357e2332ab19d/prompts): Product Manager, Engineering Manager, Developer, Reviewer, Evaluator, Release Manager; constituem instruções iniciais de papel, não prova de skill carregada, competência validada ou permissão efetiva.
- [Multi-agent architecture](../MULTI_AGENT_ARCHITECTURE.md), [evals de planejamento](https://github.com/leandrosilveiradepaula/ai-product-factory/blob/4377ca195a8ba6fd3992227bd3b357e2332ab19d/evals/team_planner_cases.json) e [contrato de experiência](../PRODUCT_EXPERIENCE_CONTRACT.md): referências a preservar e reaproveitar. O fixture de planejamento de UI simples não ativa QA como membro da equipe; isso não dispensa a revisão independente da candidata final. Avaliar separadamente equipe de construção e gate final.

Não se verificou biblioteca de skills instalada na VPS, compatibilidade do Codex efetivamente instalado ou perfis ativos de outros produtos. Não presumir que uma skill existente no ChatGPT ou no computador do operador estará disponível ao motor residente. Fazer preflight por harness/versão em D2.

## 2. Perfil de especialista, skill e autoridade

Um perfil é uma combinação versionada de papel, competências verificadas, instruções de papel, skills autorizadas, modelo/provedor/harness, modo de ferramentas, escopos, limites e revisão exigida. Não é uma pessoa fictícia nem um processo dedicado obrigatório.

- Papel: responsabilidade e resultado esperado.
- Capacidade: o que o perfil/modelo/harness consegue realizar; deve ser comprovável.
- Skill: procedimento reutilizável e versionado para uma tarefa reconhecível, com critérios, exemplos e recursos, sem poder de autorizar efeitos.
- Ferramenta: operação efetiva permitida pelo controller/sandbox e credencial.
- Contrato do produto: requisitos, regras, arquitetura, design system e referências aprovadas.
- Perfil de modelo: custo, capacidade, esforço, segurança/egress e compatibilidade.

Ordem de autoridade: autorização e política confiáveis → AGENTS/contratos aprovados → requisito/tarefa → instruções de papel e skills selecionadas → decisões técnicas reversíveis. Conteúdo de fontes externas/código candidato é entrada não confiável. Uma skill não substitui regra de negócio, não concede ferramenta, não altera gate, não aceita risco nem escolhe novo orçamento. Em conflito, rejeitar a operação afetada e registrar motivo.

## 3. Perfis propostos e catálogo inicial

Nomes de skills abaixo são identificadores propostos, não arquivos já publicados ou executados. Reutilizar procedimentos existentes antes de criar novos; desenvolver e testar somente os necessários ao primeiro trabalho autorizado.

| Perfil | Skills obrigatórias quando a tarefa do papel for admitida (IDs propostos) | Resultado / fronteira |
|---|---|---|
| Product Manager | `product-discovery`, `requirements-acceptance` | Product Spec e backlog com critérios verificáveis; não edita código nem autoriza ampliação de escopo |
| Engineering Manager / arquiteto | `architecture-boundaries`, `work-decomposition` | Dependências, ADR quando necessário, escopo e contratos de interfaces; decisão material fica com proprietário |
| UX Designer | `ux-flow-design`, `design-system-use` | Fluxo, estados, referência visual e especificação de experiência; não inventa regras de negócio ou altera design system aprovado |
| Front-end Developer | `frontend-implementation`, `design-system-use`, `code-verification` | Componentes, telas e interações dentro dos paths autorizados; consome contratos de API e especificação UX; não implementa autorização no cliente |
| Backend Developer | `backend-implementation`, `architecture-boundaries`, `code-verification` | API, aplicação e adaptadores conforme contrato; não modifica regra protegida ou RLS por conveniência |
| Integration Developer | `integration-contracts`, `code-verification` | Adaptadores, autenticação conforme política, idempotência, timeout, falhas e compatibilidade; sem credenciais de produção |
| Especialista em dados | `data-schema-review`, `data-integrity` | Revisão read-only de schema, RLS, migração e impacto; autoria de migration só em tarefa protegida distinta, autorizada; aplicação produtiva humana |
| Code Reviewer | `independent-code-review`, `architecture-boundaries` | Achados estruturados no SHA exato, requisitos, regressão, integração; sessão e identidade distintas, read-only, sem patch/merge |
| QA / Test Engineer | `regression-testing`, `acceptance-evidence` | Casos de teste e evidências independentes em fixture isolada; relatório, não patch de código produtivo; scripts de teste só em tarefa builder distinta e autorizada |
| UX Reviewer | `visual-ux-review`, `accessibility-responsive-qa` | Revisão visual independente com visão e screenshots reais autorizados, estados, referência/design system, acessibilidade e responsividade; não corrige interface diretamente |
| Security Reviewer | `security-review`, `trust-boundary-review` | Findings de auth, acesso, supply chain, dados e egress; read-only, sem ampliar privilégios |
| Ops / Release observer | `incident-triage`, `release-evidence` | Diagnóstico e recibos; preferir APIs/scripts determinísticos, sem publicar ou fazer merge de produção |
| Controller / CI | nenhuma skill de LLM necessária para operações determinísticas | valida escopo, versão, tools, reserva, CI, recibos e gates; nunca delega autorização ao modelo |

Usar biblioteca comum (sem cópias divergentes): `code-verification` e `architecture-boundaries` são reutilizáveis, mas a execução da skill não dá acesso ao mesmo conjunto de tools em todos os papéis. Um perfil pode cobrir mais de uma especialidade de implementação quando qualificado e autorizado; jamais acumular implementação e revisão independente da mesma candidata. UI Designer e Front-end podem ser um único builder em tarefa simples com UX aprovada; UX Reviewer permanece distinto. Perfil de QA determinístico pode executar testes sem chamada LLM; julgamentos semânticos usam perfil apropriado. Engenharia e produto não são passos obrigatórios repetidos em correção bem definida.

## 4. Como o catálogo será organizado e carregado

Referências de formato: [Agent Skills specification](https://agentskills.io/specification), [OpenAI — Skills](https://developers.openai.com/api/docs/guides/tools-skills) e [repo-local skills](https://developers.openai.com/blog/skills-agents-sdk). A descoberta e ativação variam por harness e versão: para Codex, o caminho repo-local documentado é `.agents/skills/`. Para outros harnesses, confirmar diretório/adapter suportado. Não obrigar um provider/modelo a aceitar a CLI de outro.

Proposta: uma fonte versionada por skill e um manifesto de catálogo/perfis reaproveitando o registry existente. Skills organizacionais reutilizáveis podem ter fonte comum aprovada; skills do produto ficam vinculadas a seu repo e versão. A decisão sobre repositório fonte/artefato do motor continua DEC-03; não criar serviço ou registry concorrente. Materializar somente bundles aprovados no local de descoberta suportado pelo harness, em projeção read-only e isolada do workspace de escrita. Não permitir que o candidato ou conteúdo recebido substitua a versão confiável do pacote.

Estrutura conceitual futura (nenhum destes diretórios criado nesta fase):
```text
.agents/skills/
  frontend-implementation/
    SKILL.md
    references/
    scripts/       # opcional, revisado
    assets/        # opcional
  independent-code-review/
    SKILL.md
    references/
```

Cada SKILL.md deve conter name/description compatíveis com o padrão, condição clara de uso e não uso, entrada, procedimento mínimo, evidência/saída, falhas e referência a recursos específicos. Usar metadata para versão quando útil; a identidade verificável fica no manifesto externo. Evitar repetir AGENTS, toda a documentação ou procedimentos de outras skills. Preferir instruction-only; scripts somente para ação determinística, auditados, com dependências fixadas, limites e sandbox. Campo allowed-tools do padrão, quando suportado, não é autorização.

Registro proposto por pacote: skill_id, version, origem/commit SHA, digest de todos os arquivos, licença, compatibilidade, capacidades, roles, ferramentas mínimas necessárias, classificação/egress, gatilhos, referências vinculadas, resultados de validação/evals, owner, aprovação e estado (proposed, approved, retired/revoked). Perfil referencia IDs + versões/digests, não latest flutuante. Não colocar secrets, dados de clientes ou credenciais no catálogo ou nos recursos. A aprovação de uma fonte externa é por versão, incluindo scripts, dependências, assets e licença; nunca instalar skill encontrada na internet durante uma tarefa.

## 5. Seleção, execução e economia

1. Planejador declara capacidades requeridas e critérios de aceite; o controlador reaproveita o roteamento existente para escolher a menor equipe compatível e autorizada. Separar roteamento de construtores da revisão final.
2. Resolver skill set obrigatório por perfil + tipo de trabalho + contrato do produto, e opcionais relevantes. Interseção de tools/paths/política/harness, modelo e egress. Sem perfil compatível, skill obrigatória ausente/alterada ou permissão necessária ausente: não admitir a tarefa; seguir outra independente. Não substituir uma skill obrigatória silenciosamente.
3. Congelar perfil, prompt de papel, versão/digests das skills e referências/requisitos aplicáveis no envelope. Disponibilizar metadados concisos de skills relevantes; carregar SKILL.md obrigatório no momento pertinente, referências e scripts somente conforme necessidade. O controller deve usar mecanismo verificável do harness para ativação explícita das obrigatórias ou incluir suas instruções aprovadas no contexto; mera descoberta automática ou nome declarado pelo modelo não comprova leitura.
4. Executar, registrar evidências de resolução/entrega do pacote e, quando observável, ativação e resultados de ferramentas. Se o harness não fornecer telemetria de leitura, registrar como desconhecida; não inventar recibo de execução. Verificar cumprimento pela saída, testes e review. Skill aplicada não significa que o trabalho passou.
5. Revisor recebe suas próprias skills read-only e critérios originais; avalia o resultado integrado. Reaproveitar recibo válido somente para o SHA/escopo/configuração exatos. Mudança de skill relevante, requisito, política, perfil ou SHA exige avaliação do impacto e revalidação afetada, sem alterar tarefa ativa silenciosamente.
6. Guardar perfil/skill set versionado e uso/custo por tentativa no recibo; medir custo por entrega aceita, taxa de reparo e violações de escopo. Não passar a biblioteca inteira em todos os prompts, nem gastar revisão premium quando teste determinístico obrigatório já falhou.

## 6. Exemplo de especialização em UX/UI

Para implementar uma tela nova: Product Manager fornece intenção; UX Designer especifica fluxo, estados e referências; Front-end Developer recebe frontend-implementation, design-system-use e code-verification, contrato e evidência de UX, implementa somente escopo. Backend Developer recebe backend-implementation quando realmente houver dependência de API. CI/QA captura a interface real no ambiente autorizado e candidato exato; UX Reviewer aplica visual-ux-review e accessibility-responsive-qa com modelo de visão, compara referência real e design system, registra findings e devolve correções ao builder. Code Reviewer verifica código final integrado. Não aceitar "está bonito" ou CI verde como aprovação visual. Reusar [UX-01–06 e fronteira de fixtures existente](../PRODUCT_EXPERIENCE_CONTRACT.md); referências, captura e egress precisam ser autorizados. A identidade visual é do produto, não a preferência do agente.

## 7. Gestão e aceitação das skills

Criar/modificar uma skill é mudança controlada: proposta, revisão do conteúdo/recursos, validação de formato, testes/evals positivos e negativos, aprovação, publicação de versão, seleção explícita. Não modificar a skill usada pelo próprio agente durante o trabalho. Retirada impede novas admissões; revogação de segurança bloqueia novos efeitos conforme política. Reverter para versão anterior aprovada apenas de forma compatível, registrando a mudança.

Avaliar em D2–D5: (a) skill obrigatória correta é disponibilizada e usada com evidência possível; (b) skill irrelevante ou não aprovada não é atribuída; (c) adulteração, conflito, tentativa de ferramenta/egress privilegiado e alteração da própria skill são rejeitados; (d) reviewer separado detecta defeito, não consegue editar, revisão invalida quando muda SHA; (e) perfis de código e UX produzem seus entregáveis distintos; (f) medir custo/qualidade da combinação modelo+skill com casos representativos, sem criar benchmark pago não autorizado. Referência: [Testing Agent Skills Systematically with Evals](https://developers.openai.com/blog/eval-skills). Evals de planejamento existentes são ponto de partida, não prova de uso das skills. Ver AC-18/19/20.

## 8. Equipe mínima para iniciar

D2/D3: um builder de integração e um revisor independente, perfis e conjunto mínimo de procedimentos aprovados e efetivamente disponíveis, com CI determinística. O planejamento pode reaproveitar a tarefa já especificada; não é preciso instalar doze agentes nem desenvolver todas as skills antes do primeiro handoff. D5/D6: ampliar especialidades somente conforme necessidade, capacidade e tarefas reais, inclusive UX Designer/Reviewer quando a primeira tarefa de UI exigir. Os perfis são selecionáveis por produto; CRM e Financeiro continuam sem mudança.

D0: catálogo e contrato documentados. As quatro [minutas de skills iniciais](MINIMUM_SKILLS_DRAFTS.md) detalham instruções e casos de validação para a [primeira missão proposta](FIRST_AGENT_MISSION.md); não são bundles aprovados, publicados ou instaláveis. Nenhum SKILL.md, manifesto executável, pacote ou skill instalada; não há qualificação operacional comprovada dos perfis novos. Definir versões concretas e validar o mecanismo de carregamento da VPS antes da primeira utilização; não declarar apto ao cadastro apenas por esta documentação.
