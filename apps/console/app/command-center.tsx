"use client";

import Link from "next/link";
import {useCallback,useEffect,useRef,useState} from "react";
import {CONSOLE_AREAS} from "./console-contract";

const destinations=[
 ...CONSOLE_AREAS.map(area=>({href:area.href,label:area.label,detail:area.description})),
 {href:"/projects/new",label:"Novo produto",detail:"Registrar uma solicitação"},
];

export function CommandCenter(){
 const [open,setOpen]=useState(false);
 const [query,setQuery]=useState("");
 const triggerRef=useRef<HTMLButtonElement>(null);
 const dialogRef=useRef<HTMLElement>(null);
 const close=useCallback(()=>{
  setOpen(false);
  window.requestAnimationFrame(()=>triggerRef.current?.focus());
 },[]);
 useEffect(()=>{
  const onKey=(event:KeyboardEvent)=>{
   if((event.metaKey||event.ctrlKey)&&event.key.toLowerCase()==="k"){
    event.preventDefault();
    setOpen(value=>{if(value)window.requestAnimationFrame(()=>triggerRef.current?.focus());return !value;});
    return;
   }
   if(event.key==="Escape")close();
  };
  window.addEventListener("keydown",onKey);return()=>window.removeEventListener("keydown",onKey);
 },[close]);
 useEffect(()=>{
  if(!open)return;
  const dialog=dialogRef.current;
  if(!dialog)return;
  const trapFocus=(event:KeyboardEvent)=>{
   if(event.key!=="Tab")return;
   const focusable=[...dialog.querySelectorAll<HTMLElement>('a[href],button:not([disabled]),input:not([disabled])')];
   if(!focusable.length){event.preventDefault();return;}
   const first=focusable[0],last=focusable[focusable.length-1];
   if(event.shiftKey&&document.activeElement===first){event.preventDefault();last.focus();}
   else if(!event.shiftKey&&document.activeElement===last){event.preventDefault();first.focus();}
  };
  dialog.addEventListener("keydown",trapFocus);
  return()=>dialog.removeEventListener("keydown",trapFocus);
 },[open]);
 const results=destinations.filter(item=>[item.label,item.detail].join(" ").toLocaleLowerCase("pt-BR").includes(query.trim().toLocaleLowerCase("pt-BR")));
 const show=()=>{setQuery("");setOpen(true);};
 return <><button ref={triggerRef} type="button" className="commandCenterTrigger" onClick={show} aria-haspopup="dialog" aria-expanded={open}><span>Ir para…</span><kbd>Ctrl K</kbd></button>
 {open?<div className="commandCenterBackdrop" role="presentation" onMouseDown={close}><section ref={dialogRef} className="commandCenter" role="dialog" aria-modal="true" aria-labelledby="command-center-title" onMouseDown={event=>event.stopPropagation()}>
  <div><span className="eyebrow">Central de comando</span><h2 id="command-center-title">Ações e áreas da Factory</h2><p>Atalhos de navegação; nenhum comando operacional é executado aqui.</p></div>
  <label className="commandCenterSearch"><span>Filtrar áreas e ações</span><input autoFocus value={query} onChange={event=>setQuery(event.target.value)} placeholder="Ex.: execução, produto ou custos"/></label>
  <div className="commandCenterList">{results.length?results.map(item=><Link key={item.href} href={item.href} onClick={()=>setOpen(false)}><span><strong>{item.label}</strong><small>{item.detail}</small></span><span aria-hidden="true">→</span></Link>):<p className="commandCenterEmpty" role="status">Nenhuma área corresponde a esta busca.</p>}</div>
  <button type="button" className="secondary" onClick={close}>Fechar</button>
 </section></div>:null}</>;
}
