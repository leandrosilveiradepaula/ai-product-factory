"use client";

import Link from "next/link";
import {useRouter} from "next/navigation";
import {useCallback,useEffect,useRef,useState} from "react";
import {CONSOLE_AREAS} from "./console-contract";

const destinations=[
 ...CONSOLE_AREAS.map(area=>({href:area.href,label:area.label,detail:area.description,group:"Áreas principais",keywords:area.id})),
 {href:"/projects/new",label:"Novo produto",detail:"Registrar uma solicitação",group:"Produtos",keywords:"criar cadastrar intake solicitação"},
 {href:"/runs",label:"Execuções detalhadas",detail:"Investigar uma run e sua evidência",group:"Investigação",keywords:"run logs worker"},
 {href:"/audit",label:"Auditoria",detail:"Consultar eventos registrados",group:"Investigação",keywords:"eventos histórico"},
 {href:"/evals",label:"Avaliações e testes",detail:"Consultar evidências de qualidade",group:"Investigação",keywords:"qa testes wcag"},
];

export function CommandCenter(){
 const [open,setOpen]=useState(false);
 const [query,setQuery]=useState("");
 const [selectedIndex,setSelectedIndex]=useState(0);
 const router=useRouter();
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
 const results=destinations.filter(item=>[item.label,item.detail,item.group,item.keywords].join(" ").toLocaleLowerCase("pt-BR").includes(query.trim().toLocaleLowerCase("pt-BR")));
 const groups=results.reduce<{label:string;items:typeof results}[]>((all,item)=>{
  const group=all.find(value=>value.label===item.group);if(group)group.items.push(item);else all.push({label:item.group,items:[item]});return all;
 },[]);
 useEffect(()=>{if(selectedIndex>=results.length)setSelectedIndex(0);},[results.length,selectedIndex]);
 const show=()=>{setQuery("");setSelectedIndex(0);setOpen(true);};
 const navigate=(href:string)=>{setOpen(false);router.push(href);};
 const chooseWithKeyboard=(event:React.KeyboardEvent<HTMLInputElement>)=>{
  if(!results.length)return;
  if(event.key==="ArrowDown"){event.preventDefault();setSelectedIndex(index=>Math.min(index+1,results.length-1));}
  if(event.key==="ArrowUp"){event.preventDefault();setSelectedIndex(index=>Math.max(index-1,0));}
  if(event.key==="Enter"&&results[selectedIndex]){event.preventDefault();navigate(results[selectedIndex].href);}
 };
 return <><button ref={triggerRef} type="button" className="commandCenterTrigger" onClick={show} aria-haspopup="dialog" aria-expanded={open}><span>Ir para…</span><kbd>Ctrl K</kbd></button>
 {open?<div className="commandCenterBackdrop" role="presentation" onMouseDown={close}><section ref={dialogRef} className="commandCenter" role="dialog" aria-modal="true" aria-labelledby="command-center-title" onMouseDown={event=>event.stopPropagation()}>
  <div><span className="eyebrow">Central de comando</span><h2 id="command-center-title">Ações e áreas da Factory</h2><p>Atalhos de navegação; nenhum comando operacional é executado aqui.</p></div>
  <label className="commandCenterSearch"><span>Filtrar áreas e ações</span><input autoFocus value={query} onChange={event=>{setQuery(event.target.value);setSelectedIndex(0);}} onKeyDown={chooseWithKeyboard} aria-describedby="command-center-help" placeholder="Ex.: execução, produto ou custos"/></label>
  <p id="command-center-help" className="visuallyHiddenStatus">Use as setas para escolher um resultado e Enter para navegar.</p>
  <div className="commandCenterList">{results.length?groups.map(group=><section className="commandCenterGroup" key={group.label}><h3>{group.label}</h3>{group.items.map(item=>{const index=results.indexOf(item);return <Link key={item.href} href={item.href} className={index===selectedIndex?"commandCenterResult selected":"commandCenterResult"} onMouseEnter={()=>setSelectedIndex(index)} onFocus={()=>setSelectedIndex(index)} onClick={event=>{event.preventDefault();navigate(item.href);}}><span><strong>{item.label}</strong><small>{item.detail}</small></span><span aria-hidden="true">→</span></Link>;})}</section>):<p className="commandCenterEmpty" role="status">Nenhuma área corresponde a esta busca.</p>}</div>
  <button type="button" className="secondary" onClick={close}>Fechar</button>
 </section></div>:null}</>;
}
