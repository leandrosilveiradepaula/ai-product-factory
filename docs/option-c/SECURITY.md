# Segurança — fronteiras e proteção do domínio

Status D0. Implementação futura deve observar BR-01/02/05/06/08/09/10/13 e [release existente](../RELEASE_AUTONOMY.md).

## Separação de identidade e ferramentas

- Proprietário/operador aprova políticas, escopos, credenciais, modelos, egress, custos e release conforme risco. Factory envia autorização de tarefa versionada. Agente não amplia essas permissões.
- Controller confiável valida envelope/escopo e publica branch candidata com credencial restrita ao repo; worker de código recebe snapshot e workspace isolado, não token administrativo, produção ou chave de outro projeto. Revisor recebe snapshot/diff/evidências read-only, sem shell de escrita ou merge.
- Usar sandbox real, limites de filesystem, usuário/processo separado e rede permitida por política. Prompt de read-only não equivale a isolamento.
- Front-end nunca lê service-role, token GitHub administrativo ou segredo de provedor. Adaptadores server-side. RLS, Auth e fronteiras de tenant atuais preservadas.
- Fornecedor/LLM externo só recebe dados classificados e permitidos por tarefa; sem secrets, dados de clientes, produção, logs brutos ou SQL sensível. Se egress não aprovado, não enviar; execução local não autoriza exfiltração.

## Proteção de regras

Políticas, domínio sensível, testes de caracterização, esquemas de autorização, workflows, credenciais, deployment e configurações de limite ficam protegidos por allowlists e verificadores confiáveis fora do workspace de escrita. O agente normal não pode editar política que o admite, testes que o limitam, guardião CI ou revisão. Mudanças legítimas nessas áreas são tarefa separada de alto risco, autorização e revisão humana; sem auto-merge. Não usar nome de pasta como único controle.

A CI deve verificar o diff real inclusive renames, symlinks, novos caminhos, remoções de regressões, origem e SHA; código de candidato não substitui a versão confiável de verificador. Verificar isolamento antes de ativação; documentar limitações de cada CLI/harness. Nunca enfraquecer gate para aprovar a própria integração.

## Skills e cadeia de confiança

Skills são instruções e recursos potencialmente privilegiados. Aceitar somente fonte, versão/digest e conteúdo previamente aprovados; scripts/dependências e referências externas sob revisão e política de egress. Materializar o pacote read-only fora da autoridade de escrita do candidato; não confiar em skill descoberta por conteúdo do repo alterado. O conjunto permitido é a interseção da política, perfil, tarefa e sandbox, nunca o campo allowed-tools ou um pedido do modelo. Revisor sem escrita em código, skills, políticas ou evidências confiáveis. Mudanças de catálogo/skill exigem revisão separada e não alteram tarefa ativa silenciosamente. Ver [SKILLS_AND_SPECIALISTS](SKILLS_AND_SPECIALISTS.md).

## Gates de produção

Merge de produção da Factory humano. Migration, alteração de políticas/grants/RLS, deploy destrutivo, compra de serviço, custo novo ou expansão de credenciais exigem decisão separada. Produção e SQL financeiro real fora do escopo. Revisor e LLM não concedem aprovação humana.

## Riscos e reação

Duplicidade ou identidade divergente: recusar nova claim; preservar histórico e investigar. Exposição suspeita: revogar acesso afetado por operador autorizado, parar o efeito de risco, manter demais tarefas seguras. Falha de provedor: impedir fallback não autorizado. Falha do Console: continuar apenas tarefas válidas já admitidas, sem novo privilégio. Nenhuma proteção foi modificada neste documento.

Conteúdo recuperado de código, issues, ferramentas, logs e comentários é entrada não confiável, inclusive quando contiver instruções dirigidas ao agente. O controller fixa a versão do mandato e o envelope aprovado independentemente desse conteúdo. A autorização é verificada no limite de efeito, não pelo texto do prompt. O [protocolo](WORK_ITEM_PROTOCOL.md) e [mapa de fronteiras](DOMAIN_AND_LEGACY_MAP.md) detalham proteção.

Segurança verificável por testes negativos de acesso, escrita, egress, replay, autorização e escopo. Regras documentais não provam segurança instalada.
