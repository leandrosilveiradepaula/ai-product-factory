import Link from "next/link";
import {revalidatePath} from "next/cache";
import {redirect} from "next/navigation";
import {getGitHubAppInstallActions,getHumanGates,resolveHumanGate} from "../../lib/control-plane";
import {mergeReadyReleaseFromConsole} from "../../lib/release-operator";
import {applyPendingMigrationFromConsole} from "../../lib/migration-operator";
import {getVerifiedMigrationOutcome} from "../../lib/migration-feedback";
import {getGitHubAppStatus} from "../../lib/github-app";
import {countGateAttention} from "../../lib/gate-attention";
import {EmptyState,PageHeader,StatusPill} from "../ui";
import {GateDecisionPending} from "./gate-decision-form";
import {GateActionErrorBanner} from "./gate-action-error-banner";
import {GateActionSuccessBanner} from "./gate-action-success-banner";
import {PlanningDecisionAnswer} from "./planning-decision-answer";
import {ConfirmSubmit} from "../confirm-submit";

type PlanningReason={question?:unknown;why_needed?:unknown;decision_key?:unknown;decision_kind?:unknown;suggested_response?:unknown};

function planningReasons(value:unknown):PlanningReason[]{
 if(!Array.isArray(value))return [];
 return value.filter(item=>item&&typeof item==="object") as PlanningReason[];
}
function decisionKindLabel(kind:unknown){
 switch(String(kind||"")){
  case "material_requirement_change": return "Mudança material de requisito";
  case "scope_authorization": return "Autorização de escopo";
  case "product_requirement": return "Requisito de produto";
  case "business_priority": return "Prioridade de negócio";
  default: return "Decisão";
 }
}
function decisionResponseHint(kind:unknown){
 switch(String(kind||"")){
  case "scope_authorization": return "Diz claramente se autorizas ou não e quais limites devem ser respeitados.";
  case "product_requirement": return "Descreve o comportamento ou regra que a Factory deve seguir.";
  case "business_priority": return "Indica a ordem ou prioridade desejada e qualquer restrição relevante.";
  default: return "Registra a decisão de forma objetiva.";
 }
}

function GateReasons({value}:{value:unknown}){
 const decisions=planningReasons(value);
 if(decisions.length){
  return <div className="decisionSummaryList">
   {decisions.map((reason,index)=>{
    const question=reason.question?String(reason.question):"Decisão sem pergunta legível";
    const why=reason.why_needed?String(reason.why_needed):null;
    const key=reason.decision_key?String(reason.decision_key):null;
    return <div className="decisionSummaryItem" key={key||String(index)}>
     <span className="decisionNumber">{index+1}</span>
     <div>
      <span className="decisionKind">{decisionKindLabel(reason.decision_kind)}</span>
      <strong>{question}</strong>
      {why?<div className="muted">{why}</div>:null}
     </div>
    </div>;
   })}
  </div>;
 }
 if(Array.isArray(value))return <div className="compactList">{value.map((item,index)=><div className="compactRow" key={index}><span>{String(item)}</span></div>)}</div>;
 if(value&&typeof value==="object")return <pre className="muted">{JSON.stringify(value,null,2)}</pre>;
 return <p className="muted">{value?String(value):"Sem motivo adicional"}</p>;
}
function safeGateActionError(error:unknown){
 const raw=error instanceof Error?error.message:"Não foi possível concluir a ação humana.";
 return raw
  .replace(/Bearer\s+\S+/gi,"Bearer [redacted]")
  .replace(/(token|secret|api[_-]?key)\s*[=:]\s*\S+/gi,"$1=[redacted]")
  .replace(/\s+/g," ")
  .trim()
  .slice(0,360)||"Não foi possível concluir a ação humana.";
}
function redirectGateError(error:unknown):never{
 redirect("/gates?error="+encodeURIComponent(safeGateActionError(error)));
}
async function resolveGate(formData:FormData){
 "use server";
 const gateId=String(formData.get("gate_id")||"");
 const gateType=String(formData.get("gate_type")||"");
 const requestedAction=String(formData.get("requested_action")||"");
 const resolution=String(formData.get("resolution")||"");
 let note=String(formData.get("note")||"").trim();
 if(gateType==="planning_decision"&&resolution==="approved"){
  const responses:string[]=[];
  for(let index=0;index<20;index++){
   const rawKey=formData.get(`decision_key_${index}`);
   if(rawKey===null)break;
   const key=String(rawKey).trim();
   const response=String(formData.get(`decision_response_${index}`)||"").trim();
   if(!key||!response)throw new Error(`Responda a decisão ${index+1} antes de continuar.`);
   responses.push(`${index+1}. ${key}\n${response}`);
  }
  if(responses.length)note=responses.join("\n\n");
 }
 if(!gateId||!["approved","rejected"].includes(resolution))throw new Error("Resolução de aprovação inválida");
 if(gateType==="material_requirement_change"&&requestedAction==="resolve_v2_material_decision"
    &&resolution==="approved"&&note.length<8)
  throw new Error("Uma mudança material exige uma decisão humana explícita.");
 if(gateType==="planning_decision"&&resolution==="approved"&&!note)throw new Error("Responda as decisões de planejamento antes de continuar.");
 let planningWakeStatus:string|null=null;
 try{
  const receipt=await resolveHumanGate(gateId,resolution as "approved"|"rejected",note||undefined);
  if(gateType==="planning_decision"&&resolution==="approved"){
   const status=String(receipt?.wakeStatus||"failed");
   planningWakeStatus=["requested","failed","unconfigured","not_needed"].includes(status)?status:"failed";
  }
 }catch(error){redirectGateError(error);}
 revalidatePath("/gates");revalidatePath("/runs");revalidatePath("/queue");
 if(planningWakeStatus)redirect("/gates?planning_wake="+encodeURIComponent(planningWakeStatus));
}
async function mergeRelease(formData:FormData){
 "use server";
 const runId=String(formData.get("run_id")||"");
 const candidate=String(formData.get("candidate_commit")||"");
 if(!runId||!candidate)throw new Error("Release inválido.");
 try{
  await mergeReadyReleaseFromConsole(runId,candidate);
 }catch(error){redirectGateError(error);}
 revalidatePath("/gates");revalidatePath("/runs");revalidatePath("/queue");revalidatePath("/deployments");
}
async function applyMigration(formData:FormData){
 "use server";
 const gateId=String(formData.get("gate_id")||"");
 const candidate=String(formData.get("candidate_commit")||"");
 if(!gateId||!candidate)throw new Error("Migration inválida.");
 try{
  await applyPendingMigrationFromConsole(gateId,candidate);
 }catch(error){redirectGateError(error);}
 revalidatePath("/gates");revalidatePath("/runs");revalidatePath("/queue");revalidatePath("/projects");
 redirect("/gates?migration_result="+encodeURIComponent(gateId));
}
const githubAppNotices:Record<string,{status:string;message:string}>={
 verified:{status:"success",message:"GitHub App verificada para o projeto. O acesso cross-repo agora usa uma instalação explicitamente autorizada."},
 blocked:{status:"failed",message:"A GitHub App foi instalada, mas ainda faltam capacidades exigidas. O projeto permanece bloqueado até a verificação ficar completa."},
 verification_failed:{status:"failed",message:"A instalação retornou do GitHub, mas a verificação server-side não foi concluída. Nenhum acesso foi assumido como válido."},
 install_project_invalid:{status:"failed",message:"A ação de instalação não corresponde a um projeto cross-repo ativo da Factory."},
 not_registered:{status:"failed",message:"A GitHub App precisa estar registrada antes da instalação em um projeto."},
};

export default async function Gates({searchParams}:{searchParams:Promise<{error?:string;github_app?:string;migration_result?:string;planning_wake?:string;q?:string;type?:string}>}){
 const params=await searchParams;
 const actionError=typeof params.error==="string"?params.error.slice(0,360):null;
 const planningWakeMessages:Record<string,string>={
  requested:"Decisão registrada. O GitHub aceitou o acionamento imediato da fila. Isso ainda não comprova que o worker iniciou.",
  failed:"Decisão registrada, mas o acionamento imediato falhou. O run permanece na fila para recuperação automática.",
  unconfigured:"Decisão registrada, mas o acionamento imediato está indisponível. A fila permanece preservada.",
  not_needed:"Decisão registrada. O projeto não está em execução; nenhum worker foi acionado automaticamente.",
 };
 const planningWakeNotice=typeof params.planning_wake==="string"?planningWakeMessages[params.planning_wake]:undefined;
 const githubNotice=typeof params.github_app==="string"?githubAppNotices[params.github_app]:undefined;
 const migrationResult=typeof params.migration_result==="string"?await getVerifiedMigrationOutcome(params.migration_result):null;
 const [gates,githubApp,githubInstallActions]=await Promise.all([getHumanGates(),getGitHubAppStatus(),getGitHubAppInstallActions()]);const pending=gates.filter(g=>g.status==="pending"&&g.actionable);const history=gates.filter(g=>g.status!=="pending"||!g.actionable);const search=(params.q||"").trim().slice(0,120).toLocaleLowerCase("pt-BR");const types=[...new Set(gates.map(g=>g.type))].sort();const selectedType=types.includes(params.type||"")?params.type:"";const matches=(g:typeof gates[number])=>(!search||[g.projectName||"",g.projectKey||"",g.taskTitle||"",g.type,g.status].join(" ").toLocaleLowerCase("pt-BR").includes(search))&&(!selectedType||g.type===selectedType);const filteredPending=pending.filter(matches);const filteredHistory=history.filter(matches);const githubAppActionPending=!githubApp.configured;const installActions=githubApp.configured?githubInstallActions:[];const {pendingHumanGateCount,pendingIntegrationActionCount}=countGateAttention(pending.length,githubInstallActions.length,githubApp.configured);const resolved=history.length;
 return <>
  {actionError?<GateActionErrorBanner message={actionError}/>:null}
  {planningWakeNotice?<div className="card noticeCard" role="status">{planningWakeNotice}</div>:null}
  {migrationResult?<GateActionSuccessBanner migrationName={migrationResult.migrationName} alreadyApplied={migrationResult.alreadyApplied}/>:null}
  {githubNotice?<div className={"card noticeCard "+(githubNotice.status==="success"?"success":"danger")} role="status"><StatusPill status={githubNotice.status}/><span>{githubNotice.message}</span></div>:null}
  <PageHeader eyebrow="Aprovações humanas e integrações" title="O que depende de você" subtitle="Decisões de produção, dados, custo e requisitos ficam separadas das configurações de integração. Uma integração pendente só afeta o projeto indicado e exige seu consentimento antes de ampliar o acesso." actions={<StatusPill status={pendingHumanGateCount>0?"attention":"healthy"} label={pendingHumanGateCount>0?pendingHumanGateCount+" "+(pendingHumanGateCount===1?"decisão humana pendente":"decisões humanas pendentes"):"0 decisões humanas pendentes"}/>}/>
  <div className="operationalStrip">
   <div className={"operationalStat"+(pendingHumanGateCount>0?" warning":"")}><span>Decisões humanas</span><strong>{pendingHumanGateCount}</strong><small>{pendingHumanGateCount>0?"sua aprovação é necessária":"nenhuma aprovação aberta"}</small></div>
   <div className={"operationalStat"+(pendingIntegrationActionCount>0?" warning":"")}><span>Configurações de integração</span><strong>{pendingIntegrationActionCount}</strong><small>consentimento por projeto</small></div>
   <div className="operationalStat"><span>Resolvidas</span><strong>{resolved}</strong><small>histórico durável</small></div>
   <div className="operationalStat"><span>Produção</span><strong>humana</strong><small>merge explícito · fail-closed</small></div>
  </div>
  <form className="portfolioFilters" method="GET" role="search" aria-label="Filtrar decisões">
   <label><span>Buscar decisão</span><input name="q" defaultValue={params.q||""} placeholder="Projeto, tarefa ou tipo"/></label>
   <label><span>Tipo</span><select name="type" defaultValue={selectedType}><option value="">Todos os tipos</option>{types.map(type=><option key={type} value={type}>{decisionKindLabel(type)}</option>)}</select></label>
   <div className="portfolioFilterActions"><button className="primary" type="submit">Aplicar filtros</button>{search||selectedType?<Link className="ghostButton linkButton" href="/gates">Limpar filtros</Link>:null}</div>
  </form>
  <p className="portfolioResultMeta" role="status">{search||selectedType?`Filtros aplicados: ${filteredPending.length} decisão${filteredPending.length===1?"":"ões"} pendente${filteredPending.length===1?"":"s"} e ${filteredHistory.length} registro${filteredHistory.length===1?"":"s"} histórico${filteredHistory.length===1?"":"s"}. Os totais acima continuam completos.`:"Mostrando o inventário completo de decisões e histórico."}</p>
  <div className="gateLayout">
   <section className="denseStack">
    {pending.length===0?<div className="humanGateEmpty" role="status"><EmptyState><span className="status"><i className="statusDot"/>Nenhum gate de produção, dados, custo ou mudança de requisito aguarda decisão nesta consulta. Ações de integração são apresentadas separadamente.</span></EmptyState></div>:filteredPending.length===0?<div className="humanGateEmpty" role="status"><EmptyState><span className="status"><i className="statusDot"/>Nenhuma decisão pendente corresponde aos filtros atuais.</span></EmptyState></div>:filteredPending.map(g=><article className={g.status==="pending"&&g.actionable?"card gateCard pending":"card gateCard"} key={g.id}>
     <div className="gateBanner"><div className="badgeLine"><StatusPill status={g.status}/><StatusPill status={g.type}/></div><span className="gateBannerProject">{g.projectName||"Projeto"}</span></div><div className="gateContextHero"><div><span className="detailLabel">Projeto</span><strong>{g.projectName||"Contexto indisponível"}</strong>{g.taskTitle?<span>{g.taskTitle}</span>:null}</div><div className="gateContextActions">{g.projectKey?<Link href={"/projects/"+g.projectKey}>Abrir projeto</Link>:null}<Link href={"/runs/"+g.runId}>Ver execução</Link></div></div>
     <div className="gateContent">
      <div><span className="detailLabel">Motivo</span><h3>{g.source==="release_report"?"Merge humano necessário":g.status==="pending"&&g.actionable?"Decisão humana necessária":g.status==="pending"?"Gate histórico":"Gate resolvido"}</h3>{g.type==="planning_decision"&&g.status==="pending"&&g.actionable?<p className="gateIntro">A Factory parou porque precisa de decisões de produto ou escopo que não pode assumir sozinha. Responde cada ponto abaixo para ela continuar.</p>:<GateReasons value={g.reasons}/>} {g.staleReason?<div className="gatePendingStatus" role="status">{g.staleReason}</div>:null}{g.candidateCommit?<div className="muted mono">candidate · {g.candidateCommit.slice(0,12)}</div>:null}</div>
      <details className="gateTechnicalMeta"><summary>Contexto técnico</summary><div className="gateTechnicalGrid"><div><span>Solicitado</span><strong>{new Date(g.requestedAt).toLocaleString("pt-BR")}</strong></div><div><span>Gate</span><strong className="mono">{g.id.slice(0,12)}</strong></div><div><span>Execução</span><strong className="mono">{g.runId.slice(0,12)}</strong></div>{g.candidateCommit?<div><span>Commit candidato</span><strong className="mono">{g.candidateCommit.slice(0,12)}</strong></div>:null}</div>{g.source==="release_report"&&g.actionUrl?<a href={g.actionUrl} target="_blank" rel="noreferrer">{g.actionLabel||"Abrir PR no GitHub"} →</a>:null}</details>
     </div>
     {g.status==="pending"&&g.actionable&&g.source==="human_gate"&&g.requestedAction==="register_github_app"?<div className="gateForm"><GateDecisionPending><div className="gatePendingStatus" role="status">A Factory precisa do teu consentimento no GitHub para registrar a App. O gate só será concluído depois que o callback do GitHub for validado e a configuração server-side for persistida.</div><div className="gateActionBar"><form action={resolveGate}><input type="hidden" name="gate_id" value={g.id}/><ConfirmSubmit className="danger" name="resolution" value="rejected" confirmMessage="Rejeitar o registro da GitHub App e manter o acesso cross-repo bloqueado?">Rejeitar / manter bloqueado</ConfirmSubmit></form><a className="primary linkButton" href={"/api/integrations/github-app/register?gate="+encodeURIComponent(g.id)}>Registrar GitHub App</a></div></GateDecisionPending></div>:g.status==="pending"&&g.actionable&&g.source==="human_gate"&&g.requestedAction==="apply_control_plane_migration"?<div className="gateForm">{g.canApplyMigration&&g.candidateCommit?<form action={applyMigration}><input type="hidden" name="gate_id" value={g.id}/><input type="hidden" name="candidate_commit" value={g.candidateCommit}/><GateDecisionPending pendingMessage="Aplicando a migration e verificando o histórico no Supabase. Não envie a operação novamente."><div className="gatePendingStatus" role="status">Migration versionada pronta. O Console vai revalidar PR, SHA, checks e arquivo exato antes de aplicar no Supabase.</div><div className="muted mono">{g.migrationFile||g.migrationName}</div><div className="gateActionBar"><ConfirmSubmit className="danger" name="resolution" value="rejected" formAction={resolveGate} confirmMessage="Rejeitar esta migration e interromper esta continuação da Factory?">Rejeitar / interromper</ConfirmSubmit><ConfirmSubmit className="primary" confirmMessage={`Aplicar ${g.migrationName||"esta migration"} no Supabase de produção a partir do commit ${g.candidateCommit.slice(0,12)}? Esta ação altera o banco de produção.`}>Aplicar migration em produção</ConfirmSubmit></div></GateDecisionPending></form>:<GateDecisionPending><div className="gatePendingStatus" role="status">{g.migrationBlocker||"Aplicação de migration pelo Console ainda não disponível."}</div><form action={resolveGate}><input type="hidden" name="gate_id" value={g.id}/><div className="gateActionBar"><ConfirmSubmit className="danger" name="resolution" value="rejected" confirmMessage="Rejeitar esta migration e interromper esta continuação da Factory?">Rejeitar / interromper</ConfirmSubmit></div></form></GateDecisionPending>}</div>:g.status==="pending"&&g.actionable&&g.source==="human_gate"?<form action={resolveGate} className="gateForm"><input type="hidden" name="gate_id" value={g.id}/><input type="hidden" name="gate_type" value={g.type}/><input type="hidden" name="requested_action" value={g.requestedAction||""}/><GateDecisionPending>{g.type==="planning_decision"?<><div className="planningDecisionHeader"><strong>O que você precisa decidir</strong><span>Responde todos os pontos. A Factory usa essas respostas para refazer o planejamento antes de criar trabalho executável.</span></div><div className="planningDecisionList">{planningReasons(g.reasons).map((reason,index)=>{const key=reason.decision_key?String(reason.decision_key):`decision_${index+1}`;const question=reason.question?String(reason.question):"Decisão sem pergunta legível";const why=reason.why_needed?String(reason.why_needed):null;return <section className="planningDecisionItem" key={key}><input type="hidden" name={`decision_key_${index}`} value={key}/><div className="planningDecisionTop"><span className="decisionNumber">{index+1}</span><div><span className="decisionKind">{decisionKindLabel(reason.decision_kind)}</span><h4>{question}</h4></div></div>{why?<div className="planningDecisionWhy"><span>Por que isso é necessário</span><p>{why}</p></div>:null}<PlanningDecisionAnswer name={`decision_response_${index}`} hint={decisionResponseHint(reason.decision_kind)} suggestion={reason.suggested_response?String(reason.suggested_response):null}/><details className="planningDecisionTechnical"><summary>Detalhes técnicos</summary><div className="mono">chave · {key}</div>{reason.decision_kind?<div className="mono">tipo · {String(reason.decision_kind)}</div>:null}</details></section>})}</div></>:g.type==="material_requirement_change"&&g.requestedAction==="resolve_v2_material_decision"?<><div className="gatePendingStatus" role="status">A Factory aguarda tua decisão de requisito. Nenhum código ou merge será executado enquanto este gate estiver pendente. A resposta vale apenas para esta jornada e este Change Set.</div><PlanningDecisionAnswer name="note" hint="Defina a regra e os limites autorizados. A Factory verificará SHA, geração e escopo antes de retomar." /></>:<input name="note" placeholder="Observação opcional da decisão"/>}<div className="gateActionBar"><ConfirmSubmit className={g.type==="planning_decision"?"secondary":"danger"} name="resolution" value="rejected" confirmMessage="Rejeitar este gate e interromper esta continuação da Factory?">{g.type==="planning_decision"?"Não seguir / interromper":"Rejeitar / interromper"}</ConfirmSubmit><ConfirmSubmit className="primary" name="resolution" value="approved" confirmMessage={g.type==="planning_decision"?"Registrar todas as respostas e permitir que a Factory refaça o planejamento com essas decisões?":"Confirmar esta aprovação humana? A Factory poderá continuar a partir deste gate, respeitando os próximos gates aplicáveis."}>{g.type==="planning_decision"?"Registrar respostas e continuar":"Assinar e aprovar"}</ConfirmSubmit></div></GateDecisionPending></form>:g.status==="pending"&&g.actionable&&g.source==="release_report"?<div className="gateForm">{g.canMergeInConsole&&g.candidateCommit?<form action={mergeRelease}><input type="hidden" name="run_id" value={g.runId}/><input type="hidden" name="candidate_commit" value={g.candidateCommit}/><GateDecisionPending pendingMessage="Revalidando o SHA e executando o merge humano confirmado. Não envie novamente."><div className="gatePendingStatus" role="status">Release validado. O merge só acontece após esta ação humana explícita e será revalidado contra o SHA exato.</div><div className="gateActionBar"><ConfirmSubmit className="primary" confirmMessage={`Fazer merge do PR #${g.prNumber||"?"} em produção no commit ${g.candidateCommit.slice(0,12)}? Esta ação altera main e não será executada automaticamente.`}>Fazer merge em produção</ConfirmSubmit></div></GateDecisionPending></form>:<><div className="gatePendingStatus" role="status">{g.mergeBlocker||"Merge pelo Console ainda não disponível."}</div>{g.actionUrl?<div className="gateActionBar"><a href={g.actionUrl} target="_blank" rel="noreferrer">{g.actionLabel||"Abrir PR no GitHub"} →</a></div>:null}</>}</div>:null}
    </article>)}
    {pendingIntegrationActionCount>0?<div className="integrationActionsIntro"><h2>Configurações de integração por projeto</h2><p>Essas ações exigem consentimento explícito para acesso ao GitHub do projeto indicado. Não são aprovações de release e não bloqueiam, por si só, a certificação da AI Product Factory.</p></div>:null}
    {githubAppActionPending?<article className="card gateCard integration">
     <div className="gateBanner"><div className="badgeLine"><StatusPill status="pending" label="configuração pendente"/><StatusPill status="sensitive_access" label="acesso sensível"/></div><span className="muted">Registro da integração</span></div>
     <div className="gateContent">
      <div><span className="detailLabel">Motivo</span><h3>Registrar GitHub App da Factory</h3><p className="muted">A Factory precisa do teu consentimento no GitHub para criar a identidade da App. O registro armazena os segredos somente no Supabase Vault e não instala a App em nenhum repositório.</p></div>
      <div className="gateMeta"><div><span className="detailLabel">Escopo</span><strong>Acesso sensível</strong><div className="muted">registro da App; instalação e seleção de repositórios continuam separadas</div></div></div>
     </div>
     <div className="gateForm"><GateDecisionPending><div className="gatePendingStatus" role="status">Esta ação só é considerada concluída depois que o GitHub retornar um callback válido e a configuração server-side for persistida.</div><div className="gateActionBar"><a className="primary linkButton" href="/api/integrations/github-app/register?return_to=gates">Registrar GitHub App</a></div></GateDecisionPending></div>
    </article>:null}
    {installActions.map(action=><article className="card gateCard integration" key={"github-app-install-"+action.projectKey}>
     <div className="gateBanner"><div className="badgeLine"><StatusPill status="pending" label="configuração pendente"/><StatusPill status="sensitive_access" label="acesso sensível"/></div><span className="muted">Integração do projeto</span></div>
     <div className="gateContent">
      <div><span className="detailLabel">Motivo</span><h3>Instalar GitHub App em {action.projectName}</h3><p className="muted">O projeto ainda depende de acesso cross-repo. A instalação exige teu consentimento no GitHub e a Factory só confiará no acesso depois de uma verificação server-side com token temporário.</p></div>
      <div className="gateMeta"><div><span className="detailLabel">Repositório</span><strong>{action.repository}</strong><div className="muted">estado atual: {action.authMode} · {action.status}</div></div></div>
     </div>
     <div className="gateForm"><GateDecisionPending><div className="gatePendingStatus" role="status">No GitHub, seleciona somente o repositório deste projeto. Não amplie para outros repositórios nesta etapa.</div><div className="gateActionBar"><a className="primary linkButton" href={"/api/integrations/github-app/install?project="+encodeURIComponent(action.projectKey)}>Instalar no GitHub</a><form method="POST" action="/api/integrations/github-app/verify"><input type="hidden" name="project" value={action.projectKey}/><input type="hidden" name="return_to" value="gates"/><button type="submit" className="linkButton">Verificar instalação</button></form></div></GateDecisionPending></div>
    </article>)}
    {history.length?<details className="gateHistory">
     <summary><span>Histórico</span><strong>{history.length}</strong><small>gates resolvidos ou substituídos</small></summary>
     <div className="gateHistoryList">
      {filteredHistory.map(g=><article className="gateHistoryItem" key={"history-"+g.id}>
       <div className="gateHistoryMain">
        <div className="badgeLine"><StatusPill status={g.status==="pending"?"cancelled":g.status} label={g.status==="pending"?"substituído":undefined}/><StatusPill status={g.type}/></div>
        <strong>{g.projectName||"Contexto histórico"}</strong>
        <span>{g.taskTitle||"Gate histórico"}</span>
       </div>
       <div className="gateHistoryMeta"><span>{new Date(g.requestedAt).toLocaleString("pt-BR")}</span><Link href={"/runs/"+g.runId}>Ver execução →</Link></div>
      </article>)}
     </div>
    </details>:null}
   </section>
   <aside className="denseStack">
    <div className="card">
     <div className="panelHeading"><strong>Quando você será chamado</strong><StatusPill status="active" label="vigente"/></div>
     <p className="muted">A Factory não possui caminho de auto-merge. Preview, CI e avaliações preparam a liberação; a promoção para produção exige uma ação humana explícita, pelo Console ou pelo GitHub.</p>
     <div className="compactList">
      <div className="compactRow"><span>Liberação de produção</span><span className="muted">merge humano explícito</span></div><div className="compactRow"><span>Migration de produção</span><span className="muted">aplicação humana explícita</span></div>
      <div className="compactRow"><span>Destruição de dados</span><span className="muted">aprovação</span></div>
      <div className="compactRow"><span>Acesso sensível</span><span className="muted">aprovação</span></div>
      <div className="compactRow"><span>Serviço pago recorrente</span><span className="muted">aprovação</span></div>
      <div className="compactRow"><span>Mudança material</span><span className="muted">aprovação</span></div>
     </div>
    </div>
    <div className="logPanel">gate.policy = durable<br/>gate.default = fail_closed<br/>release.auto_merge = false<br/>release.console_human_merge = explicit<br/>migration.console_human_apply = explicit<br/>release.observer = read_only</div>
   </aside>
  </div>
 </>;
}
