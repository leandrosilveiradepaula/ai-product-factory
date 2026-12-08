# Console 2.0 — workspace de produto

O workspace em `/projects/[key]` apresenta tarefas e evidências existentes no Control Plane em duas visualizações equivalentes: Canvas interativo e lista acessível. Filtros, zoom e seleção são locais ao navegador e não escrevem no Control Plane.

## Limites de verdade

- Cada card corresponde a uma tarefa persistida.
- Dependências são descritas como indisponíveis enquanto não houver uma relação durável exposta pelo Control Plane.
- Estados, datas e evidências recentes vêm das leituras autenticadas já usadas na página do projeto.
- O portfólio só mostra Preview como evidência quando `manifest.preview.evidence` contém fonte e SHA; uma política configurada, resposta do provedor ou etapa do ciclo não é apresentada como Preview verificado.
- A próxima ação no portfólio é uma orientação conservadora derivada do controle e da etapa registrados. O detalhe do produto continua sendo a fonte para gates, tarefas e execução observada.
- O workspace não cria runs, muda orçamento, chama modelos, altera permissões ou libera produção.

## Tema e acessibilidade

O seletor persistente de tema usa `localStorage` somente para preferência visual. Canvas, controles e lista têm alvo de toque, foco visível, rótulos e alternativa semântica em lista. Os breakpoints do workspace cobrem desktop e telas estreitas.

## Rollback

Reverter o commit desta mudança remove apenas a apresentação do workspace e a preferência de tema. Nenhuma migration, dado do Control Plane, credencial ou política precisa de rollback.
