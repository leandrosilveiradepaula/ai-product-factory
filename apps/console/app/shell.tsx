"use client";

import Link from "next/link";
import {usePathname,useRouter} from "next/navigation";
import {useCallback,useEffect,useRef,useState} from "react";
import type {ReactNode} from "react";
import {signOutAction} from "./auth-actions";
import {ConsoleNav} from "./nav";
import {ThemeToggle} from "./theme-toggle";
import {CommandCenter} from "./command-center";

type RouteContext={area:string;screen:string;purpose:string;advanced?:boolean};
function routeContext(pathname:string):RouteContext{
 if(pathname==="/")return{area:"Operação",screen:"Visão geral",purpose:"Comece aqui. Veja se existe alguma ação sua e acompanhe o estado geral da Factory."};
 if(pathname.startsWith("/projects/new"))return{area:"Projetos",screen:"Novo projeto",purpose:"Use para criar um produto novo ou importar um projeto que já está em andamento."};
 if(/^\/projects\/[^/]+/.test(pathname))return{area:"Projetos",screen:"Detalhes do projeto",purpose:"Esta é a tela principal de acompanhamento de um projeto. Veja a etapa atual e a próxima ação."};
 if(pathname==="/projects")return{area:"Projetos",screen:"Portfólio",purpose:"Use para escolher qual projeto acompanhar ou para iniciar um novo projeto."};
 if(pathname.startsWith("/gates"))return{area:"Decisões",screen:"Aprovações humanas",purpose:"Caixa de entrada das decisões que realmente precisam de você. Se estiver vazia, não há ação humana pendente."};
 if(pathname.startsWith("/runs"))return{area:"Diagnóstico",screen:"Execuções",purpose:"Tela avançada para inspecionar como uma tarefa foi executada. Não é uma etapa obrigatória do fluxo.",advanced:true};
 if(pathname.startsWith("/queue"))return{area:"Execução",screen:"Central de execução",purpose:"Acompanhe a fila, trabalhos reais e bloqueios sem confundir um pedido registrado com execução observada."};
 if(pathname.startsWith("/agents"))return{area:"Diagnóstico",screen:"Agentes da Factory",purpose:"Tela avançada para entender quais especialistas existem, sua capacidade e quais trabalhos estão executando.",advanced:true};
 if(pathname.startsWith("/orchestration"))return{area:"Diagnóstico",screen:"Orquestração",purpose:"Tela avançada do motor da Factory: prioridades, incidentes, reparos e prontidão de liberação.",advanced:true};
 if(pathname.startsWith("/evals"))return{area:"Qualidade",screen:"Avaliações e testes",purpose:"Evidências automáticas de qualidade. Normalmente você consulta esta tela para diagnóstico ou validação de um candidato.",advanced:true};
 if(pathname.startsWith("/deployments"))return{area:"Qualidade",screen:"Implantações",purpose:"Histórico de Preview e produção. Use para confirmar o que foi implantado e seu estado.",advanced:true};
 if(pathname.startsWith("/usage"))return{area:"Governança",screen:"Modelos e uso",purpose:"Observabilidade de custos, limites e uso de modelos. Não faz parte do fluxo diário normal.",advanced:true};
 if(pathname.startsWith("/audit"))return{area:"Governança",screen:"Log de auditoria",purpose:"Trilha técnica durável para investigação e compliance. Não exige acompanhamento diário.",advanced:true};
 if(pathname.startsWith("/configuration"))return{area:"Governança",screen:"Configuração",purpose:"Mostra políticas e estado operacional. Use para administração e diagnóstico, não para conduzir um projeto.",advanced:true};
 if(pathname.startsWith("/admin/operators"))return{area:"Governança",screen:"Operadores",purpose:"Administração de quem pode acessar e operar a Factory.",advanced:true};
 return{area:"Console",screen:"Factory",purpose:"Acompanhe projetos e intervenha apenas quando a Factory solicitar uma decisão."};
}
export function ConsoleShell({children,environmentLabel}:{children:ReactNode;environmentLabel:string}){
 const pathname=usePathname();
 const router=useRouter();
 const authOnly=pathname==="/login"||pathname==="/unauthorized";
 const context=routeContext(pathname);
 const [sidebarCollapsed,setSidebarCollapsed]=useState(false);
 const [attention,setAttention]=useState<{count:number;pendingHumanGateCount:number;pendingIntegrationActionCount:number;projects:string[]}|null>(null);
 const [attentionUnavailable,setAttentionUnavailable]=useState(false);
 const [attentionLoading,setAttentionLoading]=useState(true);
 const [transportDisconnected,setTransportDisconnected]=useState(false);
 const pendingTransportRoute=useRef<string|null>(null);
 const attentionSettled=useRef(false);
 // No synthetic server error. A genuine browser offline event is the source.
 // Keep the alert actionable after 'online' until the human retries.
 useEffect(()=>{
  const handleOffline=()=>setTransportDisconnected(true);
  if(!navigator.onLine)handleOffline();
  window.addEventListener("offline",handleOffline);
  return()=>window.removeEventListener("offline",handleOffline);
 },[]);
 useEffect(()=>{
  try{setSidebarCollapsed(window.localStorage.getItem("factory.sidebar.collapsed")==="true");}catch{}
 },[]);
 const toggleSidebar=()=>setSidebarCollapsed(value=>{
  const next=!value;
  try{window.localStorage.setItem("factory.sidebar.collapsed",String(next));}catch{}
  return next;
 });
 const rememberNavigation=useCallback((href:string)=>{
  if(navigator.onLine)return false;
  pendingTransportRoute.current=href;
  setTransportDisconnected(true);
  // Keep the current document mounted until the recorded navigation is retried.
  return true;
 },[]);
 const retryTransport=()=>{
  if(!navigator.onLine)return;
  const requested=pendingTransportRoute.current;
  pendingTransportRoute.current=null;
  setTransportDisconnected(false);
  if(requested&&requested!==pathname)router.push(requested);
  else router.refresh();
 };
 // A slower stale response (including 503) must never replace a newer
 // snapshot after focus, route change or a new poll.
 const attentionEpoch=useRef(0);
 const refreshAttention=useCallback(async()=>{
  const epoch=++attentionEpoch.current;
  if(!attentionSettled.current)setAttentionLoading(true);
  try{
   const response=await fetch("/api/human-attention",{cache:"no-store"});
   if(!response.ok)throw new Error("attention unavailable");
   const snapshot:unknown=await response.json();
   if(!snapshot||typeof snapshot!=="object"||!("status" in snapshot)||snapshot.status!=="ok"||!("count" in snapshot)||typeof snapshot.count!=="number"||!Number.isSafeInteger(snapshot.count)||Number(snapshot.count)<0||!("pendingHumanGateCount" in snapshot)||typeof snapshot.pendingHumanGateCount!=="number"||!Number.isSafeInteger(snapshot.pendingHumanGateCount)||snapshot.pendingHumanGateCount<0||!("pendingIntegrationActionCount" in snapshot)||typeof snapshot.pendingIntegrationActionCount!=="number"||!Number.isSafeInteger(snapshot.pendingIntegrationActionCount)||snapshot.pendingIntegrationActionCount<0||snapshot.count!==snapshot.pendingHumanGateCount+snapshot.pendingIntegrationActionCount||!("projects" in snapshot)||!Array.isArray(snapshot.projects)||!snapshot.projects.every((p:unknown)=>typeof p==="string"))throw new Error("invalid attention snapshot");
   if(epoch===attentionEpoch.current){
    setAttention({count:Number(snapshot.count),pendingHumanGateCount:Number(snapshot.pendingHumanGateCount),pendingIntegrationActionCount:Number(snapshot.pendingIntegrationActionCount),projects:snapshot.projects});
    setAttentionUnavailable(false);
    setAttentionLoading(false);
    attentionSettled.current=true;
   }
  }catch{
   if(epoch===attentionEpoch.current){
    setAttention(null);setAttentionUnavailable(true);
    setAttentionLoading(false);
    attentionSettled.current=true;
   }
  }
 },[]);
 const retryAttention=()=>{
  attentionSettled.current=false;
  setAttentionLoading(true);
  void refreshAttention();
 };
 useEffect(()=>{
  if(authOnly){
   ++attentionEpoch.current;
   setAttention(null);
   setAttentionUnavailable(false);
   setAttentionLoading(false);
   attentionSettled.current=false;
   return()=>{++attentionEpoch.current;};
  }
  void refreshAttention();
  const tick=window.setInterval(()=>{if(document.visibilityState==="visible")void refreshAttention();},60000);
  const onFocus=()=>{void refreshAttention();};
  window.addEventListener("focus",onFocus);
  return()=>{++attentionEpoch.current;window.clearInterval(tick);window.removeEventListener("focus",onFocus);};
 },[refreshAttention,pathname,authOnly]);
 if(authOnly){
  return <div className="authShell">
   <main className="authMain">{children}</main>
  </div>;
 }
 return <div className="consoleShell">
  <input className="sidebarToggle" type="checkbox" checked={sidebarCollapsed} onChange={toggleSidebar} aria-hidden="true" tabIndex={-1}/>
  <Link href="#main-content" className="skipToMain">Pular para o conteúdo principal</Link>
  <aside className="sidebar">
   <div className="brandRow">
    <Link href="/" className="brandBlock">
     <img className="brandMark" src="/ai-product-factory-logo.png" alt=""/>
     <div className="brandText"><strong>AI Product Factory</strong><span>PAINEL DE CONTROLE</span></div>
    </Link>
    <button type="button" className="collapseButton" onClick={toggleSidebar} aria-label={sidebarCollapsed?"Expandir navegação":"Recolher navegação"} title={sidebarCollapsed?"Expandir navegação":"Recolher navegação"}>
     <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m14 6-6 6 6 6" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/></svg>
    </button>
   </div>
   <div className="workspacePicker"><svg className="workspaceGlyph" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><rect x="3.5" y="3.5" width="7" height="7" rx="1" fill="none" stroke="currentColor" strokeWidth="1.7"/><rect x="13.5" y="3.5" width="7" height="7" rx="1" fill="none" stroke="currentColor" strokeWidth="1.7"/><rect x="3.5" y="13.5" width="7" height="7" rx="1" fill="none" stroke="currentColor" strokeWidth="1.7"/><rect x="13.5" y="13.5" width="7" height="7" rx="1" fill="none" stroke="currentColor" strokeWidth="1.7"/></svg><span>Infodive</span></div>
   <div className="desktopSidebarContent">
    <ConsoleNav attentionCount={attention?.pendingHumanGateCount??null} onNavigate={rememberNavigation}/>
    <div className="sidebarFooter">
     <div className="sidebarHealth"><span>Ambiente de trabalho</span></div>
     <div className="sidebarFooterRow"><span className="envBadge">{environmentLabel}</span><form action={signOutAction}><button type="submit" className="signOut">Sair</button></form></div>
    </div>
   </div>
   <details className="mobileNav" key={pathname}>
    <summary><span>Menu completo</span><span className="mobileNavHint">{context.screen}</span></summary>
    <div className="mobileNavBody">
     <ConsoleNav attentionCount={attention?.pendingHumanGateCount??null} onNavigate={rememberNavigation}/>
     <div className="mobileNavFooter"><span className="envBadge">{environmentLabel}</span><form action={signOutAction}><button type="submit" className="signOut">Sair</button></form></div>
    </div>
   </details>
  </aside>
  <nav className="mobileQuickNav" aria-label="Navegação rápida">
   <Link href="/" prefetch={false} onNavigate={event=>{if(rememberNavigation("/"))event.preventDefault();}} aria-current={pathname==="/"?"page":undefined} className={pathname==="/"?"mobileQuickLink active":"mobileQuickLink"}><svg aria-hidden="true" focusable="false" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="m3 10 9-7 9 7v10h-6v-6H9v6H3z"/></svg>Início</Link>
   <Link href="/projects" prefetch={false} onNavigate={event=>{if(rememberNavigation("/projects"))event.preventDefault();}} aria-current={pathname.startsWith("/projects")?"page":undefined} className={pathname.startsWith("/projects")?"mobileQuickLink active":"mobileQuickLink"}><svg aria-hidden="true" focusable="false" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><rect x="4" y="4" width="16" height="16" rx="1"/><path d="M8 9h8M8 13h8M8 17h6"/></svg>Projetos</Link>
   <Link href="/queue" prefetch={false} onNavigate={event=>{if(rememberNavigation("/queue"))event.preventDefault();}} aria-current={pathname.startsWith("/queue")?"page":undefined} className={pathname.startsWith("/queue")?"mobileQuickLink active":"mobileQuickLink"}><svg aria-hidden="true" focusable="false" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M6 6.5h14M6 12h14M6 17.5h14"/><circle cx="3.5" cy="6.5" r=".7" fill="currentColor" stroke="none"/><circle cx="3.5" cy="12" r=".7" fill="currentColor" stroke="none"/><circle cx="3.5" cy="17.5" r=".7" fill="currentColor" stroke="none"/></svg>Execução</Link>
   <Link href="/gates" prefetch={false} onNavigate={event=>{if(rememberNavigation("/gates"))event.preventDefault();}} aria-current={pathname.startsWith("/gates")?"page":undefined} className={pathname.startsWith("/gates")?"mobileQuickLink active":"mobileQuickLink"}><svg aria-hidden="true" focusable="false" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="m4 12 5 5L20 6"/></svg>Decisões{attention&&attention.pendingHumanGateCount>0?<strong className="mobileQuickCount">{attention.pendingHumanGateCount}</strong>:null}</Link>
  </nav>
  <div className="workspace">
   <header className={attentionLoading||attentionUnavailable||(attention&&attention.count>0)?"topbar hasAttention":"topbar"}>
    <div className="topbarTrail"><span>{context.area}</span><b>/</b><strong>{context.screen}</strong></div>
    <div className="topbarMeta">
     <CommandCenter/>
     <ThemeToggle/>
     {attentionLoading?<span className="topbarAttention loading" role="status" aria-live="polite">Carregando aprovações…</span>
      :attentionUnavailable?<div className="topbarAttentionRecovery">
       <Link href="/gates" className="topbarAttention active" role="status">Aprovações indisponíveis</Link>
       <button type="button" className="topbarAttentionRetry" onClick={retryAttention}>Tentar novamente</button>
      </div>
      :attention&&attention.count>0?<Link href="/gates" className="topbarAttention active">{attention.pendingHumanGateCount>0?attention.pendingHumanGateCount+" "+(attention.pendingHumanGateCount===1?"decisão pendente":"decisões pendentes"):""}{attention.pendingHumanGateCount>0&&attention.pendingIntegrationActionCount>0?" · ":""}{attention.pendingIntegrationActionCount>0?attention.pendingIntegrationActionCount+" "+(attention.pendingIntegrationActionCount===1?"configuração de integração":"configurações de integração"):""}</Link>
      :<span className="visuallyHiddenStatus" role="status" aria-live="polite">Nenhuma aprovação pendente</span>}
     <span className="topbarEnvironment">{environmentLabel}</span>
    </div>
   </header>
   <main className="main" id="main-content" tabIndex={-1}>
    {context.advanced?<details className="technicalRouteHelp">
     <summary>Sobre esta área técnica</summary>
     <p>{context.purpose}</p>
     <Link href="/" className="screenGuideLink">Voltar à visão geral</Link>
    </details>:null}
    {attention&&attention.pendingHumanGateCount>0&&pathname.startsWith("/projects/")&&attention.projects.includes(decodeURIComponent(pathname.split("/")[2]||""))?<Link href="/gates" className="projectHumanAttention" role="status"><strong>Decisão humana pendente neste projeto</strong><span>A Factory precisa de sua resposta para continuar. Abrir aprovações →</span></Link>:null}
    {transportDisconnected?<div className="card consoleRouteError" role="alert" aria-live="assertive" aria-atomic="true">
     <h1>Conexão interrompida</h1>
     <p className="muted">A conexão do navegador foi interrompida. Nenhuma ação foi confirmada. Reconecte-se e tente novamente para consultar o estado atual da Factory.</p>
     <button type="button" className="primary" onClick={retryTransport}>Tentar novamente</button>
    </div>:children}
   </main>
  </div>

 </div>;
}
