# Experiência e design

Status D0. Preservar o contrato de experiência existente [PRODUCT_EXPERIENCE_CONTRACT](../PRODUCT_EXPERIENCE_CONTRACT.md) e o acervo de referências aprovadas. Não propor redesign nem implementar interface agora.

## Especialização UX/UI

UX Designer prepara fluxo, estados, design system e referências aprovadas; Front-end Developer implementa conforme contrato; UX Reviewer independente usa perfil de visão, skills visual-ux-review e accessibility-responsive-qa e evidência real autorizada. Reusar UX-01–06 e a proteção de fixtures do contrato de experiência; não usar uma skill genérica de código como substituto de validação visual. Não impor um design de outro produto. Perfis e skills propostos no [catálogo de especialistas](SKILLS_AND_SPECIALISTS.md). Nenhum perfil ou skill instalado nesta revisão.

## Escopo futuro

Console é camada de apresentação: produtos, prioridades, backlog, estados operacionais projetados, ações autorizadas e configuração de agentes/modelos. Não incorporar engine nem autorização no navegador.

A tela de perfis de agentes deve permitir selecionar provedor/harness/modelo/effort por função e projeto, custo/teto e fallback permitido; exibir modelo efetivo e versão aplicada, incompatibilidade, indisponibilidade e motivo de bloqueio. Alterações de política não podem ser aplicadas por usuário sem autorização. Não mostrar chave/API token, não inferir "rodando" de mera atividade histórica.

UX: um design system consistente, componentes reutilizáveis, hierarquia, estados de carregamento/vazio/erro/bloqueio, teclado, acessibilidade e mobile. Fluxos de lista, Kanban e detalhes devem usar as mesmas regras visuais. Evidência de screenshot real e comparação com referência aprovada quando UI for alterada; CI verde, hash ou avaliação do implementador não é aceite visual.

A fonte de design system concreta permanece a existente até aprovação de evolução. Não inventar valores de tokens, fontes ou referências não inspecionadas. Separar aceitação funcional de experiência. O agente recebe critérios UX conforme risco, não uma nova fase burocrática para cada alteração backend.
