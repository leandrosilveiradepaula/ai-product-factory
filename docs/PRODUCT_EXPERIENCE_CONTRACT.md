# Product Experience — contrato reutilizável da Factory

Decisão do proprietário de 03/12/2026, issue #1679. O piloto Dark Planner expôs um problema da Factory: implementação funcional, CI verde e Preview acessível não são qualidade de produto. A solução pertence à esteira da Factory, e não a uma correção manual do piloto.

## Fluxo

Intake autorizado → Discovery/Specification → contrato de experiência → plano, tarefas e escopos → implementação → CI e especialistas → Preview exato → QA objetivo responsivo → revisão visual independente → correção e nova verificação quando necessária → Definition of Done → awaiting_release → merge humano observado.

- Para tarefas de interface, a Factory compila critérios UX-01–06: objetivo/fluxos/telas, design system, referências reais, estados e ações, acessibilidade/responsividade, prova independente.
- O contrato determinístico não cria tarefas, capacidades, escopos de escrita nem permissões. O plano de equipe vinculado ao Change Set contém a versão e digest do contrato; o manifesto mutável do projeto não substitui essa origem.
- O executor recebe a política no context packet. Reutiliza componentes existentes, respeita o escopo original e não inventa recursos nem métricas.
- O DoD inclui experiência em browser e revisão visual como evidências distintas. Trabalhos backend e planos históricos sem este contrato não recebem retroativamente um gate de UI.
- O runner confiável da Factory captura a página real nos viewports 1440×900 e 390×844 no Preview já verificado. Observa landmarks, hierarquia de títulos, nomes de controles, overflow, dimensões dos controles e alcance básico de foco. Não grava bytes da imagem, textos de cliente, cookies ou tokens. Os hashes identificam as capturas; não são uma nota visual.
- Resultado objetivo inválido ou ausente bloqueia o candidato de UI. Resultado objetivo positivo não autoriza release; a fila visual é opt-in e exige evidência independente. Não declarar experiência visual aprovada por CI, hash ou autorrevisão. Não adicionar uma aprovação humana de rotina apenas para contornar a lacuna.


## Implementação candidata e operação

- O planejamento congela `visual_review_blueprint_v1` no plano de equipe, com cobertura de cada tarefa UI e inventário de rotas/estados. O pedido V2 fornece o briefing original e as referências congeladas, não uma autorização inventada pelo modelo.
- A migration versionada `supabase/migrations/20261203203441_experience_visual_reference_inventory.sql` congela os hashes da solicitação. A migration `supabase/migrations/20261203203502_experience_visual_review_queue.sql` cria fila com RLS sem políticas públicas, RPCs invoker, identidade exata, claim e início único, recibo e handoff de reparo na mesma transação.
- O gate Preview admite apenas o run e Change Set correntes, após prova de browser, e apenas com o mesmo deployment. `FACTORY_VISUAL_REVIEW_QUEUE_ENABLED=true` liga a fila; padrão desabilitado e fail-closed. O modo GitHub de Preview reaproveita deployment, sem chamada automática de deploy adicional pelo avaliador.
- `visual_review_runtime.py` usa somente grants privados de fixture por job, emitidos pelo ambiente confiável, vinculados a projeto, pedido, SHA, geração, deployment, digest da especificação, expiração, dados sintéticos e autorização de egress OpenAI. Sessões QA são separadas por estado, nunca cookies de operador de produção. Sem grant não há claim ou envio de dados. `FACTORY_VISUAL_FIXTURE_DIR` e `FACTORY_VISUAL_FIXTURE_EGRESS_ENABLED=true` são necessários, além de Primary OpenAI ativo e orçamento válido.
- `capture_visual_review.mjs` captura screenshots em arquivos temporários privados, com domínio exato, marcadores da fixture, duas resoluções, restrição de rede e nenhuma mutação de aplicação. Não publica imagens, sessão ou tokens em logs ou artefatos. Aplicações que dependem de rede externa ou estados que exigem mutação precisam de fixture isolada específica; não reduzir isolamento para obter PASS.
- Avaliação até 12 superfícies e 10 referências, dividida em até 24 lotes de no máximo 8 imagens/16 MB (4 MB por imagem; 96 MB de entrada total). Toda superfície é comparada com todo grupo de referências. Admissão conservadora do custo de todos os lotes, reserva e medição individual existentes, menor nota por dimensão, recibo por lote. Limites excedidos bloqueiam, não omitem prova. Nenhuma chamada paga de sondagem.
- Reprovação com correções dentro dos arquivos integrados e escopos do plano gera uma onda de reparo atribuída a um builder já autorizado. O contador é por Change Set e limitado a três ciclos. A jornada V2 retorna a executing antes do novo candidato, preservando evidências anteriores. SHA novo exige CI, Preview e nova avaliação; não pode herdar PASS antigo.
- Claims pré-chamada expirados têm limite de três; avaliação já iniciada e sem recibo fica uncertain, nunca repetida automaticamente. Recovery registra vencimento. A decisão visual não autoriza merge nem altera gates humanos.

## Emissão automática de sessões QA — contrato v1

O modo `FACTORY_VISUAL_FIXTURE_POLICY_DIR` substitui grants manuais por job.
A configuração privada, aprovada por projeto **e pedido**, contém UUID da
aprovação, validade, backend QA isolado, origem fixa do emissor independente,
credencial exclusiva de lease, prefixo/sufixo do Preview, marcadores de
fixture, rotas/estados autorizados e inventário exato de hashes cujo egress
foi aprovado. Não pode coexistir com o modo manual. O candidato nunca escreve
esta política; nenhum token Factory/Control Plane/GitHub é repassado.

O emissor confiável implementa POST `/v1/fixture-lease/issue` e
`/v1/fixture-lease/revoke`. Recebe somente a identidade do job, nonce,
digest de especificação/política e inventário de estados, nunca briefing,
referências ou dados do operador. A resposta vincula sessão, backend QA e
Preview ao pedido exato. Modo inicial: cookies HttpOnly Secure de sessão
sintética, host exato, expiração máxima de 15 minutos, sem refresh token
no localStorage. O emissor deve limitar a credencial ao backend QA e
implementar revogação idempotente por job/nonce inclusive após perda da
resposta. O worker solicita a lease somente dentro do claim, usa diretório
temporário 0700, apaga a sessão local e exige recibo de revogação com zero
sessões antes de ler referências ou enviar screenshots ao modelo. Se a
política mudar, o projeto pausar, o Preview mudar ou o emissor falhar, bloqueia.

A biblioteca `visual_fixture_authority.py` implementa o outro lado do contrato:
registro SQLite privado, emissão única por job/nonce, tombstone para revogação
anterior à emissão, uma lease aberta por job, teto de três alocações,
recuperação de leases expiradas e transporte WSGI opcional atrás de TLS
aprovado. `SyntheticSessionBackend` é um adaptador concreto de QA que
armazena somente hashes dos tokens aleatórios, contexto sintético, host,
rota e expiração; resolve e revoga sessões no servidor, sem usuários reais.
O backend da aplicação de QA deve integrar essa resolução apenas no plano
de dados sintético; não usar como Auth de produção. Testes usam SQLite real,
emissão/resolução/revogação e transporte local sem credenciais reais.
O emissor está implementado como biblioteca, mas nenhum serviço real foi
instalado ou autorizado; integração de aplicação e configuração permanecem
necessárias. Não confundir o broker
histórico do Console (operadores temporários) com QA isolada de produtos.
A primeira integração real deve usar backend sintético existente e aprovado,
sem provisionar conta privilegiada ou um projeto pago por conveniência.
O SQL candidato também adiciona um trigger de defesa em profundidade para
impedir `awaiting_release` de um Change Set UI sem recibo visual do mesmo
run/SHA/época, independente de qual RPC de entrega foi chamada.

## Antes de ativar em produção

1. **Concluído em 03/12/2026:** broker v20 publicado e as duas migrations aplicadas com autorização explícita. Os timestamps efetivos do ledger Supabase são `20261203203441` e `20261203203502`. A comparação direta com `schema_migrations.statements[1]` confirmou igualdade exata do SQL de ambas com os blobs aprovados. Os arquivos foram renomeados para as versões efetivamente registradas (originais `20261203165520` e `20261203165521`), sem editar SQL, para impedir reaplicação por `supabase db push`. Não executar novamente nem alterar o ledger. A fila permanece vazia e a ativação visual desligada.
2. Configurar o emissor independente implementado e um adaptador de aplicação em ambiente QA isolado por projeto/estado. A biblioteca de emissão, o cliente e o ciclo de captura/revogação estão implementados; nenhuma credencial dedicada, instância de emissor ou integração real com produto foi provisionada. Não reutilizar contas reais nem ampliar acesso. Aprovar explicitamente egress de referências e capturas autorizadas.
3. Validar o ciclo real com dados sintéticos e referências de uma solicitação autorizada da Factory, incluindo reprovação, repair wave, novo SHA e aprovação independente. Testes com PNGs/transportes sintéticos e PostgreSQL descartável não provam estética real.
4. Preservar apenas metadados e hashes dos screenshots; captura temporária é apagada ao concluir. Se retenção privada de pixels for requerida, definir acesso e prazo antes de habilitar.

PR ainda em draft. Broker e migrations de infraestrutura já publicados sob autorização específica; runtime principal ainda não mergeado, avaliação visual não ativada, nenhum piloto alterado e nenhuma chamada paga executada. O merge de produção continua humano.

## Integração de transporte do runtime

O runner real usa o broker OIDC em `/functions/v1/factory-runtime-control-plane`.
Para binários usa POST `/visual-reference/read`, no workflow principal autorizado,
com UUID de job, claim e anexo. A RPC interna resolve o caminho pela referência
congelada e pela lease, sem aceitar bucket, caminho ou URL do caller.
O broker confere tamanho, hash e lease novamente antes de retornar o objeto.
A API genérica não acessa a tabela de leases nem a RPC interna de autorização
do Storage. A publicação autorizada do broker v20 já ocorreu antes das migrations. A verificação autenticada do novo endpoint e a configuração isolada de QA permanecem necessárias.

## Configuração operacional (desligada por padrão)

O workflow existente de Preview recebe os flags `FACTORY_VISUAL_REVIEW_QUEUE_ENABLED` e `FACTORY_VISUAL_FIXTURE_EGRESS_ENABLED`, respeita `FACTORY_PRIMARY_MODEL_ENABLED` e o provedor selecionado. Não define os flags nem cria credenciais. Somente quando as três autorizações estão ativas e o provedor é OpenAI, o step recebe `OPENAI_API_KEY` e o secret de ambiente `FACTORY_VISUAL_FIXTURE_POLICIES_JSON` (lista JSON de políticas v1 aprovadas por projeto/pedido). O secret é materializado em diretório temporário 0700 e arquivos 0600; removido do ambiente antes do runtime e apagado ao final. O scheduler recupera leases expiradas apenas com a fila habilitada, sem chamada de modelo. Nenhuma autorização ou egress é inferida de uma fixture ou do candidato. Não ativar antes da publicação autorizada do broker e aplicação das migrations.

## Reconciliação operacional — 03/12/2026

- Recibo autorizado: [PR #1680, implantação](https://github.com/leandrosilveiradepaula/ai-product-factory/pull/1680#issuecomment-7391485316). Broker v20 ativo; os dois triggers estão habilitados; 11 RPCs/trigger functions são invoker, sem EXECUTE para anon/authenticated; fila RLS sem políticas públicas. SQL no ledger idêntico aos blobs `a63f7466b400e57949e6433571680973bb5b0e2d` e `92b5c4352760ebab338f742785702a515fed31ea`.
- Inventário real: nenhum backend QA isolado registrado no Control Plane; o único registro de banco de produto é CRM prod/read-only, que não deve ser usado. Todas as cinco jornadas existentes são anteriores ao inventário visual congelado; não adicionar referências retroativamente ou reabrir uma jornada terminal. A primeira prova real exige pedido legítimo com novo contrato, fixture isolada e aprovação vinculada aos hashes. Não iniciar um produto artificial nem modificar manualmente o piloto.
- A autorização do broker/migrations não é autorização de egress ou de provisionamento de acesso. O emissor, adaptador de aplicação QA, configuração privada e egress específico permanecem pré-requisitos separados. Sem esses itens, preservar opt-ins desligados.

## Serviço instalável de autoridade QA (candidato, não publicado)

A biblioteca anterior dependia de integração em processo; um servidor de Preview remoto não consegue consultar o SQLite local. `python -m ai_product_factory.visual_fixture_service --config-dir /caminho/privado/config --state-dir /caminho/privado/state check` verifica a configuração e inicializa os stores locais de QA. As operações `serve` (listener exclusivamente 127.0.0.1, porta padrão 8788) e `recover` (revogação limitada de leases vencidas) usam os mesmos diretórios privados e separados. O supervisor e proxy TLS existentes devem ser aprovados e configurados pelo administrador; nenhum serviço, domínio, conta ou credencial foi criado por este commit.

- Uma instância por projeto/backend sintético. `service.json` privado (0600, diretório 0700) contém exatamente version=1, project_id, qa_backend_id, issuer_origin, preview_host_prefix, preview_host_suffix, resolver_credential e fixture_data_only=true. As políticas v1 aprovadas ficam em `<project UUID>.<request UUID>.json`, com a mesma identidade e origem. Não colocar segredos em Git. A credencial de resolução deve ser diferente de toda credencial de emissão.
- O worker só chama POST /v1/fixture-lease/issue e /revoke, com a credencial de emissão e política exata. O servidor da aplicação QA remota, nunca o navegador, usa POST /v1/fixture-session/resolve com credencial independente e JSON token, host e route. Token vem do cookie sintético HttpOnly; host e route devem ser derivados da URL canônica do Preview. A resolução exige host/rota/token exatos e lease ativa não expirada; responde somente etiquetas de fixture sintética e expiração, sem identidade de usuário ou credenciais. Não criar sessão da aplicação de produção nem conectar a banco real. Não expor esse adaptador no deployment de produção.
- O proxy TLS deve aceitar apenas os três POSTs exatos, sem cache, sem log de headers ou corpo, com timeout e limite de corpo de 96 KB. O processo não faz deploy, não chama modelo, não possui credencial de Supabase/GitHub/OpenAI e não provisiona contas. Revogação e recuperação preservam a autoridade existente. O aplicativo de QA deve implementar o consumo server-side e usar dados exclusivamente sintéticos; essa integração real pertence à Factory e exige projeto/pedido e ambiente aprovados.

O inventário Supabase identificou projetos de CRM homologação/QA, mas nenhum backend aprovado para avaliação visual do Dark Planner. Não reaproveitar o CRM pausado nem seu banco de produção. Próxima integração real: ambiente QA isolado dedicado ao projeto autorizado, proxy e credenciais de menor privilégio, pedido legítimo com inventário congelado, aprovação de egress e execução da Factory. Os testes locais de transporte e sessão não equivalem à prova de um Preview real.

## Instalação administrativa isolada na VPS existente

O proprietário autorizou o provisionamento QA e credenciais dedicadas em 03/12/2026, sem custo novo, uso de banco de produção ou egress de imagens. Preflight VPS confirmou Python 3.12, DNS QA resolvido para o mesmo endereço do proxy existente, porta 8788 disponível na observação e CI 12/12 no SHA de serviço d9ff333e34650a421a4b9dcd241158e301ab79cc. O executor administrativo conectado possui escrita bloqueada em /opt, /etc e /var/lib; não contornar o sandbox. A tentativa abortou antes de criar paths.

O instalador `scripts/install_vps_visual_qa.py` deve ser executado pelo proprietário em sessão root direta, a partir do Git object revisado. Busca somente o SHA de serviço já aprovado e verifica seu blob, não muda o checkout do worker, cria conta sem login, fonte root-owned, config e stores privados, duas unidades ativas (serviço + timer de recovery) e uma unidade oneshot de recovery. Repetição só aceita instalação íntegra com escopo idêntico; nenhum overwrite de segredos ou reparo destrutivo. O diagnóstico `status` usa os mesmos parâmetros de projeto/origem e verifica a instalação, três recusas HTTP sem credencial e contagens SQLite, sem imprimir segredos.

O endpoint externo não é publicado pelo instalador. A credencial de resolver é gerada localmente; nenhuma policy de pedido ou credencial de emissão é criada até aprovação vinculada de egress e inventário. O proxy Traefik existente é compartilhado; qualquer integração de TLS precisa preservar serviços existentes, limitar caminhos e não transferir a credencial de resolução ao navegador. Listener local continua fechado à rede. Não afirmar Preview operacional pela instalação isolada; ainda são necessárias integração do backend QA remoto, egress específico, merge humano e prova real.

## Integração TLS QA — 04/12/2026

Instalação local confirmada na VPS: serviço e timer ativos, porta 8788 exclusivamente loopback, três POST sem credencial retornam HTTP 403 e recuperação executada com sucesso. O URLError final do instalador foi compatível com corrida de prontidão, agora há espera curta e limitada sem repetir provisionamento. Arquivos privados continuam inacessíveis ao conector restrito.

Preflight real: Docker 29.1.5, Traefik 3.6.7 no container n8n-traefik-1, Docker discovery opt-in, entrypoint websecure e resolver mytlschallenge com TLS challenge, n8n health HTTP 200; o host qa-visual.srv1319424.hstgr.cloud resolve, porém apresenta certificado padrão inválido. O serviço de socket systemd está disponível. A imagem oficial NGINX unprivileged foi consultada no registry e fixada no digest amd64, não em tag flutuante.

`scripts/install_vps_visual_qa_edge.py install` é procedimento root do proprietário (não executar para contornar MCP). Mantém a autoridade no localhost, systemd-socket-proxyd limitado a loopback e socket UNIX com grupo dedicado, relay NGINX sem privilégios ou portas publicadas, bridge interna exclusiva e apenas Traefik como outro peer. Roteamento por host + POST + três caminhos exatos; limite de corpo 96.000 bytes, timeouts, sem logs de request, sem volume de credenciais ou docker.sock. Usa o Docker provider e ACME existentes, sem editar compose/config do n8n ou reiniciar Traefik. A verificação exige TLS público válido, 403 da própria autoridade para as três rotas, negativa de outros caminhos/métodos e health do n8n. Nunca usa TLS inseguro. Repetir status se certificado ainda estiver em emissão; instalação parcial exige inspeção, sem overwrite. Se o container Traefik for recriado, `reconcile-network` verifica a identidade e restaura apenas a conexão faltante ao bridge QA; não reinicia serviços.

O edge não cria política de pedido, não faz chamadas pagas nem aprova egress. Não compartilhar a credencial de resolução com código candidato ou browser. O adaptador deve residir em backend QA independente e confiável; a aplicação candidata recebe apenas contexto/dados sintéticos, sem credenciais privilegiadas. Para a primeira jornada real, a Factory deve planejar a integração QA específica do produto e capturar o Preview exato após autorização de escopo/egress. Não modificar piloto manualmente nem usar uma jornada antiga sem inventário congelado.
