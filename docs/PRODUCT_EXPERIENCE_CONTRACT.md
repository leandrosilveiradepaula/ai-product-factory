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

## Implementação candidata — revisão independente

- `experience_visual_review.py`: contrato tipado de identidade (projeto, pedido, run, Change Set, SHA, geração, deployment e digest), inventário de superfícies/estados, referências verificadas, cobertura exata de dois viewports, rubrica de sete dimensões. Cada dimensão deve obter pelo menos 4/5; findings major ou blocking impedem aprovação. A resposta não pode inventar cobertura, ampliar escopo nem autorizar release.
- `visual_image_input.py`, `openai_provider.py` e `metered_provider.py`: PNG/JPEG/WebP verificados; entrada multimodal real no endpoint oficial Responses, desabilitada por padrão, modelo explicitamente selecionado, reserva anterior ao transporte e medição posterior. Sem URL de imagem arbitrária ou bytes em logs/receipts. Limite inicial de oito imagens por avaliação (capturas + referências), 4 MB por imagem e 16 MB no total; exceder bloqueia, nunca omite referências. Cobertura maior exige particionamento verificável.
- `visual_reference_store.py`: leitor privado limitado ao pedido V2, projeto, operador, SHA e geração; verifica digest do texto, inventário imutável, metadados, caminho, tamanho e hash dos bytes; bloqueia redirecionamentos. Requer autorização de egress e checkpoint antes de acessar dados.
- `supabase/proposals/experience_visual_reference_inventory.sql`: proposta SQL (não migration aplicada) para congelar referências no intake V2, sem backfill; teste PostgreSQL isolado verifica identidade e imutabilidade.
- `collectReviewSurfaces`: captura múltiplas rotas e estados no domínio do Preview, com asserção de fixture confiável antes e durante a captura, desktop e mobile. Ainda depende de provisionamento real de sessão/fixture e do sink privado. Testes simulados não demonstram autenticação ou captura real de um piloto.
- `build_visual_repair_proposal`: gera proposta limitada aos escopos autorizados, com nova revisão obrigatória em outro candidato e limite de três tentativas fornecido pelo chamador. Não materializa tarefas nem persiste o contador. Não confundir proposta com reparo automático executado.

## Pendências de integração antes de ativar o gate

1. Congelar a especificação de superfícies/estados e design no planejamento do Change Set, inclusive regras de acesso e retenção; incorporar a proposta de inventário em uma migration versionada após revisão e QA. Os anexos históricos não são convertidos em referências verificadas.
2. Provisionar sessão/fixture de QA com dados não sensíveis e menor privilégio, independente do candidato; ligar as capturas reais ao avaliador e ao sink privado com retenção definida. A primeira página do Preview não representa o produto.
3. Ligar o avaliador a uma fila durável com claim, fencing, deduplicação, orçamento e autorização de acesso/egress, sem ampliar acesso de agentes. Persistir recibo exato e vincular ao DoD.
4. Implementar materialização atômica de correção visual no mesmo Change Set, contador persistido que não reinicie a cada SHA, nova CI/Preview/captura/revisão e bloqueio quando esgotado. Não reutilizar uma aprovação antiga ou uma lane de segurança/QA como prova semântica.
5. Prova real independente em uma evolução de UI autorizada executada pela Factory. A correção manual do Dark Planner é referência de falha histórica, não evidência de autoria nem autonomia.

## Rollout

Branch candidata em draft, sem merge, migration aplicada, serviços pagos novos ou alterações nos pilotos. O runtime ainda retorna `experience_visual_review_pending` após a prova objetiva; os novos módulos não estão ligados à execução autônoma. Testes de contrato, transportes simulados e PostgreSQL descartável não provam uma revisão real de produto. Não ativar em produção antes da integração e verificação do ciclo completo. O gate humano de merge de produção continua intacto.
