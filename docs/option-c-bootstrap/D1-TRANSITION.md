# D1 — correção real de segurança e caminho de transição proposto

> **Histórico (preparação de 09/12).** A PR #1723 implementou depois a ligação no workflow e o roteador; ver [D1-AUTHORITY](D1-AUTHORITY.md) para o estado vigente.

Preparação isolada, sem PR, merge, mudança de ruleset, alteração de workflow ou aprovação de Start. Base de referência: 4377ca195a8ba6fd3992227bd3b357e2332ab19d.

## Defeito confirmado
O inventário legado usa git diff --name-only com detecção de rename implícita. Em Git local, renomear arquivo de .github/workflows para outro diretório retorna somente destino; o teste de prefixos sensíveis pode deixar de identificar a origem. O candidato fixa --no-renames, --no-ext-diff e --no-textconv, mantendo os demais predicados B1–B4. Três regressões novas com Git real foram preparadas. A reprodução CLI local confirmou a diferença; execução integral dos três testes no código do repositório ainda pendente. Não declarar CI ou certificação PASS.

## Rota proposta ao proprietário
Existe uma correção B2 de segurança concreta e independente, não um incidente inventado. O guardião legado já permite avanço real B2 com código e regressões; a integração da nova governança ainda requer a decisão DEC-02 expressa, revisão independente, fonte de autoridade fora da PR e revisão humana do SHA completo. Não usar a correção como pretexto para introduzir mudanças sem mandato. Preparar um único candidato de transição coeso após essas condições, aplicar metadados que descrevam fatos e critérios efetivamente cobertos, exigir os checks existentes sem bypass, e confirmar a política efetiva pós-merge. Não mudar AGENTS ou workflow nesta entrega de preparação.

## Autoridade e CI
scripts/option_c_focus_candidate.py permanece candidato sem caller. O guardião antigo é carregado da base, mas o YAML do workflow de pull_request pode ser alterado no candidato; human-review no corpo é uma declaração, não uma autorização. Antes da transição, confirmar origem confiável do workflow e a autoridade corrente por canal administrativo separado e independente. Exigir revisão externa da configuração de checks e do candidato, incluindo possibilidade de check homônimo. Se não houver prova aceitável e decisão do proprietário, não publicar PR. A correção de rename não resolve sozinha D1, a exclusividade operacional ou a prontidão do produto.
