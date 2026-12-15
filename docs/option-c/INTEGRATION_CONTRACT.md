# Contrato de integração Factory ↔ motor residente

Status D0; proposta sem implementação. Preferir mecanismo de entrega/reconciliação já existente (por exemplo GitHub issue/handoff autorizado) se satisfizer os invariantes; avaliar alternativas antes de introduzir HTTP, broker ou banco. Não criar uma segunda fila executora.

## Responsabilidades

Factory define pedido, prioridade, requisitos, dependências, autorização e projeção. Motor é proprietário de execução/claim/checkpoints e devolve recibo. GitHub fornece provas verificáveis. Factory nunca interpreta um texto de "done" como resultado definitivo.

## Envelope de tarefa (proposta v1)

Campos mínimos: `schema_version`, `task_id` estável, `project_id`, `repository`, `target_branch`, `base_sha`, `requirements_ref` e digest/version, `acceptance_criteria`, `allowed_paths`, `protected_paths` ou policy ref, `dependencies`, `priority`, `risk_class`, `policy_version`/digest, `authorization_ref` verificável, validade e condições de revogação, `agent_profile_id`, `review_profile_id`, versões/digests dos perfis, instruções de papel e skill sets obrigatórios por papel conforme [catálogo](SKILLS_AND_SPECIALISTS.md), limites de custo/recursos aprovados e `idempotency_key`. Sem secrets ou payload de produção. ID de tarefa e tentativa separados; reenvio idêntico não cria segunda execução; payload divergente com mesma chave é conflito.

O contrato deve ter schema e testes no D3; não criar schema executável nesta fase. Autoridade do emissor verificada fora do conteúdo do envelope. Se o transporte for issue GitHub, validar autor/identidade e escopo por política; não confiar em label ou comentário como autorização suficiente. Nenhum modelo pode emitir autorização a si mesmo.

## Recibo de execução (proposta v1)

`task_id`, idempotency key/digest de entrada, `attempt_id`, `executor_id`, estados/timestamps, modelo/provedor/harness/effort realmente usados por papel, perfil/versão, skill IDs/versões/digests aprovados e efetivamente disponibilizados, ativação observável ou desconhecida, base/candidate/merge SHA quando existirem, paths e digest do diff, PR, checks com ID/conclusão/SHA, review independente com findings e digest, custo/uso (medido/estimado/desconhecido), resultado tipado, bloqueios, próximo passo e prova de merge/release quando observada. Não conter chaves, dados sensíveis ou logs brutos. Projeção na Factory preserva histórico e pode verificar PR/CI diretamente no GitHub.

## Estado operacional proposto

```text
admitted -> queued -> running -> candidate -> validating -> reviewing
                                  ^                |            |
                                  +--- repairing --+------------+
validating + review PASS -> awaiting_human_merge (quando aplicável)
                           -> integrated (merge observado)
blocked / retry_wait / no_change / cancelled: com motivo e recibo
```

Estados e transições reais devem mapear os existentes, não criar nova máquina por conveniência. Distinção: CI pendente não é falha; falha não é merge; NO_CHANGE não é entrega; BLOCKED não é conclusão; merge observado não é release verificado. `product_ready` é outro processo.

## Concorrência, idempotência e falhas

- Um dono da execução por repo/alvo, locks/leases e fences conforme runtime existente. Confirmar quiescência do executor legado e nenhum segundo escritor antes de cadastro.
- Fila por dependências/escopo; aguardar CI de A não impede B independente quando capacidade comprovada. Se base mudar, revalidar/rebase somente sem conflito e repetir gates no novo SHA. Nunca forçar ref/overwrite.
- Recuperação após crash: reconciliar intenção, commit/ref/PR e checkpoints reais, sem repetir chamada paga ou publicar duplicado. Resultado incerto permanece incerto até evidência, não "falha" automática que desperdiça trabalho.
- Factory indisponível: motor continua trabalho já admitido válido; persiste recibo/outbox local e entrega depois. Sem novo escopo; revogação/expiração impede novos efeitos quando aplicável. Motor indisponível: Factory não cria segundo executor; reconcilia quando voltar.
- Reparo limitado conforme política por tarefa, feedback preciso; impedimentos externos/segurança aguardam dependência, outros trabalhos independentes continuam.

## Dependências entre especialistas e liberação automática

- O planejador declara a dependência por ID de tarefa e versão, artefato ou resultado requerido e condição de aceite (por exemplo contrato API versionado e aceito, revisão/CI do SHA, merge observado quando realmente necessário). Não depender apenas do nome do agente nem exigir merge/produção para liberar uma atividade que necessita somente de um contrato já aprovado. O controlador verifica grafo acíclico, identidade, vigência e evidência. Ciclos e referências inválidas são impedimentos daquelas tarefas, não justificativa para novo orquestrador.
- Enquanto a condição não estiver satisfeita, a tarefa fica aguardando, sem claim de execução, repetição de prompts, consumo desnecessário de tokens ou reserva de vaga de coding; controller observa eventos/recibos já disponíveis ou consulta determinística limitada. Ao receber evidência válida e compatível, reavaliar escopo, capacidade, risco e custo, e tornar a tarefa elegível automaticamente. Não confundir elegível com execução imediata se não houver capacidade ou autorização.
- Falha, cancelamento, PR reprovada, resultado incerto ou mudança incompatível de versão não liberam dependentes; registrar causa e resolver/replanejar dentro da política. Se a evidência anterior for invalidada antes de novo efeito, revalidar dependentes afetados, sem reabrir silenciosamente terminais. Trabalho independente elegível continua; um especialista com tarefa dependente aguardando pode executar outra tarefa independente se houver capacidade e escopo autorizados.
- Espera é condição normal e não é Parado. Não concluir que um subagente está executando por ter PR aberta. O estado operacional e os vínculos reais com PR vêm do motor, a projeção simples do painel segue [DESIGN_AND_EXPERIENCE](DESIGN_AND_EXPERIENCE.md). Se todos aguardam e controlador ativo, projeto Rodando; se parar explicitamente, confirmar quiescência antes de exibir Parado.
- A capacidade de escalonamento concorrente e liberação automática será comprovada conforme AC-07, na fase aplicável; até lá não afirmar que o motor atual suporta todas as dependências intrarrepositório. D3 pode testar contrato de dependência sem criar execução paralela nem exigir reescrita do motor.

## Pausa, parada e autorização offline

Indisponibilidade da Factory não é comando de pausa. Pausa autenticada impede novas claims e deve reconhecer quiescência real; stop/revogação impede novas operações de risco, com reconciliação do que já ocorreu; restart exige geração/versão vigente e não reabre terminal. Reaproveitar semântica existente de project_execution_control. Uma tarefa offline só pode continuar dentro do envelope local verificável, validade e política de efeitos. Não prometer revogação instantânea durante partição de rede: definir validade offline e forma de verificação/fence antes da ativação; efeitos de maior risco exigem autorização atual, na ausência dela negar. Não assumir que cancelar uma chamada já aceita a desfaz. Ao voltar, reconciliar versão/geração, recibos e efeitos sem duplicar. DEC-06/07 no [checklist](ONBOARDING_CHECKLIST.md) permanecem em aberto.

## Aceite da primeira prova

Um trabalho real autorizado, sem usar CRM/Financeiro como segundo executor, com identidade e escopo exatos, PR e CI/review verificáveis, recibo devolvido, reenvio sem duplicata e recuperação de indisponibilidade controlada sem ampliar permissões. Gate humano de produção preservado. Não exigir greenfield, redesign do Console ou nova certificação global para esta prova.
