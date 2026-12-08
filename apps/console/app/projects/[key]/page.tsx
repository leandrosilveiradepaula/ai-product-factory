import {cookies} from "next/headers";
import {redirect} from "next/navigation";
import {notFound} from "next/navigation";
import {revalidatePath} from "next/cache";
import {getProjectContinuationContext,getProjectContinuationHistory,getProjectDatabases,getProjectDetail,getProjectExecutionTeamPlan,getProjectGitHubAccess,getProjectOperations,getProjectStateContext,requestProjectGitHubRecheck,enqueueProjectReconciliation,getProjectExecutionControl,commandProjectExecution,getProjectWorkObservation,getProjectRecoveryEligibility,restartBlockedProjectWork,getPortfolioOverview,getHumanGates} from "../../../lib/control-plane";
import {projectWorkFocus,projectCandidateTaskIds,projectWorkObservation,portfolioPendingReason} from "../../../lib/operational-health-inventory";
import {getCurrentFactoryCertificate,getPublicProjectMainCommit} from "../../../lib/factory-certification";
import {isSupabaseOAuthConfigured} from "../../../lib/supabase-oauth";
import {getGitHubAppStatus} from "../../../lib/github-app";
import {RepositoryLinkForm} from "./repository-link-form";
import {ProjectControlForm} from "./control-confirm";
import {getProjectControlWakeStatus} from "../../../lib/project-control-wake-outbox";
import {requireConsoleOperator} from "../../../lib/auth-server";
import {ActionLink,EmptyState,humanizeStatus,MetricCard,PageHeader,SectionHeader,StatusPill} from "../../ui";
import {ProductWorkspaceCanvas} from "./workspace-canvas";

const stages=["discovery","specification","planning","implementation","review","validation","preview","human_gate","release","operations"];
const stageLabels=["Descoberta","Especificação","Plano","Implementação","Revisão","Testes / Avaliações","Prévia","Aprovação","Liberação","Operação"];
// Whole-product checks are required even when an individual release is complete.
const productAuditDomains=[
 {key:"security",label:"Segurança e isolamento",next:"Revisar autenticação, autorização, limites de dados e segredos"},
 {key:"observability_operations",label:"Operação e recuperação",next:"Verificar saúde, alertas, incidentes e recuperação"},
 {key:"test_strategy",label:"Testes e E2E críticos",next:"Comprovar testes executados e fluxos essenciais"},
 {key:"product_experience",label:"Experiência e acessibilidade",next:"Verificar telas, celular, teclado e estados"},
 {key:"documentation",label:"Documentação e rollback",next:"Conferir configuração, operação e reversão"},
 {key:"functional_completeness",label:"Completude funcional",next:"Reconciliar requisitos, funcionalidades e dívida herdada"},
] as const;
const macroStages=[
 {label:"Entender",detail:"Descoberta e especificação",members:["discovery","specification"]},
 {label:"Planejar",detail:"Plano técnico e backlog",members:["planning"]},
 {label:"Construir",detail:"Implementação e revisão",members:["implementation","review"]},
 {label:"Validar",detail:"Testes, avaliações e prévia",members:["validation","preview"]},
 {label:"Liberar",detail:"Aprovação, release e operação",members:["human_gate","release","operations"]},
];
function macroStageIndex(stage:string){return macroStages.findIndex(item=>item.members.includes(stage))}
function display(value:unknown){return typeof value==="string"?value:JSON.stringify(value)}
function nextAction(stage:string,hasPendingDatabase:boolean,observation:Parameters<typeof projectWorkFocus>[0]["observation"],pendingCount:number|null,gateCount:number|null,projectKey:string){
 const focus=projectWorkFocus({observation,pendingCount,gateCount,hasPendingDatabase,projectKey});
 if(focus)return focus;
 if(stage==="operations")return {title:"Verificar a prontidão global do produto",body:"A etapa registrada é Operação; um release concluído não certifica o sistema inteiro. Consulte a avaliação atual, sem inferir uma execução em andamento.",href:"#product-readiness",label:"Revisar prontidão"};
 return {title:"Sem execução ativa",body:"Nenhuma execução ativa ou pendência técnica foi confirmada nesta consulta. Para registrar trabalho novo, use Solicitar alteração.",href:"/projects/"+encodeURIComponent(projectKey)+"/request",label:"Solicitar alteração"};
}

function controlNextAction(state:string){
 switch(state){
  case "draft":
   return {title:"Projeto cadastrado, aguardando seu início",body:"Nenhuma tarefa de desenvolvimento foi iniciada pelo cadastro. Use Iniciar projeto quando decidir colocar o trabalho em execução.",href:"#project-control",label:"Ver controle do projeto"};
  case "paused":
   return {title:"Projeto pausado por você",body:"Novas execuções estão bloqueadas e a fila foi preservada. Você pode retomar o trabalho quando desejar, mantendo os gates existentes.",href:"#project-control",label:"Retomar quando quiser"};
  case "stopped":
   return {title:"Projeto parado por você",body:"Nenhuma execução nova está autorizada. As tarefas pendentes continuam registradas; reiniciar depende de seu comando explícito.",href:"#project-control",label:"Ver opção de reiniciar"};
  case "pausing":
   return {title:"Pausa sendo concluída",body:"A Factory não aceita novas execuções para este projeto. Os trabalhos já assumidos podem finalizar antes de o estado mudar para Pausado.",href:"#project-control",label:"Acompanhar pausa"};
  case "stopping":
   return {title:"Parada sendo concluída",body:"A Factory não aceita novas execuções para este projeto. Trabalhos já assumidos podem finalizar antes de o estado mudar para Parado. A fila não é descartada.",href:"#project-control",label:"Acompanhar parada"};
  case "unavailable":
   return {title:"Controle de execução indisponível",body:"Por segurança, nenhum comando foi liberado. Aguarde o Control Plane voltar a responder com um estado válido.",href:"#project-control",label:"Ver diagnóstico"};
  default:return null;
 }
}

const controlMessages:Record<string,{status:"success"|"attention";message:string}>={
 requested:{status:"success",message:"Comando salvo. A Factory recebeu um sinal para verificar o estado e a fila, sem dispensar os gates de execução."},
 delayed:{status:"attention",message:"Comando salvo, mas não foi possível solicitar a verificação imediata. A próxima execução agendada poderá reconciliar o estado."},
 recorded:{status:"success",message:"Comando salvo no Control Plane. Nenhuma nova execução foi iniciada por esta confirmação."},
};

const supabaseMessages:Record<string,{status:string;message:string}>={
 connected:{status:"success",message:"Supabase conectado e acesso somente leitura verificado."},
 oauth_invalid:{status:"failed",message:"A autorização do Supabase expirou ou não corresponde ao fluxo iniciado. Tente conectar novamente."},
 control_plane_unavailable:{status:"failed",message:"O Control Plane não estava disponível para concluir a conexão."},
 project_lookup_failed:{status:"failed",message:"Não foi possível localizar o projeto durante a conexão com o Supabase."},
 project_missing:{status:"failed",message:"O projeto não foi encontrado durante a conexão com o Supabase."},
 lookup_failed:{status:"failed",message:"Não foi possível localizar o vínculo de banco durante a conexão."},
 project_ref_missing:{status:"failed",message:"O vínculo do Supabase não possui project_ref válido."},
 verification_failed:{status:"failed",message:"A autorização retornou, mas a verificação do acesso não foi concluída. Nenhuma ampliação de permissão foi aplicada."},
};

const githubAppMessages:Record<string,{status:string;message:string}>={
 registered:{status:"success",message:"GitHub App da Factory registrada. Agora instale a App no repositório desejado e verifique o acesso."},
 installed:{status:"attention",message:"O GitHub informou uma instalação/atualização. A Factory ainda valida a instalação pelo próprio GitHub antes de confiar nela."},
 verified:{status:"success",message:"GitHub App verificada para este projeto com token temporário e capacidades mínimas."},
 blocked:{status:"failed",message:"A GitHub App foi encontrada, mas não possui todas as capacidades mínimas exigidas para este projeto."},
 manifest_invalid:{status:"failed",message:"O retorno do registro da GitHub App não corresponde ao fluxo iniciado. Nenhum segredo foi salvo."},
 registration_failed:{status:"failed",message:"Não foi possível concluir o registro da GitHub App. Nenhum segredo foi exposto ao navegador."},
 verification_failed:{status:"failed",message:"Não foi possível verificar a instalação da GitHub App para este projeto."},
};

const repoLinkMessages:Record<string,{status:string;message:string}>={
 linked:{status:"success",message:"Repositório privado vinculado; permissões da GitHub App verificadas pelo servidor."},
 not_ready:{status:"attention",message:"Ainda não foi possível validar o repositório privado, a branch main e as permissões da GitHub App. Crie o repositório com README e autorize a App antes de tentar novamente."},
 already_bound:{status:"failed",message:"O repositório já está associado a outro projeto ou este projeto possui outro vínculo. Nenhuma alteração foi feita."},
 not_eligible:{status:"failed",message:"A vinculação está disponível apenas para projetos novos ativos."},
 verify_pending:{status:"attention",message:"O repositório foi encontrado, mas a verificação final ainda não foi concluída. Consulte o estado GitHub abaixo ou tente verificar novamente."},
 unavailable:{status:"failed",message:"O Control Plane não conseguiu registrar o vínculo. Nenhuma execução paga foi solicitada."},
};

const githubCapabilityLabels:Record<string,string>={
 metadata_read:"Repositório conectado",
 contents_read:"Leitura do código",
 contents_write:"Criar branch / commit",
 issues_read:"Issues · leitura",
 issues_write:"Issues · escrita",
 pull_requests_read:"Pull Requests · leitura",
 pull_requests_write:"Pull Requests · escrita",
 actions_read:"Actions / logs",
 commit_statuses_read:"Commit Statuses",
 checks_read:"Checks API · leitura",
 ci_evidence_read:"Checks / evidência de CI",
};
function githubCapabilityLabel(status:string){return status==="verified"?"Verificado":status==="missing"?"Permissão faltando":status==="unverified"?"Ainda não verificado":humanizeStatus(status)}
async function controlProject(formData:FormData){
 "use server";
 const key=String(formData.get("project_key")||"");
 if(!/^[a-z0-9][a-z0-9-]{0,63}$/.test(key))throw new Error("Projeto inválido.");
 const cmd=String(formData.get("command")||"");
 const rawVersion=formData.get("version");
 if(typeof rawVersion!=="string"||!/^(0|[1-9][0-9]*)$/.test(rawVersion))throw new Error("Versão do projeto inválida.");
 const version=Number(rawVersion);
 const id=String(formData.get("command_id")||"");
 if(!["start","pause","resume","stop","restart"].includes(cmd))throw new Error("Comando não permitido.");
 const result=await commandProjectExecution(key,cmd as "start"|"pause"|"resume"|"stop"|"restart",version,id);
 revalidatePath("/projects/"+key);
 const notice=result.wakeStatus==="requested"?"requested":result.wakeStatus==="not_needed"?"recorded":"delayed";
 redirect("/projects/"+key+"?control="+notice);
}
async function restartBlockedWork(formData:FormData){
 "use server";
 const key=String(formData.get("project_key")||"");
 const version=String(formData.get("version")||"");
 const id=String(formData.get("command_id")||"");
 if(!/^[a-z0-9][a-z0-9-]{0,63}$/.test(key)||!/^(0|[1-9][0-9]*)$/.test(version))throw new Error("Comando inválido.");
 const result=await restartBlockedProjectWork(key,Number(version),id);
 revalidatePath("/projects/"+key);
 redirect("/projects/"+key+"?control="+(result.wakeStatus==="requested"?"requested":result.wakeStatus==="not_needed"?"recorded":"delayed"));
}
async function reconcileProject(formData:FormData){
 "use server";
 const projectKey=String(formData.get("project_key")||"");
 if(!projectKey)throw new Error("Projeto inválido para reconciliação.");
 const result=await enqueueProjectReconciliation(projectKey);
 revalidatePath("/projects/"+projectKey);
 redirect("/projects/"+projectKey+"?reconciliation="+(result.created?"enqueued":"already_active"));
}
async function requestGitHubRecheck(formData:FormData){
 "use server";
 const projectId=String(formData.get("project_id")||"");
 const projectKey=String(formData.get("project_key")||"");
 if(!projectId||!projectKey)throw new Error("Projeto inválido para revalidação GitHub.");
 await requestProjectGitHubRecheck(projectId);
 revalidatePath("/projects/"+projectKey);
}

function productWorkerBlockerMessage(reason:string){
 const reasons:Record<string,string>={
  model_disabled:"Modelo principal desabilitado na configuração do GitHub Actions. A tarefa permanece preservada, sem consumo de API.",
  primary_auth_missing:"Autenticação do modelo principal indisponível ou incompleta no runner.",
  budget_not_configured:"Orçamento ou reserva por chamada ausente ou inválida.",
  cost_ledger_unavailable:"Não foi possível verificar com segurança o ledger de custos da Factory.",
  paid_cost_unknown:"O ledger contém custo pago desconhecido; nenhuma nova execução paga é permitida.",
  budget_exhausted:"Saldo do orçamento interno insuficiente para a reserva obrigatória.",
 };
 return reasons[reason]||"Motivo de bloqueio não reconhecido.";
}

export default async function Project({params,searchParams}:{params:Promise<{key:string}>;searchParams:Promise<{supabase?:string;github_app?:string;setup_action?:string;reconciliation?:string;wake_recovery?:string;repo_link?:string;control?:string;continuation?:string}>}){
 const [{key},query,operator]=await Promise.all([params,searchParams,requireConsoleOperator()]);
 const installReturned=query.github_app==="installed"||query.setup_action==="install"||query.setup_action==="update";
 const jar=installReturned?await cookies():null;
 const installProject=jar?.get("factory_github_app_install_project")?.value||"";
 const installPending=operator.role==="admin"&&installReturned&&installProject===key&&/^[a-z0-9][a-z0-9-]{0,63}$/.test(key);
 const p=await getProjectDetail(key);if(!p)notFound();
 const [ops,state,databases,teamPlan,githubAccess,githubAppStatus,continuation,continuationHistory,executionControl]=await Promise.all([getProjectOperations(p.id),getProjectStateContext(p.id),getProjectDatabases(p.id),getProjectExecutionTeamPlan(p.id),getProjectGitHubAccess(p.id,p.repository),getGitHubAppStatus(),getProjectContinuationContext(p.id),getProjectContinuationHistory(p.id),getProjectExecutionControl(p.id)]);
 const [observedWork,recoveryEligibility,portfolio,gateRows,factoryCertificate,publicMain]=await Promise.all([
  getProjectWorkObservation(projectCandidateTaskIds(p.tasks)),getProjectRecoveryEligibility(p.id),
  getPortfolioOverview().catch(()=>null),getHumanGates(100,true).catch(()=>null),
  p.key==="ai-product-factory"?getCurrentFactoryCertificate():Promise.resolve(null),
  p.key!=="ai-product-factory"?getPublicProjectMainCommit(p.repository):Promise.resolve(null),
 ]);
 const projectInventory=portfolio?.projects.find(item=>item.id===p.id&&item.key===p.key)||null;
 const workObservation=projectWorkObservation(observedWork,projectInventory,p.tasks.length,executionControl.state);
 const pendingTasks=projectInventory?.pendingTasks??null;
 const pendingCount=pendingTasks?.length??null;
 const gateCount=gateRows&&gateRows.length<100&&!gateRows.some(g=>!g.projectKey)
  ?gateRows.filter(g=>g.projectKey===p.key&&g.status==="pending"&&g.actionable).length:null;
 const currentMain=factoryCertificate?.sha??publicMain;
 const historicalAssessmentMatches=Boolean(!factoryCertificate&&currentMain&&p.productReadiness.assessedCommit===currentMain);
 const currentReadinessReady=factoryCertificate?factoryCertificate.state==="certified":historicalAssessmentMatches&&p.productReadiness.ready;
 const currentReadinessFailed=historicalAssessmentMatches&&!p.productReadiness.ready;
 const readinessLabel=currentReadinessReady?"Avaliação atual aprovada":currentReadinessFailed?"Produto não pronto no SHA atual":"Avaliação atual não comprovada";
 const oauthReady=isSupabaseOAuthConfigured();
 const hasPendingDatabase=databases.some(db=>db.status==="pending_access");
 const observedBlocker=p.pendingRun&&p.wakeEvidence?.blockerCode?p.wakeEvidence.blockerCode:null;
 const canRecover=executionControl.state==="running"&&recoveryEligibility.status==="eligible";
 const recoveryReceipt=recoveryEligibility.receipt;
 const focusedControlAction=canRecover?{
  title:"Retomar desenvolvimento interrompido",
  body:"O trabalho original está preservado. Reiniciar recupera a etapa elegível sem criar outro desenvolvimento.",
  href:"#project-control",label:"Reiniciar desenvolvimento",
 }:controlNextAction(executionControl.state);
 const controlWake=await getProjectControlWakeStatus(p.id);
 const action=focusedControlAction|| (observedBlocker?{
   title:observedBlocker==="budget_exhausted"?"Execução pausada: limite do modelo atingido":"Execução pausada: dependência do modelo",
   body:productWorkerBlockerMessage(observedBlocker)+" O trabalho permanece preservado na fila; nenhum novo run precisa ser criado.",
   href:observedBlocker==="budget_exhausted"?"/usage":"/configuration",
   label:observedBlocker==="budget_exhausted"?"Ver orçamento e uso":"Ver configuração",
 }:!p.repository&&p.kind==="greenfield"?{
  title:"Vincular repositório GitHub",
  body:"O projeto possui planejamento, mas precisa de um repositório privado autorizado pela GitHub App para iniciar a implementação. O orçamento do modelo permanece independente.",
  href:"#repository-setup",label:"Preparar repositório",
 }:nextAction(p.stage,hasPendingDatabase,workObservation,pendingCount,gateCount,p.key));
 const currentMacro=macroStageIndex(p.stage);
 const supabaseNotice=query.supabase?supabaseMessages[query.supabase]:undefined;
 const githubAppNotice=query.github_app?githubAppMessages[query.github_app]:undefined;
 const repositoryNotice=query.repo_link?repoLinkMessages[query.repo_link]:undefined;
 const controlNotice=query.control?controlMessages[query.control]:undefined;
 const continuationNotice=query.continuation==="requested"?"Pedido registrado e acionamento solicitado ao GitHub. O worker ainda precisa assumir a execução.":query.continuation==="delayed"?"Pedido registrado, mas não foi possível confirmar o acionamento imediato. A execução continua na fila.":query.continuation==="recorded"?"Pedido registrado sem iniciar o projeto pausado/parado. Retomar exige comando explícito.":query.continuation==="replayed"?"Pedido já registrado anteriormente; nenhuma execução duplicada foi criada.":undefined;
 const reconciliationNotice=query.reconciliation==="enqueued"?"Reconciliação enfileirada. A Factory vai atualizar o estado do projeto antes de planejar o trabalho restante.":query.reconciliation==="already_active"?"Já existe uma reconciliação ativa para este projeto; nenhuma duplicata foi criada.":undefined;
 const previewPolicy=p.previewPolicy;
 const previewConfigured=Boolean(previewPolicy&&(previewPolicy.required!==null||previewPolicy.provider||previewPolicy.mode));
 const humanActionNeeded=Boolean(["draft","paused","stopped","unavailable"].includes(executionControl.state)
   ||observedBlocker||hasPendingDatabase||(!p.repository&&p.kind==="greenfield")||(gateCount!==null&&gateCount>0));
 const integrationNeedsAttention=!previewConfigured||(githubAccess!==null&&githubAccess.status!=="ready");
 return <>
  {installPending?<div className="card noticeCard" role="status">
   <span>O GitHub retornou da instalação de {p.key}. Confirme a verificação das capacidades antes de considerar o acesso pronto.</span>
   <form method="POST" action="/api/integrations/github-app/verify">
    <input type="hidden" name="project" value={p.key}/>
    <button className="primary" type="submit">Verificar acesso da GitHub App</button>
   </form>
  </div>:null}
  <PageHeader eyebrow="Projeto" title={p.name} subtitle={p.repository||p.key} actions={<>{executionControl.state==="running"?<ActionLink href={"/projects/"+p.key+"/request"} variant={humanActionNeeded||canRecover?"secondary":"primary"}>Solicitar alteração</ActionLink>:null}<details className="projectMoreActions"><summary>Mais opções</summary><div className="projectMoreActionsMenu"><ActionLink href="/queue">Ver fila de trabalho</ActionLink>{p.kind==="existing"&&executionControl.state==="running"?<form action={reconcileProject}><input type="hidden" name="project_key" value={p.key}/><button type="submit" className="linkButton">Reconciliar projeto</button></form>:null}</div></details></>}/>
  <nav className="projectWorkspaceTabs" aria-label="Áreas do workspace do produto">
   <a href="#project-control">Visão geral</a><a href="#workspace-canvas-title">Canvas</a><a href="#technical-pendencies">Requisitos</a><a href="#preview-policy">Entregas</a><a href="#project-history">Histórico</a><a href="#project-integrations">Configurações</a>
  </nav>
  <section className="section" id="project-control" aria-label="Controle de execução do projeto" data-control-state={executionControl.state} data-work-observation={workObservation} data-recovery-eligibility={recoveryEligibility.status}>
   <div className="card denseStack"><strong>Execução do projeto: {executionControl.state==="draft"?"Não iniciado":executionControl.state==="running"?(workObservation==="running"?"Desenvolvendo":workObservation==="recorded"?"Pedido na fila":canRecover?"Desenvolvimento interrompido":workObservation==="idle"?"Sem execução ativa":"Execução não verificável"):executionControl.state==="pausing"?"Pausando":executionControl.state==="paused"?"Pausado":executionControl.state==="stopping"?"Parando":executionControl.state==="unavailable"?"Aguardando ativação segura":"Parado"}</strong>
    <p>{workObservation==="running"?"Existe trabalho assumido por um worker.":workObservation==="recorded"?"O pedido foi registrado, mas ainda não foi assumido.":workObservation==="unavailable"?"O estado do worker não pôde ser confirmado.":"Nenhuma execução ativa foi comprovada nesta consulta."}</p>
    <div className="actions">{([
     ["draft","start","Iniciar projeto"],["running","pause","Pausar"],["running","stop","Parar"],
     ["pausing","stop","Parar"],["paused","resume","Retomar"],["paused","stop","Parar"],["stopped","restart","Reiniciar"],
     ["running","restart","Reiniciar"]
    ] as const).filter(([state,command])=>state===executionControl.state&&(command!=="restart"||state==="stopped"||recoveryEligibility.status==="eligible")).map(([,command,label])=>
      <ProjectControlForm key={command} projectKey={p.key} command={command}
        version={executionControl.version} label={label} recovery={command==="restart"&&executionControl.state==="running"} action={command==="restart"&&executionControl.state==="running"?restartBlockedWork:controlProject}/>
    )}</div>
    {canRecover?<p role="status">A Factory encontrou uma etapa recuperável. O comando Reiniciar preserva a jornada e as decisões anteriores.</p>:null}
    {recoveryReceipt?<p role="status" data-recovery-receipt={recoveryReceipt.status}>{recoveryReceipt.historical?"Histórico de retomada: ":"Última retomada: "}{({queued:"Solicitação registrada; ainda não assumida",recovering:"Etapa em recuperação com execução confirmada",completed:"Etapa de recuperação concluída",blocked:"Recuperação interrompida"})[recoveryReceipt.status]}. Isso não significa aprovação de release.</p>:null}
    {recoveryEligibility.reason==="previous_recovery_requires_new_evidence"?<p role="status">A tentativa de recuperação anterior precisa de nova evidência antes de ser repetida.</p>:null}
    {["journey_requires_specialized_recovery","journey_checkpoint_not_unique","journey_checkpoint_lineage_invalid","journey_checkpoint_incomplete","ambiguous_recovery_target"].includes(recoveryEligibility.reason||"")?<p role="status">O trabalho está preservado, mas exige diagnóstico técnico antes de ser retomado. Nenhum reinício automático foi autorizado.</p>:null}
    {controlWake?<p role="status">Acionamento: {controlWake.status==="dispatched"?"Sinal aceito pelo GitHub":controlWake.status==="observed"?"Scheduler observou o pedido":controlWake.status==="pending"?"Nova tentativa agendada":controlWake.status==="claimed"?"Tentativa em andamento":controlWake.status==="suppressed"?"Invalidado por pausa/parada":controlWake.status==="exhausted"?"Tentativas esgotadas":"Aguardando"} · tentativas {controlWake.attempts}. Isto não comprova execução de modelo ou conclusão da tarefa.</p>:null}
     {executionControl.state==="unavailable"?<p role="alert">O controle de execução não está disponível. Nenhum comando foi liberado; verifique a ativação da migração e as permissões do Control Plane.</p>:null}
    {["pausing","stopping"].includes(executionControl.state)?<p role="status">Aguardando conclusão segura dos trabalhos em andamento. Nenhuma tarefa nova deve ser iniciada.</p>:null}
   </div>
  </section>
  {controlNotice?<div className={controlNotice.status==="success"?"card noticeCard success":"card noticeCard"} role="status"><StatusPill status={controlNotice.status}/><span>{controlNotice.message}</span></div>:null}
  {continuationNotice?<div className="card noticeCard" role="status"><StatusPill status="queued" label="Pedido registrado"/><span>{continuationNotice}</span></div>:null}
  {supabaseNotice?<div className={supabaseNotice.status==="success"?"card noticeCard success":"card noticeCard danger"} role="status"><StatusPill status={supabaseNotice.status}/><span>{supabaseNotice.message}</span></div>:null}
  {reconciliationNotice?<div className="card noticeCard success" role="status"><StatusPill status="success"/><span>{reconciliationNotice}</span></div>:null}
  {githubAppNotice?<div className={githubAppNotice.status==="success"?"card noticeCard success":githubAppNotice.status==="attention"?"card noticeCard":"card noticeCard danger"} role="status"><StatusPill status={githubAppNotice.status}/><span>{githubAppNotice.message}</span></div>:null}
  {repositoryNotice?<div className={repositoryNotice.status==="success"?"card pendingProjectNotice success":repositoryNotice.status==="attention"?"card pendingProjectNotice":"card pendingProjectNotice danger"} role="status"><strong>Repositório GitHub:</strong><p>{repositoryNotice.message}</p></div>:null}
  {!p.repository&&p.kind==="greenfield"?<section className="section" id="repository-setup">
   <SectionHeader title="Preparar repositório para implementação" action={<StatusPill status="attention" label="Ação administrativa"/>}/>
   <div className="card denseStack">
    <p>Este projeto precisa de um repositório GitHub próprio antes de receber issues, branches e código. A Factory não criará repositórios usando credenciais que não possua, nem ampliará a instalação da GitHub App sem sua autorização.</p>
    <p><strong>Nome sugerido:</strong> <code>{p.key}</code>. Escolha a conta ou organização que controla o projeto; não existe proprietário GitHub pré-definido. Crie o repositório <strong>privado</strong>, com README e branch <code>main</code>.</p>
    <div className="actions">
     <a className="linkButton primary" href={"https://github.com/new?name="+encodeURIComponent(p.key)+"&visibility=private"} target="_blank" rel="noreferrer">1. Criar repositório privado no GitHub</a>
     <a className="linkButton" href="https://github.com/settings/installations" target="_blank" rel="noreferrer">2. Autorizar repositório na GitHub App</a>
    </div>
    {operator.role==="admin"?<RepositoryLinkForm projectKey={p.key}/>:<p className="muted">Somente um administrador pode concluir a vinculação.</p>}
    <p className="muted">O servidor exige repositório privado, identidade exata, branch inicializada e token temporário com permissões de implementação. Esta ação não inicia modelos pagos nem libera merge automático.</p>
   </div>
  </section>:null}
  {query.wake_recovery?<div className="card noticeCard" role="status"><strong>Recuperação do worker:</strong> {query.wake_recovery==="requested"?"Solicitação aceita pelo GitHub; aguarde a execução real.":query.wake_recovery==="cooldown"?"Já houve uma tentativa recente. Aguarde pelo menos 15 minutos.":query.wake_recovery==="unconfigured"?"A integração de disparo não está configurada para a Factory.":query.wake_recovery==="not_eligible"?"Não foi encontrada uma execução inicial pendente elegível.":query.wake_recovery==="failed"?"Falha no acionamento. A tarefa continua preservada.":"Não foi possível verificar a recuperação."}</div>:null}
  {p.pendingRun&&(p.stage==="discovery"||!observedBlocker)?<div className="card pendingProjectNotice" role="status">
   <div className="badgeLine"><StatusPill status="queued" label="Aguardando execução"/><strong>{p.stage==="discovery"?"Descoberta ainda não iniciada":"Reconciliação aguardando o worker"}</strong></div>
   <p>O Control Plane preservou a execução <code>{p.pendingRun.id.slice(0,8)}</code>, ainda com {p.pendingRun.attemptCount} tentativas. Registrar o pedido não significa que um worker já iniciou o processamento.</p>
   {p.wakeEvidence?.wakeStatus==="requested"?<p>O Console registrou um pedido de acionamento aceito pelo GitHub. Isso não comprova que o worker executou.</p>:p.wakeEvidence?.wakeStatus==="failed"?<p>O Console registrou falha ao solicitar o acionamento imediato. A execução permanece na fila para recuperação.</p>:p.wakeEvidence?.wakeStatus==="unconfigured"?<p>O Console não encontrou uma identidade autorizada para o acionamento imediato. A execução permanece na fila.</p>:<p>Não há evidência registrada de acionamento imediato para esta execução.</p>}
   {p.wakeEvidence?.workerObservedAt?<p>Última observação global do scheduler: {new Date(p.wakeEvidence.workerObservedAt).toLocaleString("pt-BR")}. {p.wakeEvidence.productQueueDetected?"A fila de trabalho de produto foi detectada; isso não confirma que esta execução foi assumida.":"Nenhum trabalho de produto foi indicado nessa observação."} O wake solicita o acionamento do worker existente, sem ignorar bloqueios de modelo, quota ou orçamento.</p>:<p>Ainda não existe observação do scheduler posterior ao enfileiramento.</p>}
   {p.wakeEvidence?.blockerCode?<p role="status"><strong>Bloqueio registrado para esta execução:</strong> {productWorkerBlockerMessage(p.wakeEvidence.blockerCode)} {p.wakeEvidence.blockedAt?<span className="muted">Evidência de {new Date(p.wakeEvidence.blockedAt).toLocaleString("pt-BR")}{p.wakeEvidence.workerRunId?" · Actions #"+p.wakeEvidence.workerRunId:""}. O worker não assumiu o run.</span>:null}</p>:null}
   <div className="actions"><ActionLink href="/runs">Ver execuções</ActionLink>{operator.role==="admin"?<form method="POST" action="/api/projects/wake-recovery"><input type="hidden" name="project_key" value={p.key}/><button className="linkButton" type="submit">{p.stage==="discovery"?"Iniciar desenvolvimento":"Solicitar recuperação do worker"}</button></form>:null}</div>
  </div>:null}
  {p.pendingRun&&p.stage!=="discovery"&&observedBlocker?<div className="card pendingProjectNotice" role="status" aria-live="polite">
   <div className="badgeLine"><StatusPill status="blocked" label="Execução pausada"/><strong>{observedBlocker==="budget_exhausted"?"Orçamento do modelo insuficiente":"Execução aguardando dependência do modelo"}</strong></div>
   <p><strong>Motivo registrado:</strong> {productWorkerBlockerMessage(observedBlocker)} A execução <code>{p.pendingRun.id.slice(0,8)}</code> não foi assumida e permanece na fila, com {p.pendingRun.attemptCount} tentativas.</p>
   {p.wakeEvidence?.blockedAt?<p className="muted">Evidência no Control Plane em {new Date(p.wakeEvidence.blockedAt).toLocaleString("pt-BR")}{p.wakeEvidence.workerRunId?" · Actions #"+p.wakeEvidence.workerRunId:""}. Não houve chamada ao modelo nesta tentativa.</p>:null}
   <div className="actions"><ActionLink href="/usage">Ver modelos e consumo</ActionLink><ActionLink href={"/runs/"+p.pendingRun.id}>Ver execução</ActionLink></div>
  </div>:null}
  <div className="projectOrientation">
   <div>
    <div className="macroLifecycle" role="region" tabIndex={0} aria-label="Ciclo do produto em cinco macroetapas">
     {macroStages.map((item,i)=><div className={"macroStage "+(i===currentMacro?"current":"")} key={item.label}><span>Etapa {i+1}</span><strong>{item.label}</strong><small>{item.detail}</small></div>)}
    </div>
    <div className="microStageLine"><span>Última etapa registrada:</span><StatusPill status={p.stage} tone="accent"/><span className="muted">{stageLabels[stages.indexOf(p.stage)]||humanizeStatus(p.stage)}</span></div>
   </div>
   <aside className={humanActionNeeded?"nextActionCard needsHuman":"nextActionCard routine"} aria-label="Próxima etapa">
    <span className="detailLabel">{humanActionNeeded?"O que precisa da sua atenção":workObservation==="running"?"Execução observada":workObservation==="recorded"?"Pedido registrado":workObservation==="unavailable"||pendingCount===null||gateCount===null?"Estado não verificável":pendingCount>0?"Pendências técnicas":"Sem execução ativa"}</span>
    <h2>{action.title}</h2>
    <p>{action.body}</p>
    <div className="actions"><ActionLink href={action.href} variant={humanActionNeeded?"primary":"secondary"}>{action.label}</ActionLink></div>
   </aside>
  </div>
  <div className="grid compact projectPrimaryMetrics">
   <MetricCard label="Etapa do fluxo" value={currentMacro>=0?(currentMacro+1)+" de 5":"—"} note="Posição registrada, não prontidão ou release verificado."/>
   <MetricCard label="Tarefas a reconciliar" value={pendingCount===null?"—":pendingCount} note={projectInventory?projectInventory.totalTasks+" registros no histórico":"Inventário indisponível"}/>
   <MetricCard label="Histórico de evidências" value={ops.evaluations+ops.deployments} note={ops.evaluations+" avaliações · "+ops.deployments+" implantações"}/>
  </div>
  {pendingCount===null?<section className="section" id="technical-pendencies"><SectionHeader title="Requisitos e pendências"/><div className="card" role="status">Não foi possível verificar o inventário completo. Nenhum total é inferido.</div></section>:pendingCount>0?<section className="section" id="technical-pendencies">
   <SectionHeader title="Pendências técnicas" action={<span className="muted">{pendingCount} sem encerramento confirmado</span>}/>
   <div className="card denseStack">
    <p>As tarefas abaixo não são execuções em andamento. O histórico e as causas são preservados; esta tela não dispara retomadas.</p>
    <div className="compactList">{pendingTasks!.map(item=><div className="compactRow" key={item.taskId}><strong>{item.title}</strong><span>{portfolioPendingReason(item.error)}</span><div className="badgeLine"><StatusPill status={item.status}/><span className="muted">{item.legacy?"Sem jornada vinculada · ":""}{new Date(item.updatedAt).toLocaleString("pt-BR")}</span>{item.runId?<ActionLink href={"/runs/"+item.runId} variant="ghostButton">Ver execução</ActionLink>:null}</div></div>)}</div>
   </div>
  </section>:<section className="section" id="technical-pendencies"><SectionHeader title="Requisitos e pendências"/><div className="card" role="status">Nenhuma pendência técnica sem encerramento confirmado foi encontrada. Requisitos formais não estão expostos neste inventário.</div></section>}
  <section className="section" id="product-readiness"><SectionHeader title="Prontidão global do produto" action={<StatusPill status={currentReadinessReady?"verified":currentReadinessFailed?"blocked":"unverified"} label={readinessLabel}/>}/>
   <div className="card denseStack">
    <div className="badgeLine"><strong>{currentReadinessReady?"Existe avaliação aprovada para o commit principal verificado. Isso não autoriza merge de produção.":currentReadinessFailed?"A avaliação do commit principal contém impedimentos registrados.":"Não existe avaliação independente aprovada para a versão atual verificada. Auditorias anteriores não são diagnóstico atual."}</strong>{currentMain?<span className="muted mono">{currentMain.slice(0,12)}</span>:null}</div>
    {factoryCertificate?.state==="certified"?<p>19 de 19 critérios aprovados no commit atual da Factory.</p>:null}
    {currentReadinessFailed&&p.productReadiness.blockers.length?<div><span className="detailLabel">Impedimentos da avaliação do SHA atual</span><ul>{p.productReadiness.blockers.map((item,i)=><li key={i}>{item}</li>)}</ul></div>:null}
     <div className="readinessDomainChecklist" role="list" aria-label="Domínios exigidos para a prontidão global">
      {productAuditDomains.map(domain=><div className="readinessDomain" role="listitem" key={domain.key}>
       <div className="readinessDomainHeading"><strong>{domain.label}</strong><StatusPill status={currentReadinessReady?"verified":"attention"} label={currentReadinessReady?"Avaliado no SHA atual":"Comprovação atual pendente"}/></div>
       <p>{domain.next}.</p>
      </div>)}
     </div>
     <p className="readinessDomainDisclaimer">Os seis domínios são obrigatórios. Sem avaliação global independente para o SHA atual, nenhuma aprovação é inferida de CI, release ou existência de arquivos. Esta consulta não inicia tarefas nem modelos.</p>
     <div className="actions"><ActionLink href="/evals" variant="ghostButton">Examinar avaliações</ActionLink><ActionLink href="/deployments" variant="ghostButton">Examinar implantações</ActionLink></div>
    <details className="readinessEvidence"><summary>{historicalAssessmentMatches?"Ver detalhes da avaliação do SHA atual":"Ver última auditoria registrada (histórico)"}</summary>
    <div className="badgeLine"><strong>{p.productReadiness.ready?"Auditoria aprovada no SHA registrado":p.productReadiness.status==="not_assessed"?"Nenhuma auditoria registrada":"Produto não pronto na auditoria registrada"}</strong>{p.productReadiness.assessedCommit?<span className="muted mono">{p.productReadiness.assessedCommit.slice(0,12)}</span>:null}{p.productReadiness.createdAt?<span className="muted">avaliado em {new Date(p.productReadiness.createdAt).toLocaleString("pt-BR")}</span>:null}</div>
    <p className="muted">Isso não comprova que o HEAD atual permanece igual nem libera produção.</p>
    {p.productReadiness.blockers.length?<div><span className="detailLabel">Impedimentos registrados naquela avaliação</span><ul>{p.productReadiness.blockers.map((item,i)=><li key={i}>{item}</li>)}</ul></div>:null}
    {Object.keys(p.productReadiness.domains).length?<div className="detailGrid">{Object.entries(p.productReadiness.domains).map(([key,value])=><div className="detailItem" key={key}><span className="detailLabel">{humanizeStatus(key)}</span><StatusPill status={value.status} label={humanizeStatus(value.status)}/>{value.verification_state?<span className="muted">verificação · {humanizeStatus(value.verification_state)}</span>:null}{value.coverage?.length?<span className="muted">cobertura · {value.coverage.map(humanizeStatus).join(" · ")}</span>:null}{value.reason?<span className="muted">{value.reason}</span>:null}</div>)}</div>:<p className="muted" style={{margin:0}}>A Factory não infere prontidão a partir de CI, Preview, release ou ausência de issues. É necessária uma avaliação global explícita.</p>}
    <div className="badgeLine"><span className="muted">{p.productReadiness.assessmentRef||"Sem assessment_ref"}</span></div>
    </details>
   </div>
  </section>
  {continuation?<section className="section" id="latest-request"><SectionHeader title="Último pedido" action={<span className="muted">{new Date(continuation.requestedAt).toLocaleString("pt-BR")}</span>}/>
   <div className="card denseStack">
    <p style={{margin:0}}>{continuation.summary}</p>
    <div className="badgeLine"><StatusPill status="verified" label="Registrado no projeto"/><span className="muted">{continuation.attachmentCount+" anexo"+(continuation.attachmentCount===1?"":"s")}</span></div>
    {continuation.attachments.length?<div className="compactList">{continuation.attachments.map(file=><div className="compactRow" key={file.id}><strong>{file.name}</strong><div className="badgeLine"><span className="muted">{file.mimeType+" · "+(file.sizeBytes/1024/1024).toFixed(2)+" MB"}</span><a className="linkButton" href={"/api/projects/"+encodeURIComponent(p.key)+"/attachments/"+encodeURIComponent(file.id)}>Baixar</a></div></div>)}</div>:continuation.attachmentCount?<p className="muted" style={{margin:0}}>Os anexos foram registrados, mas a listagem privada não está disponível neste momento.</p>:null}
   </div>
  </section>:null}
  {continuationHistory.length>1?<details className="projectTechnicalDetails">
   <summary><span><strong>Pedidos anteriores</strong><small>Histórico durável registrado pela Factory.</small></span><span className="muted">{continuationHistory.length-1} pedido{continuationHistory.length===2?"":"s"} anterior{continuationHistory.length===2?"":"es"}</span></summary>
   <div className="projectTechnicalBody"><div className="timeline">{continuationHistory.slice(1).map(item=><div className="timelineItem" key={item.id}><div className="badgeLine"><strong>{item.summary}</strong><span className="muted">{new Date(item.requestedAt).toLocaleString("pt-BR")}</span></div><div className="timelineMeta"><span>{item.attachmentCount+" anexo"+(item.attachmentCount===1?"":"s")}</span></div></div>)}</div></div>
  </details>:null}
  <details className="projectTechnicalDetails projectIntegrations" id="project-integrations" open={integrationNeedsAttention}>
   <summary><span><strong>Configurações e integrações</strong><small>Política de Preview e acesso ao GitHub. Pendências permanecem visíveis.</small></span><span className="muted">{integrationNeedsAttention?"Precisa de verificação":"Configuradas · ver detalhes"}</span></summary>
   <div className="projectTechnicalBody">
  <section className="section" id="preview-policy"><SectionHeader title="Prévia · política do projeto" action={<StatusPill status={previewPolicy?.required===false?"not_applicable":previewConfigured?"verified":"blocked"} label={previewPolicy?.required===false?"Não aplicável":previewConfigured?"Configurada":"Pendente"}/>}/>
   <div className="card denseStack">
    {previewConfigured?<><div className="detailGrid">
     <div className="detailItem"><span className="detailLabel">Provedor</span><strong>{previewPolicy?.provider==="vercel"?"Vercel":previewPolicy?.provider||"Definido por política"}</strong></div>
     <div className="detailItem"><span className="detailLabel">Modo</span><strong>{previewPolicy?.required===false?"Preview não requerido":previewPolicy?.mode==="github"?"Integração GitHub":previewPolicy?.mode||"Política por caminhos"}</strong></div>
    </div>
    <p className="muted" style={{margin:0}}>{previewPolicy?.required===false?(previewPolicy.reason||"A política explícita deste projeto declara Preview não aplicável."):"A Factory só considera a Prévia pronta quando a política explícita e as evidências do candidato forem verificadas."}</p>
    {previewPolicy?.evidenceSource?<div className="badgeLine"><span className="pill accent">Evidência</span><span className="muted">{previewPolicy.evidenceSource}{previewPolicy.evidenceCommit?" · "+previewPolicy.evidenceCommit.slice(0,12):""}</span></div>:null}</>:<>
     <div className="badgeLine"><StatusPill status="blocked" label="Fail-closed"/><strong>Nenhuma política explícita de Preview foi verificada.</strong></div>
     <p className="muted" style={{margin:0}}>Projetos importados não caem silenciosamente no modo Vercel API e a Factory nunca presume que Preview é dispensável. O preflight do GitHub pode confirmar uma integração Vercel existente e registrar automaticamente o modo GitHub; sem evidência, a etapa permanece bloqueada.</p>
     <div className="actions"><a className="linkButton" href="#github-access">Ver acesso GitHub e revalidar</a></div>
    </>}
   </div>
  </section>
  {githubAccess?<section className="section" id="github-access"><SectionHeader title="GitHub · acesso do projeto" action={<div className="badgeLine"><StatusPill status={githubAccess.status} label={githubAccess.status==="ready"?"Pronto":githubAccess.status==="partial"?"Parcial":githubAccess.status==="blocked"?"Bloqueado":"Aguardando verificação"}/><span className="muted">{githubAccess.lastVerifiedAt?"verificado em "+new Date(githubAccess.lastVerifiedAt).toLocaleString("pt-BR"):"sem preflight registrado"}</span></div>}/>
   <div className="card denseStack">
    <div className="panelHeading"><div><strong>{githubAccess.repository}</strong><div className="muted">Autenticação operacional: {githubAccess.authMode==="github_app"?"GitHub App":githubAccess.authMode==="native_github_token"?"token nativo do workflow":"token fine-grained"}</div></div><StatusPill status={githubAccess.status}/></div>
    <div className="table">
     <div className="tableRow tableHeader"><span>Capacidade</span><span>Necessária</span><span>Estado</span><span>Ação</span></div>
     {githubAccess.capabilities.map(cap=><div className="tableRow" key={cap.key}><strong>{githubCapabilityLabels[cap.key]||cap.key}</strong><span>{cap.required?"Sim":"Não"}</span><StatusPill status={cap.status} label={githubCapabilityLabel(cap.status)}/><span className="muted">{cap.status==="verified"?"nenhuma":cap.status==="missing"?"corrigir permissão":"revalidar acesso"}</span></div>)}
     <div className="tableRow"><strong>Release humano</strong><span>Separado</span><StatusPill status={githubAccess.releaseHuman.enabled?"verified":"blocked"} label={githubAccess.releaseHuman.enabled?"Habilitado":"Bloqueado"}/><span className="muted">{githubAccess.releaseHuman.reason||"merge somente por ação humana explícita"}</span></div>
    </div>
    {githubAccess.lastError?<div className="errorText">{githubAccess.lastError}</div>:null}
    <div className="actions">
     {operator.role==="admin"&&!githubAppStatus.configured?<a className="primary linkButton" href="/api/integrations/github-app/register">Registrar GitHub App da Factory</a>:null}
     {operator.role==="admin"&&githubAppStatus.configured&&githubAccess.authMode!=="github_app"?<a className="primary linkButton" href={"/api/integrations/github-app/install?project="+encodeURIComponent(p.key)}>Instalar GitHub App neste projeto</a>:null}
     {operator.role==="admin"&&githubAppStatus.configured&&githubAccess.authMode==="github_app"&&githubAccess.status!=="ready"?<form method="POST" action="/api/integrations/github-app/verify"><input type="hidden" name="project" value={p.key}/><button type="submit" className="primary linkButton">Verificar GitHub App neste projeto</button></form>:null}
     {githubAccess.authMode!=="github_app"?<a className="linkButton" href="https://github.com/settings/personal-access-tokens" target="_blank" rel="noreferrer">Fallback: token fine-grained</a>:null}
     {operator.role==="admin"&&githubAccess.status!=="ready"?<form action={requestGitHubRecheck}><input type="hidden" name="project_id" value={p.id}/><input type="hidden" name="project_key" value={p.key}/><button type="submit" className="linkButton">Reexecutar preflight</button></form>:null}
    </div>
    <div className="badgeLine"><StatusPill status={githubAppStatus.configured?"verified":"unverified"} label={githubAppStatus.configured?"GitHub App registrada":"GitHub App ainda não registrada"}/>{githubAppStatus.app_slug?<span className="muted">@{githubAppStatus.app_slug}</span>:null}</div>
    <p className="muted" style={{margin:0}}>A Factory só executa uma etapa quando as capacidades exigidas por aquela etapa estão comprovadas. A GitHub App usa tokens temporários, limitados ao repositório; a chave privada fica server-side no Vault e nunca é enviada ao navegador. Instalar ou ampliar acesso continua sendo uma ação humana no GitHub.</p>
   </div>
  </section>:null}
   </div>
  </details>
  {state.objective?<section className="section"><SectionHeader title="Objetivo atual"/><div className="card"><p style={{margin:0}}>{state.objective}</p></div></section>:null}
  {!canRecover&&!recoveryReceipt?<ProductWorkspaceCanvas projectName={p.name} tasks={p.tasks} events={ops.timeline.map(item=>({id:item.id,title:item.title,kind:item.kind,status:item.status,at:item.at,detail:item.detail}))} inventory={{pendingTasks:pendingCount,evaluations:ops.evaluations,deployments:ops.deployments,historyEvents:ops.timeline.length,requests:continuationHistory.length,previewEvidence:previewPolicy?.evidenceSource&&previewPolicy.evidenceCommit?`${previewPolicy.evidenceSource} · ${previewPolicy.evidenceCommit.slice(0,12)}`:null}}/>:null}
  {p.kind==="existing"?<section className="section"><SectionHeader title="Estado reconciliado" action={state.snapshot?<span className="muted">atualizado em {new Date(state.snapshot.createdAt).toLocaleString("pt-BR")}</span>:undefined}/>
   {!state.snapshot?<EmptyState>A reconciliação ainda não foi concluída. A Factory vai registrar aqui o estado real confirmado, as evidências e o trabalho que ainda falta.</EmptyState>:<div className="card stack">
    <div className="cardTop"><div><span className="detailLabel">Etapa observada</span><div style={{marginTop:7}}><StatusPill status={state.snapshot.observedStage||"unknown"} label={state.snapshot.observedStage?humanizeStatus(state.snapshot.observedStage):"Não determinada"}/></div></div><div className="muted mono">{state.snapshot.runId?"execução "+state.snapshot.runId.slice(0,8):"registro independente"}</div></div>
    <div><span className="detailLabel">Resumo do estado atual</span><p>{state.snapshot.summary}</p></div>
    <div className="twoCol">
     <div><span className="detailLabel">Evidências confirmadas</span>{state.snapshot.evidence.length?<ul>{state.snapshot.evidence.map((x,i)=><li key={i}>{display(x)}</li>)}</ul>:<p className="muted">Nenhuma evidência listada.</p>}</div>
     <div><span className="detailLabel">Lacunas restantes</span>{state.snapshot.gaps.length?<ul>{state.snapshot.gaps.map((x,i)=><li key={i}>{display(x)}</li>)}</ul>:<p className="muted">Nenhuma lacuna registrada.</p>}</div>
    </div>
    <div><span className="detailLabel">Restrições preservadas</span>{state.snapshot.constraints.length?<ul>{state.snapshot.constraints.map((x,i)=><li key={i}>{display(x)}</li>)}</ul>:<p className="muted">Nenhuma restrição adicional registrada.</p>}</div>
    {Object.keys(state.snapshot.sourceStatus).length?<div><span className="detailLabel">Fontes reconciliadas</span><div className="valueList">{Object.entries(state.snapshot.sourceStatus).map(([source,value])=><div className="valueRow" key={source}><strong>{source}</strong><span className="muted">{display(value)}</span></div>)}</div></div>:null}
   </div>}
  </section>:null}
  {hasPendingDatabase?<section className="section" id="databases"><SectionHeader title="Banco de dados · ação necessária" action={<span className="muted">{databases.filter(db=>db.status==="pending_access").length} pendente{databases.filter(db=>db.status==="pending_access").length===1?"":"s"}</span>}/>
   {databases.length===0?<EmptyState>Nenhum banco foi vinculado a este projeto. A Factory pode registrar um banco existente ou preparar o provisionamento de um novo banco, sujeito aos gates aplicáveis.</EmptyState>:<div className="table">
    <div className="tableRow tableHeader"><span>Banco</span><span>Acesso</span><span>Estado</span><span>Verificação</span></div>
    {databases.map(db=><div className="tableRow" key={db.id}>
     <div><strong>{db.provider==="supabase"?"Supabase":db.provider}</strong><div className="muted mono">{db.projectRef||"project_ref pendente"} · {db.environment}</div></div>
     <div><StatusPill status={db.permissionMode} label={db.permissionMode==="read"?"Somente leitura":db.permissionMode==="read_write"?"Leitura e escrita":"Não configurado"}/><div className="muted">{db.accessMode==="oauth"?"OAuth":db.accessMode==="management_api"?"Management API":"Conexão pendente"}</div></div>
     <StatusPill status={db.status} label={db.status==="pending_access"?"Aguardando conexão":db.status==="ready_read"?"Leitura verificada":db.status==="ready_write"?"Escrita verificada":humanizeStatus(db.status)}/>
     <span className="muted">{db.lastVerifiedAt?new Date(db.lastVerifiedAt).toLocaleString("pt-BR"):"Ainda não verificado"}</span>
    </div>)}
   </div>}
   {databases.some(db=>db.status==="pending_access")?<div className="card" style={{marginTop:12}}><strong>Próxima ação</strong><p className="muted">Conecte o Supabase com acesso mínimo. A Factory valida a identidade do projeto e uma consulta somente leitura antes de considerar o banco pronto. Nenhuma credencial é exibida nesta tela.</p>{oauthReady&&operator.role==="admin"?<div className="actions">{databases.filter(db=>db.status==="pending_access"&&db.provider==="supabase").map(db=><a className="primary linkButton" key={db.id} href={`/api/integrations/supabase/connect?project=${encodeURIComponent(p.key)}&database=${encodeURIComponent(db.id)}`}>Conectar Supabase</a>)}</div>:oauthReady?<div className="badgeLine"><StatusPill status="blocked" label="Administrador necessário"/><span className="muted">A conexão OAuth altera credenciais server-side e só pode ser iniciada por um administrador da Factory.</span></div>:<div className="badgeLine"><StatusPill status="blocked" label="OAuth do Supabase não configurado"/><span className="muted">A Factory permanece fail-closed até o client ID e o client secret existirem no ambiente server-side.</span></div>}</div>:null}
  </section>:null}

  <details className="projectTechnicalDetails">
   <summary>
    <span><strong>Detalhes técnicos do projeto</strong><small>Plano de trabalho, equipe/agentes, custo, integrações prontas e linha do tempo.</small></span>
    <span className="muted">{p.tasks.length} tarefas · {teamPlan?.profilesSelected||0} perfis · {ops.timeline.length} eventos</span>
   </summary>
   <div className="projectTechnicalBody">
    <div className="grid compact">
     <MetricCard label="Custo conhecido" value={ops.estimatedCost.toFixed(4)} note={ops.usageUnits+" unidades de uso"}/>
     <MetricCard label="Avaliações" value={ops.evaluations} note="evidências de qualidade"/>
     <MetricCard label="Implantações" value={ops.deployments} note="evidências de entrega"/>
    </div>
    {databases.length&&!hasPendingDatabase?<section className="section"><SectionHeader title="Bancos de dados" action={<span className="muted">{databases.length} integração{databases.length===1?"":"ões"}</span>}/><div className="table">
     <div className="tableRow tableHeader"><span>Banco</span><span>Acesso</span><span>Estado</span><span>Verificação</span></div>
     {databases.map(db=><div className="tableRow" key={db.id}><div><strong>{db.provider==="supabase"?"Supabase":db.provider}</strong><div className="muted mono">{db.projectRef||"project_ref pendente"} · {db.environment}</div></div><div><StatusPill status={db.permissionMode} label={db.permissionMode==="read"?"Somente leitura":db.permissionMode==="read_write"?"Leitura e escrita":"Não configurado"}/><div className="muted">{db.accessMode==="oauth"?"OAuth":db.accessMode==="management_api"?"Management API":"Conexão pendente"}</div></div><StatusPill status={db.status} label={db.status==="ready_read"?"Leitura verificada":db.status==="ready_write"?"Escrita verificada":humanizeStatus(db.status)}/><span className="muted">{db.lastVerifiedAt?new Date(db.lastVerifiedAt).toLocaleString("pt-BR"):"Ainda não verificado"}</span></div>)}
    </div></section>:null}
    <section className="section"><SectionHeader title="Plano de trabalho" action={<span className="muted">{p.tasks.length} tarefas</span>}/><div className="table">
   <div className="tableRow tableHeader"><span>Tarefa</span><span>Complexidade</span><span>Estado</span><span>Chave</span></div>
   {p.tasks.length===0?<EmptyState>Nenhuma tarefa registrada.</EmptyState>:p.tasks.map(t=><div className="tableRow" key={t.id}><strong>{t.title}</strong><StatusPill status={t.complexity}/><StatusPill status={t.status}/><span className="muted mono">{t.externalKey||t.id.slice(0,8)}</span></div>)}
  </div></section>
  <section className="section"><SectionHeader title="Equipe de execução" action={teamPlan?<span className="muted">plano v{teamPlan.version} · {teamPlan.profilesSelected} perfil{teamPlan.profilesSelected===1?"":"is"} · pico {teamPlan.plannedWorkerPeak} worker{teamPlan.plannedWorkerPeak===1?"":"s"}</span>:undefined}/>
   {!teamPlan?<EmptyState>A equipe será definida automaticamente quando o planejamento de engenharia for concluído.</EmptyState>:<div className="stack">
    <div className="grid compact">
     <MetricCard label="Perfis selecionados" value={teamPlan.profilesSelected} note="menor conjunto que cobre o plano"/>
     <MetricCard label="Pico de workers" value={teamPlan.plannedWorkerPeak} note="paralelismo máximo planejado"/>
     <MetricCard label="Ondas" value={teamPlan.waves.length} note="dependências e conflitos de escopo"/>
     <MetricCard label="Estado do plano" value={teamPlan.status==="ready"?"Pronto":"Bloqueado"} note={"gerado em "+new Date(teamPlan.createdAt).toLocaleString("pt-BR")}/>
    </div>
    <div className="threeCol">
     {teamPlan.selectedAgents.map(agent=><div className="card denseStack" key={agent.agent_key}>
      <div className="panelHeading"><strong>{agent.role}</strong><StatusPill status={agent.execution_ready?"active":"blocked"} label={agent.execution_ready?agent.workers_planned+" worker"+(agent.workers_planned===1?"":"s"):"lane pendente"}/></div>
      <div className="muted mono">{agent.agent_key}</div>
      <div><span className="detailLabel">Tarefas</span><div className="badgeLine">{agent.task_keys.map(key=><code key={key}>{key}</code>)}</div></div>
      <div><span className="detailLabel">Por que foi escolhido</span><ul>{agent.reasons.map((reason,i)=><li key={i}>{reason}</li>)}</ul></div>
      <div className="muted">capacidade máxima: {agent.max_concurrency}</div>
     </div>)}
    </div>
    {teamPlan.waves.length?<div className="card"><span className="detailLabel">Ondas de execução</span><div className="timeline">{teamPlan.waves.map(wave=><div className="timelineItem" key={wave.wave}><div className="badgeLine"><StatusPill status="policy" label={"Onda "+wave.wave}/><strong>{wave.parallel_workers} worker{wave.parallel_workers===1?"":"s"} em paralelo</strong></div><div className="badgeLine">{wave.task_keys.map(key=><code key={key}>{key}</code>)}</div></div>)}</div></div>:null}
    {teamPlan.advisorySpecialistLanes.length?<div className="card"><span className="detailLabel">Especialistas recomendados para fases independentes</span><p className="muted">Estas participações foram identificadas pela política, mas permanecem fail-closed até existir uma lane própria sem escrita para review/QA/operações.</p><div className="valueList">{teamPlan.advisorySpecialistLanes.map(item=><div className="valueRow" key={item.role}><strong>{item.role}</strong><span className="muted">{item.reasons.join(" · ")}</span></div>)}</div></div>:null}
    {teamPlan.blockers.length?<div className="card"><span className="detailLabel">Bloqueios do plano</span><ul>{teamPlan.blockers.map((item,i)=><li key={i}><strong>{item.code}</strong>{item.task_key?" · "+item.task_key:""}{item.dependency?" · dependência "+item.dependency:""}</li>)}</ul></div>:null}
    {teamPlan.excludedAgents.length?<div className="card"><span className="detailLabel">Perfis não usados neste trabalho</span><div className="valueList">{teamPlan.excludedAgents.map(item=><div className="valueRow" key={item.agent_key}><strong>{item.role}</strong><span className="muted">{item.reason}</span></div>)}</div></div>:null}
   </div>}
  </section>
  <section className="section" id="project-history"><SectionHeader title="Linha do tempo operacional" action={<span className="muted">{ops.timeline.length} eventos de evidência</span>}/>
   {ops.timeline.length===0?<EmptyState>Ainda não há evidências operacionais para este projeto.</EmptyState>:<div className="card"><div className="timeline">{ops.timeline.slice(0,40).map(item=><div className="timelineItem" key={item.id}><div className="badgeLine"><StatusPill status={item.kind}/><strong>{item.title}</strong>{item.status?<StatusPill status={item.status}/>:null}</div><div className="timelineMeta"><span>{new Date(item.at).toLocaleString("pt-BR")}</span>{item.detail?<span>{item.detail}</span>:null}{item.cost!=null?<span>custo {item.cost}</span>:null}{item.ref?<code>{item.ref}</code>:null}</div></div>)}</div></div>}
  </section>
   </div>
  </details>
 </>;
}
