# Product Experience — contrato reutilizável da Factory

Decisão do proprietário de 03/12/2026, issue #1679. O piloto Dark Planner expôs um problema da Factory: implementação funcional, CI verde e Preview acessível não são qualidade de produto. A solução pertence à esteira da Factory, e não a uma correção manual do piloto.

## Fluxo

Intake autorizado → Discovery/Specification → contrato de experiência → plano, tarefas e escopos → implementação → CI e especialistas → Preview exato → QA objetivo responsivo → revisão visual independente → correção e nova verificação quando necessária → Definition of Done → awaiting_release → merge humano observado.

- Para tarefas de interface, a Factory compila critérios UX-01–06: objetivo/fluxos/telas, design system, referências reais, estados e ações, acessibilidade/responsividade, prova independente.
- O contrato determinístico não cria tarefas, capacidades, escopos de escrita nem permissões. O plano de equipe vinculado ao Change Set contém a versão e digest do contrato; o manifesto mutável do projeto não substitui essa origem.
- O executor recebe a política no context packet. Reutiliza componentes existentes, respeita o escopo original e não inventa recursos nem métricas.
- O DoD inclui experiência em browser e revisão visual como evidências distintas. Trabalhos backend e planos históricos sem este contrato não recebem retroativamente um gate de UI.
- O runner confiável da Factory captura a página real nos viewports 1440×900 e 390×844 no Preview já verificado. Observa landmarks, hierarquia de títulos, nomes de controles, overflow, dimensões dos controles e alcance básico de foco. Não grava bytes da imagem, textos de cliente, cookies ou tokens. Os hashes identificam as capturas; não são uma nota visual.
- Resultado objetivo inválido ou ausente bloqueia o candidato de UI. Resultado objetivo positivo permanece `experience_visual_review_pending` neste candidato: ainda não existe avaliador independente de imagens integrado. Não declarar experiência visual aprovada por CI, hash ou autorrevisão. Não adicionar uma aprovação humana de rotina apenas para contornar a lacuna.

## Próximos requisitos do mesmo bloco de evolução (não implementados neste candidato)

1. Contrato de referências: ler anexos autorizados do intake atual, verificar MIME, tamanho, SHA-256, projeto e requisição; nunca buscar URL arbitrária ou incluir credencial no prompt. Imagem indisponível é evidência ausente, não referência interpretada.
2. Especificação visual real: inventário de superfícies e estados ligado a requisitos, rotas, tarefas e tokens/componentes; manter as referências e decisões versionadas. Avaliar qualidade e fidelidade de forma específica ao produto, sem copiar uma identidade de CRM universal.
3. Captura de todas as superfícies afetadas, incluindo fluxos autenticados e estados de erro/vazio/carregamento; usar sessão de menor privilégio e ambiente de QA sem dados reais sensíveis. Preservar artefatos privados, hashes, origem, rota, viewport, run e SHA, com retenção definida. A primeira página do Preview, sozinha, não representa o produto.
4. Avaliador multimodal independente, integrado ao ledger de uso/custo real e ao roteamento existente, com provedor/modelo explicitamente apto a imagens e autorização de acesso/custo. Comparar screenshots reais com a especificação e referências; rubricar hierarquia, consistência, legibilidade, densidade, tarefas, estados e acessibilidade. Não aprovar se faltarem imagens, a identidade divergir ou existir finding impeditivo.
5. Reprovar de forma acionável; gerar correções limitadas aos escopos autorizados do mesmo Change Set, testar novo candidato, recapturar e reavaliar. Um novo SHA invalida a prova antiga. A IA não revisa como se fosse o próprio builder, não troca autonomamente requisitos e não contorna limite de custo.
6. Prova real independente em uma evolução de UI autorizada executada pela Factory. A correção manual do Dark Planner é referência de falha histórica, não evidência de autoria nem de autonomia.

## Rollout

Branch candidata, sem merge, migrations, novos serviços pagos ou alterações nos pilotos. Testes locais/sintéticos validam o contrato, não a qualidade de um produto real. Não ativar em produção enquanto o ciclo de revisão semântica e reparo não estiver integrado e verificado; a versão atual bloqueia deliberadamente candidatos novos de UI antes do release sem tal prova. O gate de merge humano de produção continua intacto.
