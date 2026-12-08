import Link from "next/link";
import {getOperationsHealth,getRuns,getWorkQueue} from "../../lib/control-plane";
import {ActionLink,EmptyState,PageHeader,SectionHeader,StatusPill} from "../ui";

export default async function Queue(){
 const [items,runs,health]=await Promise.all([getWorkQueue(),getRuns(16),getOperationsHealth()]);
 const operational=items.filter(x=>!x.requiresReconciliation);
 const needsReview=items.filter(x=>x.requiresReconciliation);
 const observedRuns=runs.filter(run=>["running","implementing"].includes(run.status));
 const recordedWork=operational.filter(x=>["queued","queued_execution","dispatching","ci_pending","review_ready","preview_ready"].includes(x.status));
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

  <section className="section" aria-label="Execuções observadas">
   <SectionHeader title="Execuções observadas" action={<span className="muted">{observedRuns.length} com estado de execução registrado</span>}/>
   <p className="muted">Uma run com estado registrado não é, por si só, prova de progresso. Lease e horário abaixo são fatos do Control Plane; ausência deles permanece explícita.</p>
   <div className="table queueTable">
    <div className="tableRow tableHeader"><span>Execução / tarefa</span><span>Rota e estado</span><span>Lease</span><span>Último registro</span></div>
    {observedRuns.length===0?<EmptyState>Nenhuma execução com estado running ou implementing foi observada nesta consulta.</EmptyState>:observedRuns.map(run=><Link className="tableRow" href={"/runs/"+run.id} key={run.id}>
     <div><strong>{run.taskTitle}</strong><div className="muted mono">{run.id.slice(0,12)}</div></div><div><StatusPill status={run.route||"unrouted"}/><div style={{marginTop:6}}><StatusPill status={run.status}/></div></div><span className="muted">{run.leaseOwner?run.leaseOwner+(run.leaseExpiresAt?" · expira "+new Date(run.leaseExpiresAt).toLocaleString("pt-BR"):""):"Nenhuma lease registrada"}</span><span className="muted">Criada em {new Date(run.createdAt).toLocaleString("pt-BR")}</span>
    </Link>)}
   </div>
  </section>

  <section className="section" aria-label="Comandos e trabalho registrados">
   <SectionHeader title="Comandos e trabalho registrados" action={<span className="muted">{recordedWork.length} aguardando etapa observável · {queued} marcados para despacho · {high} de alta complexidade</span>}/>
   <p className="muted">Estes itens existem na fila, mas não são apresentados como trabalho assumido. Abra o projeto ou a run para confirmar a próxima observação e os gates aplicáveis.</p>
   <div className="table queueTable">
    <div className="tableRow tableHeader"><span>Tarefa / Projeto</span><span>Complexidade</span><span>Estado</span><span>Chave</span><span>Atualizada</span></div>
    {recordedWork.length===0?<EmptyState>Nenhum comando ou trabalho aguardando despacho, CI, revisão ou Preview foi identificado neste inventário.</EmptyState>:recordedWork.map(x=><div className="tableRow" key={x.id}>
     <div><strong>{x.title}</strong><div><Link className="muted" href={"/projects/"+x.projectKey}>{x.projectName}</Link></div></div>
     <StatusPill status={x.complexity}/>
     <StatusPill status={x.status}/>
     <code>{x.externalKey||x.id.slice(0,8)}</code>
     <span className="muted">{new Date(x.updatedAt).toLocaleString("pt-BR")}</span>
    </div>)}
   </div>
  </section>

  {needsReview.length>0?<section className="section">
   <SectionHeader title="Tarefas que exigem reconciliação" action={<span className="muted">{needsReview.length} registros preservados</span>}/>
   <p className="muted">Estas tarefas continuam registradas como pendentes, mas seus pais foram encerrados. Um pai concluído não comprova que o filho foi implementado nem autoriza executá-lo novamente. A Factory deve reconciliar Work Units, dependências, runs e gates antes de decidir o próximo passo. Esta área é apenas leitura.</p>
   <div className="table queueTable">
    <div className="tableRow tableHeader"><span>Tarefa / Projeto</span><span>Complexidade</span><span>Estado</span><span>Chave</span><span>Atualizada</span></div>
    {needsReview.map(x=><div className="tableRow" key={x.id}>
     <div><strong>{x.title}</strong><div><Link className="muted" href={"/projects/"+x.projectKey}>{x.projectName}</Link></div><small className="muted">Pai: {x.parentStatus||"desconhecido"} · reconciliação necessária</small></div>
     <StatusPill status={x.complexity}/>
     <StatusPill status={x.status}/>
     <code>{x.externalKey||x.id.slice(0,8)}</code>
     <span className="muted">{new Date(x.updatedAt).toLocaleString("pt-BR")}</span>
    </div>)}
   </div>
  </section>:null}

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
