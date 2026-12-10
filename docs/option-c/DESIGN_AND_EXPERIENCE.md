# Experiência e design

Status D0. Preservar o contrato de experiência existente [PRODUCT_EXPERIENCE_CONTRACT](../PRODUCT_EXPERIENCE_CONTRACT.md) e o acervo de referências aprovadas. Não propor redesign nem implementar interface agora.

## Especialização UX/UI

UX Designer prepara fluxo, estados, design system e referências aprovadas; Front-end Developer implementa conforme contrato; UX Reviewer independente usa perfil de visão, skills visual-ux-review e accessibility-responsive-qa e evidência real autorizada. Reusar UX-01–06 e a proteção de fixtures do contrato de experiência; não usar uma skill genérica de código como substituto de validação visual. Não impor um design de outro produto. Perfis e skills propostos no [catálogo de especialistas](SKILLS_AND_SPECIALISTS.md). Nenhum perfil ou skill instalado nesta revisão.

## Visão operacional mínima — decisão do proprietário de 08/12/2026

O proprietário determinou aproveitar a simplicidade da interface dos agentes residentes: **projeto → agentes especialistas (subagentes) → PRs**. A estrutura é de acompanhamento, não uma nova hierarquia de executores ou um novo orquestrador. A referência é o painel existente conforme descrito pelo proprietário; seu código e aparência não foram inspecionados nesta revisão. Reusar seu padrão quando disponível, não redesenhar por iniciativa própria.

A primeira visão operacional terá somente:
- Projeto/agente principal: nome e estado agregado, Rodando ou Parado. Se qualquer subagente estiver comprovadamente rodando, o projeto está Rodando. Se o controlador estiver ativo e apenas aguardando trabalho, o projeto continua Rodando; o estado de espera é visível nos subagentes. Parado exige evidência de controlador parado e nenhum subagente em execução.
- Abaixo de cada projeto: agentes especializados efetivamente configurados para ele (por exemplo, UX/UI, front-end, backend, código/revisão, segurança, QA), com nome/papel, estado Rodando, Aguardando ou Parado e PR(s) vinculada(s). Não criar uma linha de agente fictício para cada perfil do catálogo.
- PR: número e link direto para o GitHub, com situação simples quando verificável (aberta, integrada, fechada). Sem PR, mostrar “—”. Revisor pode estar associado à PR de um builder sem ser seu autor; a mesma PR pode estar vinculada a mais de um agente, sem duplicá-la na mesma linha ou atribuir autoria falsa. Não atribuir PR pela semelhança do título.
- Exceção necessária de integridade: se não houver estado operacional recente/verificável, mostrar Sem dados (com última observação quando conhecida), nunca inferir Rodando/Parado por commit recente, PR aberta, serviço ativo de outro projeto ou ausência de eventos. Bloqueio conhecido aparece como Aguardando, com motivo breve somente quando necessário; não apresentar falso progresso.

### Semântica dos estados de subagentes

| Estado | Significado |
|---|---|
| Rodando | Há atividade de execução/revisão/QA realmente iniciada e vigente, não apenas processo de serviço ativo ou PR aberta. |
| Aguardando | Habilitado, sem atividade executando neste momento: aguardando entrega de outro agente, CI, revisão, gate humano, recurso ou nova tarefa elegível. Mostrar motivo curto quando conhecido e útil, por exemplo “Aguardando Backend”. Não consumir tokens em polling. |
| Parado | Desabilitado/parado ou pausado com quiescência confirmada; não significa simplesmente sem trabalho neste instante. |
| Sem dados | Não há observação confiável/recente suficiente para classificar. |

Se um subagente tem tarefa aguardando e está realizando outra tarefa autorizada, o estado agregado dele é Rodando; não criar contadores ou linhas de tarefas para resolver esse detalhe. Qualquer atividade comprovada de subagente ou controlador ativo determina projeto Rodando. Projeto só fica Parado após confirmação de parada/quiescência de todos; ausência de evidência não é Parado. O motivo curto de aguardo é parte do estado, não coluna ou painel novo. O controlador libera dependências de forma determinística conforme [contrato](INTEGRATION_CONTRACT.md), nunca pela interface ou por outro agente unilateralmente.

Exemplo conceitual, com dados ilustrativos:
```text
Projeto A                               Rodando
  UX/UI                                 Aguardando      —
  Front-end                             Aguardando Backend —
  Backend                               Rodando         #102 → GitHub
  Revisão de código                     Aguardando CI   #102 → GitHub
  Segurança                             Parado          —
Projeto B                               Parado
  Desenvolvimento                       Parado          —
```

Sem cards de métricas, gráficos, kanban, certificação, logs detalhados, indicadores de tokens, contagens, arquitetura visual ou detalhes de CI nesta visão inicial. GitHub é o destino dos detalhes de cada PR. Configurações de perfis/modelos, requisitos, planejamento, memória e evidências continuam disponíveis em suas áreas próprias quando necessárias; não misturar com a tela de acompanhamento.

Estado e vínculos vêm de recibos/health autorizados do motor e confirmação do GitHub; projeção read-only, com identidade projeto/perfil/tarefa/PR, sem nova fonte de verdade. A interface não cria claim, muda autoridade ou decide release. Não prometer dados em tempo real sem mecanismo verificado. Exibir estados com texto e acessibilidade, sem depender exclusivamente de cor; manter legível em celular. A escolha de layout/componentes deve ser feita a partir do painel real quando acessível, preservando o princípio de simplicidade.

Não é requisito para o primeiro handoff D3/D4, nem autorização de implementação em D0. Primeira evolução visual em D6, depois da evidência operacional, limitada a esta visão (FR-14/AC-21); a aprovação visual segue FR-11 e o contrato de experiência, proporcional à mudança. Nenhum redesign global.

## Escopo futuro

Console é camada de apresentação. A visão operacional mínima acima é a tela principal de acompanhamento; gestão de produtos, prioridades/backlog e configuração de agentes/modelos são responsabilidades separadas. Não incorporar engine nem autorização no navegador.

A tela de perfis de agentes deve permitir selecionar provedor/harness/modelo/effort por função e projeto, custo/teto e fallback permitido; exibir modelo efetivo e versão aplicada, incompatibilidade, indisponibilidade e motivo de bloqueio. Alterações de política não podem ser aplicadas por usuário sem autorização. Não mostrar chave/API token, não inferir "rodando" de mera atividade histórica.

UX: um design system consistente, componentes reutilizáveis, hierarquia, estados de carregamento/vazio/erro/bloqueio, teclado, acessibilidade e mobile. Fluxos de lista, Kanban e detalhes devem usar as mesmas regras visuais. Evidência de screenshot real e comparação com referência aprovada quando UI for alterada; CI verde, hash ou avaliação do implementador não é aceite visual.

A fonte de design system concreta permanece a existente até aprovação de evolução. Não inventar valores de tokens, fontes ou referências não inspecionadas. Separar aceitação funcional de experiência. O agente recebe critérios UX conforme risco, não uma nova fase burocrática para cada alteração backend.
