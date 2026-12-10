import {getConsoleConfiguration} from "../../lib/control-plane";
import {getPrimaryCostPolicyView} from "../../lib/primary-cost-policy";
import {PrimaryCostPolicyPanel} from "./cost-policy-panel";
import {requireConsoleOperator} from "../../lib/auth-server";
import {ActionLink,PageHeader,SectionHeader,StatusPill} from "../ui";

function previewLabel(manifest:unknown){
 if(!manifest||typeof manifest!=="object")return "política não informada";
 const preview=(manifest as Record<string,unknown>).preview;
 if(!preview||typeof preview!=="object")return "política não informada";
 const mode=(preview as Record<string,unknown>).mode;
 return typeof mode==="string"?mode:"configurado";
}

export default async function Configuration({searchParams}:{searchParams:Promise<{cost_policy?:string;q?:string}>}){
 const [c,operator,policy,params]=await Promise.all([
  getConsoleConfiguration(),requireConsoleOperator(),getPrimaryCostPolicyView(),searchParams,
 ]);
 const search=(params?.q||"").trim().slice(0,120).toLocaleLowerCase("pt-BR");
 const projects=c.projects.filter(project=>[project.name,project.key,project.repository||"",project.kind,project.stage].join(" ").toLocaleLowerCase("pt-BR").includes(search));
 return <>
  <PageHeader eyebrow="Governança · políticas e circuit breakers" title="Configuração" subtitle="Políticas e estado administrativo da Factory. Use para governança e diagnóstico; projetos são conduzidos pelas telas de Projeto e Aprovações." actions={operator.role==="admin"?<ActionLink href="/admin/operators">Operadores</ActionLink>:<StatusPill status="active" label="perfil operador"/>}/>
  <nav className="configTabs" aria-label="Seções de configuração">
   <a href="#governanca">Governança</a>
   <a href="#modelos">Modelos</a>
   <a href="#orcamento">Orçamento e custos</a>
   <a href="#execucao">Execução</a>
   <a href="#preview">Preview</a>
   <a href="#seguranca">Segurança</a>
  </nav>
  <form className="portfolioFilters" method="GET" role="search" aria-label="Filtrar manifestos de projeto">
   <label><span>Buscar projeto administrativo</span><input name="q" defaultValue={params?.q||""} placeholder="Nome, chave, repositório ou etapa"/></label>
   <div className="portfolioFilterActions"><button className="primary" type="submit">Filtrar projetos</button>{search?<ActionLink href="/configuration" variant="ghostButton">Limpar filtro</ActionLink>:null}</div>
  </form>
  <p className="portfolioResultMeta" role="status">{search?`Exibindo ${projects.length} de ${c.projects.length} manifestos. Políticas globais não foram filtradas.`:`Exibindo os ${c.projects.length} manifestos registrados.`}</p>
  <div className="overviewGrid configOverviewGrid">
   <section className="denseStack">
    <div className="card" id="modelos">
     <div className="panelHeading"><strong>Política de provedores</strong><StatusPill status={c.controlPlaneConfigured?"healthy":"blocked"} label={c.controlPlaneConfigured?"Control Plane pronto":"Control Plane ausente"}/></div>
     <div className="configRows">
      <div><span>Modelo principal</span><strong>Política financeira abaixo</strong><small>o estado de credencial não é exposto no Console; custo pago sem ledger válido bloqueia</small></div>
      <div><span>Codex</span><strong>Rota condicionada</strong><small>uma execução só é elegível quando a autorização e a evidência durável existem</small></div>
      <div><span>Cross-repo</span><strong>Verificação por projeto</strong><small>sem evidência de instalação e capacidade, o acesso permanece bloqueado</small></div>
      <div><span>Release</span><strong>Decisão humana explícita</strong><small>o Console não declara que existe candidato liberável sem recibo de gate e SHA exato</small></div>
     </div>
    </div>

    <PrimaryCostPolicyPanel policy={policy} admin={operator.role==="admin"} feedback={params?.cost_policy}/>
    <div className="card" id="execucao">
     <SectionHeader title="Manifestos dos projetos" action={<span className="muted">{projects.length} de {c.projects.length} projetos</span>}/>
     <div className="denseStack">{projects.length?projects.map(p=><article className="detailItem" key={p.key}>
      <div className="cardTop"><div><strong>{p.name}</strong><div className="muted mono">{p.repository||p.key}</div></div><div className="badgeLine"><StatusPill status={p.kind}/><StatusPill status={p.stage} tone="accent"/></div></div>
      <details className="manifestDetails"><summary className="muted">Manifesto</summary><pre className="jsonBlock">{JSON.stringify(p.manifest,null,2)}</pre></details>
     </article>):<div className="emptyState">Nenhum manifesto corresponde ao filtro. Nenhuma política foi alterada.</div>}</div>
    </div>

    <div className="card" id="preview">
     <div className="panelHeading"><strong>Política de Preview</strong><StatusPill status="unverified" label="verificar por projeto"/></div>
     <p className="muted">Preview só é obrigatório quando a política do projeto e os paths alterados o exigem. Quando não for aplicável, a Factory registra a não aplicabilidade como evidência durável.</p>
     <div className="compactList">
      {projects.length?projects.map(p=><div className="compactRow" key={p.key}><span>{p.name}</span><span className="muted">{previewLabel(p.manifest)}</span></div>):<div className="compactRow"><span>Sem projetos para o filtro atual</span><span className="muted">nenhuma política inferida</span></div>}
     </div>
    </div>
   </section>

   <aside className="denseStack">
    <div className="card" id="governanca">
     <div className="panelHeading"><strong>Invariantes de operação</strong><StatusPill status="unverified" label="regras, não telemetria"/></div>
     <div className="compactList">
      <div className="compactRow"><span>Auto-merge</span><span className="muted">proibido</span></div>
      <div className="compactRow"><span>Preview sem política</span><span className="muted">fail-closed</span></div>
      <div className="compactRow"><span>Custo pago desconhecido</span><span className="muted">bloqueia</span></div>
      <div className="compactRow"><span>Benchmark de 63 perguntas</span><span className="muted">adiado</span></div>
      <div className="compactRow"><span>RLS público</span><span className="muted">sem policies permissivas</span></div>
     </div>
    </div>
    <div className="card" id="seguranca">
     <div className="panelHeading"><strong>Hardening administrativo</strong></div>
     <p className="muted">Leaked Password Protection permanece uma ação administrativa externa. O Console não amplia permissões nem altera Auth por conta própria.</p>
    </div>
    <div className="logPanel">config.control_plane = {c.controlPlaneConfigured?"ready":"missing"}<br/>config.projects = {c.projects.length}<br/>release.auto_merge = false<br/>preview.default = fail_closed</div>
   </aside>
  </div>
 </>;
}
