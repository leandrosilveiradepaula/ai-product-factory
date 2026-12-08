import Link from "next/link";
import {getOperationsHealth,getRuns,getWorkQueue} from "../../lib/control-plane";
import {ActionLink,EmptyState,PageHeader,SectionHeader,StatusPill} from "../ui";

export default async function Queue({searchParams}:{searchParams:Promise<{q?:string;status?:string}>}){
 const params=await searchParams;
 const [items,runs,health]=await Promise.all([getWorkQueue(),getRuns(16),getOperationsHealth()]);
 const operational=items.filter(x=>!x.requiresReconciliation);
 const needsReview=items.filter(x=>x.requiresReconciliation);
 const search=(params.q||"").trim().slice(0,120).toLocaleLowerCase("pt-BR");
 const statuses=[...new Set([...operational.map(item=>item.status),...runs.map(run=>run.status)])].sort();
 const selectedStatus=statuses.includes(params.status||"")?params.status:"";
 const matches=(value:{title?:string;taskTitle?:string;projectName?:string;projectKey?:string;status:string;route?:string|null})=>{
  const searchable=[value.title||value.taskTitle||"",value.projectName||"",value.projectKey||"",value.status,value.route||""].join(" ").toLocaleLowerCase("pt-BR");
  return (!search||searchable.includes(search))&&(!selectedStatus||value.status===selectedStatus);
 };
 const observedRuns=runs.filter(run=>["running","implementing"].includes(run.status));
 const filteredObservedRuns=observedRuns.filter(matches);
 const filteredOperational=operational.filter(matches);
 const filteredNeedsReview=needsReview.filter(matches);
 const waitingHuman=operational.filter(x=>x.status.includes("human")||x.status.includes("release")).length;
 const executing=operational.filter(x=>["running","implementing"].includes(x.status)).length;
 const queued=operational.filter(x=>["queued","queued_execution","dispatching"].includes(x.status)).length;
 const high=operational.filter(x=>x.complexity==="high").length;
 return <>
  <PageHeader eyebrow="Execução" title="Central de execução" subtitle="Acompanhe o trabalho real, o que está aguardando uma decisão e itens que exigem reconciliação. Estar na fila não significa execução observada." actions={<><ActionLink href="/projects/new" variant="secondary">Novo projeto</ActionLink>{waitingHuman>0?<ActionLink href="/gates" variant="primary">Revisar decisões</ActionLink>:null}</>}/>
  <div className="operationalStrip">
   <div className="operationalStat"><span>Trabalho registrado</span><strong>{operational.length}</strong><small>itens persistidos na fila</small></div>
   <div className="operationalStat"><span>Runs observadas</span><strong>{observedRuns.length}</strong><small>{health.expiredLeases?health.expiredLeases+" lease(s) vencida(s)":"sem lease vencida no resumo"}</small></div>
   <div className="operationalStat warning"><span>Aguardando humano</span><strong>{waitingHuman}</strong><small>autoridade de decisão</small></div>
   <div className="operationalStat warning"><span>Para conciliar</span><strong>{needsReview.length}</strong><small>filhos de tarefas-pai encerradas</small></div>
  </div>
  <form className="portfolioFilters" method="GET" role="search" aria-label="Filtrar central de execução">
   <label><span>Buscar execução ou tarefa</span><input name="q" defaultValue={params.q||""} placeholder="Tarefa, projeto, rota ou estado"/></label>
   <label><span>Estado registrado</span><select name="status" defaultValue={selectedStatus}><option value="">Todos os estados</option>{statuses.map(status=><option key={status} value={status}>{status}</option>)}</select></label>
   <div className="portfolioFilterActions"><button className="primary" type="submit">Aplicar filtros</button>{search||selectedStatus?<Link className="ghostButton linkButton" href="/queue">Limpar filtros</Link>:null}</div>
  </form>
  <p className="portfolioResultMeta" role="status">{search||selectedStatus?"Filtros aplicados aos registros abaixo; os totais operacionais permanecem o inventário completo.":"Mostrando o inventário completo de execução."}</p>

  <section className="section" aria-label="Execuções observadas">
   <SectionHeader title="Execuções observadas" action={<span className="muted">{filteredObservedRuns.length} de {observedRuns.length} com estado de execução registrado</span>}/>
   <p className="muted">Uma run com estado registrado não é, por si só, prova de progresso. Lease e horário abaixo são fatos do Control Plane; ausência deles permanece explícita.</p>
   <div className="table queueTable">
    <div className="tableRow tableHeader"><span>Execução / tarefa</span><span>Rota e estado</span><span>Lease</span><span>Último registro</span></div>
    {filteredObservedRuns.length===0?<EmptyState>{observedRuns.length?"Nenhuma execução observada corresponde aos filtros atuais.":"Nenhuma execução com estado running ou implementing foi observada nesta consulta."}</EmptyState>:filteredObservedRuns.map(run=><Link className="tableRow" href={"/runs/"+run.id} key={run.id}>
     <div><strong>{run.taskTitle}</strong><div className="muted mono">{run.id.slice(0,12)}</div></div><div><StatusPill status={run.route||"unrouted"}/><div style={{marginTop:6}}><StatusPill status={run.status}/></div></div><span className="muted">{run.leaseOwner?run.leaseOwner+(run.leaseExpiresAt?" · expira "+new Date(run.leaseExpiresAt).toLocaleString("pt-BR"):""):"Nenhuma lease registrada"}</span><span className="muted">Criada em {new Date(run.createdAt).toLocaleString("pt-BR")}</span>
    </Link>)}
   </div>
  </section>

  <section className="section" aria-label="Comandos e trabalho registrados">
   <SectionHeader title="Comandos e trabalho registrados" action={<span className="muted">{filteredOperational.length} de {operational.length} registros persistidos · {queued} marcados para despacho · {high} de alta complexidade</span>}/>
   <p className="muted">Estes itens existem na fila, mas não são apresentados como trabalho assumido. Abra o projeto ou a run para confirmar a próxima observação e os gates aplicáveis.</p>
   <div className="table queueTable">
    <div className="tableRow tableHeader"><span>Tarefa / Projeto</span><span>Complexidade</span><span>Estado</span><span>Chave</span><span>Atualizada</span></div>
    {filteredOperational.length===0?<EmptyState>{operational.length?"Nenhum comando ou trabalho corresponde aos filtros atuais.":"Nenhum comando ou trabalho registrado foi identificado neste inventário."}</EmptyState>:filteredOperational.map(x=><div className="tableRow" key={x.id}>
     <div><strong>{x.title}</strong><div><Link className="muted" href={"/projects/"+x.projectKey}>{x.projectName}</Link></div></div>
     <StatusPill status={x.complexity}/>
     <StatusPill status={x.status}/>
     <code>{x.externalKey||x.id.slice(0,8)}</code>
     <span className="muted">{new Date(x.updatedAt).toLocaleString("pt-BR")}</span>
    </div>)}
   </div>
  </section>

  {needsReview.length>0?<section className="section">
   <SectionHeader title="Tarefas que exigem reconciliação" action={<span className="muted">{filteredNeedsReview.length} de {needsReview.length} registros preservados</span>}/>
   <p className="muted">Estas tarefas continuam registradas como pendentes, mas seus pais foram encerrados. Um pai concluído não comprova que o filho foi implementado nem autoriza executá-lo novamente. A Factory deve reconciliar Work Units, dependências, runs e gates antes de decidir o próximo passo. Esta área é apenas leitura.</p>
   <div className="table queueTable">
    <div className="tableRow tableHeader"><span>Tarefa / Projeto</span><span>Complexidade</span><span>Estado</span><span>Chave</span><span>Atualizada</span></div>
    {filteredNeedsReview.length===0?<EmptyState>Nenhuma tarefa em reconciliação corresponde aos filtros atuais.</EmptyState>:filteredNeedsReview.map(x=><div className="tableRow" key={x.id}>
     <div><strong>{x.title}</strong><div><Link className="muted" href={"/projects/"+x.projectKey}>{x.projectName}</Link></div><small className="muted">Pai: {x.parentStatus||"desconhecido"} · reconciliação necessária</small></div>
     <StatusPill status={x.complexity}/>
     <StatusPill status={x.status}/>
     <code>{x.externalKey||x.id.slice(0,8)}</code>
     <span className="muted">{new Date(x.updatedAt).toLocaleString("pt-BR")}</span>
    </div>)}
   </div>
  </section>:null}

  <section className="section" aria-label="Recuperação e observações operacionais">
   <SectionHeader title="Recuperação e observações" action={<span className="muted">{health.incidents.length} registros operacionais</span>}/>
   <p className="muted">Estes registros são observações de saúde. Consultá-los não reabre runs, não retoma trabalho e não autoriza reparo.</p>
   <div className="table queueTable"><div className="tableRow tableHeader"><span>Execução</span><span>Estado</span><span>Tentativas</span><span>Lease / registro</span></div>
    {health.incidents.length===0?<EmptyState>Nenhuma observação de recuperação, falha, bloqueio ou fila foi retornada nesta consulta.</EmptyState>:health.incidents.map(item=><Link className="tableRow" href={"/runs/"+item.id} key={item.id}><code>{item.id.slice(0,12)}</code><StatusPill status={item.status}/><span>{item.attempts}</span><span className="muted">{item.leaseExpiresAt?"lease até "+new Date(item.leaseExpiresAt).toLocaleString("pt-BR"):"sem lease"} · {new Date(item.createdAt).toLocaleString("pt-BR")}</span></Link>)}
   </div>
  </section>

  <div className="overviewGrid section">
   <div className="card">
    <div className="panelHeading"><strong>Como a Factory escolhe a execução</strong><StatusPill status="active" label="política ativa"/></div>
    <div className="compactList">
     <div className="compactRow"><span>Ferramenta determinística</span><span className="muted">preferida</span></div>
     <div className="compactRow"><span>Executor direto</span><span className="muted">padrão com IA</span></div>
     <div className="compactRow"><span>Codex</span><span className="muted">somente quando justificado</span></div>
     <div className="compactRow"><span>Produção</span><span className="muted">gate humano</span></div>
    </div>
   </div>
   <div className="logPanel">queue.operational = {operational.length}<br/>queue.reconciliation = {needsReview.length}<br/>queue.queued_status = {queued}<br/>queue.running_status = {executing}<br/>queue.human_gate = {waitingHuman}</div>
  </div>
 </>;
}
