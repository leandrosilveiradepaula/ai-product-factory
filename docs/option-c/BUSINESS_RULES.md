# Regras de negócio protegidas

Status D0. IDs estáveis; alteração semântica requer ADR/decisão humana e teste de caracterização. Não copiar regras a prompts, UI ou múltiplos backends.

| ID | Invariante |
|---|---|
| BR-01 | Uma tarefa só pode ser admitida com projeto/alvo, requisitos, escopo, risco, versão de política, critérios e autorização verificáveis. |
| BR-02 | Um único motor autorizado por repo/alvo. Concorrência interna apenas com escopos disjuntos/dependências resolvidas e integração serializada. |
| BR-03 | Factory é autoridade da intenção; motor da execução; GitHub das provas de código. Replay idêntico é idempotente; divergência de identidade é rejeitada. |
| BR-04 | Tarefa bloqueada/erro de CI não paralisa tarefa independente; tarefa dependente permanece aguardando sem chamada LLM até o pré-requisito verificável declarado ser satisfeito. Dependências acíclicas, compatíveis e liberadas pelo controlador, não pelo agente; não antecipar gates. Sem elegíveis, estado monitorando. Não reabrir tarefa terminal nem gerar churn sem nova autorização/necessidade. |
| BR-05 | Alvo, SHA base, candidato, escopo e versão de política são vinculados. Novo SHA invalida aprovação/revisão do candidato anterior. |
| BR-06 | Regras de negócio, permissões, segurança e limites não podem ser alterados pelo agente que está sujeito a eles. Alterações protegidas passam por revisão/gate humano independente. |
| BR-07 | Toda candidata de implementação recebe revisão independente de IA conforme perfil aprovado e testes determinísticos aplicáveis. Revisor não altera código nem autoriza merge; achado retorna ao executor. |
| BR-08 | Integração exige CI obrigatória no SHA exato, escopo válido, revisão independente aprovada, ausência de bloqueios e gate humano onde aplicável. Merge de produção da Factory é humano. |
| BR-09 | Modelo/harness/provedor selecionado por política e função, jamais por decisão autônoma de gastar mais. Compatibilidade, segurança, custo e autorização são precondições; fallback explícito. |
| BR-10 | Registrar uso/custo real por chamada e tarefa; reservar teto de custo antes da chamada, reconciliar antes de repetir. Desconhecido não é zero; orçamento/egress não aprovados bloqueiam somente tarefa dependente. |
| BR-11 | Tarefas de UI exigem experiência real, referências autorizadas, estados, acessibilidade, responsividade e QA visual independente; CI verde não basta. |
| BR-12 | Certificação global e release são resultados distintos da conclusão de tarefa; nunca declarar product_ready por quantidade de PRs, testes ou sucesso parcial. |
| BR-13 | Dados/credenciais sensíveis não saem do ambiente autorizado; somente o controlador/serviço confiável possui capacidades privilegiadas necessárias. |
| BR-14 | Fase D0 exclusivamente documental. Nenhuma ativação, alteração de escopo, migration, gasto ou merge de produção por texto desta proposta. |
| BR-15 | Alteração de requisito, política ou modelo vigente vale para novas tarefas admitidas após aprovação; não substituir silenciosamente política de trabalho ativo; revogação de segurança impede novos efeitos. |
| BR-16 | Perfil especialista combina capacidades, instruções, skills aprovadas/versionadas, modelo/harness e ferramentas compatíveis; o controlador seleciona o conjunto mínimo e fixa sua identidade na admissão. Skill obrigatória ausente/incompatível bloqueia somente a tarefa dependente. |
| BR-17 | Skill nunca concede autoridade, não altera regras, não amplia acesso e não pode ser modificada pelo agente que a utiliza. Conteúdo/recursos externos e versões novas exigem aprovação separada; evidência de disponibilização/ativação não substitui teste e revisão. |

Regras existentes de negócio de cada produto permanecem nele, inclusive preço/câmbio, integridade financeira, autorização e tenant. O executor recebe as regras do produto e testes de regressão; não interpretar estas regras de Factory como substitutas. Não alterar CRM/Financeiro nesta frente.
