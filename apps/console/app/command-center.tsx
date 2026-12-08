"use client";

import Link from "next/link";
import {useEffect,useState} from "react";
import {CONSOLE_AREAS} from "./console-contract";

const destinations=[
 ...CONSOLE_AREAS.map(area=>({href:area.href,label:area.label,detail:area.description})),
 {href:"/projects/new",label:"Novo produto",detail:"Registrar uma solicitação"},
];

export function CommandCenter(){
 const [open,setOpen]=useState(false);
 const [query,setQuery]=useState("");
 useEffect(()=>{
  const onKey=(event:KeyboardEvent)=>{if((event.metaKey||event.ctrlKey)&&event.key.toLowerCase()==="k"){event.preventDefault();setOpen(value=>!value);} if(event.key==="Escape")setOpen(false);};
  window.addEventListener("keydown",onKey);return()=>window.removeEventListener("keydown",onKey);
 },[]);
 const results=destinations.filter(item=>[item.label,item.detail].join(" ").toLocaleLowerCase("pt-BR").includes(query.trim().toLocaleLowerCase("pt-BR")));
 const show=()=>{setQuery("");setOpen(true);};
 return <><button type="button" className="commandCenterTrigger" onClick={show} aria-haspopup="dialog"><span>Ir para…</span><kbd>Ctrl K</kbd></button>
 {open?<div className="commandCenterBackdrop" role="presentation" onMouseDown={()=>setOpen(false)}><section className="commandCenter" role="dialog" aria-modal="true" aria-label="Central de comando" onMouseDown={event=>event.stopPropagation()}>
  <div><span className="eyebrow">Central de comando</span><h2>Ações e áreas da Factory</h2><p>Atalhos de navegação; nenhum comando operacional é executado aqui.</p></div>
  <label className="commandCenterSearch"><span>Filtrar áreas e ações</span><input autoFocus value={query} onChange={event=>setQuery(event.target.value)} placeholder="Ex.: execução, produto ou custos"/></label>
  <div className="commandCenterList">{results.length?results.map(item=><Link key={item.href} href={item.href} onClick={()=>setOpen(false)}><span><strong>{item.label}</strong><small>{item.detail}</small></span><span aria-hidden="true">→</span></Link>):<p className="commandCenterEmpty" role="status">Nenhuma área corresponde a esta busca.</p>}</div>
  <button type="button" className="secondary" onClick={()=>setOpen(false)}>Fechar</button>
 </section></div>:null}</>;
}
