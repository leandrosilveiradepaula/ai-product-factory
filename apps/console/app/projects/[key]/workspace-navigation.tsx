"use client";

import {useEffect,useState} from "react";

export const workspaceSections=[
 {id:"project-control",label:"Visão geral"},
 {id:"workspace-canvas-title",label:"Canvas"},
 {id:"technical-pendencies",label:"Requisitos"},
 {id:"preview-policy",label:"Entregas"},
 {id:"project-history",label:"Histórico"},
 {id:"project-integrations",label:"Configurações"},
] as const;

type WorkspaceSectionId=(typeof workspaceSections)[number]["id"];

function fromHash():WorkspaceSectionId{
 const match=workspaceSections.find(section=>"#"+section.id===window.location.hash);
 return match?.id||"project-control";
}

/**
 * A real in-document workspace navigator. Its active state comes from the
 * document position, not from a lifecycle stage or inferred product progress.
 */
export function WorkspaceNavigation(){
 const [current,setCurrent]=useState<WorkspaceSectionId>("project-control");
 useEffect(()=>{
  const targets=workspaceSections.map(section=>document.getElementById(section.id)).filter((node):node is HTMLElement=>node!==null);
  const syncHash=()=>setCurrent(fromHash());
  syncHash();
  window.addEventListener("hashchange",syncHash);
  const observer=new IntersectionObserver(entries=>{
   const visible=entries.filter(entry=>entry.isIntersecting).sort((a,b)=>a.boundingClientRect.top-b.boundingClientRect.top)[0];
   if(visible&&workspaceSections.some(section=>section.id===visible.target.id))setCurrent(visible.target.id as WorkspaceSectionId);
  },{rootMargin:"-96px 0px -62% 0px",threshold:[0,.1,.5]});
  targets.forEach(target=>observer.observe(target));
  return()=>{window.removeEventListener("hashchange",syncHash);observer.disconnect();};
 },[]);
 return <nav className="projectWorkspaceTabs" aria-label="Áreas do workspace do produto">
  {workspaceSections.map(section=><a key={section.id} href={`#${section.id}`} aria-current={current===section.id?"location":undefined} onClick={()=>setCurrent(section.id)}>{section.label}</a>)}
  <span className="visuallyHiddenStatus" role="status" aria-live="polite">Seção atual: {workspaceSections.find(section=>section.id===current)?.label||"Visão geral"}</span>
 </nav>;
}
