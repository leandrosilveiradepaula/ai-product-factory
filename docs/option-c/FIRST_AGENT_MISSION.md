# Primeira missão proposta — integração mínima do lado Factory

ID proposto: OPTC-D3-01. Status: minuta de trabalho, não autorizada para execução, não materializada em issue operacional. Primeiro trabalho de desenvolvimento do agente dedicado, depois de R0–R3/D1–D2. Não usar o agente CRM ou Financeiro para escrever na Factory. Após D1/D2 e autorização de Start, a missão é entregue diretamente ao motor dedicado por seu mecanismo de admissão existente; não depende do adaptador que a própria missão vai construir. Se tal admissão ou revisão mínima não estiver disponível, resolver apenas essa precondição sob autorização separada antes de Start.

## Objetivo funcional

A Factory deve conseguir preparar uma tarefa legítima autorizada em formato verificável para o motor independente, receber e reconciliar um resultado vinculado à mesma identidade e evidência GitHub. O primeiro candidato deve implementar o menor adaptador de handoff/recibo do lado Factory, inativo por padrão e testável sem credenciais ou serviço real. Preparar essa entrega é trabalho funcional real; teste isolado não comprova a operação integrada.

Requisitos: FR-01/02/08/10/13, NFR-01/02/04/05/06/07; BR-01/02/03/05/06/07/08/09/10/13/14/15/16/17. Ver [matriz](REQUIREMENTS_AND_ACCEPTANCE.md), [contrato](INTEGRATION_CONTRACT.md) e [ADR](adr/001-independent-factory-agent-runtime.md).

## Comportamento atual e hipótese de reutilização

Factory já tem módulos `manual_codex_handoff.py`, `issue_materializer.py`, `autonomous_github.py`, `journey_delivery_binding.py`, `control_plane.py` e adapters identificados no inventário. Inspecionar os entrypoints e contratos realmente utilizados na base efetiva; nomes de arquivos não provam que possam ser reutilizados sem adaptação. Motor existente é independente; seu protocolo de admissão e recibo deve ser confirmado em D2. Preferência proposta: handoff existente ou issue GitHub autenticada, se cumprir identidade, idempotência, privacidade, revogação e evidência. Não presumir que issue é autorização suficiente. Não construir transporte novo sem demonstrar lacuna.

## Escopo

- Repositório alvo: `leandrosilveiradepaula/ai-product-factory`. Base para análise: `4377ca195a8ba6fd3992227bd3b357e2332ab19d`; SHA de execução e alvo concretos serão congelados pelo controller após D1/D2. Não reutilizar automaticamente esta base histórica.
- A mudança proposta é código do adaptador, tipos/contrato e testes isolados necessários, nos paths concretos que forem inventariados e autorizados antes da admissão. Não dar permissão ampla a src/, apps/, scripts/ ou tests/ por conveniência.
- Usar domínio/policies existentes sem alterar suas invariantes. Interface de aplicação recebe intenção autorizada, valida e produz envelope versionado; adaptador traduz contrato; recibo de execução é validado e mapeado para projeção de estado. A integração não se torna novo scheduler nem store de autoridade.
- Não modificar motor compartilhado, installer, sistema de filas dos outros agentes, guardião/CI, credenciais, modelo/custo, migrations, auth/RLS, produção, Console, contratos de release, testes de caracterização protegidos ou AGENTS/skills durante esta tarefa. Se uma alteração protegida for imprescindível, registrar impedimento e propor tarefa separada; não editar.
- Sem deploy, chamada paga de sondagem, Start do produto ou ativação real do novo adaptador, emissão de credencial, publicação de tarefa não autorizada ou criação de projeto descartável. Isso não proíbe o Start previamente autorizado da instância dedicada necessária para executar a própria missão; cadastro, Start e despacho operacional são atos distintos.

## Critérios da candidata de código (D3)

- Dado pedido legítimo e autorização/policy fixadas, preparar envelope com identidade/requisitos/escopo/dependências/perfis/skills/limites verificáveis; não conceder autorização pelo payload.
- Reenvio idêntico não cria nova execução; alteração do conteúdo para a mesma chave, autorização expirada/revogada, repo/escopo incompatível ou identidade ausente são rejeitados.
- Recibo válido para tarefa/attempt/candidato atual reconcilia uma vez; recibo alheio, obsoleto, não verificável ou contraditório não altera estado nem declara conclusão. CI e revisão/merge observados são provas distintas.
- Adaptador desabilitado por padrão não produz efeito externo. Testes de contrato e negativos usam fixtures isoladas, sem credencial real.
- Nenhuma segunda fila, executor ou estado operacional duplicado; revisão demonstra reaproveitamento ou justifica a lacuna.
- PR com diff autorizado, testes aplicáveis, revisão independente no SHA candidato e evidências. Merge de produção humano. Não declarar prova D4 pela existência do código ou CI.

## Perfis mínimos

- Integration Developer: `integration-contracts`, `code-verification` e `architecture-boundaries` quando regras de camada incidirem.
- Code Reviewer: `independent-code-review`, `architecture-boundaries`; read-only, sessão e identidade separadas.
- Controller/CI determinísticos. Skills, versão/digest, modelo/harness, egress, orçamento e paths devem ser aprovados e efetivamente compatíveis. [Minutas iniciais](MINIMUM_SKILLS_DRAFTS.md). Não iniciar se review obrigatório não puder ser realizado.

## D4: prova operacional separada

Selecionar intenção real autorizada na Factory e alvo legítimo com um único executor (não CRM/Financeiro em concorrência). Comprovar envio, execução, PR e gates, integração conforme política e retorno de recibo. Demonstrar replay sem duplicata e continuidade controlada se Factory indisponível, sem afetar projetos ativos. A tarefa OPTC-D3-01 prepara o adaptador; ela não é automaticamente a prova de despacho através do adaptador que ainda não existe. A escolha do alvo D4 permanece DEC-04. Reutilizar AC-01/02/03/04/05/06/08/13/18/19/20 aplicáveis. Registrar o que não foi executado.

## Definition of Ready pendente

D1 e D2 concluídas com evidência; contrato governança na main; autorização específica, base/paths, transporte confirmado, perfil/skills, acesso, custo e gate aprovados. Até isso, esta ficha não é fila executável nem issue de trabalho.
