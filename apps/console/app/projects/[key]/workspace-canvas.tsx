"use client";

import {useEffect,useMemo,useState} from "react";
import {humanizeStatus,StatusPill} from "../../ui";

export type WorkspaceTask={id:string;title:string;status:string;complexity:string;externalKey:string|null;updatedAt:string};
export type WorkspaceEvent={id:string;title:string;kind:string;status:string|null;at:string;detail:string|null};
export type WorkspaceInventory={pendingTasks:number|null;evaluations:number;deployments:number;historyEvents:number;requests:number;previewEvidence:string|null};

// This client component also has server-rendered markup. A fixed timezone
// keeps timestamps identical during hydration in every browser locale.
const formatWorkspaceTime=(value:string)=>new Date(value).toLocaleString("pt-BR",{timeZone:"America/Sao_Paulo"});

/**
 * A visual projection of durable task records. It intentionally has no
 * inferred dependency edges: the Control Plane does not expose them here.
 */
export function ProductWorkspaceCanvas({projectName,tasks,events,inventory}:{projectName:string;tasks:WorkspaceTask[];events:WorkspaceEvent[];inventory:WorkspaceInventory}){
 const [mode,setMode]=useState<"canvas"|"list">("canvas");
 const [filter,setFilter]=useState("all");
 const [query,setQuery]=useState("");
 const [selected,setSelected]=useState<string|null>(null);
 const [zoom,setZoom]=useState(1);
 const statuses=useMemo(()=>[...new Set(tasks.map(task=>task.status))].sort(),[tasks]);
 const statusTotals=useMemo(()=>statuses.map(status=>({status,count:tasks.filter(task=>task.status===status).length})),[statuses,tasks]);
 const visible=useMemo(()=>tasks.filter(task=>{
  const matchesStatus=filter==="all"||task.status===filter;
  const needle=query.trim().toLocaleLowerCase("pt-BR");
  const matchesQuery=!needle||[task.title,task.externalKey||"",task.id].join(" ").toLocaleLowerCase("pt-BR").includes(needle);
  return matchesStatus&&matchesQuery;
 }),[filter,query,tasks]);
 const active=tasks.find(task=>task.id===selected)||null;
 useEffect(()=>{
  if(selected&&!visible.some(task=>task.id===selected))setSelected(null);
 },[selected,visible]);
 return <section className="workspaceCanvas" aria-labelledby="workspace-canvas-title">
  <div className="workspaceCanvasHead">
   <div><span className="eyebrow">Workspace do produto</span><h2 id="workspace-canvas-title">Mapa de desenvolvimento · {projectName}</h2><p>Projeção das tarefas e evidências registradas no Control Plane. Relações entre tarefas aparecem como indisponíveis quando não foram registradas.</p></div>
   <fieldset className="workspaceControls"><legend className="visuallyHiddenStatus">Opções de visualização</legend>
    <label>Estado<select value={filter} onChange={event=>setFilter(event.target.value)}><option value="all">Todos ({tasks.length})</option>{statuses.map(status=><option key={status} value={status}>{humanizeStatus(status)}</option>)}</select></label>
    <label>Buscar tarefa<input value={query} onChange={event=>setQuery(event.target.value)} placeholder="Título ou chave"/></label>
    <div className="viewSwitch" role="group" aria-label="Modo de visualização"><button type="button" className={mode==="canvas"?"selected":""} onClick={()=>setMode("canvas")}>Canvas</button><button type="button" className={mode==="list"?"selected":""} onClick={()=>setMode("list")}>Lista acessível</button></div>
   </fieldset>
  </div>
   <div className="workspaceTruthNotice" role="status"><span>Fonte: Control Plane</span><span>Dependências e módulos: {tasks.length?"indisponíveis no registro atual":"sem tarefas registradas"}</span><span>Progresso: não mensurável sem critérios persistidos</span></div>
   <nav className="workspaceSectionMap" aria-label="Resumo das áreas do workspace">
    <a href="#technical-pendencies"><span>Requisitos</span><strong>{inventory.pendingTasks===null?"Inventário indisponível":inventory.pendingTasks+" pendência"+(inventory.pendingTasks===1?"":"s")}</strong><small>Requisitos formais não estão expostos nesta leitura.</small></a>
    <a href="#preview-policy"><span>Entregas</span><strong>{inventory.deployments+" implantação"+(inventory.deployments===1?"":"ões")}</strong><small>{inventory.previewEvidence||inventory.evaluations+" avaliação"+(inventory.evaluations===1?"":"ões")+" registradas"}</small></a>
    <a href="#project-history"><span>Histórico</span><strong>{inventory.historyEvents+" evento"+(inventory.historyEvents===1?"":"s")}</strong><small>{inventory.requests+" pedido"+(inventory.requests===1?"":"s")+" registrado"+(inventory.requests===1?"":"s")}</small></a>
   </nav>
   <section className="workspaceEvidencePanels" aria-labelledby="workspace-evidence-heading"><h3 id="workspace-evidence-heading" className="visuallyHiddenStatus">Evidências do produto</h3>
    <section><span className="detailLabel">Requisitos</span><strong>{inventory.pendingTasks===null?"Inventário indisponível":inventory.pendingTasks?inventory.pendingTasks+" pendência"+(inventory.pendingTasks===1?"":"s"):"Sem pendências abertas"}</strong><p>Dependências, módulos e requisitos formais só aparecem quando persistidos.</p></section>
    <section><span className="detailLabel">Entregas</span><strong>{inventory.deployments+" implantação"+(inventory.deployments===1?"":"ões")}</strong><p>{inventory.previewEvidence?"Preview comprovado: "+inventory.previewEvidence:inventory.evaluations+" avaliação"+(inventory.evaluations===1?"":"ões")+" registrada"+(inventory.evaluations===1?"":"s")+"; Preview não comprovado aqui."}</p></section>
    <section><span className="detailLabel">Histórico</span><strong>{inventory.historyEvents+" evento"+(inventory.historyEvents===1?"":"s")}</strong><p>{events.length?"Último registro: "+events[0].title:"Nenhum evento operacional registrado."}</p></section>
   </section>
   <section className="workspaceEvidenceSummary" aria-label="Inventário de tarefas persistidas">
   <div><span>Registradas</span><strong>{tasks.length}</strong><small>tarefas no Control Plane</small></div>
   {statusTotals.map(item=><button type="button" key={item.status} className={filter===item.status?"selected":""} onClick={()=>setFilter(item.status)}><span>{humanizeStatus(item.status)}</span><strong>{item.count}</strong><small>filtrar estado</small></button>)}
  </section>
  {mode==="canvas"?<>
   <div className="canvasToolbar"><span>{visible.length} tarefa{visible.length===1?"":"s"} visível{visible.length===1?"":"is"}{query?" para a busca atual":""}</span><div><button type="button" onClick={()=>setZoom(value=>Math.max(.8,Number((value-.1).toFixed(1))))}>Reduzir</button><output aria-live="polite">{Math.round(zoom*100)}%</output><button type="button" onClick={()=>setZoom(value=>Math.min(1.2,Number((value+.1).toFixed(1))))}>Ampliar</button>{zoom!==1?<button type="button" onClick={()=>setZoom(1)}>Redefinir zoom</button>:null}</div></div>
   <div className="canvasViewport">
    <div className="taskCanvas" style={zoom===1?undefined:{transform:`scale(${zoom})`}}>{visible.length?visible.map((task,index)=><button type="button" className={selected===task.id?"canvasTask selected":"canvasTask"} key={task.id} onClick={()=>setSelected(task.id)} aria-controls="workspace-task-detail" aria-pressed={selected===task.id}><span className="canvasTaskIndex">{String(index+1).padStart(2,"0")}</span><strong>{task.title}</strong><span>{task.externalKey||task.id.slice(0,8)}</span><StatusPill status={task.status}/></button>):<div className="canvasEmpty" role="status"><p>Nenhuma tarefa corresponde aos filtros.</p><button type="button" className="secondary" onClick={()=>{setFilter("all");setQuery("");}}>Limpar filtros</button></div>}</div>
   </div>
  </>:<ul className="workspaceTaskList">{visible.length?visible.map(task=><li key={task.id}><button type="button" className={selected===task.id?"workspaceTaskRow selected":"workspaceTaskRow"} onClick={()=>setSelected(task.id)} aria-controls="workspace-task-detail"><span><strong>{task.title}</strong><small>{task.externalKey||task.id.slice(0,8)} · atualizado em {formatWorkspaceTime(task.updatedAt)}</small></span><StatusPill status={task.status}/></button></li>):<li className="canvasEmpty" role="status"><p>Nenhuma tarefa corresponde ao filtro.</p><button type="button" className="secondary" onClick={()=>setFilter("all")}>Mostrar todas as tarefas</button></li>}</ul>}
  <aside id="workspace-task-detail" className="workspaceDetail" aria-live="polite"><div><span className="detailLabel">{active?"Detalhe da tarefa":"Painel contextual"}</span><h3>{active?active.title:"Selecione uma tarefa"}</h3>{active?<><div className="badgeLine"><StatusPill status={active.status}/><StatusPill status={active.complexity}/></div><p>Chave: <code>{active.externalKey||active.id}</code></p><p className="muted">Atualizada em {formatWorkspaceTime(active.updatedAt)}. Dependências: não disponíveis no registro atual.</p></>:<p className="muted">Use o Canvas ou a lista para consultar uma tarefa persistida. Nenhum progresso, módulo ou dependência é criado por esta visualização.</p>}</div><div className="workspaceEvidence"><span className="detailLabel">Evidência recente</span>{events.length?<ul>{events.slice(0,3).map(event=><li key={event.id}><strong>{event.title}</strong><small>{formatWorkspaceTime(event.at)}{event.status?" · "+humanizeStatus(event.status):""}</small></li>)}</ul>:<p className="muted">Sem evidências operacionais registradas.</p>}</div></aside>
 </section>;
}
