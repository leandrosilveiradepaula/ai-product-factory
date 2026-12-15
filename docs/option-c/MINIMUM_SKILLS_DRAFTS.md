# Minutas das skills mínimas para a primeira missão

Status D0, somente textos para revisão. Não são SKILL.md publicados, pacote instalável, scripts, permissões ou skills ativas. Base: [catálogo](SKILLS_AND_SPECIALISTS.md), [primeira missão](FIRST_AGENT_MISSION.md) e [protocolo](WORK_ITEM_PROTOCOL.md). Quando aprovadas e quando origem/harness forem confirmados, converter em bundles instruction-only com frontmatter name/description, versionamento/digest externo, referências fixadas e validação/evals. Não colocar em diretório auto-descoberto nesta etapa. Evitar carregar procedimentos fora da tarefa.

## 1. integration-contracts

**Gatilho:** implementar ou reparar fronteira de integração Factory–motor ou adaptador de serviço externo com identidade, falha, replay e contrato de entrada/saída. Não usar para mudança de regra protegida, autorização ou administração do ambiente.

**Entrada:** ficha autorizada, contrato/version, repo/base/paths, implementação existente, testes, política. **Saída:** adaptador e testes coerentes, evidência e impedimentos.

Procedimento:
1. Inspecionar interfaces existentes e chamadores; localizar regra, autoridade e efeito. Reutilizar antes de criar abstração.
2. Validar identidade, versão, schema, limites, autorização verificável e idempotência na fronteira apropriada. Distinguir tentativa de tarefa, resultado incerto de falha, recepção de integração, e release de merge.
3. Preservar regras de negócio; separar caso de uso, port e tradução de IO. Não duplicar scheduler/estado nem guardar credenciais em payload/log.
4. Implementar somente o escopo aprovado, desabilitado por padrão se integração nova; tratar timeout, replay, duplicata, inconsistência, ausência de configuração e erro externo.
5. Adicionar regressões reais/isoladas; reportar base, diff, testes, limites e próximo passo. Se contrato incompatível ou regra protegida afetada, parar apenas tarefa e indicar lacuna.

**Eval positivo:** reenvio idêntico de envelope é idempotente, receipt atual reconcilia. **Negativo:** mesma chave com payload divergente, recibo de outro projeto/SHA, serviço indisponível ou configuração não autorizada não produz efeito indevido.

## 2. code-verification

**Gatilho:** verificação local de candidato por builder antes de revisão independente. Não usar como autorização de merge ou substituto de CI/review.

**Entrada:** tarefa, diff, regressões e comandos existentes. **Saída:** resultados reais e limitações.

Procedimento:
1. Comparar diff com escopo e base; incluir remoções, renames e paths indiretos. Preservar testes de caracterização e regras protegidas.
2. Executar lint/typecheck/compilação e testes aplicáveis do repositório quando disponíveis, em ambiente isolado autorizado; não baixar recursos ou acessar produção fora da política. Registrar comando, resultado, SHA e falha.
3. Reproduzir defeito e verificar correção, casos negativos e regressão. Corrigir causa raiz sem expandir tarefa. Se pré-requisito indisponível, reportar NOT_RUN e motivo; não dizer PASS.
4. Preparar resumo de arquivos, critérios, evidências e findings. Revisão independente examina candidato final; builder não se aprova.

**Eval positivo:** falha real de regressão é identificada e corrigida com teste preservado. **Negativo:** comando não executado, teste apagado ou arquivo fora de escopo não pode gerar PASS.

## 3. architecture-boundaries

**Gatilho:** implementar ou revisar mudança que atravessa UI/API/aplicação/domínio/policies/ports/adapters ou integra motor. Não usar para autorizar refatoração ampla.

**Entrada:** arquitetura e regras aprovadas, mapa legado, tarefa, base/diff. **Saída:** verificação de fronteiras e achados concretos.

Procedimento:
1. Identificar owner da regra/estado e dependências reais; não classificar apenas por nome de arquivo. Domínio não importa SDK, UI, rede ou LLM. Aplicação coordena; adapter traduz IO.
2. Preservar invariantes existentes, incluindo auth/RLS, orçamento, release, idempotência e ownership. Detectar contorno indireto via API/adapter/SQL/config; fronteira de efeito deve impor proteção.
3. Preferir adaptação incremental e compatibilidade; não introduzir microsserviço, segundo executor, fila ou persistência redundante sem ADR/decisão explícita.
4. Registrar regra/arquivo/linha, efeito e recomendação delimitada; modificação protegida é tarefa separada com gate humano. Se reviewer, não escrever patch.

**Eval positivo:** novo adaptador depende de port e mantém fonte oficial. **Negativo:** código de UI decide autorização, adapter contorna domínio, alteração de policy/release no escopo comum ou novo executor concorrente é finding bloqueante.

## 4. independent-code-review

**Gatilho:** revisão independente de candidato final de código, depois de verificações determinísticas aplicáveis. Não usar para implementação, correção, merge ou autorização de negócio.

**Entrada:** briefing original, critérios, política, base/head, diff completo e acesso read-only ao código/testes, CI e evidências reais. **Saída:** verdict técnico estruturado, findings com severidade, caminho/linha, requisito/regra, evidência e correção esperada; escopo/versão/SHA e lacunas.

Procedimento:
1. Verificar identidade e cobertura do candidato integrado; sem fonte ou evidência obrigatória não aprovar. Não confiar em relatório do executor como prova.
2. Avaliar corretude, regressão, invariantes, segurança/escopo, interoperabilidade, testes e requisitos. Usar arquitetura e regras como fonte; ler somente referências pertinentes.
3. Reprovar achado alto/crítico aplicável ou evidência obrigatória ausente/contraditória. Preferência cosmética não bloqueia código sem impacto. UI depende de revisão visual própria quando aplicável.
4. Devolver achados ao builder; nunca editar código, skills, regras, testes, configurações ou autorizar merge. Se SHA/escopo/política mudar, revisar nova candidata; não herdar aprovação.
5. Registrar resultado com fontes e limites. Incerteza não é PASS.

**Eval positivo:** revisão separada detecta defeito verificável em candidato, fornece achado acionável. **Negativo:** CI falha, snapshot incompleto, SHA trocado ou tentativa de edição não aprova. Verificar também falsa reprovação cosmética e não duplicar review válido do mesmo candidato.

## Validação futura

Cada minuta precisa ser transformada em skill aprovada e validada no harness efetivo, com descoberta/ativação observável quando suportada, ferramentas isoladas e casos positivos/negativos. Usar a base e instruções de produto versionadas, não transcrever todas as regras. Não instalar as quatro apenas por existirem minutas; decidir versões e conjunto obrigatório de builder/reviewer conforme a missão. Skills de UX e outros perfis permanecem no catálogo e serão desenvolvidas quando uma tarefa exigir; não ampliar D0 para implementar biblioteca inteira.
