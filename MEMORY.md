# MEMORY.md — continuidade da AI Product Factory

**Candidato documental, 08/12/2026.** Fonte normativa: [AGENTS.md](AGENTS.md), [PROJECT_PLAN.md](PROJECT_PLAN.md) e [índice da opção C](docs/option-c/README.md). Este arquivo contém decisões e fatos de continuidade, não substitui evidências operacionais.

## Decisões registradas

- O proprietário escolheu a opção C: dois sistemas independentes integrados por contrato, aproveitando o motor de agentes residente para desenvolver a integração. Não fundir nem reconstruir tudo.
- O proprietário determinou trabalhar **somente a documentação** neste momento; não pode cadastrar a Factory agora. A ativação será outra fase, com autorização e pré-condições verificadas.
- Preservar os agentes CRM e Financeiro que já operam. Nunca modificar ambos para desenvolver a Factory. Evitar concorrência de executores no mesmo repositório.
- Arquitetura limpa, domínio e políticas determinísticas protegidas; evitar refatoração em massa e serviços desnecessários.
- LLM selecionável por agente/papel, com executores econômicos e revisão independente mais capaz, inspiração no Orca. Nenhum modelo/provedor, orçamento novo ou transferência de dados foi aprovado.
- Priorizar entregas reais, blocos substanciais e continuidade; não voltar ao ciclo de certificação como objetivo exclusivo da nova frente. Não descartar a certificação nem alterar sua contagem.
- Alterações materiais de escopo, segurança, banco e produção exigem decisão humana. Nenhum merge de produção automático para a Factory.

## Fatos observados, limites e pendências

- Base documental GitHub consultada: `4377ca195a8ba6fd3992227bd3b357e2332ab19d` em 08/12/2026. Não confundir com SHA de uma futura integração.
- Agentes residentes: entregas reais integradas nos repositórios CRM e Financeiro, registradas em GitHub. Em consulta anterior de 17h09 BRT: CRM 10 PRs da campanha integradas; Financeiro 21. São snapshots históricos, não estado atual nem certificação de qualidade global. Execução interna da VPS não foi verificada nesta revisão.
- Factory: a PR #1686 registra oscilações das provas de certificação. Não há nova consulta ao certificado persistido nesta revisão documental. A maturidade global continua não comprovada nesta frente.
- Há PRs existentes da Factory, incluindo #1692 de Console e #1668 de runtime. Não fechar, reabrir ou alterar por causa desta proposta.
- O guardião `scripts/check_block1_focus.py` da main restringe PRs à certificação B1–B4; rejeita avanço somente documental. Não contornar. Será preciso deliberar sobre transição do contrato executável antes de integração real.
- Cadastro do motor possui proteção contra concorrência com a Factory; não removê-la nesta fase. Identidade e estado do executor legado na VPS devem ser comprovados futuramente.
- Não se comprovou criação greenfield completa pelos agentes, execução paralela independente dentro de um repo, nem seleção dinâmica de modelos por papel em produção. São requisitos futuros, não entregas.

## Complemento documental — revisão de 08/12/2026

- Adicionados mapa inicial de regras existentes, Definition of Ready, checklist de cadastro/transição e cenários de aceite. Não existe nova aprovação operacional; as decisões pendentes estão no [registro de decisões pendentes](docs/option-c/ONBOARDING_CHECKLIST.md).
- Revisor deve avaliar o candidato integrado final, não só subtarefas; pausa, stop, expiração e revogação são diferentes de indisponibilidade do Console.
- Não foi comprovada a procedência/versionamento restaurável do motor instalado nem sua compatibilidade com múltiplos modelos. Validar esses pontos em D2/D5 sem alterar os agentes atuais.

## Revisão final D0 — especialização (08/12/2026)

- O proprietário solicitou especialistas com skills próprias de UX e código. Proposta registrada em [SKILLS_AND_SPECIALISTS](docs/option-c/SKILLS_AND_SPECIALISTS.md): perfil = papel + capacidades + skills versionadas + LLM/harness + ferramentas e limites. Papéis de UX/design, implementação e revisão visual separados conforme risco; revisor independente não escreve código.
- Código base possui AgentProfile/Assignment, roteamento de capacidades, prompts e evals de equipe; os tipos inspecionados não incluem vínculo explícito a skill/version. Não se confirmou catálogo instalado na VPS nem compatibilidade de carregamento. Nenhuma skill efetivamente criada/instalada nesta fase.
- Entrada mínima de integração: builder e reviewer, conjunto mínimo de skills aprovado e comprovado no harness; não cadastrar toda equipe nem construir catálogo completo para iniciar. DEC-08 registra a decisão ainda pendente.
- Revisão final do pacote D0 sob produto, arquitetura e segurança: direção e limites documentados; aprovação do proprietário e preflight/guardião continuam pendentes. Não confundir revisão documental com aceite operacional.

## Preparação pré-cadastro — 08/12/2026

- Ruleset #24457514 ativo na main: PR obrigatório, checks estritos test/factory-acceptance, sem bypass; zero aprovações exigidas no ruleset, logo política/credenciais e gate humano continuam necessários. CI validate #47460061402 success no SHA base histórico; guardião não admite documentação-only advance. Não há caminho de transição administrativa comprovado. Ver [plano](docs/option-c/PRE_INSTALLATION_PLAN.md).
- Primeira missão proposta OPTC-D3-01: adaptador mínimo lado Factory, inativo por padrão, contrato e testes isolados; D4 prova real separada. Não autorizada nem publicada como issue executável. [Ficha](docs/option-c/FIRST_AGENT_MISSION.md).
- Quatro minutas instruction-only (integração, verificação de código, fronteiras, review independente), ainda não SKILL.md aprovados/instalados: [minutas](docs/option-c/MINIMUM_SKILLS_DRAFTS.md). Origem/versão instalada e backup/restore do motor ainda a verificar na VPS. Nenhuma alteração fora desta branch documental.

## Decisão de interface — 08/12/2026

- O proprietário prefere a simplicidade do painel dos agentes atuais à interface histórica da Factory: projeto/agente principal com estado agregado, abaixo os especialistas efetivamente configurados com estados Rodando/Aguardando/Parado e PRs com links ao GitHub. Se algum subagente rodar, o projeto estará Rodando. Não incluir métricas, gráficos, Kanban ou detalhes desnecessários nessa visão.
- Contrato em [DESIGN_AND_EXPERIENCE](docs/option-c/DESIGN_AND_EXPERIENCE.md), FR-14 e AC-21. Como decisões técnicas de apresentação propostas: controlador ativo em espera mantém projeto Rodando, e estado sem evidência é Sem dados; PR compartilhada pode aparecer nos perfis participantes sem autoria inventada. Configurações e gestão continuam separadas. A aparência/código do painel atual não foram inspecionados.
- Decisão registrada em D0, exclusivamente documental. Implementação visual depois da prova operacional, sem atrasar o primeiro handoff. Nenhum serviço ou UI modificado.

## Fechamento da preparação documental — 08/12/2026

- O proprietário confirmou que um especialista pode aguardar entrega de outro. Estado Aguardando é normal, não falha; o controller libera trabalho automaticamente por condição de dependência versionada e verificável, sem polling LLM, preservando trabalho independente. Refletido em BR-04, FR-07/14, AC-07/21, protocolo, contrato e painel.
- Ajustado o bootstrap de OPTC-D3-01: tarefa via admissão existente do motor dedicado, não via adaptador que ainda será construído; Start da instância autorizada é distinto da ativação do novo adaptador. A missão não é autorização para release.
- Revisão final confrontou regras, fases, fontes oficiais, limites do painel, skills, orçamento, segurança e critérios; nenhuma mudança operacional. A main e seu ruleset permanecem na base observada, D0 aguardando aprovação do SHA do pacote. Próxima sessão: seguir a sequência única em [PRE_INSTALLATION_PLAN](docs/option-c/PRE_INSTALLATION_PLAN.md), começando pela confirmação documental e preflight read-only; não instalar direto nem abrir frentes paralelas.

## Retomada

1. Ler o índice da opção C e fase vigente no plano.
2. Verificar SHA, tarefa e autorização reais. Não retomar automaticamente os históricos B1–B4 nem reexecutar tarefa terminal.
3. Manter D0 até aprovação documental; registrar escolhas ainda em aberto e avançar somente nesta fase.
4. Preservar o histórico de decisões em ADRs; atualização de MEMORY deve indicar data e fonte, sem reescrever fatos.

Histórico anterior integral: [MEMORY.md no SHA base](https://github.com/leandrosilveiradepaula/ai-product-factory/tree/4377ca195a8ba6fd3992227bd3b357e2332ab19d/MEMORY.md). O estado de cada produto gerenciado continua em `.factory/` conforme [PROJECT_MEMORY.md](docs/PROJECT_MEMORY.md), sem secrets.

## Decisão do proprietário — DEC-01 (08/12/2026, 18h52 BRT)

Registro da autorização explícita recebida do proprietário no chat do projeto Factory+Agent, vinculada ao pacote documental imutável `718ca1a5e0f80bbc830e7235bb5e945350ff6ded`:

> Autorizo o pacote documental da Opção C no commit 718ca1a5e0f80bbc830e7235bb5e945350ff6ded, o encerramento da fase D0, a preparação da fase D1 e a inspeção da VPS em modo somente leitura.

DEC-01 aprovado; D0 encerrada do ponto de vista documental. D1 em preparação, sem autorização para aplicar mudança protegida de guardião, ruleset, workflow ou credenciais. Inspeção read-only autorizada; cadastro, Start, gasto, escolha de modelos/skills, merge, deploy e outras mutações continuam sujeitos aos gates específicos. A main verificada permanece `4377ca195a8ba6fd3992227bd3b357e2332ab19d`; seu guardião executável continua vigente. O presente registro acrescenta a decisão sem modificar o conteúdo normativo do pacote aprovado e não é autorização operacional para o motor.

## Preflight inicial da VPS e preparação D1 — 08/12/2026, 18h55 BRT

Evidência: saída do terminal root enviada pelo proprietário (21:55 UTC), comando de inventário read-only previsto no plano. Serviços CRM controller/worker/painel e Financeiro controller/worker ativos. Templates infodive-agent-control@ e worker@ presentes; nenhuma instância Factory dedicada aparece na lista. Quatro timers legados Factory (direct, product, wake, rollout) ativos/waiting; serviços correspondentes inativos no instante do inventário, o que não prova quiescência. Timers Dark Channel Studio e visual QA também observados. GitHub confirmou execuções recentes do Factory autonomous runner, inclusive run #48168703013 (workflow_dispatch, success, main 4377ca195a8ba6fd3992227bd3b357e2332ab19d, 21:46:28 UTC) e #48159291651 (schedule, success). Não confundir sucesso de workflow com escrita efetiva ou tarefa concluída.

Recursos observados: 1 vCPU, 3.8 GiB RAM total, 2.3 GiB disponível, sem swap; disco 48G, 21G disponíveis. Capacidade de execução concorrente ainda não comprovada; não ampliar equipe inicialmente além do builder/reviewer mínimos autorizados.

Hashes instalados (origem ainda não confrontada):
- /opt/infodive-agents/engine.py: fd7337125b089da21e97c542b6e689f0d441f2e011cbf04e3905d4364a4633de
- /opt/infodive-agents/primitives.py: d72621515fecd771c8f76d6d8408d1db42f3a6e1266132a996a5516ac7dc74ca
- /opt/infodive-agents/admin.py: bb5f8c9ecd2929e3dde057e67009ef6879109a9c49ed834e036f7c51ceb0c4b0
- /opt/crm-autonomo/agent/agent.py: e901cb75c87506e9cdb2df9ed704720ac0af35d6ebf8c5c808880114c08760c6
- /opt/crm-autonomo/agent/campaign.py: d630eee8eb5db8da5a0bcf631e27d37c379b8d0828e3fe86309b9b237910a52b

D1: main efetiva e guardião da base inspecionados. validate.yml executa o script confiável da base da PR antes da suíte; documentação-only advance não é aceita; a classificação declarativa não concede autorização. Ruleset 24457514 é o único listado, ativo, bypass vazio, checks estritos test/factory-acceptance. Proposta a preparar para revisão humana: manter ramo de certificação legado e suas 19 regras; adicionar classes de intenção separadas para documentação de governança e entrega Option C, com autorização confiável externa ao candidato vinculada a identidade, versão de política, base/head, escopo e paths; verificar diff com origens/destinos de rename, symlinks e alterações protegidas; negar por padrão e manter todos os checks. Testes negativos para autorização ausente/expirada, escopo protegido, repo divergente, mudança de SHA, falso PASS, regressão de política e casos legados. A transição inicial permanece bloqueada até rota administrativa legítima e revisão independente aprovadas; não existe exceção automática no código atual. Não aplicar alteração de governança, forçar merge ou alterar proteção nesta fase.

R2 parcial: próximo inventário read-only deve confirmar origem/instalador, versão/pin legado, perfis e mecanismo de admissão por inspeção estática, capacidade/isolamento, fontes de estado e recuperação. A exclusão mútua deve contemplar também workflows GitHub (wake e schedule), e não apenas timers locais; preservar demais projetos e timers de observação que não escrevem no alvo. Nenhum serviço, credencial, código operacional ou workflow alterado.

## Preflight VPS complementar — 08/12/2026, 18h58 BRT

Terminal do proprietário: /opt/infodive-agents e /opt/crm-autonomo sem HEAD Git identificado; checkout legado /opt/ai-product-factory/worker no mesmo SHA da main 4377ca195a8ba6fd3992227bd3b357e2332ab19d. Instaladores locais encontrados: /root/infodive-agentes.sh (39865 bytes, SHA256 65aec2951f7fe925ca5b33129462c5efc0bcd985b473d48cdf0de8bbd17af547), /root/infodive-painel-detalhes.sh (53082 bytes, SHA256 64ca420ab388890fc74744310e8192b497e0ee10ce313230a7c1a88e01f24376), /root/infodive-agentes-recuperar-publicacao.sh (32079 bytes, SHA256 6952a0ca178d6d832c77c05eb20444dd884e6f72754ecf0ea6eeaf5e58b495c1). Cópia de referência do instalador do painel identificada por nome/tamanho na biblioteca do projeto anterior, mas materialização indisponível; não afirmar correspondência byte a byte. Verificar payloads dos instaladores locais sem executá-los e confrontar hashes de engine/admin/primitives e testes. Recuperabilidade ainda não comprovada.

Controller Financeiro ativo, UID nominal ia-c-agente-financeiro, workspace control separado, memória cgroup ~17 MB; worker ia-w-agente-financeiro, workspace code, ~80 MB; snapshot pontual, não pico de carga. Identidades separadas são evidência parcial de isolamento. Módulos instalados engine.py, primitives.py, admin.py, panel*.py. AST confirma funções register/snapshot/status em admin e validate_config/verify_changes/needs_review/run_job/resources_available/worker em engine; nomes não comprovam semântica ou suporte a perfis de LLM/skills. A próxima coleta concentrará origem do pacote, semântica de admissão, perfis, sandbox e estado de recuperação, sem imprimir configuração real ou credenciais.

Leitura da main confirmou autonomous-runner.yml: schedules, workflow_dispatch, outros eventos e job de integração com contents/pull-requests write. Não parar todo o workflow ou os timers de produtos indiscriminadamente: distinguir observação/gestão de autorização efetiva de escrita e reservar exclusão do alvo Factory. D1 permanece em preparação (mudança protegida/admin não autorizada); R2 parcial. Sem cadastro, Start, nova chamada LLM ou alteração de sistema.

## Preflight de compatibilidade — 08/12/2026, 19h00 BRT

Evidência do terminal do proprietário (22:00 UTC), leitura estática dos pacotes e fontes efetivamente instaladas, sem execução. Origem local dos seis módulos confirmada por igualdade de bytes: engine.py e primitives.py correspondem ao payload e958fe30aff02ea4ec7ceb583926a4db3d2be834878badd8613c1643ab5e2da0 de infodive-agentes-recuperar-publicacao.sh; admin.py, primitives.py, panel.py, panel_details.py e panel_control.py correspondem ao payload 05f183631938575b3e40e8155a292280853ef084676daaff125a6fa6a7a35e3f de infodive-painel-detalhes.sh. Instalador inicial/corrigido tem payload ce272a2dfcea59f01fbf4221ef32ad9689a88182a22229c9e01eefcf87cbdfab e versões anteriores de alguns módulos. Testes test_engine.py, test_panel_details.py e test_publication_recovery.py presentes nos pacotes, não executados; não confundir reconstrução de código com backup/restore de estado. Diretórios de configuração/estado existem; restauração isolada permanece não comprovada.

Bloqueios concretos: admin.register e engine.validate_config rejeitam explicitamente tanto Factory quanto CRM. Não remover o bloqueio global nem cadastrar sob identidade falsa. register exige confirmação INICIAR e chama systemctl enable --now para controller/worker, acoplando cadastro a Start e uso pago; fluxo não satisfaz a separação de autorização da Opção C. Defaults de auto_merge, audit e all_owner_issues são verdadeiros; Factory deve iniciar com os três falsos, admissão exclusiva da missão aprovada, autorização vinculada ao SHA e paths concretos, não raízes amplas. A configuração observada valida roots/gates e flags; não demonstra política de orçamento ou seleção de modelo por papel. run_job executa Codex workspace-write, sem modelo explícito no argv exibido, com rede de sandbox desabilitada e verificação de alterações. Nenhuma sessão de revisor read-only ou skills versionadas demonstrada nesta amostra; não concluir ausência em todo o motor sem inspecionar Controller/needs_review. Gate local de capacidade: MemAvailable >= 1350 MiB e disco >= 2 GiB; não garante paralelismo seguro.

Preparação de decisão: dois blocos de bootstrap protegidos antes de OPTC-D3-01. (1) D1 transição formal do guardião com preservação da trilha antiga, check confiável da base e autorização vinculada a identidade/SHA/escopo, sem contorno de CI; admin precisa deliberar rota legítima específica. (2) D2 adequação mínima do motor existente, em versão candidata isolada, sem tocar serviços/instalação dos agentes atuais: admissão Factory somente mediante prova confiável de exclusividade e política específica; CRM continua recusado; cadastro sem Start; human merge, audit/all-owner-issues off; envelope da missão, escopo exato e perfis builder/reviewer compatíveis, skills e teto de custo. Reutilizar funções existentes onde possível, testar negativos e regressões de CRM/Financeiro, preservar recuperação e rollback. Não conceder autoridade à configuração textual de uma tarefa. A preparação não autoriza implementar/aplicar a mudança protegida, alterar rulesets, parar legado, cadastrar ou iniciar. Obter código fonte/testes dos pacotes por canal autorizado (somente código, sem configs/estado/credenciais), depois revisar a mudança específica. Nenhum novo orquestrador.

## DEC-02 preparação autorizada — 08/12/2026 19h04 BRT

Autorização explícita do proprietário: "Autorizo a preparação das alterações de governança da Factory e da adequação mínima do motor residente em ambiente isolado, preservando as proteções existentes, sem modificar os agentes CRM e Financeiro e sem instalação ou ativação em produção."

Candidato isolado [prep/option-c-bootstrap-20261208](https://github.com/leandrosilveiradepaula/ai-product-factory/tree/3b8ded84caa056f87d12f81c8a194124250cca8f) commit 3b8ded84caa056f87d12f81c8a194124250cca8f, base 4377ca195a8ba6fd3992227bd3b357e2332ab19d, com novo verificador de escopo assinado, testes e plano de adaptação do motor (docs/option-c-bootstrap/CANDIDATE.md). 17/17 testes isolados locais passaram, Git temporário e chaves fictícias; hashes dos blobs testados conferidos. Sem CI de PR, revisão independente, integração com workflow ou suite integral Factory. Guardião legado, ruleset e main não alterados. Decisão candidata (não aprovada/ativa): autorização externa destacada assinada, política e chave confiáveis, oracle de revogação obrigatório; fonte/rotação e transição legítima ainda pendentes. D2 tem plano de patch específico mas depende dos fontes e testes completos dos pacotes instalados para implementação real e regressão; não usar agentes atuais nem remover bloqueio global. Próxima dependência: receber apenas código/testes dos três instaladores verificados ou pacote equivalente sem segredos/estado/configuração real. Nenhum serviço ou gasto alterado. Aprovação de preparação não é DEC-02 concluída, não permite aplicação protegida, cadastro ou Start.

## D2 — fonte integral recebida e candidato de admissão isolado (09/12/2026 BRT)

Arquivo fornecido pelo proprietário factory-motor-fonte.tar.gz contém os seis módulos. Todos os SHA256 coincidem com o inventário anterior, inclusive painel. Leitura integral do engine confirmou Controller com uma tarefa ativa por instância, lock global worker.lock, recuperação de publicação persistente, CI por SHA, seleção de issue por autor e prefixo [autonomo] quando all_owner_issues=false; isso não é autorização de tarefa específica. needs_review é heurística determinística de alterações sensíveis, não revisão LLM independente. O worker recebe zipball integral, executa Codex workspace-write e não seleciona explicitamente modelo; egress do conteúdo completo deve ser avaliado antes de ativação. open_pr não emite metadata Option C. Rebase automático não é compatível com grant congelado sem nova autorização. O controller pode publicar draft antes de revisão; regras efetivas da Factory precisam proteger publicação/merge. Preservar recuperação existente.

Artefato isolado local factory-admissao-candidato.zip (não instalador), com factory_admission_candidate.py, suíte test_factory_admission_candidate.py, README e resultado. 19 testes locais aprovados contra módulos originais, incluindo identidade, flags false, tarefa OPTC-D3-01, validade, verificador externo fail-closed, paths exatos e regras allowed do engine, issue digest, reserva de review, recibo independente vinculado ao SHA, restrições originais de CRM/Factory e configuração genérica legada. Fixtures de modelo/orçamento não são escolhas aprovadas. Não houve modificação dos seis módulos, instalação, Start, GitHub write operacional ou chamada paga. Verificadores externos são ports injetados em teste, não serviço de confiança implementado. Ainda faltam integração efetiva com controller/admin, revisor read-only, enforcement de custo, fonte confiável de autorização e exclusividade, testes originais do instalador (não incluídos no tar), recuperação de estado e transição D1. Não tratar aprovação unitária como prontidão.

## DEC-05 — escolha da organização de API (09/12/2026)

O proprietário decidiu utilizar a organização OpenAI Personal existente e não solicitar outra organização nem contratar fornecedor adicional. Interface de faturamento apresentada pelo proprietário oferece US$ 37 no resgate inicial e US$ 40 no próximo ciclo (06/01/2027). Resgate ainda não confirmado. O benefício cobre uso direto da API, não Codex por chave de API; aviso da interface indica que o resgate desabilita Codex via chave em toda a organização, inclusive uso com saldo comprado. Decisão de preparação: priorizar adaptador Responses API para a Factory, preservando o motor residente, execução isolada e perfis/revisão independentes; confirmar IDs dos modelos, compatibilidade, egress, orçamento por tarefa e reserva de review antes de uso real. Não presumir que o benefício é exclusivo da Factory; não ampliar o orçamento anterior automaticamente. Não alterar configuração, chaves, serviços ou código dos agentes CRM/Financeiro sem autorização própria. Eles podem ser afetados pela escolha de faturamento, caso usem Codex via API da mesma organização; funcionamento não verificado após resgate. Nenhum resgate executado pelo assistente, chamada paga ou alteração operacional nesta decisão.
