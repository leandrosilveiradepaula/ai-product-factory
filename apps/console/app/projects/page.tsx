import Link from "next/link";
import {cookies} from "next/headers";
import {getDashboard} from "../../lib/control-plane";
import {ActionLink,EmptyState,humanizeStatus,PageHeader,StatusPill} from "../ui";
import {portfolioSignal} from "../console-contract";

const macroStages=[
 {label:"Entender",members:["discovery","specification"]},
 {label:"Planejar",members:["planning"]},
 {label:"Construir",members:["implementation","review"]},
 {label:"Validar",members:["validation","preview"]},
 {label:"Liberar",members:["human_gate","release","operations"]},
];
function macroIndex(stage:string){return macroStages.findIndex(item=>item.members.includes(stage))}
function macroLabel(stage:string){return macroStages.find(item=>item.members.includes(stage))?.label||humanizeStatus(stage)}

const notices:Record<string,string>={
 oauth_invalid:"A autorização do Supabase expirou ou não corresponde ao fluxo iniciado. Volte ao projeto e inicie a conexão novamente.",
 project_missing:"O projeto associado à autorização do Supabase não foi encontrado.",
};

export default async function Projects({searchParams}:{searchParams:Promise<{supabase?:string;github_app?:string;setup_action?:string;q?:string;status?:string}>}){
 const query=await searchParams;
 const installReturned=query.github_app==="installed"||query.setup_action==="install"||query.setup_action==="update";
 const jar=installReturned?await cookies():null;
 const rawInstallProject=jar?.get("factory_github_app_install_project")?.value||"";
 const installProject=/^[a-z0-9][a-z0-9-]{0,63}$/.test(rawInstallProject)?rawInstallProject:null;
 const d=await getDashboard();const notice=query.supabase?notices[query.supabase]:undefined;
 const search=(query.q||"").trim().slice(0,120);
 const statuses=[...new Set(d.projects.map(project=>project.status))].sort();
 const selectedStatus=statuses.includes(query.status||"")?query.status:"";
 const shownProjects=d.projects.filter(project=>{
  const searchable=[project.name,project.key,project.repository||"",humanizeStatus(project.stage),humanizeStatus(project.status)].join(" ").toLocaleLowerCase("pt-BR");
  return (!search||searchable.includes(search.toLocaleLowerCase("pt-BR")))&&(!selectedStatus||project.status===selectedStatus);
 });
 const activeProjects=d.projects.filter(project=>project.status==="active").length;
 const pausedProjects=d.projects.filter(project=>project.status!=="active").length;
 const installPending=installReturned&&installProject&&d.projects.some(p=>p.key===installProject);
 return <>
  <PageHeader eyebrow="Portfólio" title="Produtos" subtitle="Localize um produto, interprete seu estado registrado e siga para o próximo passo com evidências. Etapa não significa prontidão ou release." actions={<ActionLink href="/projects/new" variant="primary">Novo produto</ActionLink>}/>
  <section className="portfolioSummary" aria-label="Resumo do portfólio">
   <div><span>Produtos no portfólio</span><strong>{d.projects.length}</strong></div><div><span>Ativos</span><strong>{activeProjects}</strong></div><div><span>Em espera ou inativos</span><strong>{pausedProjects}</strong></div>
  </section>
  <form className="portfolioFilters" method="GET" role="search" aria-label="Filtrar produtos">
   <label><span>Buscar produto</span><input name="q" defaultValue={search} placeholder="Nome, chave, repositório ou etapa"/></label>
   <label><span>Estado do produto</span><select name="status" defaultValue={selectedStatus}><option value="">Todos os estados</option>{statuses.map(status=><option key={status} value={status}>{humanizeStatus(status)}</option>)}</select></label>
   <div className="portfolioFilterActions"><button className="primary" type="submit">Aplicar filtros</button>{search||selectedStatus?<Link className="ghostButton linkButton" href="/projects">Limpar filtros</Link>:null}</div>
  </form>
  {notice?<div className="card noticeCard danger" role="status"><StatusPill status="failed"/><span>{notice}</span></div>:null}
  {installPending?<div className="card noticeCard" role="status">
   <span>Instalação da GitHub App iniciada para {installProject}. Confira as permissões concedidas no GitHub e confirme a verificação; retornar a esta tela não comprova acesso.</span>
   <form method="POST" action="/api/integrations/github-app/verify">
    <input type="hidden" name="project" value={installProject}/>
    <input type="hidden" name="return_to" value="gates"/>
    <button type="submit" className="primary">Verificar acesso da GitHub App</button>
   </form>
  </div>:null}
  <div className="portfolioResultMeta" role="status">{shownProjects.length===d.projects.length?`${d.projects.length} produto${d.projects.length===1?"":"s"} no portfólio.`:`Exibindo ${shownProjects.length} de ${d.projects.length} produto${d.projects.length===1?"":"s"}.`}</div>
  <div className="projectCards">
   {d.projects.length===0?<div className="homeEmptyProject"><EmptyState>Nenhum projeto cadastrado. Inicie um produto ou importe um repositório existente.</EmptyState><ActionLink href="/projects/new" variant="primary">Criar primeiro projeto</ActionLink></div>
   :shownProjects.length===0?<div className="homeEmptyProject"><EmptyState>Nenhum produto corresponde aos filtros atuais. Os dados do Control Plane não foram alterados.</EmptyState><Link className="secondary linkButton" href="/projects">Limpar filtros</Link></div>
   :shownProjects.map(p=>{
    const current=macroIndex(p.stage);
    const signal=portfolioSignal({key:p.key,stage:p.stage,active:p.status==="active",updatedAt:p.updatedAt,repository:p.repository,preview:p.preview});
    return <Link className="card projectCard" href={"/projects/"+p.key} key={p.key}>
     <div className="cardTop"><div><h2 className="cardTitle">{p.name}</h2><p className="cardMeta mono">{p.key}</p></div><StatusPill status={p.status}/></div>
     <div className="projectStageLabel"><span>Etapa registrada</span><strong>{macroLabel(p.stage)}</strong></div>
     <div className="projectMiniRail" role="img" aria-label={current>=0?`Etapa ${current+1} de 5: ${macroLabel(p.stage)}. Indicador de posição, não de prontidão.`:"Etapa ainda não classificada; nenhuma prontidão inferida."}>
      {macroStages.map((step,i)=><span key={step.label} className={i===current?"projectMiniStep current":i<current?"projectMiniStep done":"projectMiniStep"}>{step.label}</span>)}
     </div>
     <div className="portfolioFacts" aria-label="Sinais verificados do produto">
      <span>{signal.lastActivity}</span><span>{signal.nextAction}</span><span>{signal.preview}</span>
     </div>
     <div className="projectCardFooter"><span className="muted">{p.repository||"Repositório não informado"}</span><strong className="cardAction">Abrir acompanhamento →</strong></div>
    </Link>;
   })}
  </div>
 </>;
}
